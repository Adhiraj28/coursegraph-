"""Run the whole ingestion pipeline: calendar PDF and course outlines -> structured data -> FAISS index.

    python -m coursegraph.build              # build everything
    python -m coursegraph.build --no-index   # parse and chunk only, skip the embedding step
"""
from __future__ import annotations

import argparse
import json
from collections import Counter

from coursegraph import config, index
from coursegraph.chunking import build_chunks
from coursegraph.ingest.courses import CODE, parse_courses
from coursegraph.ingest.download import download_calendar
from coursegraph.ingest.outlines import read_outlines
from coursegraph.ingest.pdf_text import join_lines, read_lines
from coursegraph.ingest.sections import parse_sections


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-index", action="store_true", help="stop after writing chunks.jsonl")
    args = parser.parse_args()

    pdf = download_calendar()
    print(f"reading {pdf.name}")
    lines = read_lines(pdf)

    courses = parse_courses(lines)
    sections = parse_sections(lines)
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (config.PROCESSED_DIR / "courses.json").write_text(
        json.dumps([c.to_dict() for c in courses], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"parsed {len(courses)} courses in {len({c.subject for c in courses})} subjects -> courses.json")

    # Every code the calendar mentions anywhere, so the interface can tell an invented
    # course from a real one that simply has no description (a graduate course, say).
    named = sorted(set(CODE.findall(join_lines([line.text for line in lines]))))
    (config.PROCESSED_DIR / "named_codes.json").write_text(json.dumps(named), encoding="utf-8")

    in_scope = [c for c in courses if c.subject in config.SCOPE_SUBJECTS]
    ambiguous = [c for c in in_scope if c.prerequisites_ambiguous]
    print(f"  {len(in_scope)} {'/'.join(config.SCOPE_SUBJECTS)} courses, "
          f"{sum(bool(c.prerequisites) for c in in_scope)} with prerequisites")
    if ambiguous:
        print(f"  {len(ambiguous)} prerequisite statements mix 'and'/'or' and need a manual read:")
        for c in ambiguous:
            print(f"    {c.code}: {c.prerequisites}")

    outlines = read_outlines(config.OUTLINE_DIR) if config.OUTLINE_DIR.exists() else []
    print(f"read {len(outlines)} course outlines from {config.OUTLINE_DIR.name}/")
    for outline in outlines:
        print(f"    {outline.name}: {', '.join(s.label.split(' (')[0] for s in outline.sections)}")

    chunks = build_chunks(courses, sections, outlines)
    index.save_chunks(chunks)
    kinds = Counter(d.metadata["type"] for d in chunks)
    print(f"wrote {len(chunks)} chunks -> chunks.jsonl  ({dict(kinds)})")

    if args.no_index:
        return
    print(f"embedding with {config.EMBED_MODEL} (the first run downloads the model)")
    index.build_index(chunks)
    print(f"FAISS index saved to {config.INDEX_DIR}")


if __name__ == "__main__":
    main()
