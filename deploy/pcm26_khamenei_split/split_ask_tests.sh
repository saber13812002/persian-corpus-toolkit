#!/bin/bash
# PCM-26 part 3: real ask tests after shims+registry are up.
set -uo pipefail
D=/home/saber/dedicated-rag
echo "=== A. portal /api/corpora (verify both entries) ==="
curl -sk https://rag.ai.ismc.ir/api/corpora | python3 -c '
import json,sys
d=json.load(sys.stdin)
for e in d:
    if "khamenei" in e.get("id",""):
        print("CORPUS:",e.get("id"),"| name_fa:",e.get("name_fa"),"| model:",e.get("model"))
' 2>&1

SPDRAG=$(grep '^DRAG_SERVICE_TOKEN=' "$D/env/khamenei-speeches.env" | cut -d= -f2-)
BKDRAG=$(grep '^DRAG_SERVICE_TOKEN=' "$D/env/khamenei-books.env" | cut -d= -f2-)

echo ""
echo "=== B. direct drag /v1/ask (speeches :8116) ==="
python3 - "$SPDRAG" <<'PYEOF'
import json,sys,urllib.request,time
tok=sys.argv[1]
q="در بیان سال 1359 امام درباره انقلاب چه گفته‌اند؟"
body=json.dumps({"question":q,"top_k":5}).encode()
req=urllib.request.Request("http://127.0.0.1:8116/v1/ask",data=body,method="POST",
    headers={"Content-Type":"application/json","Authorization":f"Bearer {tok}"})
t=time.time()
try:
    with urllib.request.urlopen(req,timeout=180) as r:
        d=json.loads(r.read().decode())
        dt=time.time()-t
        print("STATUS:",r.status,"LATENCY: %.1fs"%dt)
        print("ANSWER:",(d.get("answer") or d.get("text") or "")[:500])
        for c in (d.get("citations") or [])[:3]:
            print("CIT:",c.get("source_file"),"| page:",c.get("page_number"))
except Exception as e:
    print("ERROR:",e)
PYEOF

echo ""
echo "=== C. direct drag /v1/ask (books :8117) ==="
python3 - "$BKDRAG" <<'PYEOF'
import json,sys,urllib.request,time
tok=sys.argv[1]
q="در کتاب امام درباره مدیریت و حکومت چه گفته‌اند؟"
body=json.dumps({"question":q,"top_k":5}).encode()
req=urllib.request.Request("http://127.0.0.1:8117/v1/ask",data=body,method="POST",
    headers={"Content-Type":"application/json","Authorization":f"Bearer {tok}"})
t=time.time()
try:
    with urllib.request.urlopen(req,timeout=180) as r:
        d=json.loads(r.read().decode())
        dt=time.time()-t
        print("STATUS:",r.status,"LATENCY: %.1fs"%dt)
        print("ANSWER:",(d.get("answer") or d.get("text") or "")[:500])
        for c in (d.get("citations") or [])[:3]:
            print("CIT:",c.get("source_file"),"| page:",c.get("page_number"))
except Exception as e:
    print("ERROR:",e)
PYEOF

echo ""
echo "=== D. cross-contamination check ==="
echo "--- speeches instance (should be 0 book_%) ---"
sqlite3 "file:$D/data/khamenei-speeches/drag.db?mode=ro" "SELECT COUNT(*) FROM chunks WHERE source_file LIKE 'book_%'; SELECT COUNT(*) FROM chunks WHERE source_file LIKE 'speeches_%';"
echo "--- books instance (should be 0 speeches_%) ---"
sqlite3 "file:$D/data/khamenei-books/drag.db?mode=ro" "SELECT COUNT(*) FROM chunks WHERE source_file LIKE 'speeches_%'; SELECT COUNT(*) FROM chunks WHERE source_file LIKE 'book_%';"
echo ""
echo "=== E. nginx bridge test ==="
for loc in ragkham-speeches ragkham-books; do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://172.30.0.133/$loc/health || true)
  echo "$loc/health -> $code"
done
echo "ASK-TESTS-DONE"
