# CourseGraph

A retrieval-augmented course advisor for the University of Windsor Computer Science
program. It answers questions about courses, prerequisites and degree requirements
from the official undergraduate calendar and cites the page each fact came from.
A toggle switches between RAG and a no-retrieval baseline that uses the same model,
so the two can be compared directly.

COMP-4990 project by Mathusan Gunabalasingam and Adhiraj Singh Bains.

## How it works

```
calendar PDF ──> styled lines ──> courses  ──┐
 (data/raw)      (pdf_text.py)    (courses.py)├─> chunks ──> FAISS index ──> retrieve ──> LLM ──> answer + citations
                                  sections ──┘  (chunking.py) (index.py)    (rag.py)    (llm.py)
                                  (sections.py)
```

1. **Ingest.** The calendar is one 669-page PDF. `ingest/pdf_text.py` reads it with
   font size and weight, which is how headings and course entries are told apart.
   `ingest/courses.py` extracts every course (code, title, description, prerequisites,
   antirequisites) and builds the prerequisite graph. `ingest/sections.py` chunks
   program requirements and regulations by heading.
2. **Index.** Chunks are embedded with `all-MiniLM-L6-v2` and stored in FAISS.
3. **Retrieve.** Any course the student names (`COMP-3150`, `comp 3150`, or just `3150`)
   is looked up directly by code. The remaining slots are filled by a hybrid ranking: embedding
   similarity, plus a boost when a passage's title or the question's rarer words match
   (so "machine learning" finds the course whose description says it). Near-identical
   passages, such as the four Co-op Work Term courses, are limited to two.
4. **Generate.** The passages go to a chat model with instructions to answer only
   from them and cite each one. Baseline mode sends the same question to the same
   model with no passages. The model is set by `COURSEGRAPH_CHAT_MODEL` in `.env`:
   a name of the form `organisation/model` uses NVIDIA's hosted API, any other
   name uses the Anthropic API (named by `COURSEGRAPH_API_MODEL`).

## The interface

- **Three answer modes** in the top bar: *Grounded* (RAG), *Model only* (baseline) and
  *Compare*, which streams both answers side by side.
- **Citations** appear as numbered chips; hovering one shows the passage it points to.
  The cited passages are listed under the answer and open to show the calendar text.
- **Course-code check.** Every course code in an answer is looked up in the calendar.
  Hovering a code shows its title, and a code that does not exist is flagged. This is
  what makes an invented course visible in baseline mode.
- **Follow-up questions** such as "what are the prerequisites for those courses?" carry
  over the courses from the previous answer.

Only the Computer Science slice of the calendar is indexed: all COMP courses, the
courses from other departments that CS programs and prerequisites refer to, the CS
program requirements, and the university-wide academic regulations. The scope is
set in `coursegraph/config.py`.

## Course outlines

Outlines (syllabi) add what the calendar does not have: the instructor, the mark
breakdown, test dates, the textbook and course policies. They are not public, so
the app uses the ones in `outlines/`, from courses the team has taken.

- Name each file `COURSE-NUMBER-TERM.pdf`, for example `COMP-3150-F26.pdf`
  (F = Fall, W = Winter, S = Summer), then run `python -m coursegraph.build`.
- Outlines that follow the School of Computer Science template are split into
  their sections; the standard policy pages, identical in every outline, are left
  out. An outline in another layout is kept whole.
- A scanned outline with no text needs a transcription saved beside it as
  `COMP-2650-S25.transcribed.txt`. The one in this folder was transcribed
  from the scan.
- Answers that use an outline say which term it is from, since instructors, dates
  and weights change between terms. For a course with no outline, the assistant
  says so.
- `outlines/` is excluded from version control: the files contain instructors'
  contact details and are not public documents.

## Setup

Requires Python 3.10 or newer.

```powershell
# Create the environment outside OneDrive so it is not synced.
python -m venv $HOME\.venvs\coursegraph
& $HOME\.venvs\coursegraph\Scripts\Activate.ps1
pip install -r requirements.txt

# Add an API key: Anthropic (https://console.anthropic.com) or NVIDIA (https://build.nvidia.com).
Copy-Item .env.example .env      # then edit .env
```

## Run

```powershell
python -m coursegraph.build      # parse the calendar and build the index (about a minute)
streamlit run app.py             # open the chat interface
python -m pytest                 # run the tests
```

The build downloads the calendar only if `data/raw/` does not already have it, and
prints any prerequisite statement that mixes "and" and "or" without parentheses so
it can be checked by hand.

## Layout

| Path | Purpose |
| --- | --- |
| `app.py` | Streamlit page: what is shown and in what order |
| `coursegraph/ui.py` | HTML for each interface piece (answers, citations, source cards) |
| `assets/style.css` | All interface styling |
| `.streamlit/config.toml` | Theme and fonts |
| `static/fonts/` | Bundled fonts (Inter, Newsreader, JetBrains Mono; SIL Open Font License) |
| `coursegraph/config.py` | Paths, source URL, scope, model names |
| `coursegraph/build.py` | Runs the ingestion pipeline end to end |
| `coursegraph/ingest/` | PDF reading, course parsing, section chunking, course outlines |
| `outlines/` | Course outlines from the team's courses (not public; not committed) |
| `coursegraph/chunking.py` | Builds the indexed documents and their citation metadata |
| `coursegraph/index.py` | Embeddings and the FAISS index |
| `coursegraph/rag.py` | Retrieval, prompts, RAG and baseline answering |
| `coursegraph/llm.py` | Anthropic and NVIDIA chat clients with an on-disk response cache |
| `coursegraph/evaluation/` | Benchmark audit, grading, the evaluation runner and the report |
| `eval/` | The benchmark, the graded results and the evaluation report |
| `data/raw/` | The calendar PDF |
| `data/processed/` | `courses.json` (all parsed courses), `named_codes.json` (every code the calendar mentions) and `chunks.jsonl` (generated) |
| `data/index/` | FAISS index (generated) |
| `data/cache/` | Cached model responses (generated) |

## Evaluation

50 questions, answered by both systems and graded against reference answers from
the calendar. See [eval/report.md](eval/report.md) for the results and
[eval/README.md](eval/README.md) for the method.

```powershell
python -m coursegraph.evaluation.audit      # check the benchmark against the calendar
python -m coursegraph.evaluation.run        # answer and grade (about two US dollars)
python -m coursegraph.evaluation.report     # write eval/report.md
```
