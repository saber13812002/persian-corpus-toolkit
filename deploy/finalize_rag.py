#!/usr/bin/env python3
"""Fix collection status + retry query test."""
import json
import sqlite3
import subprocess
import urllib.request
import time

BASE = "http://127.0.0.1:8106"

def get_token():
    r = subprocess.run(
        ["docker", "exec", "khamenei-rag", "printenv", "DRAG_SERVICE_TOKEN"],
        capture_output=True, text=True
    )
    return r.stdout.strip()

TOKEN = get_token()

# Step 6: Fix collection status
db = "/home/saber/dedicated-rag/data/khamenei/drag.db"
conn = sqlite3.connect(db)
conn.execute("UPDATE collections SET status='ready' WHERE collection_id='c-86347897'")
conn.commit()
row = conn.execute("SELECT collection_id, name, status FROM collections").fetchall()
conn.close()
print("=== COLLECTION STATUS FIXED ===")
for r in row:
    print(f"  {r}")

# Step 7: Query test with longer timeout
print("\n=== QUERY TEST (timeout=120s) ===")
def api_post(path, body, timeout=120):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"
        },
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())

try:
    result = api_post("/v1/ask", {
        "question": "بیانات رهبر در سال 1404 درباره اقتصاد",
        "top_k": 3
    })
    print(json.dumps(result, indent=2, ensure_ascii=False))
except Exception as e:
    print(f"Query failed: {e}")
    # Try a simpler retrieval-only test
    print("\n=== RETRIEVAL TEST (no LLM) ===")
    try:
        # Use the search endpoint if available
        r2 = subprocess.run(
            ["docker", "exec", "khamenei-rag", "python", "-m", "drag.cli",
             "ask", "بیانات رهبر در سال 1404 درباره اقتصاد",
             "--collection-id", "c-86347897", "--top-k", "3"],
            capture_output=True, text=True, timeout=120
        )
        print("STDOUT:", r2.stdout[:2000])
        print("STDERR:", r2.stderr[:500])
    except Exception as e2:
        print(f"CLI ask also failed: {e2}")
