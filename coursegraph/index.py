"""Embed chunks with a sentence-transformer and store them in a FAISS index.

The embedding and FAISS imports are done inside the functions that need them, so
reading chunks.jsonl (and `build --no-index`) does not load PyTorch.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

from langchain_core.documents import Document

from coursegraph import config

CHUNKS_FILE = config.PROCESSED_DIR / "chunks.jsonl"


def _model_downloaded() -> bool:
    hub = os.getenv("HF_HUB_CACHE") or os.path.join(
        os.getenv("HF_HOME", os.path.join(os.path.expanduser("~"), ".cache", "huggingface")), "hub")
    return os.path.isdir(os.path.join(hub, "models--" + config.EMBED_MODEL.replace("/", "--"), "snapshots"))


@lru_cache(maxsize=1)
def embeddings():
    # Once the model is downloaded, skip Hugging Face's online update check: it adds ~10 s to
    # every start, more on slow Wi-Fi. Must be set before huggingface_hub is imported.
    if _model_downloaded():
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from langchain_huggingface import HuggingFaceEmbeddings

    # Normalised vectors make FAISS's L2 ranking equivalent to cosine similarity.
    return HuggingFaceEmbeddings(
        model_name=config.EMBED_MODEL,
        encode_kwargs={"normalize_embeddings": True},
    )


def save_chunks(chunks: list[Document]) -> None:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    with CHUNKS_FILE.open("w", encoding="utf-8") as f:
        for doc in chunks:
            f.write(json.dumps({"text": doc.page_content, "metadata": doc.metadata}, ensure_ascii=False) + "\n")


def load_chunks() -> list[Document]:
    with CHUNKS_FILE.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [Document(page_content=r["text"], metadata=r["metadata"]) for r in rows]


def build_index(chunks: list[Document]):
    from langchain_community.vectorstores import FAISS

    store = FAISS.from_documents(chunks, embeddings())
    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    store.save_local(str(config.INDEX_DIR))
    return store


def load_index():
    from langchain_community.vectorstores import FAISS

    if not (config.INDEX_DIR / "index.faiss").exists():
        raise FileNotFoundError("No index found. Build it first with: python -m coursegraph.build")
    # The docstore is a pickle, which is safe to load here because we wrote it ourselves.
    return FAISS.load_local(str(config.INDEX_DIR), embeddings(), allow_dangerous_deserialization=True)
