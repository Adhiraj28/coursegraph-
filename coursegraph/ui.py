"""HTML building blocks for the Streamlit interface.

Streamlit removes <svg>, <img> and empty elements from custom HTML, so icons and
the logo are drawn by the stylesheet (assets/style.css), not placed here.

app.py decides what goes on the page; this module decides what each piece looks
like. Everything here is a pure function from data to an HTML or Markdown string,
so the logic (which sources were cited, which course codes exist) can be tested
without a browser. The styling lives in assets/style.css.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from langchain_core.documents import Document

ASSETS = Path(__file__).resolve().parent.parent / "assets"

CITATION = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")
COURSE_CODE = re.compile(r"\b[A-Z]{4}-\d{4}\b")
WRITTEN_CODE = re.compile(r"\b([A-Z]{4})[- ]?(\d{4})\b")     # as a model may write it: with a hyphen, a space or neither
_SUBJECTS: dict[int, frozenset[str]] = {}

KIND_LABEL = {
    "course": "Course description",
    "program": "Program requirements",
    "regulation": "Academic regulation",
    "outline": "Course outline",
}
_SMALL_WORDS = {"A", "An", "And", "As", "At", "By", "For", "In", "Of", "On", "Or", "The", "To", "With"}

def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def scroll_to_question(turn_no: int, finished: bool) -> str:
    """A script that brings a turn's question to the top of the page.

    It runs when a question is asked, and again when a long answer finishes, because
    the page follows the text down as it streams. The second time it only acts if the
    reader is still at the end of the page, so it never pulls them away from what
    they scrolled to.
    """
    # When finishing, wait for the sources under the answer to be laid out first;
    # otherwise the page follows them down again after the scroll.
    return f"""<script>
setTimeout(() => {{  // turn {turn_no}, {'finished' if finished else 'asked'}
  const heading = document.querySelector(".st-key-turn-{turn_no} .cg-question h2");
  if (!heading) return;
  let page = heading.parentElement;
  while (page && !/(auto|scroll)/.test(getComputedStyle(page).overflowY)) page = page.parentElement;
  const atEnd = !page || page.scrollHeight - page.scrollTop - page.clientHeight < 120;
  if ({'true' if finished else 'false'} && !atEnd) return;
  heading.scrollIntoView({{ behavior: "smooth", block: "start" }});
}}, {450 if finished else 0});
</script>"""


def tooltips() -> str:
    """A script that shows a pop-up for any element carrying a data-tip attribute.

    The pop-up is one element attached to the page body and positioned by script, so
    nothing can clip it or sit on top of it. It shows data-tip as a title, then the
    optional data-tip-meta and data-tip-body lines. It installs itself once per page.
    """
    return """<script>
(() => {
  if (window.cgTooltips) return;
  window.cgTooltips = true;
  const tip = document.createElement("div");
  tip.className = "cg-tip";
  document.body.appendChild(tip);
  let shown = null;
  const line = (cls, text) => {
    if (!text) return;
    const el = document.createElement("div");
    el.className = cls;
    el.textContent = text;
    tip.appendChild(el);
  };
  const show = (el) => {
    shown = el;
    tip.replaceChildren();
    line("cg-tip-title", el.dataset.tip);
    line("cg-tip-meta", el.dataset.tipMeta);
    line("cg-tip-body", el.dataset.tipBody);
    tip.classList.add("cg-tip-on");
    const at = el.getBoundingClientRect(), size = tip.getBoundingClientRect();
    const left = Math.max(12, Math.min(at.left + at.width / 2 - size.width / 2, window.innerWidth - size.width - 12));
    const above = at.top - size.height - 8;
    tip.style.left = left + "px";
    tip.style.top = (above < 68 ? at.bottom + 8 : above) + "px";   // below the text when there is no room above
  };
  const hide = () => { shown = null; tip.classList.remove("cg-tip-on"); };
  const target = (e) => e.target instanceof Element ? e.target.closest("[data-tip]") : null;
  document.addEventListener("mouseover", (e) => { const el = target(e); if (el) show(el); else if (shown) hide(); });
  document.addEventListener("click", (e) => { const el = target(e); if (el) show(el); else if (shown) hide(); });
  document.addEventListener("scroll", hide, true);
})();
</script>"""


def stylesheet(content_width: int, last_turn: int) -> str:
    """The app's CSS, plus the two values that depend on the page state."""
    css = (ASSETS / "style.css").read_text(encoding="utf-8")
    css = css.replace(".cg-last-turn", f".st-key-turn-{last_turn}")
    return f"<style>:root {{ --cg-width: {content_width}px; }}\n{css}</style>"


# --- text helpers -------------------------------------------------------------

def tidy_title(title: str) -> str:
    """Turn the calendar's ALL-CAPS headings into title case; leave mixed case alone."""
    if not title.isupper():
        return title
    words = title.title().split()
    words = [w.lower() if i and w in _SMALL_WORDS else w for i, w in enumerate(words)]
    tidy = " ".join(words).replace("Co-Operative", "Co-operative")
    return re.sub(r"\(([^)]*)\)", lambda m: f"({m.group(1).upper()})", tidy)


def cited_numbers(text: str, n_sources: int) -> list[int]:
    """The source numbers an answer cites, in ascending order."""
    numbers = {int(raw) for group in CITATION.findall(text) for raw in group.split(",")}
    return sorted(n for n in numbers if 1 <= n <= n_sources)


def _subjects(catalog: dict[str, str]) -> frozenset[str]:
    key = id(catalog)
    if key not in _SUBJECTS:
        _SUBJECTS[key] = frozenset(code.split("-")[0] for code in catalog)
    return _SUBJECTS[key]


def check_codes(text: str, catalog: dict[str, str]) -> tuple[list[str], list[str]]:
    """Split the course codes in an answer into those in the calendar and those that are not.

    A model may write MATH-1710, MATH 1710 or MATH1710. Only real subject codes count,
    so "FALL 2026" is not taken for a course.
    """
    subjects = _subjects(catalog)
    codes = list(dict.fromkeys(f"{s}-{n}" for s, n in WRITTEN_CODE.findall(text) if s in subjects))
    return [c for c in codes if c in catalog], [c for c in codes if c not in catalog]


def _code_span(match: re.Match, catalog: dict[str, str]) -> str:
    """Wrap one written course code; text that only looks like a code is returned unchanged."""
    written, (subject, number) = match.group(0), match.groups()
    if subject not in _subjects(catalog):
        return written
    title = catalog.get(f"{subject}-{number}")
    if title:
        return f'<span class="cg-code" data-tip="{esc(title)}">{written}</span>'
    return f'<span class="cg-code cg-code-unknown" data-tip="No course with this code exists">{written}</span>'


def source_title(doc: Document) -> str:
    return tidy_title(doc.metadata["title"])


def source_excerpt(doc: Document, limit: int = 190) -> str:
    """The opening of a source's text, cut at a word, for the citation pop-up."""
    lines = [line for line in doc.page_content.split("\n")[1:] if line.strip()]
    # Leave out sub-headings ("Degree Requirements"): short lines that do not end a sentence.
    sentences = [line for line in lines if len(line) >= 60 or line[-1] in ".;:)"]
    text = " ".join(sentences or lines)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "..."


def decorate(text: str, sources: list[Document], catalog: dict[str, str], caret: bool = False) -> str:
    """Prepare a model answer (Markdown) for display.

    Course codes show the course title on hover, or a warning when no such course
    exists. Citations like [2] become numbered chips; hovering one shows the source
    it points to, the page, and the opening of its text.
    """
    text = text.replace("<", "&lt;")
    text = WRITTEN_CODE.sub(lambda m: _code_span(m, catalog), text)

    def citation(match: re.Match) -> str:
        chips = []
        for raw in match.group(1).split(","):
            n = int(raw)
            if not 1 <= n <= len(sources):
                return match.group(0)
            doc = sources[n - 1]
            meta = f"{KIND_LABEL.get(doc.metadata['type'], 'Source')} · page {doc.metadata['page']}"
            chips.append(
                f'<span class="cg-cite" data-tip="{esc(source_title(doc))}" data-tip-meta="{esc(meta)}" '
                f'data-tip-body="{esc(source_excerpt(doc))}">{n}</span>'
            )
        return "".join(chips)

    text = CITATION.sub(citation, text)
    if caret:
        text += '<span class="cg-caret"></span>'
    return text


# --- page furniture -----------------------------------------------------------

def brand() -> str:
    return f'<div class="cg-brand"><span class="cg-wordmark">CourseGraph</span></div>'


def hero(n_courses: int, n_sources: int, n_outlines: int, edition: str) -> str:
    return f"""
<div class="cg-hero">
  <div class="cg-eyebrow">University of Windsor &middot; Computer Science</div>
  <h1>Course advice you can <em>verify</em>.</h1>
  <p class="cg-lede">Ask about prerequisites, degree requirements and course sequencing.
  Every answer comes from UWindsor's official course descriptions, program requirements and
  course outlines, and shows you exactly where.</p>
  <div class="cg-stats">
    <span><b>{n_courses}</b> courses</span>
    <span><b>{n_outlines}</b> course outlines</span>
    <span><b>{n_sources}</b> official sources</span>
    <span>{esc(edition)}</span>
  </div>
</div>
<div class="cg-section-label">Try asking</div>"""


def question(text: str, first: bool) -> str:
    # Keep a course code on one line instead of letting it break at its hyphen.
    heading = COURSE_CODE.sub(lambda m: f'<span class="cg-nowrap">{m.group(0)}</span>', esc(text))
    return f'<div class="cg-question{" cg-first" if first else ""}"><h2>{heading}</h2></div>'


def label(kind: str, n_sources: int = 0, model: str = "") -> str:
    by = f" · {esc(model)}" if model else ""
    if kind == "rag":
        detail = f"{n_sources} source{'s' if n_sources != 1 else ''} read{by}"
        return f'<div class="cg-label cg-label-rag"><i></i>From official sources<span>{detail}</span></div>'
    return f'<div class="cg-label cg-label-baseline"><i></i>Model only<span>No sources{by}</span></div>'


def thinking(message: str) -> str:
    return f'<div class="cg-thinking"><span class="cg-dots"><i></i><i></i><i></i></span>{esc(message)}</div>'


def error(message: str) -> str:
    return f'<div class="cg-note cg-note-warn"><span>{esc(message)}</span></div>'


# --- answer footer: code check and sources ------------------------------------

def _code_check(text: str, catalog: dict[str, str]) -> str:
    known, unknown = check_codes(text, catalog)
    if unknown:
        listed = ", ".join(unknown)
        noun = "code does" if len(unknown) == 1 else "codes do"
        return (
            f'<div class="cg-note cg-note-warn"><span><b>{len(unknown)} course {noun} not exist:</b> '
            f"{esc(listed)}</span></div>"
        )
    if known:
        if len(known) == 1:
            return '<div class="cg-note cg-note-ok"><span>The course code mentioned is a real course</span></div>'
        return (
            f'<div class="cg-note cg-note-ok"><span>All {len(known)} course codes mentioned are real courses'
            "</span></div>"
        )
    return ""


def _passage(doc: Document, catalog: dict[str, str]) -> str:
    """The body of a source card: the source text with light structure restored."""
    lines = doc.page_content.split("\n")
    crumb = ""
    if doc.metadata["type"] == "course":
        lines = lines[1:]                       # the first line repeats the card title
    else:
        parts = [tidy_title(part) for part in lines[0].split(" > ")]
        crumb = f'<div class="cg-crumb">{esc(" / ".join(parts))}</div>'
        lines = lines[1:]
    out = []
    for line in (line for line in lines if line.strip()):
        is_heading = len(line) < 60 and line[-1] not in ".;:)," and not line.startswith("(")
        body = WRITTEN_CODE.sub(lambda m: _code_span(m, catalog), esc(line))
        out.append(f'<p class="cg-sub">{body}</p>' if is_heading else f"<p>{body}</p>")
    return crumb + "".join(out)


def _source(n: int, doc: Document, cited: bool, catalog: dict[str, str]) -> str:
    kind = KIND_LABEL.get(doc.metadata["type"], "Source")
    return f"""
<details class="cg-source{' cg-cited' if cited else ''}">
  <summary>
    <span class="cg-num">{n}</span>
    <span class="cg-source-text"><span class="cg-source-title">{esc(source_title(doc))}</span>
    <span class="cg-source-kind">{kind}</span></span>
    <span class="cg-page">p. {doc.metadata['page']}</span>
  </summary>
  <div class="cg-passage">{_passage(doc, catalog)}</div>
</details>"""


def _sources(text: str, sources: list[Document], catalog: dict[str, str]) -> str:
    if not sources:
        return ""
    cited = cited_numbers(text, len(sources))
    others = [n for n in range(1, len(sources) + 1) if n not in cited]
    rows = "".join(_source(n, sources[n - 1], True, catalog) for n in cited)
    extra = "".join(_source(n, sources[n - 1], False, catalog) for n in others)
    if cited and others:
        noun = "source" if len(others) == 1 else "sources"
        extra = (
            f'<details class="cg-more"><summary>{len(others)} more {noun} read, not used in the answer'
            f"</summary>{extra}</details>"
        )
    kinds = {doc.metadata["type"] for doc in sources}
    origins = []
    if kinds - {"outline"}:
        origins.append(next(d.metadata["source"] for d in sources if d.metadata["type"] != "outline"))
    if "outline" in kinds:
        origins.append("Course outlines")
    origin = esc(" · ".join(origins))
    return (
        f'<div class="cg-sources"><div class="cg-sources-head"><span>Sources</span><span>{origin}</span></div>'
        f'<div class="cg-source-list">{rows}{extra}</div></div>'
    )


def footer(kind: str, text: str, sources: list[Document], catalog: dict[str, str]) -> str:
    """Everything under an answer: the course-code check, then the sources or a caveat."""
    parts = [_code_check(text, catalog)]
    if kind == "rag":
        parts.append(_sources(text, sources, catalog))
    else:
        parts.append(
            '<div class="cg-caveat">Answered from the model\'s general knowledge, '
            "with no official sources to check it against.</div>"
        )
    return f'<div class="cg-footer">{"".join(parts)}</div>'
