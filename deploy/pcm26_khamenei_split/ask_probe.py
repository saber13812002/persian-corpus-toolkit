#!/usr/bin/env python3
"""Probe a drag /v1/ask response to see all keys and where the answer lives."""
import json, sys, urllib.request, time
port = sys.argv[1]
env_file = sys.argv[2]
question = sys.argv[3] if len(sys.argv) > 3 else "test"
tok = ""
with open(env_file) as f:
    for line in f:
        if line.startswith("DRAG_SERVICE_TOKEN="):
            tok = line.strip().split("=", 1)[1]
body = json.dumps({"question": question, "top_k": 5}).encode()
req = urllib.request.Request(
    f"http://127.0.0.1:{port}/v1/ask", data=body, method="POST",
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {tok}"})
t = time.time()
try:
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
        dt = time.time() - t
        print("STATUS:", r.status, "LATENCY: %.1fs" % dt)
        print("KEYS:", list(d.keys()))
        for k, v in d.items():
            s = str(v)
            print(f"  {k}: {s[:150]}{'...' if len(s)>150 else ''}")
        if "citations" in d:
            for c in d["citations"][:3]:
                print("  CIT:", {k: c.get(k) for k in ("source_file", "page_number", "snippet") if c.get(k)})
except Exception as e:
    print("ERROR:", type(e).__name__, e)
