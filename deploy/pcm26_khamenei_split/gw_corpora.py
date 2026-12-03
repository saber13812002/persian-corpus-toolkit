#!/usr/bin/env python3
"""Probe the rag-gateway (port 8210) for corpora/ask endpoints and inspect its route table."""
import urllib.request, json, sys

GW = "http://127.0.0.1:8210"

def get(path, timeout=15):
    try:
        req = urllib.request.Request(GW+path, headers={"Accept":"application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8","replace")
    except Exception as e:
        return None, str(e)[:120]

# try common corpora routes on the gateway
for path in ["/api/corpora","/corpora","/api/v1/corpora","/api/rags","/api/rag-registry","/v1/corpora","/api/corpus/list","/api/v1/qa/corpora"]:
    st, body = get(path)
    if st:
        print(f"{path} -> {st} len={len(body)}")
        if "khamenei" in body:
            print("   has khamenei:", [x for x in ["khamenei","khamenei-speeches","khamenei-books"] if x in body])
    else:
        print(f"{path} -> {body}")

print()
print("=== /api/corpora full (if 200) ===")
st, body = get("/api/corpora")
if st == 200:
    try:
        d = json.loads(body)
        items = d if isinstance(d, list) else d.get("corpora") or d.get("items") or []
        print("count:", len(items) if isinstance(items, list) else "n/a")
        for c in (items if isinstance(items, list) else []):
            s = json.dumps(c, ensure_ascii=False)
            if "khamenei" in s.lower():
                print("  ", c.get("id") or c.get("rag_id"), "|", (c.get("name_fa") or c.get("display_name") or "")[:40])
    except Exception as e:
        print("parse err", e, body[:300])
else:
    print("not 200:", st, body[:200])
