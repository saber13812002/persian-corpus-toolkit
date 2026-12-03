#!/usr/bin/env python3
"""Verify the khamenei RAG collection after speeches ingest."""
import json
import subprocess
import urllib.request

BASE = "http://127.0.0.1:8106"

def get_token():
    r = subprocess.run(
        ["docker", "exec", "khamenei-rag", "printenv", "DRAG_SERVICE_TOKEN"],
        capture_output=True, text=True
    )
    return r.stdout.strip()

TOKEN = get_token()
print(f"Token: {TOKEN[:8]}...")

def api_get(path):
    req = urllib.request.Request(
        BASE + path,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode())

def api_post(path, body):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"
        },
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())

print("\n=== STATS ===")
print(json.dumps(api_get("/v1/stats"), indent=2, ensure_ascii=False))

print("\n=== COLLECTIONS ===")
print(json.dumps(api_get("/v1/collections"), indent=2, ensure_ascii=False))

print("\n=== INDEX VERSIONS ===")
print(json.dumps(api_get("/v1/index-versions"), indent=2, ensure_ascii=False))

print("\n=== QUERY TEST ===")
try:
    result = api_post("/v1/ask", {
        "question": "بیانات رهبر در سال 1404 درباره اقتصاد",
        "top_k": 3
    })
    print(json.dumps(result, indent=2, ensure_ascii=False))
except Exception as e:
    print(f"Query failed: {e}")
