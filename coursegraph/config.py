"""Central configuration: paths, model names and tunables.

Everything that might change between machines or experiments lives here and can
be overridden through environment variables (see .env.example).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# --- data locations ---------------------------------------------------------
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"              # the downloaded calendar PDF (kept, so we never re-download)
PROCESSED_DIR = DATA_DIR / "processed"  # courses.json, chunks.jsonl
INDEX_DIR = DATA_DIR / "index"          # FAISS index
CACHE_DIR = DATA_DIR / "cache"          # cached LLM responses
OUTLINE_DIR = ROOT / "outlines"         # course outlines the team has (not public, so not downloaded)

# --- source ----------------------------------------------------------------
# The University of Windsor publishes its undergraduate calendar as one PDF on the
# Secretariat site: https://www.uwindsor.ca/secretariat/282/undergraduate-and-graduate-calendars
# When a new edition comes out, update these three values and rebuild.
CALENDAR_URL = (
    "https://www.uwindsor.ca/secretariat/sites/uwindsor.ca.secretariat/files/"
    "undergraduate_calendar_winter_2027.pdf"
)
CALENDAR_FILE = RAW_DIR / "undergraduate_calendar_winter_2027.pdf"
CALENDAR_TITLE = "Undergraduate Calendar, Winter 2027"     # the document's own name, shown where sources are credited
CALENDAR_EDITION = "Updated for Winter 2027"                # how the interface describes it to students
USER_AGENT = "Mozilla/5.0 (compatible; course-catalog-research/0.1)"

# --- scope ------------------------------------------------------------------
# The whole calendar is parsed, but only this slice is indexed.
SCOPE_SUBJECTS = ("COMP",)                       # every course with these subject codes
PROGRAM_DEPARTMENTS = ("COMPUTER SCIENCE",)      # program requirements and regulations
PROGRAM_KEYWORDS = ("computer science",)         # joint programs listed under other departments
GENERAL_DEPARTMENTS = (                          # university-wide rules a CS student is bound by
    "ACADEMIC REGULATIONS",
    "EXAMINATIONS, GRADING, AND GRADUATION",
    "FACULTY OF SCIENCE",
)

# --- models -----------------------------------------------------------------
# A name of the form "organisation/model" goes to NVIDIA's hosted API, any other name to
# the Anthropic API (see llm.py). The hosted API model, and the judge model the evaluation
# uses, are named in .env (see .env.example).
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
# NVIDIA's site shows the key as "Bearer nvapi-...": the word "Bearer" belongs to the request header, not the key.
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "").strip().removeprefix("Bearer ").strip()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
API_MODEL = os.getenv("COURSEGRAPH_API_MODEL", "")
JUDGE_MODEL = os.getenv("COURSEGRAPH_JUDGE_MODEL", "")
OPEN_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
CHAT_MODEL = os.getenv("COURSEGRAPH_CHAT_MODEL", "") or API_MODEL or OPEN_MODEL
# The models the app's Model menu offers, with their display names. One shows only when its key is set.
MODELS = {m: name for m, name in ((API_MODEL, "API model"), (OPEN_MODEL, "Nemotron 3.5 Lightning (open)")) if m}


def model_label(model: str) -> str:
    """How results files name a model: the hosted API model and the judge by role, others by name."""
    if API_MODEL and model.startswith(API_MODEL):
        return "api-model"
    if JUDGE_MODEL and model.startswith(JUDGE_MODEL):
        return "judge-model"
    return model
EMBED_MODEL = os.getenv("COURSEGRAPH_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

# --- retrieval / generation -------------------------------------------------
TOP_K = int(os.getenv("COURSEGRAPH_TOP_K", "6"))
# How much a title match adds to cosine similarity when ranking (see rag.retrieve).
# Chosen by hand on a few questions; tune it on the evaluation benchmark.
TITLE_WEIGHT = float(os.getenv("COURSEGRAPH_TITLE_WEIGHT", "0.3"))
# How much sharing the question's rarer words adds (see rag.keyword_overlap). Also hand-picked.
KEYWORD_WEIGHT = float(os.getenv("COURSEGRAPH_KEYWORD_WEIGHT", "0.3"))
TEMPERATURE = 0.0   # NVIDIA models only: deterministic answers make the comparison repeatable
MAX_TOKENS = 700    # NVIDIA models only
# The API model thinks before it answers and that thinking counts against the limit, so the
# limit is set high enough that an answer is never cut off. It is a ceiling, not a target.
API_MAX_TOKENS = 16000
# Reasoning effort for the API model. The passages already contain the answer, so "low" is
# enough here and brings the first word of a reply from about ten seconds to about two.
API_EFFORT = os.getenv("COURSEGRAPH_API_EFFORT", "low")
