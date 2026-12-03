#!/usr/bin/env bash
# Phase D Step 3: khamenei year range (correct column) + khamenei-rag logs + integration run detail
set -u
cd /home/saber/saberprojects/persian-corpus-toolkit || exit 1
DB=backend/thesaurus.db

echo "=== KHAMENEI YEAR RANGE (speech_year column) ==="
sqlite3 "$DB" "SELECT MIN(speech_year), MAX(speech_year), COUNT(DISTINCT speech_year) FROM khamenei_speeches WHERE speech_year IS NOT NULL AND speech_year != '';"
echo "--- per-year counts (all) ---"
sqlite3 "$DB" "SELECT speech_year, COUNT(*) FROM khamenei_speeches GROUP BY speech_year ORDER BY speech_year;"
echo
echo "=== KHAMENEI SHORT-TEXT DETAIL (47 records) ==="
sqlite3 "$DB" "SELECT record_id, source_id, date, length(text), substr(text,1,80) FROM unified_dataset WHERE source='khamenei' AND (text IS NULL OR text = '' OR length(text) < 50) LIMIT 10;"
echo
echo "=== INTEGRATION RUN udr-f4ad48e5 DETAIL ==="
sqlite3 "$DB" "SELECT run_id, status, total_input, added, duplicates, errors, rejected, updated, started_at, finished_at FROM unified_dataset_runs WHERE run_id='udr-f4ad48e5';"
echo
echo "=== UNIFIED_DATASET TOTALS ==="
sqlite3 "$DB" "SELECT COUNT(*) FROM unified_dataset;"
sqlite3 "$DB" "SELECT source, COUNT(*) FROM unified_dataset GROUP BY source ORDER BY COUNT(*) DESC;"
echo
echo "=== EAMAM PAGES (confirm 0) ==="
sqlite3 "$DB" "SELECT COUNT(*) FROM emam_pages;"
echo
echo "=== KHAMENEI-RAG CONTAINER LOGS (last 20) ==="
docker logs khamenei-rag 2>&1 | tail -20
echo
echo "=== RAG-KHAMENEI-SHIM LOGS (last 10) ==="
docker logs rag-khamenei-shim 2>&1 | tail -10
echo
echo "=== KHAMENEI-RAG HEALTH ==="
curl -s --max-time 5 http://127.0.0.1:8106/health
echo
echo "=== RAG GATEWAY (port?) ==="
docker ps --format "{{.Names}}\t{{.Ports}}" | grep -i gateway
echo
echo "=== LITELLM CONFIG: khamenei/rag references (current) ==="
grep -n "khamenei\|rag" /home/saber/saberprojects/litellm/litellm_config.yaml 2>/dev/null | head -30
echo
echo "=== DONE ==="
