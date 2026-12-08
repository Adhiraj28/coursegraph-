"""Extract course entries from the calendar and structure their requisites.

A course entry in the calendar looks like this (the first line is bold):

    COMP-1410. Introduction to Algorithms and Programming II
    This course is the continuation of COMP-1400 ... (Prerequisite: COMP-1000
    (or MATH-1720) and COMP-1400.) (3 lecture and 1.5 laboratory hours a week).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from coursegraph.ingest.pdf_text import Line, join_lines

HEADING = re.compile(r"^([A-Z]{4})-(\d{4})\.?\s+(\S.*)$")
CODE = re.compile(r"\b[A-Z]{4}-\d{4}\b")
SECTION_SIZE = 14.0     # lines this large are section titles, never course text
DEPARTMENT_SIZE = 30.0  # department names are set in 36pt

# A requisite note is usually parenthesised: "(Prerequisite: ...)". The colon is
# sometimes missing inside parentheses, so it is only optional there.
_PREREQ = re.compile(r"(?:\(\s*Pre-?requisites?\b:?|\bPre-?requisites?:)\s*", re.I)
_ANTIREQ = re.compile(r"(?:\(\s*Anti-?requisites?\b:?|\bAnti-?requisites?:)\s*", re.I)
_COREQ = re.compile(r"((?:Recommended\s+)?)Co-?requisites?:\s*", re.I)
# One note sometimes runs straight into the next: "(Prerequisite: COMP-2547, Antirequisite: COMP-3150)".
_NEXT_NOTE = re.compile(r"[,;]?\s*\b(?:Recommended\s+)?(?:Anti-?requisites?|Co-?requisites?|Pre-?requisites?\s+or)\b", re.I)
# "COMP-1000 and 2087" means COMP-1000 and COMP-2087.
_SHORTHAND = re.compile(r"\b([A-Z]{4})-(\d{4})(\s*(?:,|and|or)\s*)(\d{4})\b(?!-)")


@dataclass
class Course:
    code: str
    subject: str
    title: str
    department: str
    description: str                  # the calendar text, unmodified apart from line joins
    page: int
    prerequisites: str = ""           # as worded in the calendar
    prerequisite_codes: list[str] = field(default_factory=list)
    prerequisites_ambiguous: bool = False
    corequisites: str = ""
    antirequisites: str = ""
    antirequisite_codes: list[str] = field(default_factory=list)
    required_by: list[str] = field(default_factory=list)   # courses that list this one as a prerequisite

    def to_dict(self) -> dict:
        return asdict(self)


def _note_text(description: str, start: int) -> str:
    """Return the requisite wording that begins at `start`.

    The note ends at its closing parenthesis or at the end of its first sentence.
    The calendar sometimes forgets to close a note before opening the next one,
    as in "(Prerequisites: COMP-2540 and (STAT-2910 or STAT-2920) (3 lecture hours",
    so a ")" that is directly followed by "(" also ends the note.
    """
    following = _NEXT_NOTE.search(description, start)
    end = following.start() if following else len(description)
    depth = 1
    i = start
    while i < end:
        ch = description[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                break
            if description[i + 1 :].lstrip().startswith("("):
                i += 1
                break
        elif ch == "." and (i + 1 == len(description) or description[i + 1] in " )"):
            break
        i += 1
    return description[start:i].strip(" .;,")


def _codes(text: str) -> list[str]:
    """The course codes in a requisite note, including numbers that borrow the previous code's subject."""
    while (expanded := _SHORTHAND.sub(r"\1-\2\3\1-\4", text)) != text:
        text = expanded
    return list(dict.fromkeys(CODE.findall(text)))


def _is_ambiguous(prerequisites: str) -> bool:
    """True when "and" and "or" are mixed at the top level with no parentheses to order them."""
    top_level = re.sub(r"\([^()]*\)", " ", prerequisites).lower()
    return bool(re.search(r"\band\b", top_level) and re.search(r"\bor\b", top_level))


def parse_requisites(description: str) -> dict:
    """Pull prerequisite, corequisite and antirequisite wording out of a description."""
    out = {
        "prerequisites": "",
        "prerequisite_codes": [],
        "prerequisites_ambiguous": False,
        "corequisites": "",
        "antirequisites": "",
        "antirequisite_codes": [],
    }
    if m := _PREREQ.search(description):
        text = _note_text(description, m.end())
        out["prerequisites"] = text
        out["prerequisite_codes"] = _codes(text)
        out["prerequisites_ambiguous"] = _is_ambiguous(text)
    if m := _ANTIREQ.search(description):
        text = _note_text(description, m.end())
        out["antirequisites"] = text
        out["antirequisite_codes"] = _codes(text)
    if m := _COREQ.search(description):
        text = _note_text(description, m.end())
        out["corequisites"] = f"{text} (recommended)" if m.group(1) else text
    return out


def parse_courses(lines: list[Line]) -> list[Course]:
    """Find every course entry in the calendar lines."""
    courses: dict[str, Course] = {}
    department = ""
    current: Course | None = None
    body: list[str] = []
    in_title = False

    def close() -> None:
        nonlocal current, body
        if current is not None:
            current.description = join_lines(body)
            for key, value in parse_requisites(current.description).items():
                setattr(current, key, value)
            # Programs sometimes repeat a course heading in a list; the real entry has the longest text.
            known = courses.get(current.code)
            if known is None or len(current.description) > len(known.description):
                courses[current.code] = current
        current, body = None, []

    previous_size = 0.0
    for line in lines:
        if line.size >= SECTION_SIZE:
            close()
            if line.size >= DEPARTMENT_SIZE:
                # A long department name wraps onto a second line of the same size.
                wrapped = previous_size >= DEPARTMENT_SIZE
                department = f"{department} {line.text}" if wrapped else line.text
            previous_size = line.size
            continue
        previous_size = line.size
        match = HEADING.match(line.text) if line.bold else None
        if match:
            close()
            subject, number, title = match.groups()
            current = Course(
                code=f"{subject}-{number}", subject=subject, title=title,
                department=department, description="", page=line.page,
            )
            in_title = True
        elif current is None:
            continue
        elif line.bold and in_title:
            current.title += " " + line.text      # a long title wrapped onto a second line
        elif line.bold:
            close()                                # a bold sub-heading inside a course list
        else:
            in_title = False
            body.append(line.text)
    close()

    for course in courses.values():
        for code in course.prerequisite_codes:
            if code in courses and code != course.code:
                courses[code].required_by.append(course.code)
    for course in courses.values():
        course.required_by.sort()
    return sorted(courses.values(), key=lambda c: c.code)
