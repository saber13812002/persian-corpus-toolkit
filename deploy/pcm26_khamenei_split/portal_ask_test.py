#!/usr/bin/env python3
# Portal ask test: hit the REAL portal /api/qa/stream for each khamenei corpus
# (no portal auth needed on the backend side; exercises portal->nginx->shim->drag).
import json, sys, urllib.request, ssl

HOST = "https://rag.ai.ismc.ir"
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

QUERIES = {
    "rag-khamenei-books": "در کتاب امام دربارهٔ مدیریت و حکومت چه گفته‌اند؟",
    "rag-khamenei-speeches": "در بیان سال 1359 امام دربارهٔ انقلاب چه گفته‌اند؟",
}

def sse_read(resp):
    events = []
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if not line or line.startswith(":"):
            continue
        if line.startswith("event:"):
            events.append(("event", line[6:].strip()))
        elif line.startswith("data:"):
            events.append(("data", line[5:].strip()))
    return events

for model, q in QUERIES.items():
    print("=" * 70)
    print("MODEL:", model)
    print("Q:", q)
    body = json.dumps({"model": model, "question": q, "stream": True}).encode()
    req = urllib.request.Request(HOST + "/api/qa/stream", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
            print("HTTP", r.status, r.headers.get("Content-Type"))
            evs = sse_read(r)
            steps, done, errors, texts = [], None, [], []
            i = 0
            while i < len(evs):
                kind, val = evs[i]
                if kind == "event":
                    name = val
                    data = evs[i+1][1] if i+1 < len(evs) and evs[i+1][0] == "data" else ""
                    i += 2
                else:
                    name = "message"; data = val; i += 1
                try:
                    d = json.loads(data) if data else {}
                except Exception:
                    d = {"_raw": data}
                if name == "step" or (isinstance(d, dict) and "step" in d and "text" not in d and "answer" not in d):
                    steps.append(d.get("text") or d.get("message") or d.get("step") or str(d)[:80])
                elif name == "done":
                    done = d
                elif name == "error":
                    errors.append(str(d)[:300])
                else:
                    t = d.get("text") or d.get("answer") or d.get("delta") or ""
                    if t:
                        texts.append(t)
            print("STEPS:", " | ".join(steps)[:600] if steps else "(none)")
            print("DONE:", json.dumps(done, ensure_ascii=False)[:400] if done else "(none)")
            full = "".join(texts)
            print("ANSWER[:600]:", full[:600] if full else "(empty)")
            if done:
                cits = (done.get("citations") or done.get("sources") or [])
                print("CITATIONS:", len(cits))
                for c in cits[:4]:
                    print("  CIT:", (c.get("source_file") or c.get("file") or c.get("title")),
                          "| page:", c.get("page_number") or c.get("page"))
            if errors:
                print("ERRORS:", errors)
    except Exception as e:
        print("EXCEPTION:", repr(e))
print("=" * 70)
print("PORTAL-ASK-TEST-DONE")
