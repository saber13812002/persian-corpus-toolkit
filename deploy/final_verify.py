#!/usr/bin/env python3
"""Final comprehensive verification after speeches ingest."""
import json
import sqlite3
import subprocess

DB = "/home/saber/dedicated-rag/data/khamenei/drag.db"
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

print("=== FINAL STATE ===")
print()

# Collection
coll = conn.execute("SELECT * FROM collections").fetchone()
print(f"Collection: {coll['collection_id']}")
print(f"  Name: {coll['name']}")
print(f"  Status: {coll['status']}")
print(f"  Source: {coll['source_id']}")
print(f"  Work: {coll['work_id']}")
print(f"  Embed model: {coll['embed_model']}")
print(f"  Embed dim: {coll['embed_dim']}")
print()

# Documents
docs_total = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
docs_books = conn.execute("SELECT COUNT(*) FROM documents WHERE source_file LIKE 'book_%'").fetchone()[0]
docs_speeches = conn.execute("SELECT COUNT(*) FROM documents WHERE source_file LIKE 'speeches_%'").fetchone()[0]
print(f"Documents: {docs_total} total")
print(f"  Books (DOCX): {docs_books}")
print(f"  Speeches (JSONL by year): {docs_speeches}")
print()

# Chunks
chunks_total = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
chunks_books = conn.execute("SELECT COUNT(*) FROM chunks WHERE source_file LIKE 'book_%'").fetchone()[0]
chunks_speeches = conn.execute("SELECT COUNT(*) FROM chunks WHERE source_file LIKE 'speeches_%'").fetchone()[0]
chunks_indexed = conn.execute("SELECT COUNT(*) FROM chunks WHERE indexed=1").fetchone()[0]
chunks_pending = conn.execute("SELECT COUNT(*) FROM chunks WHERE indexed=0").fetchone()[0]
print(f"Chunks: {chunks_total} total")
print(f"  Books: {chunks_books}")
print(f"  Speeches: {chunks_speeches}")
print(f"  Indexed: {chunks_indexed}")
print(f"  Pending: {chunks_pending}")
print()

# Embeddings
emb_total = conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
print(f"Embeddings: {emb_total}")
print()

# Index versions
print("Index versions:")
for v in conn.execute("SELECT * FROM index_versions ORDER BY created_at DESC").fetchall():
    print(f"  {v['version_id']}: {v['status']} - {v['chunk_count']} chunks, {v['embed_count']} embeddings, model={v['embed_model']}")
print()

# Speech coverage
years = conn.execute("SELECT DISTINCT source_file FROM chunks WHERE source_file LIKE 'speeches_%' ORDER BY source_file").fetchall()
print(f"Speech year files indexed: {len(years)}")
print(f"  First: {years[0]['source_file']}")
print(f"  Last: {years[-1]['source_file']}")
print()

# Sample: verify a specific speech chunk
sample = conn.execute("""
    SELECT c.chunk_id, c.heading, c.document_id, c.source_file, c.char_len, substr(c.text, 1, 120) as snippet
    FROM chunks c
    WHERE c.source_file = 'speeches_1404.jsonl'
    LIMIT 3
""").fetchall()
print("Sample speech chunks (year 1404):")
for s in sample:
    print(f"  {s['chunk_id']} | {s['source_file']} | {s['char_len']} chars | {s['heading'][:60]}")
    print(f"    snippet: {s['snippet']}")

conn.close()
