#!/usr/bin/env bash
# STEP 3b (portal host llm): FIX the real RAG_SERVICE_TOKENS tuple (idempotent, targeted),
# confirm container up, rebuild + restart, verify env + /api/corpora.
set -uo pipefail
P=/home/saber/saberprojects/rag-portal
cd "$P"
TS=$(date +%Y%m%d-%H%M%S)
echo "=== container status (no healthcheck defined; use State) ==="
docker inspect ragportal_api --format 'running={{.State.Running}} status={{.State.Status}} started={{.State.StartedAt}} restarts={{.RestartCount}}'
echo
echo "=== backup app.py again before tuple fix ==="
cp -v server/app.py "server/app.py.bak-tuple-$TS"
echo
echo "=== PATCH: real RAG_SERVICE_TOKENS tuple (targeted, idempotent) ==="
python3 - <<'PY'
p = "/home/saber/saberprojects/rag-portal/server/app.py"
s = open(p, encoding="utf-8").read()
anchor = '"rag-tasnim", "rag-khamenei", "rag-mizan", "rag-manla", "rag-alghadir",'
add    = '"rag-tasnim", "rag-khamenei", "rag-khamenei-speeches", "rag-khamenei-books", "rag-mizan", "rag-manla", "rag-alghadir",'
# Ensure we target the tuple line specifically: it is the line that starts (after spaces) with the anchor.
import re
lines = s.splitlines(keepends=True)
patched = False
for i, l in enumerate(lines):
    stripped = l.strip()
    if stripped == '"rag-tasnim", "rag-khamenei", "rag-mizan", "rag-manla", "rag-alghadir",':
        indent = l[:len(l) - len(l.lstrip())]
        lines[i] = indent + add + "\n"
        patched = True
        print(f"patched tuple at line {i+1}")
        break
if not patched:
    # maybe already patched
    if '"rag-khamenei-speeches", "rag-khamenei-books"' in s:
        print("tuple already contains both models")
    else:
        raise SystemExit("ERROR: tuple anchor line not found")
open(p, "w", encoding="utf-8").write("".join(lines))
print("app.py written")
PY
echo "--- verify tuple now ---"
awk '/^RAG_SERVICE_TOKENS: Dict\[str, str\] = \{/{f=1} f{print NR": "$0} f&&/^\}/{exit}' server/app.py
echo
echo "=== python syntax check ==="
python3 -c "import ast; ast.parse(open('server/app.py',encoding='utf-8').read()); print('AST OK')"
echo
echo "=== rebuild + restart ==="
docker compose build ragportal_api 2>&1 | tail -6
echo "build rc=${PIPESTATUS[0]}"
docker compose up -d ragportal_api 2>&1 | tail -6
echo "up rc=${PIPESTATUS[0]}"
echo
echo "=== wait for up (State.Running) ==="
for i in $(seq 1 24); do
  RUN=$(docker inspect ragportal_api --format '{{.State.Running}}' 2>/dev/null)
  UP=$(docker inspect ragportal_api --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}nocheck-{{.State.Status}}{{end}}' 2>/dev/null)
  echo "  try $i: running=$RUN state=$UP"
  [ "$RUN" = "true" ] && break
  sleep 5
done
echo
echo "=== verify RAG_SERVICE_TOKENS populated at runtime (python exec in container) ==="
docker exec ragportal_api python3 - <<'PY'
import importlib, sys
sys.path.insert(0, "/app")
try:
    import server.app as a
    for m in ("rag-khamenei", "rag-khamenei-speeches", "rag-khamenei-books"):
        t = a.RAG_SERVICE_TOKENS.get(m, "")
        u = a.RAG_BASE_URLS.get(m, "")
        print(f"{m}: token={'SET(len=%d)'%len(t) if t else 'EMPTY'} url={u}")
except Exception as e:
    print("IMPORT_ERR", repr(e))
PY
echo
echo "=== /api/corpora count (baseline; corpus rows inserted in next step) ==="
curl -s -m 15 http://127.0.0.1:8033/api/corpora 2>/dev/null | python3 -c 'import sys,json;d=json.load(sys.stdin);items=d if isinstance(d,list) else d.get("corpora",d.get("items",[]));print("count",len(items));[print(" -",c.get("id")) for c in items if str(c.get("id","")).startswith("khamenei")]' 2>/dev/null || echo "(corpora fetch failed)"
