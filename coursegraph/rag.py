"""Retrieval-augmented answering, plus the no-retrieval baseline it is compared against.

Both modes send the same question to the same model. The only difference is that
RAG mode puts retrieved calendar passages in the prompt and asks for citations.
"""
from __future__ import annotations

import json
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from langchain_core.documents import Document

from coursegraph import config, index, llm

# Matches COMP-3150, COMP 3150 and comp3150.
COURSE_CODE = re.compile(r"\b([A-Za-z]{4})[-\s]?(\d{4})\b")
# A four-digit number, with the four-letter word before it if there is one.
_MENTION = re.compile(r"(?<![\w-])(?:([A-Za-z]{4})[-\s]?)?(\d{4})(?![\w-])")
_STOPWORDS = frozenset("a an and are at by do for i in is of on or the to what which with".split())
# Wording that points back at the conversation instead of naming its subject.
_FOLLOW_UP = re.compile(
    r"\b(it|its|they|them|their|those|these|that course|this course|the same)\b|^\s*(and|also|what about|how about)\b",
    re.IGNORECASE,
)
# Wording that asks for what only a course outline has.
_OUTLINE_QUESTION = re.compile(
    r"\b(instructors?|professors?|profs?|teach(es|ing)?|taught|office hours?|e-?mail|contact|marks?|marked|marking|"
    r"graded|grading|grades?|weights?|weighted|worth|midterms?|finals?|exams?|tests?|quiz(zes)?|assignments?|"
    r"projects?|textbooks?|books?|syllabus|outlines?|schedule|deadlines?|due|lectures?|labs?|rooms?|late|"
    r"generative ai|chatgpt|ai tools?|topics?|covered|weeks?)\b",
    re.IGNORECASE,
)
OUTLINE_SECTIONS_PER_COURSE = 2       # at least this many outline sections for a named course
MAX_OUTLINE_SECTIONS = 4              # at most this many, when the question asks about several things
# Which outline section answers which kind of question. Embedding search alone does not
# connect "who teaches it?" with a section headed "Instructor".
_SECTION_FOR = [
    (re.compile(r"\b(instructors?|professors?|profs?|teach(es|ing)?|taught|office hours?|e-?mail|contact)\b", re.I),
     "Instructor"),
    (re.compile(r"\b(marks?|marked|marking|graded|grading|grades?|weights?|weighted|worth|breakdown|evaluat\w*)\b", re.I),
     "Evaluation"),
    (re.compile(r"\b(midterms?|finals?|exams?|tests?|quiz(zes)?|due|deadlines?|dates?|when)\b", re.I),
     "Important dates"),
    (re.compile(r"\b(midterms?|finals?|exams?|tests?|quiz(zes)?)\b", re.I), "Evaluation"),
    (re.compile(r"\b(textbooks?|books?|readings?)\b", re.I), "Textbook"),
    (re.compile(r"\b(topics?|covered|weeks?|weekly|schedule)\b", re.I), "Schedule"),
    (re.compile(r"\b(lectures?|labs?|rooms?|class times?|meets?)\b", re.I), "Lectures and labs"),
    (re.compile(r"\b(chatgpt|generative ai|ai tools?|copilot|use ai)\b", re.I), "Generative AI policy"),
    (re.compile(r"\b(late|assignments?|projects?)\b", re.I), "Assignments and course work"),
]


def _wanted_sections(question: str) -> list[str]:
    """Outline section labels the question asks about, in the order the question implies."""
    wanted: list[str] = []
    for pattern, label in _SECTION_FOR:
        if pattern.search(question) and label not in wanted:
            wanted.append(label)
    return wanted


def _section_label(doc: Document) -> str:
    return doc.metadata.get("section", "").split(" > ")[-1]
NEAR_COPY = 0.85            # share of words two chunks must have in common to count as near copies
MAX_NEAR_COPIES = 2
_SINGULAR = re.compile(r"\b(it|its|this course|that course|the course)\b", re.I)
_PLURAL = re.compile(r"\b(they|them|their|those|these|both|each)\b", re.I)
_CITATION = re.compile(r"\s*\[\d{1,2}(?:\s*,\s*\d{1,2})*\]")

RAG_SYSTEM = """You are CourseGraph, an academic advising assistant for Computer Science students at the University of Windsor.

Each message gives you numbered sources, then the student's question. The sources are excerpts from the University of Windsor's official course descriptions, program requirements and academic regulations. Answer using ONLY these sources. Rules:
- Cite every fact with the number of the source it came from, like [1] or [2][3].
- Write course codes and titles exactly as they appear in the sources. Never mention a course that is not in the sources.
- State prerequisites exactly as the source states them, keeping "and" / "or" intact.
- Write the way an advisor would speak to a student. State the fact and cite it. Never use the words "passage" or "calendar", and never refer to "the sources I was given" or to a source by its number in a sentence ("source 2 says"). If you need to name where the information comes from, call it "UWindsor's official course information".
- If the sources do not contain the answer, say you could not find it in UWindsor's official course information, and say who the student could ask: the School of Computer Science or an academic advisor. Point the student to people, not to a document. Do not guess.
- Some sources are course outlines (syllabi) from one particular term. They give the instructor, the mark breakdown, test and assignment dates, the textbook and course policies. Whenever you use one, say which term it is from (for example "in the Fall 2024 outline"), because these details can change from term to term.
{outline_note}
- Your earlier answers in this conversation were written from other sources that you can no longer see, and they were correct. Never retract, correct or cast doubt on an earlier answer because its details are missing from the current sources. Just answer the new question.
- Be concise and direct."""

BASELINE_SYSTEM = """You are CourseGraph, an academic advising assistant for Computer Science students at the University of Windsor.

Answer the student's question about courses, prerequisites and degree requirements. Be concise and direct."""

RAG_USER = """Sources:

{context}

Student question: {question}"""


@dataclass
class Answer:
    text: str
    mode: str                                   # "rag" or "baseline"
    sources: list[Document] = field(default_factory=list)


def extract_codes(text: str) -> list[str]:
    """Return the course codes mentioned in `text`, normalised to COMP-3150 form."""
    seen: list[str] = []
    for subject, number in COURSE_CODE.findall(text):
        code = f"{subject.upper()}-{number}"
        if code not in seen:
            seen.append(code)
    return seen


@lru_cache(maxsize=1)
def _courses_by_code() -> dict[str, Document]:
    return {
        d.metadata["code"]: d
        for d in index.load_chunks()
        if d.metadata.get("type") == "course"
    }


@lru_cache(maxsize=1)
def _outlines_by_code() -> dict[str, list[Document]]:
    """Course outline sections, grouped by course code."""
    grouped: dict[str, list[Document]] = {}
    for doc in index.load_chunks():
        if doc.metadata.get("type") == "outline":
            grouped.setdefault(doc.metadata["code"], []).append(doc)
    return grouped


def outline_terms() -> dict[str, list[str]]:
    """{course code: [terms]} for every course with an outline."""
    terms: dict[str, list[str]] = {}
    for code, docs in sorted(_outlines_by_code().items()):
        terms[code] = sorted({d.metadata["term"] for d in docs})
    return terms


@lru_cache(maxsize=1)
def rag_system() -> str:
    """The RAG instructions, with the list of courses that have an outline."""
    terms = outline_terms()
    if terms:
        listed = ", ".join(f"{code} ({', '.join(t)})" for code, t in terms.items())
        note = (f"- Course outlines are available only for: {listed}. If the student asks about the instructor, "
                "marks, dates or textbook of any other course, say that no course outline is available for it.")
    else:
        note = "- No course outlines are available. Instructor, marks, dates and textbooks are not covered."
    return RAG_SYSTEM.replace("{outline_note}", note)


@lru_cache(maxsize=1)
def _subjects() -> frozenset[str]:
    """Every subject code the calendar uses (COMP, MATH, HIST, ...)."""
    return frozenset(code.split("-")[0] for code in catalog())


def _course_for_number(number: str) -> str | None:
    """The indexed course a bare number most likely means: a COMP course first, else a unique match."""
    known = {**_courses_by_code(), **{code: None for code in _outlines_by_code()}}
    for subject in config.SCOPE_SUBJECTS:
        if f"{subject}-{number}" in known:
            return f"{subject}-{number}"
    matches = [code for code in known if code.endswith(f"-{number}")]
    return matches[0] if len(matches) == 1 else None


def named_courses(text: str) -> list[str]:
    """The indexed courses a question names, in order of appearance.

    Accepts COMP-4540, comp 4540, comp4540 and a number on its own (4540). A bare
    number is only taken as a course when a course with that number exists, so a
    year such as 2027 is left alone.
    """
    known = {**_courses_by_code(), **{code: None for code in _outlines_by_code()}}
    found: list[str] = []
    for word, number in _MENTION.findall(text):
        code = f"{word.upper()}-{number}"
        if code in known:
            pick = code
        elif word.upper() in _subjects():
            pick = None             # a real subject with no such course here: do not guess another subject
        else:
            pick = _course_for_number(number)
        if pick and pick not in found:
            found.append(pick)
    return found


@lru_cache(maxsize=1)
def catalog() -> dict[str, str]:
    """Every course code in the calendar with its title, for checking codes in an answer.

    Some codes are named in a program's requirements but have no course entry of their
    own (graduate courses, for example). They are real, so they are included with a
    note in place of a title.
    """
    courses = json.loads((config.PROCESSED_DIR / "courses.json").read_text(encoding="utf-8"))
    titles = {c["code"]: c["title"] for c in courses}
    for code, docs in _outlines_by_code().items():           # graduate courses appear only in outlines
        titles.setdefault(code, docs[0].metadata.get("course_title") or "Course with an outline")
    named_file = config.PROCESSED_DIR / "named_codes.json"      # absent if the data predates this file
    named = json.loads(named_file.read_text(encoding="utf-8")) if named_file.exists() else []
    for code in named:
        titles.setdefault(code, "A real UWindsor course, but no description is available for it")
    return titles


@lru_cache(maxsize=1)
def _load_store():
    return index.load_index()


_store_lock = threading.Lock()


def _store():
    # The lock lets the app warm the index up in a background thread: a question
    # asked during the warm-up waits for it instead of loading the model twice.
    with _store_lock:
        return _load_store()


def warm_up() -> None:
    """Load the embedding model and the index so the first question is not slow."""
    _store().similarity_search("warm up", k=1)


def _semantic_scores(question: str) -> list[tuple[Document, float]]:
    """Every chunk with its cosine similarity to the question."""
    store = _store()
    scored = store.similarity_search_with_score(question, k=store.index.ntotal)
    # FAISS returns squared L2 distance; for unit vectors that is 2 - 2 * cosine.
    return [(doc, 1 - distance / 2) for doc, distance in scored]


def _words(text: str) -> set[str]:
    """Lower-case words with stopwords removed and plural endings dropped."""
    words = (w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS)
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


def title_overlap(question: str, title: str) -> float:
    """The share of a chunk title's words that appear in the question (0 if fewer than two do)."""
    title_words = _words(title)
    matched = title_words & _words(question)
    return len(matched) / len(title_words) if len(matched) >= 2 else 0.0


@lru_cache(maxsize=1)
def _lexicon() -> tuple[dict[str, set[str]], dict[str, float]]:
    """The words in each chunk, by chunk id, and how informative each word is (BM25 IDF)."""
    chunks = index.load_chunks()
    words = {d.metadata["id"]: _words(d.page_content) for d in chunks}
    frequency = Counter(word for chunk_words in words.values() for word in chunk_words)
    total = len(chunks)
    idf = {w: math.log((total - n + 0.5) / (n + 0.5) + 1) for w, n in frequency.items()}
    return words, idf


def keyword_overlap(question: str, doc_id: str) -> float:
    """How much of the question's wording a chunk contains, weighting rare words more.

    "Which courses cover machine learning?" scores high against the one course whose
    description says "machine learning", which embedding similarity alone ranks below
    courses that merely have "Artificial Intelligence" in the title.
    """
    words, idf = _lexicon()
    rarest = max(idf.values(), default=1.0)
    asked = _words(question)
    total = sum(idf.get(w, rarest) for w in asked)      # a word no chunk has still counts against the match
    found = sum(idf[w] for w in asked & words.get(doc_id, set()))
    return found / total if total else 0.0


def _near_copies(doc_id: str, chosen: set[str]) -> int:
    """How many already-chosen chunks have almost the same wording as this one."""
    words, _ = _lexicon()
    mine = words.get(doc_id, set())
    if not mine:
        return 0
    return sum(
        len(mine & words.get(other, set())) / len(mine | words.get(other, set())) >= NEAR_COPY
        for other in chosen
    )


def retrieve(question: str, k: int | None = None, history: list[dict] | None = None) -> list[Document]:
    """Return up to `k` passages for the question.

    Embedding similarity alone is weak on names and exact terms, so it is combined
    with three other signals:
    1. Any course the student names is fetched directly by its code and placed first.
       "COMP-4540", "comp 4540" and a bare "4540" all work (see named_courses).
    2. Every chunk is scored by cosine similarity to the question.
    3. That score is raised when the chunk's title is spelled out in the question. The
       calendar has about twenty programs with near-identical names, and this is what
       separates "Bachelor of Computer Science (Honours)" from its college-transfer
       and second-degree variants.
    4. It is raised again when the chunk contains the question's rarer words.

    Chunks that are near copies of each other (the four Co-op Work Term courses share
    one description) are limited to two, so they cannot crowd out everything else.

    A follow-up that points back at the conversation ("what are the prerequisites for
    those courses?") names nothing itself. It takes the courses from the previous
    question and answer, for up to half the slots, and is searched together with the
    previous question so the topic carries over.
    """
    k = k or config.TOP_K
    codes = named_courses(question)
    query, direct_limit = question, k
    if not codes and not extract_codes(question) and history and _FOLLOW_UP.search(question):
        codes = named_courses(" ".join(turn["content"] for turn in history[-2:]))
        if _SINGULAR.search(question) and not _PLURAL.search(question):
            # "its prerequisites" points at one course: the one the last exchange was about,
            # which is the first it names. Other courses the answer mentioned in passing are left out.
            codes = codes[:1]
        asked_before = next((t["content"] for t in reversed(history) if t["role"] == "user"), "")
        query, direct_limit = f"{asked_before} {question}", max(k // 2, 1)

    by_code = _courses_by_code()
    results = [by_code[c] for c in codes if c in by_code][:direct_limit]
    taken = {d.metadata["id"] for d in results}
    scored = _semantic_scores(query)

    def score(pair: tuple[Document, float]) -> float:
        doc, similarity = pair
        return (
            similarity
            + config.TITLE_WEIGHT * title_overlap(query, doc.metadata["title"])
            + config.KEYWORD_WEIGHT * keyword_overlap(query, doc.metadata["id"])
        )

    # A question about a named course's instructor, marks, dates or textbook also gets that
    # course's outline sections, right after its description: first the sections the wording
    # asks for ("who teaches" -> Instructor), then the best-scoring ones, up to a limit.
    if _OUTLINE_QUESTION.search(question):
        similarity = {d.metadata["id"]: s for d, s in scored}
        outlines = _outlines_by_code()
        wanted = _wanted_sections(question)
        for code in codes:
            ranked = sorted(outlines.get(code, []),
                            key=lambda d: score((d, similarity.get(d.metadata["id"], 0.0))), reverse=True)
            chosen = [d for label in wanted for d in ranked if _section_label(d).startswith(label)][:MAX_OUTLINE_SECTIONS]
            for doc in ranked:
                if len(chosen) >= max(OUTLINE_SECTIONS_PER_COURSE, len(chosen)):
                    break
                if doc not in chosen:
                    chosen.append(doc)
            for doc in chosen:
                if len(results) < k and doc.metadata["id"] not in taken:
                    results.append(doc)
                    taken.add(doc.metadata["id"])

    from_outline: dict[str, int] = {}
    for doc in results:
        if doc.metadata.get("type") == "outline":
            from_outline[doc.metadata["code"]] = from_outline.get(doc.metadata["code"], 0) + 1
    for doc, _ in sorted(scored, key=score, reverse=True):
        if len(results) >= k:
            break
        doc_id = doc.metadata["id"]
        if doc_id in taken or _near_copies(doc_id, taken) >= MAX_NEAR_COPIES:
            continue
        if doc.metadata.get("type") == "outline":
            # One outline's sections all talk about the same course; without a cap a topic
            # question ("which course covers Java?") would get nothing but one outline.
            code = doc.metadata["code"]
            if from_outline.get(code, 0) >= OUTLINE_SECTIONS_PER_COURSE:
                continue
            from_outline[code] = from_outline.get(code, 0) + 1
        results.append(doc)
        taken.add(doc_id)
    return results


def source_label(doc: Document) -> str:
    """A short human-readable citation for a passage."""
    m = doc.metadata
    return f"{m['title']} ({m['source']}, p. {m['page']})"


def format_context(docs: list[Document]) -> str:
    return "\n\n".join(
        f"[{i}] {source_label(d)}\n{d.page_content}" for i, d in enumerate(docs, start=1)
    )


def rag_messages(question: str, docs: list[Document], history: list[dict] | None = None):
    """The prompt for RAG mode: instructions, prior turns, then the passages and the question.

    Citation markers are removed from earlier answers. Passages are renumbered for every
    question, so an old "[2]" would point at a different passage and confuse the model.
    """
    earlier = [
        {**turn, "content": _CITATION.sub("", turn["content"])} if turn["role"] == "assistant" else turn
        for turn in history or []
    ]
    user = RAG_USER.format(context=format_context(docs), question=question)
    return llm.to_messages(rag_system(), earlier, user)


def baseline_messages(question: str, history: list[dict] | None = None):
    """The prompt for baseline mode: the same question with no passages."""
    return llm.to_messages(BASELINE_SYSTEM, history or [], question)


def answer_rag(question: str, history: list[dict] | None = None, k: int | None = None) -> Answer:
    docs = retrieve(question, k=k, history=history)
    text = llm.chat(rag_messages(question, docs, history))
    return Answer(text=text, mode="rag", sources=docs)


def answer_baseline(question: str, history: list[dict] | None = None) -> Answer:
    text = llm.chat(baseline_messages(question, history))
    return Answer(text=text, mode="baseline")
