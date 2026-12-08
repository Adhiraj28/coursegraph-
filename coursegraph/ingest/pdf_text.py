"""Read a calendar PDF into styled lines.

Font size and weight are kept because they are the only reliable marker of
structure in the calendar: section titles are large and bold, course headings and
sub-headings are bold at body size, and the running page header is small.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

BOLD_FLAG = 16
HEADER_MAX_SIZE = 9.0   # the running header and page number are set in 7.5pt
BLANK_LINE_GAP = 1.8    # in multiples of the font size


@dataclass(frozen=True)
class Line:
    text: str
    page: int       # 1-based; matches the page number printed in the calendar
    size: float
    bold: bool
    after_gap: bool = False     # preceded by a blank line on the page, i.e. starts a new paragraph


def _clean(text: str) -> str:
    # NFKC folds ligatures (ﬁ -> fi) and non-breaking spaces into plain characters.
    return " ".join(unicodedata.normalize("NFKC", text).split())


def read_lines(pdf_path: Path, first_page: int = 1, last_page: int | None = None) -> list[Line]:
    """Return the text lines of pages first_page..last_page (inclusive, 1-based)."""
    lines: list[Line] = []
    with pymupdf.open(pdf_path) as doc:
        last_page = min(last_page or len(doc), len(doc))
        for page_no in range(first_page, last_page + 1):
            page_prev_y = None
            for block in doc[page_no - 1].get_text("dict")["blocks"]:
                prev_y = None
                for raw in block.get("lines", []):
                    spans = [s for s in raw["spans"] if s["text"].strip()]
                    if not spans:
                        continue
                    main = max(spans, key=lambda s: len(s["text"]))
                    if main["size"] < HEADER_MAX_SIZE:
                        continue
                    text = _clean("".join(s["text"] for s in raw["spans"]))
                    bold = all(s["flags"] & BOLD_FLAG or "Bold" in s["font"] for s in spans)
                    y = raw["bbox"][1]
                    # A list number and its text share a baseline but arrive as two lines.
                    if prev_y is not None and abs(y - prev_y) < 3:
                        last = lines[-1]
                        lines[-1] = Line(f"{last.text} {text}", page_no, last.size, last.bold and bold, last.after_gap)
                    else:
                        # Consecutive lines sit about 1.2x the font size apart; a blank line doubles that.
                        after_gap = page_prev_y is not None and y - page_prev_y > BLANK_LINE_GAP * main["size"]
                        lines.append(Line(text, page_no, round(main["size"], 1), bold, after_gap))
                    prev_y = page_prev_y = y
    return lines


def join_lines(texts: list[str]) -> str:
    """Join wrapped lines into one paragraph.

    A line ending in a hyphen is joined without a space, because the calendar
    breaks course codes across lines ("COMP-" / "1000").
    """
    out = ""
    for text in texts:
        if not out:
            out = text
        elif out.endswith("-"):
            out += text
        else:
            out += " " + text
    return out
