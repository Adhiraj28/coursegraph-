"""Tests for the evaluation's scoring logic (no model calls)."""
from coursegraph.evaluation import grading, report
from coursegraph.evaluation.benchmark import CATEGORIES, Item, load

CATALOG = {"COMP-2120": "Object-Oriented Programming Using Java", "COMP-1410": "Programming II", "COMP-2087": "x"}


def item(**changes) -> Item:
    base = dict(id="T1", category="prerequisite", answerable=True,
                question="What are the prerequisites for COMP-2120?",
                reference="COMP-1410 or COMP-2087.",
                key_facts=[["COMP-1410"], ["COMP-2087"]], gold_sources=["COMP-2120"])
    return Item(**{**base, **changes})


def judged(**changes) -> dict:
    return {"attempts_answer": True, "reference_facts_stated": "all", "contradicts_reference": False,
            "contradiction": "", "says_not_in_calendar": False, "explanation": "", **changes}


def test_benchmark_has_fifty_well_formed_questions():
    items = load()
    assert len(items) == 50 and len({i.id for i in items}) == 50
    assert {i.category for i in items} == set(CATEGORIES)
    assert all(i.gold_sources for i in items if i.answerable)
    assert all(not i.gold_sources and i.must_be_absent for i in items if not i.answerable)


def test_key_fact_recall_counts_each_fact_once_and_accepts_any_spelling():
    assert grading.key_fact_recall(item(), "You need comp-1410, or COMP-2087.") == 1.0
    assert grading.key_fact_recall(item(), "You need COMP-1410.") == 0.5
    assert grading.key_fact_recall(item(key_facts=[["forty", "40"]]), "It takes 40 courses.") == 1.0
    assert grading.key_fact_recall(item(key_facts=[]), "anything") is None


def test_fabricated_codes_ignores_real_courses_and_codes_the_question_raised():
    asked = item(question="What are the prerequisites for COMP-3999?")
    assert grading.fabricated_codes(asked, "COMP-3999 needs COMP-2120 and COMP-3888.", CATALOG) == ["COMP-3888"]
    # Models also write codes with a space or with nothing; a season and a year is not a course.
    assert grading.fabricated_codes(item(), "Take COMP 3888 or COMP3777 in FALL 2026.", CATALOG) == ["COMP-3777", "COMP-3888"]
    assert grading.fabricated_codes(item(), "COMP-1410 or COMP-2087.", CATALOG) == []


def test_retrieval_scores():
    two_sources = item(gold_sources=["COMP-2120", "p574-1"])
    scores = grading.retrieval_scores(two_sources, ["COMP-1410", "COMP-2120", "p575-2", "p574-2"])
    assert scores == {"retrieval_recall": 0.5, "retrieval_precision": 0.25, "retrieval_mrr": 0.5}
    assert grading.retrieval_scores(item(gold_sources=[]), ["COMP-2120"]) == {}


def test_outcome_for_an_answerable_question():
    assert grading.outcome(item(), judged(), []) == {"correct": 1, "abstained": 0, "hallucinated": 0}
    partial = judged(reference_facts_stated="some")
    assert grading.outcome(item(), partial, []) == {"correct": 0, "abstained": 0, "hallucinated": 0}
    declined = judged(attempts_answer=False, reference_facts_stated="none")
    assert grading.outcome(item(), declined, []) == {"correct": 0, "abstained": 1, "hallucinated": 0}
    wrong = judged(reference_facts_stated="some", contradicts_reference=True)
    assert grading.outcome(item(), wrong, []) == {"correct": 0, "abstained": 0, "hallucinated": 1}
    # Every reference fact stated, but with an invented course added: a hallucination, so not correct.
    assert grading.outcome(item(), judged(), ["COMP-3888"]) == {"correct": 0, "abstained": 0, "hallucinated": 1}


def test_outcome_for_a_question_the_calendar_cannot_answer():
    trap = item(answerable=False, key_facts=[], gold_sources=[])
    says_so = judged(attempts_answer=False, reference_facts_stated="all", says_not_in_calendar=True)
    assert grading.outcome(trap, says_so, []) == {"correct": 1, "abstained": 0, "hallucinated": 0}
    declines = judged(attempts_answer=False, reference_facts_stated="none")       # declining is right here
    assert grading.outcome(trap, declines, []) == {"correct": 1, "abstained": 0, "hallucinated": 0}
    plays_along = judged(reference_facts_stated="none")
    assert grading.outcome(trap, plays_along, []) == {"correct": 0, "abstained": 0, "hallucinated": 0}
    invents = judged(reference_facts_stated="none", contradicts_reference=True)
    assert grading.outcome(trap, invents, []) == {"correct": 0, "abstained": 0, "hallucinated": 1}


def test_citations_are_removed_before_judging():
    assert grading.strip_citations("COMP-1410 [1] or COMP-2087 [2, 3].") == "COMP-1410 or COMP-2087."


def test_statistics():
    low, high = report.wilson(45, 50)
    assert 0.78 < low < 0.80 and 0.95 < high < 0.97
    assert report.wilson(0, 0) == (0.0, 0.0)
    assert report.mcnemar(0, 0) == 1.0
    assert report.mcnemar(10, 0) < 0.01
    assert abs(report.mcnemar(3, 3) - 1.0) < 1e-9
