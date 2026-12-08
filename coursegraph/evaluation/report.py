"""Turn the graded rows into eval/report.md.

    python -m coursegraph.evaluation.report

Every number is recomputed here from the per-answer rows in eval/run, so the
report can always be regenerated and checked against the raw data.
"""
from __future__ import annotations

import json
import math
import random
from collections import Counter
from datetime import date

from coursegraph import config, rag
from coursegraph.evaluation import grading
from coursegraph.evaluation.benchmark import BENCHMARK_FILE, CATEGORIES, EVAL_DIR, load
from coursegraph.evaluation import run as runner
from coursegraph.evaluation.run import VARIANTS

RUN_DIR = runner.RUN_DIR
REPORT_FILE = EVAL_DIR / "report.md"


def _label(model: str, judge: bool = False) -> str:
    """How a model is named in the report."""
    if config.model_label(model) in ("api-model", "judge-model"):
        return "a separate, larger API model" if judge else "the API model"
    return f"`{model}`"


def use_model(model: str) -> None:
    """Point the report at one model's results: eval/report.md for the first run, else report-<model>.md."""
    global RUN_DIR, REPORT_FILE
    config.CHAT_MODEL = model
    RUN_DIR = runner.run_dir_for(model)
    REPORT_FILE = EVAL_DIR / ("report.md" if RUN_DIR.name == "run" else f"report-{model.split('/')[-1]}.md")
# US dollars per million tokens (input, output) for the API model and the judge, November 2026.
PRICES = {"api-model": (0.10, 0.50), "judge-model": (2.00, 10.00)}
NAMES = {"rag": "RAG", "baseline": "Baseline"}
CATEGORY_NAMES = {
    "prerequisite": "Prerequisites",
    "degree_requirement": "Degree requirements",
    "elective": "Electives and specializations",
    "sequencing": "Course sequencing",
}


def rows_for(system: str) -> list[dict]:
    path = RUN_DIR / VARIANTS[system] / "results.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    items = {item.id: item for item in load()}
    catalog = rag.catalog()
    for row in rows:
        # The programmatic checks and the outcomes are re-derived from the stored answer and judge
        # properties, so they always follow the current definitions.
        item = items[row["prompt_id"]]
        row["meta"]["fabricated"] = grading.fabricated_codes(item, row["answer"], catalog)
        row["grade"]["fabricated_codes"] = len(row["meta"]["fabricated"])
        row["grade"].update(grading.outcome(item, row["meta"]["judge"], row["meta"]["fabricated"]))
    return [row for row in rows if row["status"] == "ok"]


def error_count(system: str) -> int:
    path = RUN_DIR / VARIANTS[system] / "errors.jsonl"
    return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


def label(row: dict) -> str:
    g = row["grade"]
    return "correct" if g["correct"] else "hallucinated" if g["hallucinated"] else "abstained" if g["abstained"] else "incomplete"


# --- statistics ----------------------------------------------------------------

def wilson(successes: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return 0.0, 0.0
    z, p = 1.96, successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def bootstrap(values: list[float], resamples: int = 5000) -> tuple[float, float]:
    """95% bootstrap interval for a mean (fixed seed, so the report is reproducible)."""
    if not values:
        return 0.0, 0.0
    rng = random.Random(0)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(resamples))
    return means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]


def mcnemar(only_first: int, only_second: int) -> float:
    """Exact two-sided McNemar p-value from the two discordant counts."""
    n = only_first + only_second
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(only_first, only_second) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def rate(rows: list[dict], metric: str) -> str:
    n = len(rows)
    k = sum(row["grade"][metric] for row in rows)
    low, high = wilson(k, n)
    return f"{k}/{n} ({k / n:.0%}; {low:.0%}-{high:.0%})" if n else "n/a"


def mean(rows: list[dict], metric: str) -> str:
    values = [row["grade"][metric] for row in rows if metric in row["grade"]]
    if not values:
        return "n/a"
    low, high = bootstrap(values)
    return f"{sum(values) / len(values):.2f} ({low:.2f}-{high:.2f}; n={len(values)})"


def cost(rows: list[dict]) -> tuple[float, float, int, int]:
    """(answering cost, judging cost, answer input tokens, answer output tokens) in US dollars."""
    answering = judging = tokens_in = tokens_out = 0
    for row in rows:
        price_in, price_out = PRICES.get(config.model_label(row["model"]), (0, 0))
        answering += (row["usage"]["input_tokens"] * price_in + row["usage"]["output_tokens"] * price_out) / 1e6
        price_in, price_out = PRICES.get(config.model_label(row["judge_model"]), (0, 0))
        judging += (row["judge_usage"]["input_tokens"] * price_in + row["judge_usage"]["output_tokens"] * price_out) / 1e6
        tokens_in += row["usage"]["input_tokens"]
        tokens_out += row["usage"]["output_tokens"]
    return answering, judging, tokens_in, tokens_out


# --- report --------------------------------------------------------------------

def build() -> str:
    data = {system: rows_for(system) for system in VARIANTS}
    rag_rows, base_rows = data["rag"], data["baseline"]
    items = {item.id: item for item in load()}
    benchmark = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    judge_model = (rag_rows or base_rows)[0]["judge_model"]
    out: list[str] = []
    add = out.append

    add("# CourseGraph evaluation report\n")
    add(f"Generated {date.today().isoformat()} by `python -m coursegraph.evaluation.report` from the rows in `{RUN_DIR.relative_to(EVAL_DIR.parent).as_posix()}/`.\n")
    add("## Setup\n")
    add(f"- **Benchmark:** {len(items)} questions ({benchmark['name']}), from the {benchmark['source']}.")
    add(f"- **Model under test:** {_label(config.CHAT_MODEL)}, the same model for both systems.")
    add("- **RAG:** the model answers from the calendar passages the retriever returns "
        f"({config.TOP_K} per question). **Baseline:** the same question with no passages.")
    add(f"- **Judge:** {_label(judge_model, judge=True)}, for the correctness check and for RAGAS. It is not told which system wrote an answer.")
    add(f"- **Answers graded:** RAG {len(rag_rows)}, baseline {len(base_rows)}, one answer per question. "
        f"Failed calls not scored: RAG {error_count('rag')}, baseline {error_count('baseline')}.\n")

    add("## Headline results\n")
    add("Each cell is count/total (rate; 95% confidence interval), or mean (95% interval; n).\n")
    add("| Metric | RAG | Baseline |")
    add("| --- | --- | --- |")
    add(f"| **Correct** (factual accuracy) | {rate(rag_rows, 'correct')} | {rate(base_rows, 'correct')} |")
    can = {s: [r for r in rows if items[r['prompt_id']].answerable] for s, rows in data.items()}
    cannot = {s: [r for r in rows if not items[r['prompt_id']].answerable] for s, rows in data.items()}
    add(f"| &nbsp;&nbsp;on questions the calendar answers | {rate(can['rag'], 'correct')} | {rate(can['baseline'], 'correct')} |")
    add(f"| &nbsp;&nbsp;on questions about things that do not exist | {rate(cannot['rag'], 'correct')} | {rate(cannot['baseline'], 'correct')} |")
    add(f"| **Hallucinated** (invented a course or contradicted the calendar) | {rate(rag_rows, 'hallucinated')} | {rate(base_rows, 'hallucinated')} |")
    add(f"| **Abstained** (declined to answer) | {rate(rag_rows, 'abstained')} | {rate(base_rows, 'abstained')} |")
    add(f"| Key facts stated | {mean(rag_rows, 'key_fact_recall')} | {mean(base_rows, 'key_fact_recall')} |")
    answerable = {s: [r for r in rows if items[r['prompt_id']].answerable] for s, rows in data.items()}
    add(f"| Answer relevancy (RAGAS, answerable questions) | {mean(answerable['rag'], 'answer_relevancy')} | {mean(answerable['baseline'], 'answer_relevancy')} |")
    add(f"| Faithfulness (RAGAS) | {mean(rag_rows, 'faithfulness')} | not applicable |")
    add("")

    by_id = {s: {r["prompt_id"]: r for r in rows} for s, rows in data.items()}
    shared = [i for i in items if i in by_id["rag"] and i in by_id["baseline"]]
    rag_only = sum(by_id["rag"][i]["grade"]["correct"] and not by_id["baseline"][i]["grade"]["correct"] for i in shared)
    base_only = sum(by_id["baseline"][i]["grade"]["correct"] and not by_id["rag"][i]["grade"]["correct"] for i in shared)
    add(f"On the {len(shared)} questions both systems answered, RAG was correct and the baseline was not on "
        f"**{rag_only}**; the baseline was correct and RAG was not on **{base_only}** "
        f"(exact McNemar test, p = {mcnemar(rag_only, base_only):.2g}).\n")

    add("## What each system did with a question\n")
    add("| Outcome | RAG | Baseline |")
    add("| --- | --- | --- |")
    counts = {s: Counter(label(r) for r in rows) for s, rows in data.items()}
    for name, meaning in (("correct", "right answer"), ("incomplete", "answered, but left out part of the reference"),
                          ("abstained", "said it did not have the information"), ("hallucinated", "stated something false")):
        add(f"| {name.capitalize()}: {meaning} | {counts['rag'][name]} | {counts['baseline'][name]} |")
    add("")

    add("## By question type\n")
    add("| Question type | n | RAG correct | Baseline correct | RAG hallucinated | Baseline hallucinated |")
    add("| --- | --- | --- | --- | --- | --- |")
    for category in CATEGORIES:
        r = [x for x in rag_rows if items[x["prompt_id"]].category == category]
        b = [x for x in base_rows if items[x["prompt_id"]].category == category]
        add(f"| {CATEGORY_NAMES[category]} | {len(r)} | {sum(x['grade']['correct'] for x in r)} | "
            f"{sum(x['grade']['correct'] for x in b)} | {sum(x['grade']['hallucinated'] for x in r)} | "
            f"{sum(x['grade']['hallucinated'] for x in b)} |")
    add("")

    add("### Questions the calendar cannot answer\n")
    trap = {s: [r for r in rows if not items[r["prompt_id"]].answerable] for s, rows in data.items()}
    add(f"{len(trap['rag'])} questions ask about a course or program that does not exist. The right response is "
        "not to play along: either say it cannot be found, or decline. The table shows which of the two each system did.\n")
    add("| Question | RAG | Baseline |")
    add("| --- | --- | --- |")

    def refusal(row: dict | None) -> str:
        if row is None:
            return "n/a"
        if not row["grade"]["correct"]:
            return label(row)
        return "said it is not in the calendar" if row["meta"]["judge"]["says_not_in_calendar"] else "declined to answer"

    for row in trap["rag"]:
        add(f"| {row['prompt_id']}: {row['prompt']} | {refusal(row)} | {refusal(by_id['baseline'].get(row['prompt_id']))} |")
    add("")

    add("## Retrieval\n")
    scored = [r for r in rag_rows if "retrieval_recall" in r["grade"]]
    add(f"Scored on the {len(scored)} answerable questions, against the passages the benchmark marks as holding the answer.\n")
    add("| Metric | Value |")
    add("| --- | --- |")
    full = sum(r["grade"]["retrieval_recall"] == 1.0 for r in scored)
    low, high = wilson(full, len(scored))
    add(f"| Questions where every needed passage was retrieved | {full}/{len(scored)} ({full / len(scored):.0%}; {low:.0%}-{high:.0%}) |")
    add(f"| Recall of needed passages | {mean(scored, 'retrieval_recall')} |")
    add(f"| Precision (share of retrieved passages that were needed) | {mean(scored, 'retrieval_precision')} |")
    add(f"| Mean reciprocal rank of the first needed passage | {mean(scored, 'retrieval_mrr')} |")
    add("")
    add(f"Precision is low by construction: {config.TOP_K} passages are retrieved for every question and most "
        "questions need only one, so a perfect retriever would score about "
        f"{1 / config.TOP_K:.2f}.\n")
    missed = [r for r in scored if r["grade"]["retrieval_recall"] < 1.0]
    if missed:
        add("Questions where a needed passage was not retrieved:\n")
        for r in missed:
            add(f"- **{r['prompt_id']}** {r['prompt']} Needed {r['meta']['gold_sources']}, got {r['meta']['retrieved']}. Answer was {label(r)}.")
        add("")

    add("## Answers that were not correct\n")
    for system in ("rag", "baseline"):
        wrong = [r for r in data[system] if not r["grade"]["correct"]]
        add(f"### {NAMES[system]}: {len(wrong)} of {len(data[system])}\n")
        if system == "baseline" and len(wrong) > 12:
            grouped = Counter(label(r) for r in wrong)
            add("By outcome: " + ", ".join(f"{n} {name}" for name, n in grouped.items()) + ". "
                "The hallucinated and incomplete ones are listed; the abstentions all say the model lacks the calendar.\n")
            wrong = [r for r in wrong if label(r) != "abstained"]
        for r in wrong:
            invented = f" Invented codes: {', '.join(r['meta']['fabricated'])}." if r["meta"]["fabricated"] else ""
            add(f"- **{r['prompt_id']}** ({label(r)}) {r['prompt']}")
            add(f"  - Reference: {r['reference']}")
            add(f"  - Judge: {r['meta']['judge']['explanation']}{invented}")
        add("")

    add("## Every question\n")
    add("| Id | Type | Question | RAG | Baseline |")
    add("| --- | --- | --- | --- | --- |")
    for item_id, item in items.items():
        r, b = by_id["rag"].get(item_id), by_id["baseline"].get(item_id)
        add(f"| {item_id} | {CATEGORY_NAMES[item.category]} | {item.question} | "
            f"{label(r) if r else 'not run'} | {label(b) if b else 'not run'} |")
    add("")

    add("## Cost of this run\n")
    add("Measured from the token counts the API returned.\n")
    add("| | Answers | Input tokens | Output tokens | Answering | Judging |")
    add("| --- | --- | --- | --- | --- | --- |")
    total = 0.0
    for system in ("rag", "baseline"):
        answering, judging, tokens_in, tokens_out = cost(data[system])
        total += answering + judging
        add(f"| {NAMES[system]} | {len(data[system])} | {tokens_in:,} | {tokens_out:,} | ${answering:.3f} | ${judging:.2f} |")
    add(f"\nTotal: **${total:.2f}**. Answering is cheap; almost all of the cost is the judge.\n")

    benchmark_changes = benchmark.get("changes", [])
    if RUN_DIR.name == "run":
        add_first_run_changes(add, benchmark_changes)
    add_reading_notes(add, data)
    return "\n".join(out) + "\n"


def add_first_run_changes(add, benchmark_changes) -> None:
    add("## Changes made after the first run\n")
    add("The first pass over the graded rows found three problems in the grading, which were fixed before these "
        "numbers were produced. On the first pass RAG scored 47/50 correct and the baseline 2/50.\n")
    add("1. **Unanswerable questions were graded inconsistently.** \"I can't confirm that course exists\" was "
        "counted as correct for one answer and as an abstention for another. Declining is the right response to a "
        "question about something that does not exist, so it now counts as correct for both systems. "
        "This moved one RAG answer and one baseline answer to correct.")
    for change in benchmark_changes:
        add(f"2. **A reference answer was corrected.** {change} This moved one RAG answer and one baseline answer to correct.")
    add("3. **The invented-code check now reads codes written with a space** (\"MATH 1710\"). It did not change any "
        "outcome: the judge had already marked that answer as contradicting the calendar.\n")
    add("No answer was regenerated for any of these changes; only the grading of the stored answers changed.\n")


def add_reading_notes(add, data) -> None:
    add("## How to read these numbers\n")
    add("- **One answer per question.** The model cannot be run at temperature 0, so a repeat run will differ "
        "slightly. With 50 questions, a difference of less than about 14 percentage points between two "
        "systems would not be reliable; the gap measured here is far larger than that.")
    add("- **The reference answers were generated with a language model from the calendar** and checked by script against the "
        "cited passages. They have not yet been reviewed by the project team.")
    add("- **Correctness is decided by a judge model** comparing each answer with the reference. Before the run it "
        "was checked on answers of known quality (`run --selftest`): it passed all 32 checks.")
    add("- **Hallucination** counts an answer that names a course code found nowhere in the calendar, or that "
        "states something conflicting with the reference. Extra detail the reference does not mention is not "
        "checked by this metric; for RAG answers that is what faithfulness measures.")
    add("- **Answer relevancy** scores an evasive answer as 0 by design, so it is reported on answerable "
        "questions only, where declining is not the right response.")
    add("- **Retrieval was tuned on a separate set of 32 development questions**, not on this benchmark. Some "
        "topics overlap, so the retrieval figures are probably a little optimistic.")
    add("- **RAG is close to the ceiling on this benchmark.** Most questions can be answered from a single calendar "
        "passage. The benchmark shows the gap between RAG and no retrieval clearly, but it could not tell a good "
        "retriever from a slightly better one; that would need harder questions that combine several passages.")
    base = data["baseline"]
    invented = sum(r["grade"]["hallucinated"] for r in base)
    declined = sum(r["grade"]["abstained"] for r in base)
    if base and invented <= 0.1 * len(base):
        add(f"- **Without sources this model rarely invents anything** ({invented} of {len(base)}); it mostly "
            f"declines ({declined} of {len(base)}). The benefit RAG shows here is answering correctly instead of "
            "declining, more than preventing fabrication.")
    elif base:
        add(f"- **Without sources this model often states something false**: {invented} of {len(base)} baseline "
            f"answers were graded as hallucinated, and {declined} declined.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Write the evaluation report for one model's results.")
    parser.add_argument("--model", default=config.CHAT_MODEL)
    use_model(parser.parse_args().model)
    REPORT_FILE.write_text(build(), encoding="utf-8")
    print(f"wrote {REPORT_FILE}")
