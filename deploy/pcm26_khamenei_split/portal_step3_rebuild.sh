#!/usr/bin/env bash
# STEP 3 (portal host llm): verify real tuple, rebuild ragportal_api, restart, verify env.
set -uo pipefail
P=/home/saber/saberprojects/rag-portal
cd "$P"
echo "=== CRITICAL: the REAL RAG_SERVICE_TOKENS tuple (not the comment) ==="
# show the tuple region: from the 'RAG_SERVICE_TOKENS:' assignment to its closing brace
awk '/^RAG_SERVICE_TOKENS: Dict\[str, str\] = \{/{f=1} f{print NR": "$0} f&&/^\}/{exit}' server/app.py
echo
echo "=== count occurrences of each model in app.py ==="
for m in rag-khamenei-speeches rag-khamenei-books; do
  echo "$m -> $(grep -c "$m" server/app.py)"
done
echo
echo "=== BUILD ragportal_api (offline wheels; may take a minute) ==="
docker compose build ragportal_api 2>&1 | tail -25
echo "build rc=${PIPESTATUS[0]}"
echo
echo "=== restart ragportal_api (recreate with new env) ==="
docker compose up -d ragportal_api 2>&1 | tail -10
echo "up rc=${PIPESTATUS[0]}"
echo
echo "=== wait for healthy ==="
for i in $(seq 1 30); do
  ST=$(docker inspect ragportal_api --format '{{.State.Health.Status}}' 2>/dev/null || echo starting)
  echo "  try $i: health=$ST"
  [ "$ST" = "healthy" ] && break
  [ "$ST" = "unhealthy" ] && { echo "UNHEALTHY"; break; }
  sleep 5
done
echo
echo "=== verify NEW env in running container ==="
docker inspect ragportal_api --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null \
  | grep -E 'RAGTOK_KHAMENEI_SPEECHES|RAGTOK_KHAMENEI_BOOKS|RAG_BASE_URLS' \
  | sed -E 's/(RAGTOK_KHAMENEI_(SPEECHES|BOOKS)=)(.{12}).*/\1\2…(masked)/'
echo
echo "=== api process started? (log tail) ==="
docker logs --tail 15 ragportal_api 2>&1
