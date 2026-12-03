#!/usr/bin/env python3
"""Export 2,294 Khamenei speeches from PCT SQLite DB into drag-compatible
blocks.jsonl files (grouped by Jalali year) + an ingest manifest.

Run ON THE SERVER (s52):
    python3 deploy/export_khamenei_speeches.py

Reads:  /home/saber/saberprojects/persian-corpus-toolkit/backend/thesaurus.db
Writes: /home/saber/dedicated-rag/data/khamenei/speeches/{year}.jsonl
        /home/saber/dedicated-rag/data/khamenei/speeches_manifest.json

CRITICAL: block_id must be globally unique within a year file because the
chunker uses (source_id, document_id, block_start, block_end, version) as the
chunk_id hash. If two speeches in the same year share block_id b00002, the
second overwrites the first (ON CONFLICT DO NOTHING). So we use a running
counter across all speeches in a year.
"""
import hashlib
import json
import re
import sqlite3
from pathlib import Path

PCT_DB = "/home/saber/saberprojects/persian-corpus-toolkit/backend/thesaurus.db"
OUT_DIR = Path("/home/saber/dedicated-rag/data/khamenei/speeches")
MANIFEST_PATH = Path("/home/saber/dedicated-rag/data/khamenei/speeches_manifest.json")

COLLECTION_ID = "c-86347897"
SOURCE_ID = "khamenei"
WORK_ID = "w-316721be"


def split_paragraphs(text: str) -> list[str]:
    """Split speech text into paragraphs on blank lines. If there are no blank
    lines, split on sentence boundaries and group into ~400-900 char paragraphs."""
    parts = re.split(r"\n\s*\n", text.strip())
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) > 1:
        return parts

    text = text.strip()
    if len(text) < 500:
        return [text]

    sentences = re.split(r"(?<=[.\u060c!؟])\s+", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    paragraphs = []
    current = ""
    for s in sentences:
        if current and len(current) + len(s) + 1 > 800:
            paragraphs.append(current)
            current = s
        else:
            current = (current + " " + s) if current else s
    if current:
        paragraphs.append(current)
    return paragraphs


def make_blocks(speech: dict, block_counter_start: int) -> tuple[list[dict], int]:
    """Convert one speech row into Word-Factory block dicts.

    Returns (blocks, next_counter). block_counter_start is the next available
    block index (globally unique within the year file).
    """
    title = (speech.get("title") or "").strip()
    content = (speech.get("content") or "").strip()
    date = (speech.get("speech_date") or "").strip()
    year = (speech.get("speech_year") or "").strip()
    url = (speech.get("url") or "").strip()

    blocks = []
    idx = block_counter_start

    # Block: heading (title)
    heading_text = f"{title} ({date}\u200c \u200e{year})" if date and year else title
    blocks.append({
        "block_id": f"b{idx:06d}:heading",
        "block_index": idx,
        "type": "heading",
        "raw_text": heading_text,
        "normalized_text": heading_text,
        "style": "Heading 1",
        "page": None,
        "source_ref": url or None,
        "norm_version": "n-1",
    })
    idx += 1

    # Block: metadata line
    meta_line = f"\u0628\u06cc\u0627\u0646\u0627\u062a {date} | \u0633\u0627\u0644 {year} | \u0645\u0646\u0628\u0639: {url}".strip(" |")
    blocks.append({
        "block_id": f"b{idx:06d}:paragraph",
        "block_index": idx,
        "type": "paragraph",
        "raw_text": meta_line,
        "normalized_text": meta_line,
        "style": "Normal",
        "page": None,
        "source_ref": url or None,
        "norm_version": "n-1",
    })
    idx += 1

    # Blocks: content paragraphs
    paragraphs = split_paragraphs(content)
    for para in paragraphs:
        blocks.append({
            "block_id": f"b{idx:06d}:paragraph",
            "block_index": idx,
            "type": "paragraph",
            "raw_text": para,
            "normalized_text": para,
            "style": "Normal",
            "page": None,
            "source_ref": url or None,
            "norm_version": "n-1",
        })
        idx += 1

    return blocks, idx


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(f"file:{PCT_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT speech_id, title, speech_date, content, content_hash, "
        "char_count, url, speech_year FROM khamenei_speeches "
        "ORDER BY speech_year, speech_date, speech_id"
    ).fetchall()
    conn.close()

    total = len(rows)
    print(f"Read {total} speeches from PCT DB")

    # Group by year
    by_year: dict[str, list[dict]] = {}
    for r in rows:
        year = r["speech_year"] or "unknown"
        by_year.setdefault(year, []).append(dict(r))

    print(f"Grouped into {len(by_year)} years")

    manifest_docs = []
    total_blocks = 0

    for year in sorted(by_year.keys()):
        speeches = by_year[year]
        fname = f"speeches_{year}.jsonl"
        fpath = OUT_DIR / fname
        doc_hash = hashlib.sha256(f"speeches_{year}".encode()).hexdigest()
        doc_id = f"d-{doc_hash[:8]}"

        block_count = 0
        counter = 0  # global block counter within this year file
        with open(fpath, "w", encoding="utf-8") as fh:
            for s in speeches:
                blocks, counter = make_blocks(s, counter)
                for b in blocks:
                    fh.write(json.dumps(b, ensure_ascii=False) + "\n")
                block_count += len(blocks)

        total_blocks += block_count
        manifest_docs.append({
            "document_id": doc_id,
            "source_file": fname,
            "source_hash": doc_hash,
            "blocks_path": f"/data/speeches/{fname}",
        })
        print(f"  {year}: {len(speeches)} speeches -> {fname} ({block_count} blocks)")

    # Write manifest
    manifest = {
        "collection": {
            "collection_id": COLLECTION_ID,
            "name": "\u0628\u06cc\u0627\u0646\u0627\u062a \u0648 \u06a9\u062a\u0628 \u0627\u0645\u0627\u0645 \u062e\u0627\u0645\u0646\u0647\u200c\u0627\u06cc",
            "source_id": SOURCE_ID,
            "work_id": WORK_ID,
        },
        "documents": manifest_docs,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nTotal: {total} speeches, {total_blocks} blocks, {len(manifest_docs)} year-files")
    print(f"Manifest: {MANIFEST_PATH}")
    print(f"Blocks dir: {OUT_DIR}")


if __name__ == "__main__":
    main()
