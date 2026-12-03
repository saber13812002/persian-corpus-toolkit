#!/usr/bin/env python3
# REAL portal ask tests (end-to-end through the public URL).
#  1) /api/compare (synchronous side-by-side) -> direct answer + citations per corpus
#  2) /api/ask + /api/sessions/{sid} (the actual UI flow) -> streamed answer
import json, ssl, time, urllib.request

HOST = "https://rag.ai.ismc.ir"
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE

def post(path, obj):
    req = urllib.request.Request(HOST + path, data=json.dumps(obj).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240, context=ctx) as r:
        return r.status, json.loads(r.read().decode())

def get(path):
    req = urllib.request.Request(HOST + path)
    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
        return r.status, json.loads(r.read().decode())

print("=" * 78)
print("TEST 1: /api/compare (synchronous side-by-side)")
print("=" * 78)
try:
    st, d = post("/api/compare", {"question": "در آثار امام دربارهٔ مدیریت و حکومت چه گفته‌اند؟",
                                  "datasets": ["khamenei-books", "khamenei-speeches"]})
    print("HTTP", st)
    for res in d.get("results", []):
        print("-" * 60)
        print("dataset:", res.get("dataset"), "| model:", res.get("model"),
              "| ok:", res.get("ok"), "| ms:", res.get("ms"))
        print("TEXT[:500]:", (res.get("text") or "")[:500])
        cits = res.get("citations") or []
        print("CITATIONS:", len(cits))
        for c in cits[:4]:
            print("   CIT:", (c.get("source_file") or c.get("file") or c.get("title") or c.get("path")),
                  "| page:", c.get("page_number") or c.get("page"))
        if res.get("error"):
            print("ERROR:", res.get("error"))
except Exception as e:
    print("EXCEPTION:", repr(e))

print()
print("=" * 78)
print("TEST 2: /api/ask + /api/sessions/{sid} (real UI flow)")
print("=" * 78)
for corpus, q in (("khamenei-books", "در کتاب امام دربارهٔ مدیریت چه گفته‌اند؟"),
                  ("khamenei-speeches", "در بیان سال 1359 دربارهٔ انقلاب چه گفته‌اند؟")):
    print("-" * 70)
    print("CORPUS:", corpus)
    try:
        st, d = post("/api/ask", {"question": q, "corpora": [corpus]})
        sid = d.get("session_id")
        print("ask HTTP", st, "phase:", d.get("phase"), "sid:", sid)
        deadline = time.time() + 180
        final = None
        while time.time() < deadline:
            time.sleep(4)
            s2, sess = get(f"/api/sessions/{sid}")
            status = sess.get("status")
            print("  poll status:", status)
            if status in ("done", "completed", "complete", "error", "failed"):
                final = sess; break
        if final is None:
            print("  (timeout waiting for completion)")
        else:
            # answer may be under 'answers' list or 'answer'
            ans = final.get("answers") or final.get("answer") or []
            if isinstance(ans, dict):
                ans = [ans]
            for a in ans[:3]:
                txt = a.get("text") or a.get("answer") or ""
                print("  ANSWER[:500]:", txt[:500])
                cits = a.get("citations") or []
                print("  CITATIONS:", len(cits))
                for c in cits[:4]:
                    print("    CIT:", (c.get("source_file") or c.get("file") or c.get("title") or c.get("path")),
                          "| page:", c.get("page_number") or c.get("page"))
            print("  final status:", final.get("status"))
    except Exception as e:
        print("EXCEPTION:", repr(e))

print("=" * 78)
print("PORTAL-ASK-TEST2-DONE")
