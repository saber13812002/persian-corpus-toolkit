#!/bin/bash
# Post-crawl verification + dataset integration + corpus registry + integrity
# Run ON s52: bash /tmp/final_verification.sh
APP=/home/saber/saberprojects/persian-corpus-toolkit
DB="$APP/backend/thesaurus.db"
cd "$APP" || exit 1

echo "==============================================================="
echo "=== POST-CRAWL VERIFICATION + DATASET INTEGRATION  $(date +%H:%M:%S)"
echo "==============================================================="

echo "=== 5. FULL KHAMENEI PER-YEAR COUNTS (1350-1404) ==="
python3 - "$DB" <<'PYEOF'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print('=== FULL KHAMENEI PER-YEAR COUNTS (1350-1404) ===')
total = 0
for y in range(1350, 1405):
    c = db.execute('SELECT COUNT(*) FROM khamenei_speeches WHERE speech_year=?', (str(y),)).fetchone()[0]
    total += c
    print(f'{y}: {c}')
print(f'TOTAL 1350-1404: {total}')
PYEOF

echo "=== /api/khamenei/crawl-status ==="
curl -s http://127.0.0.1:5055/api/khamenei/crawl-status | python3 -m json.tool 2>/dev/null

echo "=== EMAM STATS ==="
curl -s http://127.0.0.1:5055/api/emam/stats | python3 -m json.tool 2>/dev/null

echo "=== GHARAATI STATS ==="
curl -s http://127.0.0.1:5055/api/gharaati/stats | python3 -m json.tool 2>/dev/null

echo "=== 6. DATASET INTEGRATION (re-run after full Khamenei crawl) ==="
DASH_PW=""
if [ -f "$APP/.env" ]; then
  DASH_PW=$(grep -E '^PCT_DASHBOARD_PASSWORD=' "$APP/.env" | head -n1 | cut -d= -f2-)
fi
if [ -z "$DASH_PW" ]; then
  echo "    !! FAIL: PCT_DASHBOARD_PASSWORD not found"
else
  COOKIE=/tmp/pct-cookies-final.txt
  rm -f "$COOKIE"
  LOGIN=$(curl -s -c "$COOKIE" -X POST http://127.0.0.1:5055/api/auth/login \
    -H "Content-Type: application/json" \
    -d "{\"password\":\"$DASH_PW\"}")
  echo "$LOGIN" | python3 -c "import sys,json; d=json.load(sys.stdin); print('login ok:', d.get('ok'))" 2>/dev/null \
    || echo "    !! FAIL: login failed"
  echo "--- integrate ---"
  curl -s -b "$COOKIE" -X POST http://127.0.0.1:5055/api/datasets/integrate \
    -H "Content-Type: application/json" -d '{}' | python3 -m json.tool 2>/dev/null \
    || echo "    !! FAIL: integrate failed"
  echo "--- dataset stats ---"
  curl -s -b "$COOKIE" http://127.0.0.1:5055/api/datasets | python3 -m json.tool 2>/dev/null \
    || echo "    !! FAIL: dataset stats failed"
  rm -f "$COOKIE"
fi

echo "=== 7. CORPUS REGISTRY ==="
COOKIE2=/tmp/pct-cookies-corpus.txt
rm -f "$COOKIE2"
if [ -n "$DASH_PW" ]; then
  curl -s -c "$COOKIE2" -X POST http://127.0.0.1:5055/api/auth/login \
    -H "Content-Type: application/json" \
    -d "{\"password\":\"$DASH_PW\"}" > /dev/null 2>&1
fi
curl -s -b "$COOKIE2" http://127.0.0.1:5055/api/corpus/registry | python3 -m json.tool 2>/dev/null \
  || echo "    (registry not available or no cookie)"
rm -f "$COOKIE2"

echo "=== 8. FINAL INTEGRITY CHECK ==="
sqlite3 "$DB" "PRAGMA integrity_check;"

echo "=== TABLE ROW COUNTS (key tables) ==="
python3 - "$DB" <<'PYEOF'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
tables = ['khamenei_speeches', 'emam_records', 'gharaati_records',
           'unified_dataset', 'unified_dataset_runs', 'corpus_registry']
for t in tables:
    try:
        c = db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
        print(f'{t}: {c}')
    except Exception as e:
        print(f'{t}: ERROR ({e})')
PYEOF

echo "==============================================================="
echo "=== FINAL VERIFICATION DONE  $(date +%H:%M:%S)"
echo "==============================================================="
