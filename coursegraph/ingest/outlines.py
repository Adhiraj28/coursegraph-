"""Read course outlines (syllabi) and split them into sections.

Outlines are not public, so they are not downloaded: the team puts the ones they
have in outlines/, named COURSE-NUMBER-TERM, for example COMP-3150-F26.pdf
(F = Fall, W = Winter, S = Summer). A scanned outline with no text layer is used
through a transcription saved next to it as COMP-2650-S25.transcribed.txt.

Most School of Computer Science outlines follow one template: a column of bold
section labels (INSTRUCTOR:, COURSE EVALUATION:, ...) with the content beside
them, followed by several pages of standard policy text that is the same in
every outline. Only the course-specific sections are kept; the standard text
would otherwise fill every search with identical passages. An outline that does
not follow the template is kept whole.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

FILE_NAME = re.compile(r"^([A-Za-z]{4})-(\d{4})([A-Za-z]?)-([FWS])(\d{2})", re.I)
TERMS = {"F": "Fall", "W": "Winter", "S": "Summer"}
BOLD_FLAG = 16

# Section labels, normalised (capitals, no "*" or ":"), and how each is shown.
# A label mapped to None starts a section that is left out.
LABELS: dict[str, str | None] = {
    "INSTRUCTOR": "Instructor (professor, contact and office hours)",
    "PRE-REQUISITES": "Prerequisites",
    "PREREQUISITES": "Prerequisites",
    "LECTURES/LABS": "Lectures and labs (times and rooms)",
    "LECTURES": "Lectures and labs (times and rooms)",
    "LABS": "Lectures and labs (times and rooms)",
    "LEARNING OUTCOMES": "Learning outcomes",
    "REQUIRED TEXTBOOK": "Textbook",
    "RECOMMENED TEXTBOOK": "Textbook",
    "RECOMMENDED TEXTBOOK": "Textbook",
    "COURSE EVALUATION": "Evaluation (grading and mark weights)",
    "COURSE SCHEDULE": "Schedule (weekly topics)",
    "IMPORTANT DATES": "Important dates",
    "ASSIGNMENTS AND COURSE WORK": "Assignments and course work",
    "USE OF GENERATIVE AI": "Generative AI policy",
    # The calendar already has the description; the rest is the same in every outline.
    "COURSE DESCRIPTION": None,
    "LAND ACKNOWLEDGEMENT": None,
    "TEACHING ASSISTANT(S)": None,
    "RESOURCES": None,
    "GRADING": None,
    "SPTS": None,
    "SUPPORT CONTACTS": None,
    "STUDENT ACCOMMODATIONS": None,
    "PRIVACY AND COPYRIGHTS": None,
    "SAFETY, ACADEMIC INTEGRITY, AND NON-ACADEMIC MISCONDUCT": None,
    "CONFIDENTIALITY AGREEMENT & STATEMENT OF HONESTY": None,
    "PENALTIES AND DISCIPLINARY ACTION FOR DEFICIENT TERM WORK": None,
}
# Paragraphs that open with these are template text, the same in every outline.
BOILERPLATE = (
    "Note: Only email", "*The course outline that is available", "Never used Microsoft Teams",
    "Download the free MS Teams", "Getting Started - Students", "Note: Students are strongly encouraged",
    "(The instructor reserves the right", "*Note: Students are advised", "*Note:", "This course assumes the student",
    "No student is allowed to take a course more than two times", "*This description is from the official",
    "(source: https://ctl2", "Source: https://ctl2", "(source:", "Campus Bookstore", "Leddy Library",
    "- Campus Bookstore", "- Leddy Library", "Click or tap here to enter text", "School of Computer Science - Page",
    "Costs of Textbooks and Other Learning Materials", "Each publicly assisted college",
    "Each textbook or other learning material", "Whether any restrictions would prevent",
    "- Each textbook", "- Whether any restrictions",
)
# Template text that also turns up in the middle of a paragraph: the paragraph is cut there.
CUT_AT = ("Note: Only email originating", "Never used Microsoft Teams")
PLACEHOLDER = "Click or tap here to enter text."
MAX_CHARS = 1500


@dataclass
class Section:
    label: str
    page: int
    paragraphs: list[str] = field(default_factory=list)


@dataclass
class Outline:
    code: str               # COMP-3150
    term: str               # Fall 2026
    term_code: str          # F26
    path: Path
    title: str = ""
    section_letter: str = ""
    sections: list[Section] = field(default_factory=list)

    @property
    def name(self) -> str:
        section = f" section {self.section_letter}" if self.section_letter else ""
        return f"{self.code}{section} course outline, {self.term}"


@dataclass
class _Line:
    text: str
    bold: bool
    page: int
    block: int


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _normalise(label: str) -> str:
    text = _clean(label).upper().replace("*", "").rstrip(":").strip()
    text = re.sub(r"\s*-\s*", "-", text)
    if text.startswith("USE OF GENERATIVE AI"):
        return "USE OF GENERATIVE AI"
    return text


def _is_label_prefix(text: str) -> bool:
    norm = _normalise(text)
    return bool(norm) and any(label.startswith(norm) for label in LABELS)


def _pdf_lines(path: Path) -> list[_Line]:
    lines: list[_Line] = []
    with pymupdf.open(path) as doc:
        block_no = 0
        for page_no, page in enumerate(doc, start=1):
            for block in page.get_text("dict")["blocks"]:
                block_no += 1
                for raw in block.get("lines", []):
                    spans = [s for s in raw["spans"] if s["text"].strip()]
                    if not spans:
                        continue
                    text = _clean("".join(s["text"] for s in raw["spans"]))
                    bold = all(s["flags"] & BOLD_FLAG or "Bold" in s["font"] for s in spans)
                    lines.append(_Line(text, bold, page_no, block_no))
    return lines


def _text_lines(path: Path) -> list[_Line]:
    """Lines of a transcription. A capitalised line ending in a colon is a section label."""
    lines: list[_Line] = []
    page = 1
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines()):
        text = _clean(raw)
        if not text:
            continue
        if m := re.match(r"^=== page (\d+) ===$", text):
            page = int(m.group(1))
            continue
        label = (text.endswith(":") and text.upper() == text) or text.startswith("Use of Generative AI")
        lines.append(_Line(text, label, page, n))
    return lines


def _join(lines: list[_Line]) -> list[str]:
    """Turn the lines of one section into paragraphs: one per text block, bullets kept as list items."""
    paragraphs: list[str] = []
    current: list[str] = []
    block = None
    pending_bullet = False

    def flush():
        nonlocal current
        if current:
            text = ""
            for part in current:
                text = part if not text else (text + part if text.endswith("-") and not part.startswith("-") else text + " " + part)
            paragraphs.append(text)
        current = []

    for line in lines:
        text = line.text
        if text in ("•", "-", "•", ""):
            flush()
            pending_bullet = True
            block = line.block
            continue
        starts_item = pending_bullet or text.startswith(("- ", "• ", "• ")) or re.match(r"^\d+\.\s", text)
        if line.block != block or starts_item or line.bold:
            flush()
        if pending_bullet:
            text = "- " + text
            pending_bullet = False
        elif text.startswith(("• ", "• ")):
            text = "- " + text[2:]
        current.append(text)
        block = line.block
    flush()
    cleaned = []
    for paragraph in paragraphs:
        paragraph = paragraph.replace(PLACEHOLDER, "").strip()
        for marker in CUT_AT:
            if marker in paragraph:
                paragraph = paragraph[: paragraph.index(marker)].strip()
        if paragraph and not paragraph.startswith(BOILERPLATE):
            cleaned.append(paragraph)
    return cleaned


def _split(lines: list[_Line]) -> tuple[list[_Line], list[tuple[str | None, list[_Line]]]]:
    """Split lines into the text before the first label and a list of (label, lines) sections."""
    preamble: list[_Line] = []
    sections: list[tuple[str | None, list[_Line]]] = []
    i = 0
    in_ai_policy = False
    while i < len(lines):
        line = lines[i]
        if line.bold and _is_label_prefix(line.text):
            # A label may be wrapped over several bold lines: "COURSE" / "EVALUATION:".
            j, text = i, ""
            while j < len(lines) and lines[j].bold:
                part = lines[j].text
                candidate = part if not text else (text + part if text.endswith("-") else text + " " + part)
                if not _is_label_prefix(candidate):
                    break
                text, j = candidate, j + 1
                if _normalise(text) in LABELS:
                    break
            norm = _normalise(text)
            if norm in LABELS:
                sections.append((LABELS[norm], [lines[j - 1]] if norm == "USE OF GENERATIVE AI" else []))
                in_ai_policy = norm == "USE OF GENERATIVE AI"
                i = j
                continue
        if in_ai_policy and line.bold:
            # The AI policy is one paragraph inside a longer policy section; the next sub-heading ends it.
            sections.append((None, []))
            in_ai_policy = False
        (sections[-1][1] if sections else preamble).append(line)
        i += 1
    return preamble, sections


def _title(preamble: list[_Line], code: str) -> str:
    """The course title from the outline's heading lines."""
    number = code.split("-")[1]
    for line in preamble:
        text = line.text
        if number in text.replace(" ", "") and len(text) > 12:            # "COMP 4990A Project Management: ..."
            return re.sub(rf"^[A-Za-z]{{4}}[- ]?{number}[A-Za-z]?\s*", "", text).strip()
    candidates = [
        l.text for l in preamble
        if not re.search(r"\d", l.text) and "SCHOOL" not in l.text.upper() and "S Y L" not in l.text.upper()
        and "SYLLABUS" not in l.text.upper() and "COMPUTER" != l.text.upper() and "SCIENCE" != l.text.upper()
        and len(l.text) > 6
    ]
    return candidates[0] if candidates else ""


def read_outline(path: Path) -> Outline:
    m = FILE_NAME.match(path.name)
    if not m:
        raise ValueError(f"{path.name}: outline files must be named like COMP-3150-F26.pdf")
    subject, number, letter, season, year = m.groups()
    outline = Outline(
        code=f"{subject.upper()}-{number}", term=f"{TERMS[season.upper()]} 20{year}",
        term_code=f"{season.upper()}{year}", path=path, section_letter=letter.upper(),
    )
    lines = _text_lines(path) if path.suffix == ".txt" else _pdf_lines(path)
    preamble, sections = _split(lines)
    outline.title = _title(preamble, outline.code)
    kept = [(label, body) for label, body in sections if label]
    if not kept:
        # No template labels: keep the whole outline (minus its heading lines) as one section.
        body = [l for l in lines if l not in preamble[:3]]
        kept = [("Course outline", body)]
    merged: dict[str, Section] = {}
    for label, body in kept:
        paragraphs = _join(body)
        if not paragraphs:
            continue
        if label in merged:                     # "LECTURES:" and "LABS:" share one section
            merged[label].paragraphs += paragraphs
        else:
            merged[label] = Section(label, body[0].page if body else 1, paragraphs)
    outline.sections = list(merged.values())
    return outline


def read_outlines(folder: Path) -> list[Outline]:
    """Every outline in the folder. A PDF with no text uses its .transcribed.txt instead."""
    outlines = []
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() == ".pdf":
            transcription = path.with_suffix(".transcribed.txt")
            with pymupdf.open(path) as doc:
                has_text = any(page.get_text().strip() for page in doc)
            if not has_text:
                if not transcription.exists():
                    print(f"  skipped {path.name}: it is a scan with no text, and has no transcription")
                    continue
                path = transcription
            outlines.append(read_outline(path))
    return outlines


def chunk(outline: Outline) -> list[tuple[str, str, int]]:
    """(label, text, page) chunks; each starts with a line naming the course, term and section."""
    title = f" {outline.title}" if outline.title else ""
    out = []
    for section in outline.sections:
        header = f"{outline.code}{title} course outline ({outline.term}) > {section.label}"
        pieces: list[tuple[str, int]] = []
        for paragraph in section.paragraphs:
            if pieces and len(pieces[-1][0]) + len(paragraph) + 1 <= MAX_CHARS:
                pieces[-1] = (pieces[-1][0] + "\n" + paragraph, pieces[-1][1])
            else:
                pieces.append((paragraph[: MAX_CHARS * 2], section.page))
        for text, page in pieces:
            out.append((section.label, f"{header}\n\n{text}", page))
    return out
