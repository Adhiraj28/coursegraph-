"""Tests for reading course outlines (no real outline files needed)."""
from pathlib import Path

from langchain_core.documents import Document

from coursegraph import rag
from coursegraph.ingest.outlines import chunk, read_outline

TRANSCRIPTION = """=== page 1 ===
SCHOOL OF COMPUTER SCIENCE
COMP2650
Computer Architecture I: Digital Design
Summer 2025
COURSE SYLLABUS
LAND ACKNOWLEDGEMENT
The School of Computer Science sits on the Traditional Territory of the Three Fires Confederacy.
INSTRUCTOR:
Jane Doe
E-mail: jdoe@uwindsor.ca
Note: Only email originating from a valid University of Windsor student account will be accepted.
COURSE DESCRIPTION*:
This course covers fundamental concepts of digital design.
=== page 2 ===
COURSE EVALUATION:
Midterm Exam | 30% | July 23, 2025
Final Exam | 30% | Aug. 09 - 18, 2025
Click or tap here to enter text.
GRADING:
A minimum grade of 50% is required to pass this course.
"""


def test_a_transcribed_outline_keeps_only_course_specific_sections(tmp_path: Path):
    path = tmp_path / "COMP-2650-S25.transcribed.txt"
    path.write_text(TRANSCRIPTION, encoding="utf-8")
    outline = read_outline(path)
    assert (outline.code, outline.term, outline.term_code) == ("COMP-2650", "Summer 2025", "S25")
    assert outline.title == "Computer Architecture I: Digital Design"
    labels = [s.label.split(" (")[0] for s in outline.sections]
    assert labels == ["Instructor", "Evaluation"]            # description, acknowledgement and grading left out
    instructor, evaluation = outline.sections
    assert instructor.paragraphs == ["Jane Doe", "E-mail: jdoe@uwindsor.ca"]     # template note removed
    assert evaluation.page == 2 and "Click or tap" not in " ".join(evaluation.paragraphs)

    label, text, page = chunk(outline)[1]
    assert text.startswith("COMP-2650 Computer Architecture I: Digital Design course outline (Summer 2025) > Evaluation")
    assert "Midterm Exam | 30% | July 23, 2025" in text


def test_outline_files_must_be_named_with_course_and_term(tmp_path: Path):
    bad = tmp_path / "database syllabus.txt"
    bad.write_text("x", encoding="utf-8")
    try:
        read_outline(bad)
    except ValueError as exc:
        assert "COMP-3150-F26" in str(exc)
    else:
        raise AssertionError("expected a ValueError")


def test_outline_sections_are_added_only_for_outline_questions(monkeypatch):
    def doc(doc_id, kind="course", **extra):
        return Document(page_content=doc_id, metadata={"id": doc_id, "title": doc_id, "type": kind, **extra})

    course = doc("COMP-3150", code="COMP-3150")
    outline = [doc(f"outline-COMP-3150-F26-{n}", "outline", code="COMP-3150", term="Fall 2026") for n in (1, 2, 3)]
    others = [doc("p574-1", "program"), doc("p575-1", "program")]
    monkeypatch.setattr(rag, "_courses_by_code", lambda: {"COMP-3150": course})
    monkeypatch.setattr(rag, "_outlines_by_code", lambda: {"COMP-3150": outline})
    monkeypatch.setattr(rag, "_lexicon", lambda: ({}, {}))
    monkeypatch.setattr(rag, "_subjects", lambda: frozenset({"COMP"}))
    scores = {"outline-COMP-3150-F26-2": 0.6, "outline-COMP-3150-F26-1": 0.4, "outline-COMP-3150-F26-3": 0.1,
              "p574-1": 0.5, "p575-1": 0.3}
    monkeypatch.setattr(rag, "_semantic_scores",
                        lambda q: [(d, scores[d.metadata["id"]]) for d in outline + others])

    ids = [d.metadata["id"] for d in rag.retrieve("Who teaches 3150 and how is it graded?", k=4)]
    assert ids == ["COMP-3150", "outline-COMP-3150-F26-2", "outline-COMP-3150-F26-1", "p574-1"]

    ids = [d.metadata["id"] for d in rag.retrieve("Can I take 3150 in second year?", k=3)]
    assert ids == ["COMP-3150", "outline-COMP-3150-F26-2", "p574-1"]    # outline only through normal ranking


def test_the_section_a_question_asks_for_is_chosen_even_when_it_scores_low(monkeypatch):
    def doc(doc_id, kind, label="", **extra):
        meta = {"id": doc_id, "title": doc_id, "type": kind, "section": f"x > {label}", **extra}
        return Document(page_content=doc_id, metadata=meta)

    instructor = doc("o-instructor", "outline", "Instructor (professor, contact and office hours)", code="COMP-2560")
    evaluation = doc("o-evaluation", "outline", "Evaluation (grading and mark weights)", code="COMP-2560")
    schedule = doc("o-schedule", "outline", "Schedule (weekly topics)", code="COMP-2560")
    monkeypatch.setattr(rag, "_courses_by_code", lambda: {"COMP-2560": doc("COMP-2560", "course", code="COMP-2560")})
    monkeypatch.setattr(rag, "_outlines_by_code", lambda: {"COMP-2560": [instructor, evaluation, schedule]})
    monkeypatch.setattr(rag, "_lexicon", lambda: ({}, {}))
    monkeypatch.setattr(rag, "_subjects", lambda: frozenset({"COMP"}))
    scores = {"o-schedule": 0.7, "o-evaluation": 0.5, "o-instructor": 0.1}
    monkeypatch.setattr(rag, "_semantic_scores", lambda q: [(d, scores[d.metadata["id"]]) for d in (instructor, evaluation, schedule)])

    ids = [d.metadata["id"] for d in rag.retrieve("Who teaches 2560?", k=3)]
    assert ids == ["COMP-2560", "o-instructor", "o-schedule"]          # instructor first despite its low score
    ids = [d.metadata["id"] for d in rag.retrieve("Who teaches 2560 and how is it marked?", k=4)]
    assert ids[:3] == ["COMP-2560", "o-instructor", "o-evaluation"]
