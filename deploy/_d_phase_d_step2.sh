#!/usr/bin/env bash
# Phase D Step 2 (fixed) + API verification + RAG status (read-only)
set -u
cd /home/saber/saberprojects/persian-corpus-toolkit || exit 1
DB=backend/thesaurus.db

echo "=== SCHEMA: khamenei_speeches ==="
sqlite3 "$DB" "PRAGMA table_info(khamenei_speeches);"
echo
echo "=== SCHEMA: unified_dataset ==="
sqlite3 "$DB" "PRAGMA table_info(unified_dataset);"
echo

# Derive year from whatever date-like column exists
echo "=== KHAMENEI YEAR RANGE (from date field) ==="
# khamenei dates are Jalali strings; try to extract year as leading 4 digits
sqlite3 "$DB" "SELECT MIN(CAST(SUBSTR(date,1,4) AS INTEGER)), MAX(CAST(SUBSTR(date,1,4) AS INTEGER)), COUNT(DISTINCT SUBSTR(date,1,4)) FROM khamenei_speeches WHERE date IS NOT NULL AND date != '';" 2>&1
echo
echo "=== KHAMENEI SHORT-TEXT SAMPLES (limit 5) ==="
sqlite3 "$DB" "SELECT record_id, source_id, date, length(text) FROM unified_dataset WHERE source='khamenei' AND (text IS NULL OR text = '' OR length(text) < 50) LIMIT 5;"
echo

echo "=== API: login + khamenei stats + datasets + corpus registry ==="
source /home/saber/saberprojects/persian-corpus-toolkit/.env
curl -s -c /tmp/pct_ck.txt -X POST http://127.0.0.1:5055/api/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"password\":\"$PCT_DASHBOARD_PASSWORD\"}" > /dev/null
echo "--- /api/khamenei/stats ---"
curl -s -b /tmp/pct_ck.txt http://127.0.0.1:5055/api/khamenei/stats
echo
echo "--- /api/datasets?source=khamenei&limit=5 ---"
curl -s -b /tmp/pct_ck.txt "http://127.0.0.1:5055/api/datasets?source=khamenei&limit=5"
echo
echo "--- /api/corpus/registry ---"
curl -s -b /tmp/pct_ck.txt "http://127.0.0.1:5055/api/corpus/registry"
echo
echo "--- /api/datasets/integration-runs (latest 3) ---"
curl -s -b /tmp/pct_ck.txt "http://127.0.0.1:5055/api/datasets/runs?limit=3"
echo
echo
echo "=== RAG / LITELLM / NEO4J CONTAINER STATUS (read-only) ==="
echo "--- docker ps (rag/neo4j/litellm/vllm/gateway/registry) ---"
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep -iE "rag|neo4j|litellm|vllm|gateway|registry"
echo
echo "--- khamenei-rag container? ---"
docker ps -a --format "{{.Names}}\t{{.Status}}" | grep -i khamenei || echo "(none)"
echo
echo "--- Neo4j ports ---"
for port in 7474 7687 17687 17688 17689 17690; do
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "http://127.0.0.1:$port/" 2>/dev/null)
  echo "Neo4j $port -> $code"
done
echo
echo "--- LiteLLM ports ---"
for port in 4000 4101 4102; do
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "http://127.0.0.1:$port/health" 2>/dev/null)
  echo "LiteLLM $port -> $code"
done
echo
echo "--- RAG shim ports ---"
for port in 8102 8103 8104 8105 8106 8107 8108 8109 18080; do
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "http://127.0.0.1:$port/health" 2>/dev/null)
  echo "RAG shim $port -> $code"
done
echo
echo "--- vLLM embeddings ---"
docker ps -a --format "{{.Names}}\t{{.Status}}" | grep -i vllm
echo
echo "--- graph-rag project khamenei refs ---"
grep -rl "khamenei" /home/saber/saberprojects/graph-rag/ 2>/dev/null | head -10 || echo "(none)"
echo
echo "--- litellm config khamenei/rag refs ---"
grep -rl "khamenei\|rag" /home/saber/saberprojects/litellm/ 2>/dev/null | head -10 || echo "(none)"
echo
echo "=== DONE ==="
