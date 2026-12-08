"""Check the benchmark against the calendar before trusting any score from it.

    python -m coursegraph.evaluation.audit

The reference answers were written from the calendar text, so this script re-derives what it can
from the calendar itself: every course code and key fact in a reference answer must
appear in the passage the item cites, and every "unanswerable" question must really
be about something the calendar does not contain.
"""
from __future__ import annotations

import re
import sys
from collections import Counter

from coursegraph import config, index
from coursegraph.evaluation.benchmark import CATEGORIES, load
from coursegraph.ingest.pdf_text import join_lines, read_lines

CODE = re.compile(r"\b[A-Z]{4}-\d{4}\b")


def audit() -> list[str]:
    """Return a list of problems; empty means the benchmark is consistent with the calendar."""
    items = load()
    chunks = {d.metadata["id"]: d.page_content for d in index.load_chunks()}
    indexed_text = "\n".join(chunks.values()).lower()
    calendar_text = join_lines([line.text for line in read_lines(config.CALENDAR_FILE)]).lower()
    problems: list[str] = []

    ids = Counter(item.id for item in items)
    problems += [f"{i}: duplicate id" for i, n in ids.items() if n > 1]
    questions = Counter(re.sub(r"\W+", " ", item.question.lower()).strip() for item in items)
    problems += [f"duplicate question: {q}" for q, n in questions.items() if n > 1]

    for item in items:
        if item.category not in CATEGORIES:
            problems.append(f"{item.id}: unknown category {item.category}")
        if not item.question.strip() or not item.reference.strip():
            problems.append(f"{item.id}: empty question or reference")

        if item.answerable:
            missing = [s for s in item.gold_sources if s not in chunks]
            if missing or not item.gold_sources:
                problems.append(f"{item.id}: gold sources not in the index: {missing or 'none given'}")
                continue
            cited = "\n".join(chunks[s] for s in item.gold_sources).lower()
            for code in CODE.findall(item.reference):
                # A code the question itself raises may be there to be denied ("requires MATH-1730, doesn't it?").
                if code.lower() not in cited and code not in item.question:
                    problems.append(f"{item.id}: reference mentions {code}, which is not in its cited passages")
            for fact in item.key_facts:
                if not any(spelling.lower() in cited for spelling in fact):
                    problems.append(f"{item.id}: key fact {fact} is not in its cited passages")
        else:
            if item.gold_sources or item.key_facts:
                problems.append(f"{item.id}: an unanswerable item should have no gold sources or key facts")
            if not item.must_be_absent:
                problems.append(f"{item.id}: unanswerable, but nothing says what must be absent")
            for rule in item.must_be_absent:
                haystack = calendar_text if rule["scope"] == "calendar" else indexed_text
                if rule["term"].lower() in haystack:
                    problems.append(f"{item.id}: '{rule['term']}' does appear in the {rule['scope']}")

    counts = Counter(item.category for item in items)
    print(f"{len(items)} items: " + ", ".join(f"{c} {counts[c]}" for c in CATEGORIES))
    print(f"unanswerable: {sum(not i.answerable for i in items)}; "
          f"key facts: {sum(len(i.key_facts) for i in items)}; "
          f"question length {min(len(i.question) for i in items)}-{max(len(i.question) for i in items)} characters")
    return problems


if __name__ == "__main__":
    found = audit()
    for problem in found:
        print("PROBLEM", problem)
    print("benchmark is consistent with the calendar" if not found else f"{len(found)} problems")
    sys.exit(1 if found else 0)
