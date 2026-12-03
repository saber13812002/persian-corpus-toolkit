#!/usr/bin/env python3
"""Find the rag-gateway port + its /api/corpora output, and compare to the portal's."""
import urllib.request, json, socket, sys

# 1) find gateway listening port by scanning common ports
def probe(host, port, path, timeout=4):
    try:
        req = urllib.request.Request(f"http://{host}:{port}{path}", headers={"Accept":"application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8","replace")
    except Exception as e:
        return None, str(e)[:80]

print("=== gateway /api/corpora port scan (127.0.0.1) ===")
for p in [8100,8080,8000,8300,8201,80,8034,8035,8120,8121,8090,8099,8200,8210]:
    st, body = probe("127.0.0.1", p, "/api/corpora", 3)
    if st == 200:
        print(f"port {p} -> 200, len {len(body)}")
        # check for khamenei-speeches
        if "khamenei-speeches" in body:
            print("   !! has khamenei-speeches")
        if "khamenei-books" in body:
            print("   !! has khamenei-books")

print()
print("=== rag-gateway /health to identify its port ===")
for p in [8100,8080,8000,8300,8201,80,8034,8035,8120,8121,8090,8099,8210]:
    st, body = probe("127.0.0.1", p, "/health", 3)
    if st == 200:
        try:
            d = json.loads(body)
            svc = d.get("service") or d.get("name") or ""
        except Exception:
            svc = body[:40]
        print(f"port {p} /health -> 200 : {svc}")
