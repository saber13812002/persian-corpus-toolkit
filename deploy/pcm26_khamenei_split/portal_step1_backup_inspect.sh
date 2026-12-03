#!/usr/bin/env bash
# STEP 1 (portal host llm): BACKUP ragportal_db + read current exact config. READ config; WRITE only backup.
set -uo pipefail
TS=$(date +%Y%m%d-%H%M%S)
BK=/home/saber/backups
mkdir -p "$BK"
echo "TS=$TS"
echo "=== BACKUP: pg_dump ragportal_db -> $BK/ragportal-$TS.sql ==="
docker exec ragportal_db pg_dump -U ragportal ragportal > "$BK/ragportal-$TS.sql" 2> "$BK/ragportal-$TS.sql.err"
echo "pg_dump rc=$?"
ls -l "$BK/ragportal-$TS.sql"
echo "err (if any):"; cat "$BK/ragportal-$TS.sql.err" 2>/dev/null | head
echo "dump integrity (line count + tail):"
wc -l "$BK/ragportal-$TS.sql"
tail -3 "$BK/ragportal-$TS.sql"
echo "backup file: $BK/ragportal-$TS.sql"
echo
echo "=== current corpus row count (baseline before insert) ==="
docker exec ragportal_db psql -U ragportal -d ragportal -tA -c "SELECT count(*) FROM corpus"
echo
echo "=== app.py: _RAGTOK_ALIASES block (verbatim, for precise edit) ==="
sed -n '/_RAGTOK_ALIASES = {/,/^}/p' /home/saber/saberprojects/rag-portal/server/app.py
echo
echo "=== app.py: RAG_SERVICE_TOKENS tuple (verbatim) ==="
sed -n '/^RAG_SERVICE_TOKENS: Dict\[str, str\] = {/,/^}/p' /home/saber/saberprojects/rag-portal/server/app.py
echo
echo "=== .env: khamenei + RAG_BASE_URLS lines (values shown, needed to extend) ==="
grep -nE 'RAGTOK_KHAMENEI|RAG_BASE_URLS' /home/saber/saberprojects/rag-portal/.env
echo
echo "=== .env full khamenei token line (to clone for two new) ==="
grep -nE '^RAGTOK_KHAMENEI=' /home/saber/saberprojects/rag-portal/.env | sed -E 's/(RAGTOK_KHAMENEI=)(.{6}).*/\1\2<...masked...>/'
echo
echo "=== Dockerfile ==="
cat /home/saber/saberprojects/rag-portal/Dockerfile
echo
echo "=== compose ragportal_api service block (env + build) ==="
sed -n '/ragportal_api:/,/^[a-z]/p' /home/saber/saberprojects/rag-portal/docker-compose.yml | head -60
