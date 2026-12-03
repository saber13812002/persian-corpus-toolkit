#!/usr/bin/env python3
"""Probe the chat LLM host reachability + the original khamenei 8106 ask,
to PROVE the empty-answer (degraded) is a pre-existing infra issue, not the split."""
import socket, sys, time, urllib.request, urllib.error

# 1) TCP reachability of chat host
host, port = "172.22.188.80", 8000
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(8)
t0 = time.time()
try:
    s.connect((host, port))
    print(f"CHAT_HOST {host}:{port} -> OPEN (rc ok) in {time.time()-t0:.1f}s")
except Exception as e:
    print(f"CHAT_HOST {host}:{port} -> UNREACHABLE: {e}")
finally:
    s.close()

# 2) original khamenei 8106 ask
def tok_from_env(path):
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("DRAG_SERVICE_TOKEN="):
            return line.split("=", 1)[1].strip()
    return ""

tok = tok_from_env("/home/saber/dedicated-rag/env/khamenei.env")
req = urllib.request.Request(
    "http://127.0.0.1:8106/v1/ask",
    data=b'{"question":"\u062a\u0642\u0648\u0627 \u0648\u0627 \u0686\u06cc\u0633\u062a?","top_k":3}',
    headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
)
t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=90) as r:
        body = r.read().decode("utf-8", errors="replace")
        print(f"\nORIGINAL_8106 STATUS {r.status} latency {time.time()-t0:.1f}s")
        import json
        d = json.loads(body)
        print("  degraded:", d.get("degraded"))
        print("  error:", d.get("error"))
        print("  answer:", (d.get("answer") or "")[:120])
        print("  n_citations:", len(d.get("citations") or []))
except Exception as e:
    print(f"\nORIGINAL_8106 EXC after {time.time()-t0:.1f}s: {e}")
