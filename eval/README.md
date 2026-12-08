# Evaluation

Compares two systems on 50 questions about the University of Windsor Computer
Science program:

- **RAG**: the model answers from calendar passages the retriever returns.
- **Baseline**: the same model, the same question, no passages.

Results are in [report.md](report.md) for the API model and
[report-nemotron-3.5-lightning-30b-a3b.md](report-nemotron-3.5-lightning-30b-a3b.md)
for the open model, Nemotron 3.5 Lightning (run with its reasoning switched off).

| | Correct, RAG | Correct, no sources | Invented something, RAG | Invented something, no sources |
| --- | --- | --- | --- | --- |
| API model (25 Nov) | 49/50 | 5/50 | 0/50 | 1/50 (it declined 43) |
| Nemotron 3.5 Lightning, open (3 Dec) | 43/50 | 6/50 | 2/50 | 41/50 |

The API-model run predates the course outlines and the latest prompt wording, so the two
rows come from slightly different versions of the system.

## Files

| Path | What it is |
| --- | --- |
| `benchmark.json` | The 50 questions, reference answers, key facts and the passages that hold each answer |
| `report.md` | The results, regenerated from the raw rows |
| `run/baseline/`, `run/v1/` | One graded row per answer (`results.jsonl`) and the full prompt and reply for each (`traces/`). `v1` is RAG; the names follow the report viewer's convention |
| `run/report.html` | A per-question table linking to each trace |

## Run it

```powershell
python -m coursegraph.evaluation.audit       # check the benchmark against the calendar (free)
python -m coursegraph.evaluation.run --selftest   # check the graders on answers of known quality
python -m coursegraph.evaluation.run         # answer and grade all 50 questions with both systems
python -m coursegraph.evaluation.report      # write report.md
python -m coursegraph.evaluation.run --model nvidia/nemotron-3.5-lightning-30b-a3b    # another model (needs NVIDIA_API_KEY)
python -m coursegraph.evaluation.report --model nvidia/nemotron-3.5-lightning-30b-a3b
```

A full run costs about two US dollars, nearly all of it the judge model. It
resumes where it stopped: delete `run/` to start again from nothing. Add
`--ids P01 D03` to run a few questions, `--reps 3` for three answers per question,
or `--judge-model` to change the judge.

## The benchmark

50 questions in the four types named in the project proposal: prerequisites (14),
degree requirements (13), electives and specializations (11) and course sequencing
(12). Four of them ask about a course or program that does not exist, where the
right answer is to say so, and two contain a false premise.

The questions and reference answers were generated with a language model from the calendar text.
`audit` then checks, for every question, that each course code and key fact in the
reference answer appears in the calendar passage the question cites, and that each
"unanswerable" question really is about something absent from the calendar.

**The team should read `benchmark.json` before quoting the results**: the checks
catch a reference answer that disagrees with the calendar, but not a question that
is unrepresentative or too easy.

## How an answer is scored

1. **Programmatic checks.**
   - *Key facts stated*: the share of the reference's key facts (course codes,
     numbers) that appear in the answer.
   - *Invented course codes*: codes in the answer that appear nowhere in the 669-page
     calendar and that the question did not raise.
   - *Retrieval*: whether the passages that hold the answer were retrieved (recall,
     precision, reciprocal rank).
2. **A judge model** compares the answer with the reference answer and reports
   separate properties: does it attempt an answer, does it state all, some or none
   of the reference's facts, does it contradict the reference, does it say the
   thing is not in the calendar. It is not told which system wrote the answer, and
   citation markers are removed first.
3. **RAGAS** (the library, version 0.4) computes *faithfulness* (the share of an
   answer's claims supported by the retrieved passages; RAG only) and *answer
   relevancy*.

These combine into three outcomes per answer:

| Outcome | Meaning |
| --- | --- |
| Correct | States every fact in the reference and nothing that conflicts with the calendar. For an unanswerable question: says it is not in the calendar |
| Hallucinated | Names a course code that does not exist, or states something that conflicts with the reference |
| Abstained | Declines, or says it does not have the information |

An answer that is none of these gave part of the reference and nothing false; the
report calls it incomplete.

## Checks made before trusting the numbers

- The reference answer for each of 8 questions was fed to the graders as if it were
  a system's answer and had to come out correct. "I don't know", an empty answer and
  the right answer to a different question had to come out not correct. All 32 passed.
- A call that fails (network, rate limit, grader crash) goes to `errors.jsonl` and
  is never scored as a wrong answer.
- The run checks that the model that answered is the model that was asked for.
- Both systems go through the same code the app uses, with the same model settings.
