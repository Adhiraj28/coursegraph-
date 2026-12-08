"""CourseGraph chat interface.

Run with:  streamlit run app.py

This file decides what is on the page and in what order. What each piece looks
like is in coursegraph/ui.py (HTML) and assets/style.css.
"""
from __future__ import annotations

import queue
import threading
from collections.abc import Iterator

import streamlit as st

from coursegraph import config, index, llm, rag, ui

MODES = {"Grounded": "rag", "Model only": "baseline", "Compare": "compare"}
SUGGESTIONS = [
    ("Prerequisites", "What are the prerequisites for COMP-3710?"),
    ("Course outlines", "How is COMP-3150 graded, and who teaches it?"),
    ("Degree requirements", "Which math courses does the Honours Computer Science degree require?"),
    ("Specializations", "What do I need for the Artificial Intelligence specialization?"),
]
HISTORY_TURNS = 3       # earlier exchanges sent to the model, enough for follow-up questions
NON_BREAKING_HYPHEN = chr(0x2011)

st.set_page_config(
    page_title="CourseGraph",
    page_icon=str(ui.ASSETS / "favicon.png"),
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_resource(show_spinner=False)
def start_warm_up() -> threading.Thread:
    """Load the embedding model in the background, once per server process."""
    thread = threading.Thread(target=rag.warm_up, daemon=True)
    thread.start()
    return thread


@st.cache_data(show_spinner=False)
def index_stats() -> tuple[int, int, int]:
    """(courses, sources, course outlines) in the index."""
    chunks = index.load_chunks()
    outlines = {(d.metadata["code"], d.metadata["term"]) for d in chunks if d.metadata["type"] == "outline"}
    return sum(d.metadata["type"] == "course" for d in chunks), len(chunks), len(outlines)


def history_for(kind: str) -> list[dict]:
    """Earlier turns as role/content pairs, as seen by the RAG side or the baseline side.

    Each side only sees the turns it answered itself. If the baseline were shown a
    grounded answer as its own earlier reply, it would start talking about passages
    it was never given.
    """
    own_turns = [turn for turn in st.session_state.turns if kind in turn["answers"]]
    messages: list[dict] = []
    for turn in own_turns[-HISTORY_TURNS:]:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answers"][kind]["text"]})
    return messages


def interleave(streams: dict[str, Iterator[str]]) -> Iterator[tuple[str, str | Exception | None]]:
    """Run several text streams at once and yield (name, piece) as pieces arrive.

    A stream that finishes yields (name, None); one that fails yields (name, exception).
    This is what lets both columns of Compare mode write at the same time.
    """
    events: queue.Queue = queue.Queue()

    def pump(name: str, stream: Iterator[str]) -> None:
        try:
            for piece in stream:
                events.put((name, piece))
            events.put((name, None))
        except Exception as exc:  # reported to the page by the caller
            events.put((name, exc))

    for name, stream in streams.items():
        threading.Thread(target=pump, args=(name, stream), daemon=True).start()
    running = len(streams)
    while running:
        name, piece = events.get()
        if piece is None or isinstance(piece, Exception):
            running -= 1
        yield name, piece


def panels(turn_no: int, mode: str) -> dict:
    """Lay out the answer area for one turn and return the slots to fill, by answer kind."""
    kinds = ["rag", "baseline"] if mode == "compare" else [mode]
    columns = st.columns(2, gap="medium") if mode == "compare" else [st.container()]
    slots = {}
    for kind, column in zip(kinds, columns):
        prefix = "cmp" if mode == "compare" else "ans"
        with column.container(key=f"{prefix}-{turn_no}-{kind}"):
            slots[kind] = {"label": st.empty(), "body": st.empty(), "footer": st.empty()}
    return slots


def show_answer(slot: dict, kind: str, answer: dict, catalog: dict[str, str]) -> None:
    sources = answer.get("sources", [])
    slot["label"].html(ui.label(kind, len(sources), llm.model_name(answer.get("model", ""))))
    slot["body"].markdown(ui.decorate(answer["text"], sources, catalog), unsafe_allow_html=True)
    slot["footer"].html(ui.footer(kind, answer["text"], sources, catalog))


def show_turn(turn_no: int, turn: dict, catalog: dict[str, str]) -> None:
    with st.container(key=f"turn-{turn_no}"):
        st.html(ui.question(turn["question"], first=turn_no == 0))
        slots = panels(turn_no, turn["mode"])
        for kind, answer in turn["answers"].items():
            show_answer(slots[kind], kind, answer, catalog)


def run_turn(turn_no: int, text: str, mode: str, top_k: int, catalog: dict[str, str], model: str) -> None:
    """Answer a new question with the chosen model, streaming into the page, then store the finished turn."""
    turn_area = st.container(key=f"turn-{turn_no}")
    with turn_area:
        st.html(ui.question(text, first=turn_no == 0))
        slots = panels(turn_no, mode)
    st.html(ui.scroll_to_question(turn_no, finished=False), unsafe_allow_javascript=True)
    answers: dict[str, dict] = {kind: {"text": "", "model": model} for kind in slots}
    shown_name = llm.model_name(model)
    streams: dict[str, Iterator[str]] = {}
    failed: set[str] = set()

    def fail(kind: str, exc: Exception) -> None:
        """Replace one side's progress indicator with the error; the other side carries on."""
        reason = str(exc) if isinstance(exc, llm.MissingAPIKey) else f"The request failed: {str(exc)[:300]}"
        slots[kind]["body"].html(ui.error(reason))
        slots[kind]["footer"].empty()
        failed.add(kind)

    if "baseline" in slots:
        slots["baseline"]["label"].html(ui.label("baseline", model=shown_name))
        slots["baseline"]["body"].html(ui.thinking("Answering from the model alone"))
        streams["baseline"] = llm.stream(rag.baseline_messages(text, history_for("baseline")), model=model)
    if "rag" in slots:
        slots["rag"]["label"].html(ui.label("rag", top_k, shown_name))
        slots["rag"]["body"].html(ui.thinking("Searching official course information"))
        try:
            history = history_for("rag")
            docs = rag.retrieve(text, k=top_k, history=history)
            answers["rag"]["sources"] = docs
            slots["rag"]["label"].html(ui.label("rag", len(docs), shown_name))
            slots["rag"]["body"].html(ui.thinking(f"Reading {len(docs)} sources"))
            streams["rag"] = llm.stream(rag.rag_messages(text, docs, history), model=model)
        except Exception as exc:
            fail("rag", exc)

    for kind, piece in interleave(streams):
        answer, slot = answers[kind], slots[kind]
        if isinstance(piece, Exception):
            fail(kind, piece)
        elif piece is None:
            show_answer(slot, kind, answer, catalog)
        else:
            answer["text"] += piece
            shown = ui.decorate(answer["text"], answer.get("sources", []), catalog, caret=True)
            slot["body"].markdown(shown, unsafe_allow_html=True)

    if failed:      # an incomplete turn is not kept, so it cannot confuse later questions
        return

    st.html(ui.scroll_to_question(turn_no, finished=True), unsafe_allow_javascript=True)
    st.session_state.turns.append({"question": text, "mode": mode, "answers": answers})


def new_chat() -> None:
    st.session_state.turns = []


def ask(text: str) -> None:
    st.session_state.pending = text


# --- page ---------------------------------------------------------------------
st.session_state.setdefault("turns", [])
st.session_state.setdefault("mode", "Grounded")

with st.container(key="topbar"):
    brand_col, mode_col, tools_col = st.columns([1, 2, 1], vertical_alignment="center")
    brand_col.html(ui.brand())
    with mode_col:
        picked = st.segmented_control(
            "Answer mode", list(MODES), default=st.session_state.mode,
            label_visibility="collapsed", key="mode_control",
        )
        if picked:                              # the control can be clicked off; keep the last choice
            st.session_state.mode = picked
    with tools_col.container(key="tools", horizontal=True, horizontal_alignment="right"):
        with st.popover("Settings", icon=":material/tune:"):
            models = llm.available_models()
            model = st.selectbox("Model", list(models), format_func=models.get, key="model",
                                 index=list(models).index(config.CHAT_MODEL) if config.CHAT_MODEL in models else 0)
            st.caption("Answers use this model. Compare the open model with the API model on the same question.")
            top_k = st.slider("Sources per answer", min_value=2, max_value=12, value=config.TOP_K)
            st.caption("How many official sources the assistant reads before it answers.")
            n_courses, n_passages, n_outlines = index_stats()
            st.html(
                '<dl class="cg-meta">'
                f"<dt>Model id</dt><dd>{ui.esc(model)}</dd>"
                f"<dt>Embeddings</dt><dd>{ui.esc(config.EMBED_MODEL.split('/')[-1])}</dd>"
                f"<dt>Source</dt><dd>{ui.esc(config.CALENDAR_TITLE)}</dd>"
                f"<dt>Indexed</dt><dd>{n_passages} sources, {n_courses} courses</dd>"
                f"<dt>Outlines</dt><dd>{n_outlines} courses</dd>"
                "</dl>"
            )
        st.button("New chat", icon=":material/edit_square:", on_click=new_chat, type="tertiary", key="new_chat")

typed = st.chat_input("Ask about a course, a prerequisite or a degree requirement")
asked = typed or st.session_state.pop("pending", None)

mode = MODES[st.session_state.mode]
wide = mode == "compare" or any(t["mode"] == "compare" for t in st.session_state.turns)
newest_turn = len(st.session_state.turns) - (0 if asked else 1)
st.html(ui.stylesheet(content_width=1180 if wide else 760, last_turn=newest_turn))

if not (config.INDEX_DIR / "index.faiss").exists():
    st.html(ui.error("The course index has not been built yet. Run: python -m coursegraph.build"))
    st.stop()
start_warm_up()
catalog = rag.catalog()
st.html(ui.tooltips(), unsafe_allow_javascript=True)

if not st.session_state.turns and not asked:
    st.html(ui.hero(n_courses, n_passages, n_outlines, config.CALENDAR_EDITION))
    with st.container(key="suggestions"):
        for row in (SUGGESTIONS[:2], SUGGESTIONS[2:]):
            for column, (topic, text) in zip(st.columns(2, gap="small"), row):
                shown = text.replace("-", NON_BREAKING_HYPHEN)     # keeps a course code on one line
                column.button(f"**{topic}**\n\n{shown}", on_click=ask, args=(text,), use_container_width=True)

for turn_no, turn in enumerate(st.session_state.turns):
    show_turn(turn_no, turn, catalog)

if asked:
    run_turn(len(st.session_state.turns), asked, mode, top_k, catalog, model)
