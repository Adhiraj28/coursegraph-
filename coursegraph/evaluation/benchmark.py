"""Load the benchmark questions."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from coursegraph import config

EVAL_DIR = config.ROOT / "eval"
BENCHMARK_FILE = EVAL_DIR / "benchmark.json"
CATEGORIES = ("prerequisite", "degree_requirement", "elective", "sequencing")


@dataclass(frozen=True)
class Item:
    id: str
    category: str
    question: str
    reference: str                      # the correct answer
    answerable: bool                    # False when the calendar does not contain the answer
    key_facts: list[list[str]] = field(default_factory=list)    # each entry: acceptable spellings of one fact
    gold_sources: list[str] = field(default_factory=list)       # ids of the passages that contain the answer
    must_be_absent: list[dict] = field(default_factory=list)    # unanswerable items: what must not exist


def load(path: Path = BENCHMARK_FILE) -> list[Item]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Item(**item) for item in data["items"]]
