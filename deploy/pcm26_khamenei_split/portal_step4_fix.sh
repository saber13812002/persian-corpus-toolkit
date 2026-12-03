#!/usr/bin/env bash
# STEP 4 fix (portal host llm):
#  A) apply the two rotated shim tokens (base64) to .env
#  B) re-create ragportal_api so the env is baked in
#  C) INSERT the 2 corpus rows (stdin -> docker exec psql) + verify count==19
set -uo pipefail
P=/home/saber/saberprojects/rag-portal
cd "$P"
TS=$(date +%Y%m%d-%H%M%S)

# ---- rotated shim tokens (base64, from s52 live containers) ----
SPEECHES_B64="N2FhOTEyZDUxNmUxN2MzNDAwNDRkMjdlMTU2OTc0MzcxZDg4ZTFiMDQ2MDY0YzFj"
BOOKS_B64="MTZhMDNkMGNmOWQ3Yzk3YzNmNjI5MmFhYjhiM2Y3ZDc4ZjU2NjY0NmMwZDNjYmRl"
SPEECHES=$(printf '%s' "$SPEECHES_B64" | base64 -d)
BOOKS=$(printf '%s' "$BOOKS_B64" | base64 -d)
echo "decoded lengths: speeches=${#SPEECHES} books=${#BOOKS}"

echo
echo "=== [A] apply tokens to .env (backup first) ==="
cp -v .env ".env.bak-tok-$TS"
sed -i "s|^RAGTOK_KHAMENEI_SPEECHES=.*|RAGTOK_KHAMENEI_SPEECHES=${SPEECHES}|" .env
sed -i "s|^RAGTOK_KHAMENEI_BOOKS=.*|RAGTOK_KHAMENEI_BOOKS=${BOOKS}|" .env
echo "verify .env (masked):"
grep -E '^RAGTOK_KHAMENEI_(SPEECHES|BOOKS)=' .env | sed -E 's/=(.{6}).*/=\1.../'

echo
echo "=== [B] re-create ragportal_api ==="
docker compose config -q && echo "compose config OK"
docker compose up -d --force-recreate ragportal_api 2>&1 | tail -3
for i in $(seq 1 20); do
  r=$(docker inspect -f '{{.State.Running}}' ragportal_api 2>/dev/null)
  st=$(docker inspect -f '{{.State.Status}}' ragportal_api 2>/dev/null)
  echo "try $i: running=$r status=$st"
  [ "$r" = "true" ] && break
  sleep 3
done

echo
echo "=== runtime token check (len, no secret) ==="
docker exec ragportal_api python3 -c "import sys; sys.path.insert(0,'/app'); import server.app as a; [print(m,'token_len='+str(len(a.RAG_SERVICE_TOKENS.get(m) or '')),'url='+a.RAG_BASE_URLS.get(m,'')) for m in ('rag-khamenei','rag-khamenei-speeches','rag-khamenei-books')]" 2>&1

echo
echo "=== [C] INSERT 2 corpus rows via stdin (idempotent) ==="
docker exec -i ragportal_db psql -U ragportal -d ragportal -v ON_ERROR_STOP=1 <<'SQL'
INSERT INTO corpus (id, name_fa, model, description, min_points) VALUES
  ('khamenei-speeches',
   U&'\0628\06CC\0627\0646\0627\062A \0627\0645\0627\0645 \062E\0627\0645\0646\0647 \0627\06CC',
   'rag-khamenei-speeches',
   U&'\0628\06CC\0627\0646\0627\062A \0645\0642\0627\0645 \0645\0639\0636\0648\0645 \0631\0631\0627\0631\06CC \2014 \06A9\0631\0627\0647\0647 \0633\0627\0644 \0647\0627 \0645\0627\0646 \2014 RAG drag (c-khamenei-speeches)',
   0),
  ('khamenei-books',
   U&'\06A9\062A\0628 \0627\0645\0627\0645 \062E\0627\0645\0646\0647 \0627\06CC',
   'rag-khamenei-books',
   U&'\06A9\062A\0628 \0645\0642\0627\0645 \0645\0639\0636\0648\0645 \0631\0647\0628\0631\06CC \2014 13 \06A9\062A\0627\0628 (ghaemiyeh) \2014 RAG drag (c-khamenei-books)',
   0)
ON CONFLICT (id) DO UPDATE SET
  name_fa = EXCLUDED.name_fa,
  model   = EXCLUDED.model,
  description = EXCLUDED.description,
  min_points = EXCLUDED.min_points;
SQL
echo "insert rc=$?"

echo
echo "=== corpus rows now (khamenei*) ==="
docker exec ragportal_db psql -U ragportal -d ragportal -tA -c "SELECT id || ' | ' || name_fa || ' | ' || model || ' | ' || min_points FROM corpus WHERE id LIKE 'khamenei%' ORDER BY id"
echo "total corpus rows: $(docker exec ragportal_db psql -U ragportal -d ragportal -tA -c 'SELECT count(*) FROM corpus')"

echo
echo "=== /api/corpora via local 8033 ==="
curl -s -m 20 http://127.0.0.1:8033/api/corpora > /tmp/c8033.json
python3 -c "import json;d=json.load(open('/tmp/c8033.json'));i=d if isinstance(d,list) else (d.get('corpora') or d.get('items') or d.get('data') or []);print('TOTAL',len(i));print('khamenei*:',[(c.get('id'),c.get('model')) for c in i if str(c.get('id','')).startswith('khamenei')])" 2>&1

echo
echo "=== /api/corpora via portal nginx 8034 ==="
curl -s -m 20 http://127.0.0.1:8034/api/corpora | python3 -c "import sys,json;d=json.load(sys.stdin);i=d if isinstance(d,list) else (d.get('corpora') or d.get('items') or d.get('data') or []);print('TOTAL',len(i));print('has-speeches:',any(c.get('id')=='khamenei-speeches' for c in i));print('has-books:',any(c.get('id')=='khamenei-books' for c in i))" 2>&1
