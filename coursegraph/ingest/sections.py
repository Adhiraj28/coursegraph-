"""Chunk the prose parts of the calendar: program requirements and regulations.

The calendar's heading hierarchy is recovered from font size:

    36pt  department            COMPUTER SCIENCE
    20pt  part                  PROGRAMS
    16pt  program / topic       Bachelor of Computer Science (Honours)
    bold  sub-heading           Degree Requirements

Each chunk carries its full heading path as its first line, so a passage such as
"Total courses: forty" still says which program it belongs to once it is cut
loose from the page.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from coursegraph.ingest.courses import HEADING as COURSE_HEADING
from coursegraph.ingest.pdf_text import Line, join_lines

MAX_CHARS = 1500        # the embedding model only reads ~256 tokens; longer chunks dilute retrieval
SHORT_LINE = 70         # a line this short that ends a sentence is the end of a paragraph
LIST_ITEM = re.compile(r"^(\([a-z]{1,3}\)|\d{1,2}\.|[•▪\-–])\s")
SENTENCE_END = (".", ":", ";", "!", "?", ")")


@dataclass
class Unit:
    """A sub-heading and the paragraphs under it."""
    heading: str
    page: int
    paragraphs: list[tuple[str, int]] = field(default_factory=list)   # (text, page)


@dataclass
class Section:
    path: tuple[str, ...]       # (department, part, program), empty levels removed
    units: list[Unit] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.path[-1]


def _heading_level(size: float) -> int | None:
    if size >= 30:
        return 0
    if size >= 19:
        return 1
    if size >= 14:
        return 2
    return None


def parse_sections(lines: list[Line]) -> list[Section]:
    """Split the calendar into sections, skipping the course lists (see courses.py)."""
    sections: list[Section] = []
    heads = ["", "", ""]
    last_heading_level: int | None = None
    section: Section | None = None
    in_course_list = False
    paragraph: list[str] = []
    paragraph_page = 0

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph and section is not None:
            if not section.units:
                section.units.append(Unit("", paragraph_page))
            section.units[-1].paragraphs.append((join_lines(paragraph), paragraph_page))
        paragraph = []

    for line in lines:
        level = _heading_level(line.size)
        if level is not None:
            flush_paragraph()
            if level == last_heading_level:
                heads[level] += " " + line.text         # a heading wrapped onto a second line
            else:
                heads[level] = line.text
                heads[level + 1 :] = [""] * (2 - level)
            last_heading_level = level
            section = None
            in_course_list = False
            continue
        last_heading_level = None

        if in_course_list:
            continue
        if line.bold and "COURSES" in heads[1].upper() and COURSE_HEADING.match(line.text):
            flush_paragraph()
            in_course_list = True
            continue

        if section is None:
            section = Section(path=tuple(h for h in heads if h))
            sections.append(section)

        if line.bold and len(line.text) < 120:
            flush_paragraph()
            last = section.units[-1] if section.units else None
            if last is not None and last.heading and not last.paragraphs:
                last.heading += " " + line.text         # a sub-heading wrapped onto a second line
            else:
                section.units.append(Unit(line.text, line.page))
            continue

        previous = paragraph[-1] if paragraph else ""
        ends_paragraph = len(previous) < SHORT_LINE and previous.endswith(SENTENCE_END)
        if paragraph and (line.after_gap or LIST_ITEM.match(line.text) or ends_paragraph):
            flush_paragraph()
        if not paragraph:
            paragraph_page = line.page
        paragraph.append(line.text)

    flush_paragraph()
    return [s for s in sections if any(u.paragraphs for u in s.units)]


def _pack(parts: list[tuple[str, int]], limit: int, sep: str) -> list[tuple[str, int]]:
    """Greedily join neighbouring (text, page) parts while the result stays within `limit`."""
    packed: list[tuple[str, int]] = []
    for text, page in parts:
        if packed and len(packed[-1][0]) + len(sep) + len(text) <= limit:
            packed[-1] = (packed[-1][0] + sep + text, packed[-1][1])
        else:
            packed.append((text, page))
    return packed


def _unit_pieces(unit: Unit, limit: int) -> list[tuple[str, int]]:
    """Render one unit as text, split into several pieces if it is longer than `limit`."""
    paragraphs: list[tuple[str, int]] = []
    for text, page in unit.paragraphs:
        if len(text) > limit:       # an over-long paragraph is split at sentence boundaries
            sentences = [(s, page) for s in re.split(r"(?<=[.;])\s+", text)]
            paragraphs.extend(_pack(sentences, limit, " "))
        else:
            paragraphs.append((text, page))

    room = limit - len(unit.heading) - 15
    pieces = _pack(paragraphs, room, "\n")
    if not unit.heading:
        return pieces
    return [
        (f"{unit.heading}{' (continued)' if i else ''}\n{text}", unit.page if i == 0 else page)
        for i, (text, page) in enumerate(pieces)
    ]


def chunk_section(section: Section, limit: int = MAX_CHARS) -> list[tuple[str, int]]:
    """Return the section as (text, page) chunks, each prefixed with the heading path."""
    header = " > ".join(section.path)
    pieces: list[tuple[str, int]] = []
    for unit in section.units:
        if unit.paragraphs:
            pieces.extend(_unit_pieces(unit, limit))
    return [(f"{header}\n\n{text}", page) for text, page in _pack(pieces, limit, "\n\n")]
