"""Turn parsed courses, calendar sections and course outlines into the documents that get indexed.

One course is one chunk. Program requirements and regulations are chunked by
heading (see ingest/sections.py), and course outlines by section (see
ingest/outlines.py). Every chunk carries the metadata needed to cite it: a
title, the source document and the page number.
"""
from __future__ import annotations

from langchain_core.documents import Document

from coursegraph import config
from coursegraph.ingest.courses import CODE, Course
from coursegraph.ingest import outlines as outline_reader
from coursegraph.ingest.sections import Section, chunk_section


def _is_program_section(section: Section) -> bool:
    if section.path[0] in config.PROGRAM_DEPARTMENTS:
        return True
    rest = " ".join(section.path[1:]).lower()
    return any(keyword in rest for keyword in config.PROGRAM_KEYWORDS)


def section_documents(sections: list[Section]) -> list[Document]:
    docs: list[Document] = []
    on_page: dict[int, int] = {}     # ids are "p574-1": page and position on it, stable across rebuilds
    for section in sections:
        program = _is_program_section(section)
        if not program and section.path[0] not in config.GENERAL_DEPARTMENTS:
            continue
        for text, page in chunk_section(section):
            on_page[page] = on_page.get(page, 0) + 1
            docs.append(
                Document(
                    page_content=text,
                    metadata={
                        "id": f"p{page}-{on_page[page]}",
                        "type": "program" if program else "regulation",
                        "title": section.title,
                        "section": " > ".join(section.path),
                        "source": config.CALENDAR_TITLE,
                        "page": page,
                    },
                )
            )
    return docs


def course_text(course: Course) -> str:
    """The calendar entry, plus two facts derived from the prerequisite graph."""
    parts = [f"{course.code}. {course.title}", course.description]
    if not course.prerequisites:
        parts.append("No prerequisite is listed for this course in the calendar.")
    if course.required_by:
        parts.append(f"{course.code} is listed as a prerequisite for: {', '.join(course.required_by)}.")
    return "\n".join(parts)


def course_document(course: Course) -> Document:
    return Document(
        page_content=course_text(course),
        metadata={
            "id": course.code,
            "type": "course",
            "code": course.code,
            "title": f"{course.code} {course.title}",
            "section": f"{course.department} > COURSES",
            "source": config.CALENDAR_TITLE,
            "page": course.page,
        },
    )


def courses_in_scope(courses: list[Course], program_docs: list[Document]) -> list[Course]:
    """Courses in the scoped subjects, plus any course those programs or courses refer to.

    A Computer Science student also needs MATH-1720 or STAT-2910, so courses from
    other departments are included when the CS material names them.
    """
    wanted: set[str] = set()
    for doc in program_docs:
        if doc.metadata["type"] == "program":
            wanted.update(CODE.findall(doc.page_content))
    for course in courses:
        if course.subject in config.SCOPE_SUBJECTS:
            wanted.add(course.code)
            wanted.update(course.prerequisite_codes)
            wanted.update(course.antirequisite_codes)
    return [c for c in courses if c.code in wanted]


def outline_documents(outlines: list[outline_reader.Outline], courses: list[Course]) -> list[Document]:
    """One document per outline section. The calendar's title is used when the course is in it."""
    titles = {c.code: c.title for c in courses}
    docs: list[Document] = []
    for outline in outlines:
        outline.title = titles.get(outline.code, outline.title)
        for n, (label, text, page) in enumerate(outline_reader.chunk(outline), start=1):
            docs.append(Document(
                page_content=text,
                metadata={
                    "id": f"outline-{outline.code}-{outline.term_code}-{n}",
                    "type": "outline",
                    "code": outline.code,
                    "course_title": outline.title,
                    "term": outline.term,
                    "title": f"{outline.name}: {label.split(' (')[0]}",
                    "section": f"{outline.name} > {label}",
                    "source": "Course outline",
                    "page": page,
                },
            ))
    return docs


def build_chunks(courses: list[Course], sections: list[Section],
                 outlines: list[outline_reader.Outline] | None = None) -> list[Document]:
    section_docs = section_documents(sections)
    course_docs = [course_document(c) for c in courses_in_scope(courses, section_docs)]
    return course_docs + section_docs + outline_documents(outlines or [], courses)
