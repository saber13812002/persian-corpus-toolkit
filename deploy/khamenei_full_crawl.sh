#!/bin/bash
# Extended Khamenei crawl: ALL 55 years 1350-1404
# Run ON s52: bash /tmp/khamenei_full_crawl.sh
set -o pipefail
APP=/home/saber/saberprojects/persian-corpus-toolkit
cd "$APP" || exit 1

echo "==============================================================="
echo "=== KHAMENEI FULL CRAWL 1350-1404  $(date +%H:%M:%S)"
echo "==============================================================="

# Batch 1: 1350-1370 (21 years)
echo ""
echo "### BATCH 1: 1350-1370 ###"
for y in $(seq 1350 1370); do
  echo "=== YEAR $y ==="
  python3 corpus/scrape_khamenei.py --year "$y" --max 200 2>&1 | tail -3
done

# Batch 2: 1371-1390 (20 years)
echo ""
echo "### BATCH 2: 1371-1390 ###"
for y in $(seq 1371 1390); do
  echo "=== YEAR $y ==="
  python3 corpus/scrape_khamenei.py --year "$y" --max 200 2>&1 | tail -3
done

# Batch 3: 1391-1404 (14 years)
echo ""
echo "### BATCH 3: 1391-1404 ###"
for y in $(seq 1391 1404); do
  echo "=== YEAR $y ==="
  python3 corpus/scrape_khamenei.py --year "$y" --max 200 2>&1 | tail -3
done

echo ""
echo "==============================================================="
echo "=== KHAMENEI FULL CRAWL DONE  $(date +%H:%M:%S)"
echo "==============================================================="

# Post-crawl: per-year counts for ALL 55 years
DB="$APP/backend/thesaurus.db"
python3 - "$DB" <<'PYEOF'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print("=== FULL KHAMENEI PER-YEAR COUNTS (1350-1404) ===")
total = 0
for y in range(1350, 1405):
    c = db.execute('SELECT COUNT(*) FROM khamenei_speeches WHERE speech_year=?', (str(y),)).fetchone()[0]
    total += c
    print(f'{y}: {c}')
print(f'TOTAL 1350-1404: {total}')
PYEOF

echo "=== /api/khamenei/crawl-status ==="
curl -s http://127.0.0.1:5055/api/khamenei/crawl-status | python3 -m json.tool 2>/dev/null

echo "=== FINAL INTEGRITY CHECK ==="
sqlite3 "$DB" "PRAGMA integrity_check;"
echo "DONE"
