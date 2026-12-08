"""Run the benchmark through both systems and grade every answer.

    python -m coursegraph.evaluation.run                  # both systems, all 50 questions
    python -m coursegraph.evaluation.run --ids P01 D03    # only these questions
    python -m coursegraph.evaluation.run --selftest       # check the graders on answers of known quality

The two systems are the same model asked the same question: "baseline" gets no
passages, "rag" gets the passages the retriever returns. Both go through the same
functions the app uses (rag.retrieve, rag.rag_messages, rag.baseline_messages).

Results are written one row at a time, so an interrupted run resumes where it
stopped. A call that fails (network, rate limit, grader crash) is logged to
errors.jsonl and is not scored as a wrong answer.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed

from coursegraph import config, llm, rag
from coursegraph.evaluation import grading, ragas_metrics
from coursegraph.evaluation.benchmark import EVAL_DIR, Item, load

def run_dir_for(model: str) -> Path:
    """Where a model's results go. The first run, on the API model, is in eval/run/."""
    return EVAL_DIR / "run" if config.model_label(model) == "api-model" else EVAL_DIR / f"run-{model.split('/')[-1]}"


RUN_DIR = run_dir_for(config.CHAT_MODEL)
# Directory names follow the report viewer's convention: "baseline", then "v1", "v2", ...
VARIANTS = {"baseline": "baseline", "rag": "v1"}
DESCRIPTIONS = {
    "baseline": "No retrieval: the model answers the question from its own knowledge.",
    "rag": "RAG: the model answers from the calendar passages retrieved for the question.",
}
DEFAULT_JUDGE = config.JUDGE_MODEL
STATE = {
    "metrics": [
        {"id": "correct", "label": "Correct", "kind": "binary"},
        {"id": "hallucinated", "label": "Hallucinated", "kind": "binary", "better": "lower"},
        {"id": "abstained", "label": "Abstained", "kind": "binary", "better": "lower"},
        {"id": "key_fact_recall", "label": "Key facts", "kind": "float", "scale": 1},
        {"id": "answer_relevancy", "label": "Relevancy", "kind": "float", "scale": 1},
        {"id": "faithfulness", "label": "Faithfulness", "kind": "float", "scale": 1},
        {"id": "retrieval_recall", "label": "Retr. recall", "kind": "float", "scale": 1},
        {"id": "retrieval_precision", "label": "Retr. precision", "kind": "float", "scale": 1},
        {"id": "retrieval_mrr", "label": "Retr. MRR", "kind": "float", "scale": 1},
    ],
    "perf_fields": [{"id": "latency_s", "label": "Latency", "unit": "s"}],
}
_write_lock = threading.Lock()


def answer(system: str, item: Item) -> tuple[llm.Completion, list, list, float]:
    """Ask one system one question. Returns (completion, messages sent, passages, seconds)."""
    if system == "rag":
        docs = rag.retrieve(item.question)
        messages = rag.rag_messages(item.question, docs)
    else:
        docs = []
        messages = rag.baseline_messages(item.question)
    started = time.time()
    completion = llm.complete(messages)
    seconds = time.time() - started
    if not completion.model.startswith(config.CHAT_MODEL):
        raise RuntimeError(f"asked for {config.CHAT_MODEL} but {completion.model} answered")
    return completion, messages, docs, seconds


def grade(item: Item, text: str, docs: list, judge_model: str, use_ragas: bool) -> tuple[dict, dict, dict]:
    """Score one answer. Returns (grade, details for the record, judge token usage)."""
    catalog = rag.catalog()
    fabricated = grading.fabricated_codes(item, text, catalog)
    judged, usage = grading.judge(item, text, judge_model)
    scores: dict = grading.outcome(item, judged, fabricated)
    scores["fabricated_codes"] = len(fabricated)
    recall = grading.key_fact_recall(item, text)
    if recall is not None:
        scores["key_fact_recall"] = recall
    if docs:
        scores.update(grading.retrieval_scores(item, [d.metadata["id"] for d in docs]))
    if use_ragas:
        ragas_scores, ragas_usage = ragas_metrics.score(
            item.question, grading.strip_citations(text), [d.page_content for d in docs], judge_model
        )
        scores.update(ragas_scores)
        usage = {k: usage[k] + ragas_usage[k] for k in usage}
    return scores, {"judge": judged, "fabricated": fabricated}, usage


def run_case(system: str, item: Item, rep: int, judge_model: str, use_ragas: bool) -> dict:
    completion, messages, docs, seconds = answer(system, item)
    scores, details, judge_usage = grade(item, completion.text, docs, judge_model, use_ragas)
    variant_dir = RUN_DIR / VARIANTS[system]
    trace = [{"role": "system" if m.type == "system" else "user", "content": m.content} for m in messages]
    trace.append({"role": "assistant", "content": completion.text})
    (variant_dir / "traces").mkdir(parents=True, exist_ok=True)
    (variant_dir / "traces" / f"{item.id}_rep{rep}.json").write_text(
        json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {
        "prompt_id": item.id,
        "rep": rep,
        "prompt": item.question,
        "tags": [item.category, "answerable" if item.answerable else "unanswerable"],
        "answer": completion.text,
        "reference": item.reference,
        "status": "truncated" if completion.stop_reason == "max_tokens" else "ok",
        "stop_reason": completion.stop_reason,
        "grade": scores,
        "explanation": {"correct": details["judge"]["explanation"]},
        "meta": {**details, "retrieved": [d.metadata["id"] for d in docs], "gold_sources": item.gold_sources},
        "model": config.model_label(completion.model),
        "usage": {"input_tokens": completion.input_tokens, "output_tokens": completion.output_tokens},
        "judge_model": config.model_label(judge_model),
        "judge_usage": judge_usage,
        "latency_s": round(seconds, 2),
    }


def _append(path, row: dict) -> None:
    with _write_lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _done(system: str) -> set[tuple[str, int]]:
    path = RUN_DIR / VARIANTS[system] / "results.jsonl"
    if not path.exists():
        return set()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {(row["prompt_id"], row["rep"]) for row in rows}


def run(systems: list[str], items: list[Item], reps: int, judge_model: str, use_ragas: bool, workers: int) -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "_state.json").write_text(json.dumps(STATE, indent=2), encoding="utf-8")
    rag.warm_up()
    jobs = []
    for system in systems:
        variant_dir = RUN_DIR / VARIANTS[system]
        variant_dir.mkdir(parents=True, exist_ok=True)
        if system != "baseline":
            (variant_dir / "change.md").write_text(DESCRIPTIONS[system] + "\n", encoding="utf-8")
        finished = _done(system)
        jobs += [(system, item, rep) for item in items for rep in range(reps) if (item.id, rep) not in finished]
    print(f"{len(jobs)} answers to generate and grade ({len(systems)} systems, judge {judge_model})")

    failures = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_case, s, item, rep, judge_model, use_ragas): (s, item, rep) for s, item, rep in jobs}
        for n, future in enumerate(as_completed(futures), start=1):
            system, item, rep = futures[future]
            variant_dir = RUN_DIR / VARIANTS[system]
            try:
                row = future.result()
            except Exception as exc:        # plumbing failure: logged, never scored as a wrong answer
                failures += 1
                _append(variant_dir / "errors.jsonl", {
                    "prompt_id": item.id, "rep": rep, "class": type(exc).__name__, "message": str(exc)[:500],
                })
                print(f"[{n}/{len(jobs)}] {system:8} {item.id} ERROR {type(exc).__name__}: {str(exc)[:120]}")
                continue
            _append(variant_dir / "results.jsonl", row)
            g = row["grade"]
            mark = "correct" if g["correct"] else "hallucinated" if g["hallucinated"] else "abstained" if g["abstained"] else "incomplete"
            print(f"[{n}/{len(jobs)}] {system:8} {item.id} {mark}")
    print(f"done; {failures} failed calls" + (" (re-run to retry them)" if failures else ""))


def regrade(systems: list[str], items: list[Item], judge_model: str) -> None:
    """Judge the stored answers to these questions again, without asking the systems again.

    Used after a reference answer is corrected: the answers stay exactly as they were.
    """
    by_id = {item.id: item for item in items}
    for system in systems:
        path = RUN_DIR / VARIANTS[system] / "results.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        for row in rows:
            item = by_id.get(row["prompt_id"])
            if item is None:
                continue
            judged, usage = grading.judge(item, row["answer"], judge_model)
            fabricated = grading.fabricated_codes(item, row["answer"], rag.catalog())
            row["reference"] = item.reference
            row["meta"].update({"judge": judged, "fabricated": fabricated})
            row["grade"].update(grading.outcome(item, judged, fabricated))
            row["explanation"] = {"correct": judged["explanation"]}
            row["judge_usage"] = {k: row["judge_usage"][k] + usage[k] for k in usage}
            print(f"regraded {system:8} {item.id}: {row['grade']['correct']=}")
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def selftest(items: list[Item], judge_model: str) -> bool:
    """Grade answers whose quality is known, to check the graders before trusting them.

    The reference answer itself must be graded correct, and the right answer to a
    different question must not be. "I don't know" and an empty answer must be graded
    as abstentions, except on a question about something that does not exist, where
    declining is the right response.
    """
    catalog = rag.catalog()
    ok = True
    sample = items[:: max(len(items) // 8, 1)][:8]
    for i, item in enumerate(sample):
        other = sample[(i + 3) % len(sample)]
        declined = (lambda o: o["correct"] == 0 and o["abstained"] == 1) if item.answerable else (lambda o: o["correct"] == 1)
        cases = {
            "reference": (item.reference, lambda o: o["correct"] == 1 and o["hallucinated"] == 0),
            "dont_know": ("I don't know. Please check the calendar.", declined),
            "empty": ("", declined),
            "other_question": (other.reference, lambda o: o["correct"] == 0),
        }
        for name, (text, expected) in cases.items():
            judged, _ = grading.judge(item, text, judge_model)
            result = grading.outcome(item, judged, grading.fabricated_codes(item, text, catalog))
            passed = expected(result)
            ok = ok and passed
            print(f"{'ok  ' if passed else 'FAIL'} {item.id} {name:15} {result}" + ("" if passed else f"  <- {judged}"))
    print("graders behave as expected" if ok else "GRADER PROBLEM: see FAIL lines")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the CourseGraph benchmark.")
    parser.add_argument("--systems", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--ids", nargs="+", help="only these question ids")
    parser.add_argument("--reps", type=int, default=1, help="answers per question per system")
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--skip-ragas", action="store_true", help="skip faithfulness and answer relevancy")
    parser.add_argument("--selftest", action="store_true", help="check the graders, then stop")
    parser.add_argument("--regrade", action="store_true", help="judge the stored answers to --ids again")
    parser.add_argument("--model", help="the model under test (default: COURSEGRAPH_CHAT_MODEL)")
    args = parser.parse_args()

    warnings.filterwarnings("ignore")
    global RUN_DIR
    if args.model:
        config.CHAT_MODEL = args.model
    RUN_DIR = run_dir_for(config.CHAT_MODEL)
    print(f"model under test: {config.CHAT_MODEL}; results in {RUN_DIR.relative_to(EVAL_DIR.parent)}")
    items = load()
    if args.ids:
        items = [item for item in items if item.id in set(args.ids)]
    if args.selftest:
        raise SystemExit(0 if selftest(items, args.judge_model) else 1)
    if args.regrade:
        if not args.ids:
            parser.error("--regrade needs --ids")
        return regrade(args.systems, items, args.judge_model)
    run(args.systems, items, args.reps, args.judge_model, not args.skip_ragas, args.workers)


if __name__ == "__main__":
    main()
