#!/usr/bin/env bash
# STEP 4 (portal host llm): insert 2 corpus rows (U& hex) + verify /api/corpora + runtime tokens.
set -uo pipefail
P=/home/saber/saberprojects/rag-portal
cd "$P"
TS=$(date +%Y%m%d-%H%M%S)

echo "=== archive config backups (rollback reference) ==="
cp -v .env ".env.bak-split-$TS" 2>/dev/null || true
cp -v server/app.py "server/app.py.bak-split-$TS" 2>/dev/null || true
cp -v docker-compose.yml "docker-compose.yml.bak-split-$TS" 2>/dev/null || true

echo
echo "=== pre-insert snapshot ==="
docker exec ragportal_db psql -U ragportal -d ragportal -tA -c "SELECT id FROM corpus ORDER BY id" > /home/saber/backups/corpus-ids-before-$TS.txt
echo "rows before: $(wc -l < /home/saber/backups/corpus-ids-before-$TS.txt)"
echo

echo "=== INSERT 2 corpus rows (idempotent) ==="
docker exec ragportal_db psql -U ragportal -d ragportal -v ON_ERROR_STOP=1 <<'SQL'
INSERT INTO corpus (id, name_fa, model, description, min_points) VALUES
  ('khamenei-speeches',
   U&'\0628\06CC\0627\0646\0627\062A \0627\0645\0627\0645 \062E\0627\0645\0646\0647 \0627\06CC',
   'rag-khamenei-speeches',
   U&'\0628\06CC\0627\0646\0627\062A \0645\0642\0627\0645 \0645\0639\0636\0648\0645 \0631\0631\0628\0631\06CC \2014 \06A9\0631\0627\0648\0648 \0633\0627\0644 \0647\0627 \0645\0627\0646 \2014 RAG drag (c-khamenei-speeches)',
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
docker exec ragportal_db psql -U ragportal -d ragportal -tA -F ' || ' -c "SELECT id, name_fa, model, min_points FROM corpus WHERE id LIKE 'khamenei%' ORDER BY id"
echo "total corpus rows: $(docker exec ragportal_db psql -U ragportal -d ragportal -tA -c 'SELECT count(*) FROM corpus')"

echo
echo "=== runtime check: tokens/urls inside container ==="
docker exec ragportal_api python3 -c "import sys; sys.path.insert(0,'/app'); import server.app as a; [print(m,'token='+(('SET len=%d'%len(a.RAG_SERVICE_TOKENS[m])) if a.RAG_SERVICE_TOKENS.get(m) else 'EMPTY'),'url='+a.RAG_BASE_URLS.get(m,'')) for m in ('rag-khamenei','rag-khamenei-speeches','rag-khamenei-books')]" 2>&1

echo
echo "=== /api/corpora via local 8033 ==="
curl -s -m 20 http://127.0.0.1:8033/api/corpora 2>/dev/null > /tmp/corpora8033.json
echo "bytes: $(wc -c < /tmp/corpora8033.json)"
python3 -c "import json;d=json.load(open('/tmp/corpora8033.json'));items=d if isinstance(d,list) else (d.get('corpora') or d.get('items') or d.get('data') or []);print('TOTAL',len(items));print('khamenei*:',[(c.get('id'),c.get('model')) for c in items if str(c.get('id','')).startswith('khamenei')])" 2>&1

echo
echo "=== /api/corpora via portal nginx 8034 (public path) ==="
curl -s -m 20 http://127.0.0.1:8034/api/corpora 2>/dev/null | python3 -c "import sys,json;d=json.load(sys.stdin);items=d if isinstance(d,list) else (d.get('corpora') or d.get('items') or d.get('data') or []);print('TOTAL',len(items));print('has khamenei-speeches:',any(c.get('id')=='khamenei-speeches' for c in items));print('has khamenei-books:',any(c.get('id')=='khamenei-books' for c in items))" 2>&1
