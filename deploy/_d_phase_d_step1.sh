#!/usr/bin/env bash
# Phase D Step 1+2: emam accessibility + Khamenei verification (read-only)
set -u
echo "=== HOST ==="
hostname; date
echo
echo "=== EMAM ACCESSIBILITY ==="
UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
for url in \
  "https://emam.com/" \
  "https://emam.com/posts/sahifehbydate/58/1/1/1" \
  "https://emam.com/posts/sahifehbydate/36/1/1/1" \
  "https://emam.com/posts/sahifehbydate/64/1/1/1"; do
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 20 -A "$UA" "$url" 2>/dev/null)
  echo "$url -> $code"
done
echo
echo "=== KHAMENEI SOURCE TABLE ==="
cd /home/saber/saberprojects/persian-corpus-toolkit || exit 1
DB=backend/thesaurus.db
echo "--- count ---"
sqlite3 "$DB" "SELECT COUNT(*) FROM khamenei_speeches;"
echo "--- year range/distinct ---"
sqlite3 "$DB" "SELECT MIN(year), MAX(year), COUNT(DISTINCT year) FROM khamenei_speeches;"
echo
echo "=== KHAMENEI IN UNIFIED_DATASET ==="
echo "--- total khamenei ---"
sqlite3 "$DB" "SELECT COUNT(*) FROM unified_dataset WHERE source='khamenei';"
echo "--- null/empty date ---"
sqlite3 "$DB" "SELECT COUNT(*) FROM unified_dataset WHERE source='khamenei' AND (date IS NULL OR date = '');"
echo "--- short/empty text ---"
sqlite3 "$DB" "SELECT COUNT(*) FROM unified_dataset WHERE source='khamenei' AND (text IS NULL OR text = '' OR length(text) < 50);"
echo "--- null/empty title (limit 5) ---"
sqlite3 "$DB" "SELECT record_id, source_id, title, date, source_url FROM unified_dataset WHERE source='khamenei' AND (title IS NULL OR title = '') LIMIT 5;"
echo "--- null date (limit 5) ---"
sqlite3 "$DB" "SELECT record_id, source_id, date FROM unified_dataset WHERE source='khamenei' AND date IS NULL LIMIT 5;"
echo
echo "=== CORPUS REGISTRY crp-04a1bdc5 ==="
sqlite3 "$DB" "SELECT corpus_id, name, status, record_count, created_at FROM corpus_registry WHERE corpus_id='crp-04a1bdc5';"
echo
echo "=== UNIFIED_DATASET BY SOURCE ==="
sqlite3 "$DB" "SELECT source, COUNT(*) FROM unified_dataset GROUP BY source ORDER BY COUNT(*) DESC;"
echo
echo "=== CORPUS REGISTRY (all) ==="
sqlite3 "$DB" "SELECT corpus_id, name, status, record_count, created_at FROM corpus_registry ORDER BY created_at DESC LIMIT 10;"
echo
echo "=== EAMAM PAGES TABLE (if exists) ==="
sqlite3 "$DB" ".tables" | tr ' ' '\n' | grep -i emam
sqlite3 "$DB" "SELECT COUNT(*) FROM emam_pages;" 2>/dev/null || echo "emam_pages: no such table"
