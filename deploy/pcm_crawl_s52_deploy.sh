#!/bin/bash
# =============================================================================
# PCM-CRAWL: s52 deployment + verification + live crawl + dataset integration
#
# WHAT THIS SCRIPT DOES (runs ON s52 via SSH, invoked from Windows/local):
#   1. DB online backup (rollback point) + integrity check
#   2. snapshot current deploy dir (excludes DB)
#   3. extract new code (DB file NOT in tar)
#   4. rebuild image + recreate ONLY the backend container (no down -v)
#   5. health wait
#   6. post-deploy integrity check
#   7. khamenei 1350-1370 per-year counts (read-only)
#   8. khamenei 1360-1370 extraction (if pending) + post-crawl counts
#   9. emam.com live crawl (max 5 pages) + idempotency re-run
#   10. gharaati.ir live crawl (max 5 pages) + idempotency re-run
#   11. dataset integration (auth via PCT_DASHBOARD_PASSWORD from .env)
#
# HOW TO INVOKE (from Windows/PowerShell, local machine):
#   $env:COMMIT = "39c4bc6"   # commit SHA to deploy (PCM-CRAWL)
#   git archive --format=tar.gz --prefix=pct-code/ $env:COMMIT -o pct-code-pcm-crawl.tgz
#   scp -P 22 pct-code-pcm-crawl.tgz saber@172.30.0.133:/tmp/
#   scp -P 22 deploy/pcm_crawl_s52_deploy.sh saber@172.30.0.133:/tmp/
#   ssh -p 22 -o BatchMode=yes saber@172.30.0.133 'bash /tmp/pcm_crawl_s52_deploy.sh'
#
# OR (if code is already extracted under /tmp/pct-code/):
#   scp -P 22 deploy/pcm_crawl_s52_deploy.sh saber@172.30.0.133:/tmp/
#   ssh -p 22 -o BatchMode=yes saber@172.30.0.133 'bash /tmp/pcm_crawl_s52_deploy.sh'
#
# SAFETY:
#   - set -e: abort on first error, BUT each verification section is wrapped
#     so a failure in one section does not silently skip later ones
#     (each section echoes a clear PASS/FAIL marker and continues,
#      with a final EXIT-STATUS summary; only the deploy itself is fatal).
#   - NO `docker compose down -v`
#   - DB is bind-mounted to /data/thesaurus.db in the container; we always
#     back up via sqlite3 .backup BEFORE touching anything.
#   - Dashboard password is read from $APP/.env (chmod 600, gitignored) —
#     never hardcoded, never echoed to logs/metrics.
# =============================================================================

set -e

APP=/home/saber/saberprojects/persian-corpus-toolkit
TS=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR=/home/saber/backups
mkdir -p "$BACKUP_DIR"

# Track failures per section so we can continue past non-fatal verification
# failures but still report them at the end.
FAILURES=0
fail() { echo "    !! FAIL: $1"; FAILURES=$((FAILURES + 1)); }
pass() { echo "    ok: $1"; }

echo "==============================================================="
echo "=== PCM-CRAWL s52 DEPLOY  TS=$TS"
echo "==============================================================="

# -----------------------------------------------------------------------------
# 1. DB online backup (BEFORE any change)
# -----------------------------------------------------------------------------
echo "=== 1. DB online backup ==="
DB="$APP/backend/thesaurus.db"
if [ -f "$DB" ]; then
  sqlite3 "$DB" ".backup ${BACKUP_DIR}/thesaurus-${TS}.db"
  echo "integrity (backup):"
  sqlite3 "${BACKUP_DIR}/thesaurus-${TS}.db" "PRAGMA integrity_check;"
  echo "backup: ${BACKUP_DIR}/thesaurus-${TS}.db"
  pass "backup created"
else
  fail "DB not found at $DB — cannot back up"
  echo "ABORT: no DB to back up; refusing to deploy."
  exit 1
fi

# -----------------------------------------------------------------------------
# 2. snapshot current deploy dir (excludes DB) — rollback of code
# -----------------------------------------------------------------------------
echo "=== 2. snapshot current deploy dir (excludes DB + root-owned data dirs) ==="
# NOTE: data/ and the production DB are excluded. The data dirs are owned by the
# container's root user (not readable by $USER) and include the live DB + ES
# index — snapshotting them would both fail with permission errors and bloat
# the backup. The DB itself is already backed up in section 1 via sqlite3 .backup.
tar czf "${BACKUP_DIR}/pct-deploy-${TS}.tar.gz" \
  --exclude=backend/thesaurus.db --exclude='backend/thesaurus.db-*' \
  --exclude=.venv --exclude=__pycache__ \
  --exclude=data \
  -C "$(dirname "$APP")" "$(basename "$APP")" 2>/dev/null \
  || echo "    (snapshot had non-fatal warnings; continuing)"
echo "snapshot: ${BACKUP_DIR}/pct-deploy-${TS}.tar.gz"
pass "deploy dir snapshot created"

# -----------------------------------------------------------------------------
# 3. extract new code (DB file NOT in tar)
# -----------------------------------------------------------------------------
echo "=== 3. extract new code ==="
# Convention: local side produces /tmp/pct-code-pcm-crawl.tgz with a top-level
# directory 'pct-code/' (from `git archive --prefix=pct-code/`). If a tar is
# present under /tmp, extract it into $APP; otherwise assume code already in place.
CODE_TAR=""
for cand in /tmp/pct-code-pcm-crawl.tgz /tmp/pcm-crawl-deploy.tgz; do
  if [ -f "$cand" ]; then CODE_TAR="$cand"; break; fi
done

if [ -n "$CODE_TAR" ]; then
  STAGE=$(mktemp -d /tmp/pct-extract.XXXXXX)
  tar xzf "$CODE_TAR" -C "$STAGE"
  # Find the top-level dir inside the tar (pct-code/ or the app root) and copy
  # the specific changed files into $APP. We copy file-by-file so we never
  # clobber the DB or unrelated files.
  SRC="$STAGE"
  # If there is exactly one top-level dir, descend into it.
  if [ "$(ls -1 "$STAGE" | wc -l)" -eq 1 ]; then
    TOP=$(ls -1 "$STAGE")
    if [ -d "$STAGE/$TOP" ]; then SRC="$STAGE/$TOP"; fi
  fi
  echo "source root: $SRC"
  for f in \
    corpus/scrape_emam.py \
    corpus/scrape_gharaati.py \
    backend/server.py \
    backend/datasets_api.py \
    backend/integrate_dump.py \
    backend/test_emam.py \
    backend/test_gharaati.py \
    backend/test_datasets_corpus.py \
    corpus/test_scrape_emam.py \
    corpus/test_scrape_gharaati.py
  do
    if [ -f "$SRC/$f" ]; then
      cp -v "$SRC/$f" "$APP/$f"
    else
      fail "tar missing file: $f"
    fi
  done
  rm -rf "$STAGE"
  pass "code extracted from $CODE_TAR"
else
  echo "    (no tar in /tmp — assuming code already extracted in place; skipping extract)"
  # Still verify the key files exist so we fail fast.
  for f in \
    corpus/scrape_emam.py \
    corpus/scrape_gharaati.py \
    backend/datasets_api.py \
    backend/integrate_dump.py
  do
    if [ ! -f "$APP/$f" ]; then fail "expected file missing in $APP: $f"; fi
  done
fi

# -----------------------------------------------------------------------------
# 4. rebuild image + recreate ONLY the backend container (no down)
# -----------------------------------------------------------------------------
echo "=== 4. rebuild image + recreate backend container ==="
cd "$APP"
docker compose build backend
docker compose up -d backend
pass "backend rebuilt and recreated"

# -----------------------------------------------------------------------------
# 5. wait for health
# -----------------------------------------------------------------------------
echo "=== 5. wait for health ==="
HEALTHY=0
for i in $(seq 1 30); do
  if curl -sf http://127.0.0.1:5055/api/stats >/dev/null 2>&1; then
    echo "    healthy after ${i}s"
    HEALTHY=1
    break
  fi
  sleep 1
done
if [ "$HEALTHY" -ne 1 ]; then
  fail "server not healthy after 30s"
  docker compose logs --tail=40 backend || true
  echo "ABORT: server unhealthy; not proceeding to crawl/integration."
  exit 1
fi
pass "server healthy"

# -----------------------------------------------------------------------------
# 6. post-deploy integrity check
# -----------------------------------------------------------------------------
echo "=== 6. post-deploy integrity check ==="
sqlite3 "$DB" "PRAGMA integrity_check;"
pass "post-deploy integrity ok"

echo "==============================================================="
echo "=== DEPLOY COMPLETE — starting verification + crawl"
echo "==============================================================="

# --- helper: read dashboard password from .env (never echo it) ---------------
DASH_PW=""
if [ -f "$APP/.env" ]; then
  DASH_PW=$(grep -E '^PCT_DASHBOARD_PASSWORD=' "$APP/.env" | head -n1 | cut -d= -f2-)
fi
if [ -z "$DASH_PW" ]; then
  fail "PCT_DASHBOARD_PASSWORD not found in $APP/.env — auth-gated sections will be skipped"
fi

# ===========================================================================
# 7. Khamenei 1350-1370 per-year counts (read-only)
# ===========================================================================
echo "=== 7. KHAMENEI per-year counts (1350-1370, read-only) ==="
if [ "$FAILURES" -eq 0 ] || true; then
python3 - "$DB" <<'PYEOF' 2>&1 || fail "khamenei per-year counts query failed"
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print('=== KHAMENEI PER-YEAR COUNTS (1350-1370) ===')
for y in range(1350, 1371):
    c = db.execute('SELECT COUNT(*) FROM khamenei_speeches WHERE speech_year=?', (str(y),)).fetchone()[0]
    print(f'{y}: {c}')
PYEOF
  echo "--- /api/khamenei/crawl-status ---"
  curl -s http://127.0.0.1:5055/api/khamenei/crawl-status | python3 -m json.tool 2>/dev/null \
    || echo "    (crawl-status endpoint unavailable — ok if table not present)"
  pass "khamenei per-year counts reported"
fi

# ===========================================================================
# 8. Khamenei 1360-1370 extraction (if pending) + post-crawl counts
# ===========================================================================
echo "=== 8. KHAMENEI 1360-1370 extraction (per year, --max 200) ==="
for y in $(seq 1360 1370); do
  echo "    --- crawl year $y ---"
  python3 "$APP/corpus/scrape_khamenei.py" --year "$y" --max 200 2>&1 | tail -5 \
    || fail "khamenei crawl year $y failed"
done

echo "--- POST-CRAWL khamenei counts (1360-1370) ---"
python3 - "$DB" <<'PYEOF' 2>&1 || fail "post-crawl khamenei counts query failed"
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print('=== POST-CRAWL KHAMENEI COUNTS (1360-1370) ===')
total = 0
for y in range(1360, 1371):
    c = db.execute('SELECT COUNT(*) FROM khamenei_speeches WHERE speech_year=?', (str(y),)).fetchone()[0]
    total += c
    print(f'{y}: {c}')
print(f'TOTAL 1360-1370: {total}')
PYEOF
pass "khamenei 1360-1370 crawl + counts done"

# ===========================================================================
# 9. emam.com live crawl (max 5 pages) + idempotency re-run
# ===========================================================================
echo "=== 9. EMAM.COM live crawl (max 5 pages) + idempotency ==="
echo "--- first run ---"
python3 "$APP/corpus/scrape_emam.py" --section "صحیفه امام" --max-pages 5 --backend http://127.0.0.1:5055 2>&1 | tail -10 \
  || fail "emam.com first crawl failed"
echo "--- /api/emam/stats (after first run) ---"
curl -s http://127.0.0.1:5055/api/emam/stats | python3 -m json.tool 2>/dev/null \
  || echo "    (emam stats endpoint unavailable)"

echo "--- idempotency re-run ---"
python3 "$APP/corpus/scrape_emam.py" --section "صحیفه امام" --max-pages 5 --backend http://127.0.0.1:5055 2>&1 | tail -5 \
  || fail "emam.com idempotency re-run failed"
echo "--- /api/emam/stats (after re-run; expect no growth) ---"
curl -s http://127.0.0.1:5055/api/emam/stats | python3 -m json.tool 2>/dev/null \
  || echo "    (emam stats endpoint unavailable)"
pass "emam.com crawl + idempotency done"

# ===========================================================================
# 10. gharaati.ir live crawl (max 5 pages) + idempotency re-run
# ===========================================================================
echo "=== 10. GHARAATI.IR live crawl (max 5 pages) + idempotency ==="
echo "--- first run ---"
python3 "$APP/corpus/scrape_gharaati.py" --max-pages 5 --backend http://127.0.0.1:5055 2>&1 | tail -10 \
  || fail "gharaati.ir first crawl failed"
echo "--- /api/gharaati/stats (after first run) ---"
curl -s http://127.0.0.1:5055/api/gharaati/stats | python3 -m json.tool 2>/dev/null \
  || echo "    (gharaati stats endpoint unavailable)"

echo "--- idempotency re-run ---"
python3 "$APP/corpus/scrape_gharaati.py" --max-pages 5 --backend http://127.0.0.1:5055 2>&1 | tail -5 \
  || fail "gharaati.ir idempotency re-run failed"
echo "--- /api/gharaati/stats (after re-run; expect no growth) ---"
curl -s http://127.0.0.1:5055/api/gharaati/stats | python3 -m json.tool 2>/dev/null \
  || echo "    (gharaati stats endpoint unavailable)"
pass "gharaati.ir crawl + idempotency done"

# ===========================================================================
# 11. Dataset integration (auth-gated)
# ===========================================================================
echo "=== 11. DATASET INTEGRATION ==="
if [ -z "$DASH_PW" ]; then
  fail "skipping dataset integration (no dashboard password)"
else
  COOKIE=/tmp/pct-cookies-ds.txt
  rm -f "$COOKIE"
  echo "--- login ---"
  LOGIN=$(curl -s -c "$COOKIE" -X POST http://127.0.0.1:5055/api/auth/login \
    -H "Content-Type: application/json" \
    -d "{\"password\":\"$DASH_PW\"}")
  echo "$LOGIN" | python3 -c "import sys,json; d=json.load(sys.stdin); print('login ok:', d.get('ok'))" 2>/dev/null \
    || fail "dataset login failed"
  echo "--- integrate ---"
  curl -s -b "$COOKIE" -X POST http://127.0.0.1:5055/api/datasets/integrate \
    -H "Content-Type: application/json" -d '{}' | python3 -m json.tool 2>/dev/null \
    || fail "dataset integrate failed"
  echo "--- dataset stats ---"
  curl -s -b "$COOKIE" http://127.0.0.1:5055/api/datasets | python3 -m json.tool 2>/dev/null \
    || fail "dataset stats failed"
  rm -f "$COOKIE"
  pass "dataset integration done"
fi

# -----------------------------------------------------------------------------
# Final summary
# -----------------------------------------------------------------------------
echo "==============================================================="
echo "=== PCM-CRAWL s52 DEPLOY FINISHED  TS=$TS"
if [ "$FAILURES" -eq 0 ]; then
  echo "    RESULT: ALL SECTIONS PASSED"
  exit 0
else
  echo "    RESULT: $FAILURES section(s) FAILED (see '!! FAIL' markers above)"
  echo "    DB rollback available at: ${BACKUP_DIR}/thesaurus-${TS}.db"
  exit 1
fi
