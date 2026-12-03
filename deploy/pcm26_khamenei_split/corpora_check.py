#!/usr/bin/env python3
"""Verify the RAG portal /api/corpora lists BOTH khamenei-speeches and khamenei-books."""
import json, urllib.request, sys
url = sys.argv[1] if len(sys.argv) > 1 else "http://172.20.1.53:8034/api/corpora"
req = urllib.request.Request(url, headers={"Accept": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=25) as r:
        body = r.read().decode("utf-8", errors="replace")
        print("STATUS", r.status, "len", len(body))
        d = json.loads(body)
except Exception as e:
    print("EXC", e); sys.exit(1)

items = d if isinstance(d, list) else (d.get("corpora") or d.get("items") or d.get("data") or [])
if not isinstance(items, list):
    print("RAW:", body[:600]); sys.exit(0)
print("TOTAL corpora:", len(items))
print("--- khamenei* entries ---")
for c in items:
    s = json.dumps(c, ensure_ascii=False)
    if "khamenei" in s.lower():
        rid = c.get("rag_id") or c.get("id") or c.get("name")
        dn = c.get("display_name") or c.get("name") or ""
        en = c.get("enabled", "?")
        print(f"  {rid} | {dn[:55]} | enabled={en}")
found = set()
for c in items:
    s = json.dumps(c, ensure_ascii=False).lower()
    if "khamenei-speeches" in s: found.add("speeches")
    if "khamenei-books" in s: found.add("books")
print("RESULT:", "BOTH PRESENT" if {"speeches","books"} <= found else f"MISSING {set(['speeches','books'])-found}")
