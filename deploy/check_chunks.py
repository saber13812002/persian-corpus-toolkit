#!/usr/bin/env python3
import sqlite3
conn = sqlite3.connect('/home/saber/dedicated-rag/data/khamenei/drag.db')
conn.row_factory = sqlite3.Row
total = conn.execute('SELECT COUNT(*) FROM chunks').fetchone()[0]
print('Total chunks:', total)
u = conn.execute(
    "SELECT COUNT(DISTINCT document_id || '|' || IFNULL(block_start,'') || '|' || IFNULL(block_end,'') || '|' || chunk_version) FROM chunks"
).fetchone()[0]
print('Unique (doc,start,end,ver) combos:', u)
print('Collisions lost:', total - u)
print()
rows = conn.execute(
    "SELECT chunk_id, document_id, block_start, block_end, char_len, substr(text,1,80) as txt FROM chunks WHERE document_id = 'd-9b0d353b' LIMIT 10"
).fetchall()
print('Sample from year 1404 (d-9b0d353b):')
for r in rows:
    print(' ', dict(r))
