# PCM-DATASETS — s52 Deployment & Smoke Test Checklist

> **Status: PREPARED (NOT EXECUTED)** — awaiting owner approval for any action on s52.
> This checklist is a **plan only**. No commands below have been run against s52.

---

## 1. Pre-Deploy (on s52)

### 1.1 Online DB Backup + Integrity Check
```bash
ssh -p 22 saber@172.30.0.133
cd /home/saber/saberprojects/persian-corpus-toolkit

TS=$(date +%Y%m%d_%H%M%S)
sqlite3 backend/thesaurus.db ".backup /home/saber/backups/thesaurus-${TS}.db"
sqlite3 backend/thesaurus.db "PRAGMA integrity_check;"
# Expected: "ok"
```

### 1.2 Deploy Directory Snapshot (without DB)
```bash
cd /home/saber/saberprojects/persian-corpus-toolkit
tar --exclude='backend/thesaurus.db' --exclude='backend/thesaurus.db-wal' \
    --exclude='backend/thesaurus.db-shm' \
    -czf /home/saber/backups/pct-deploy-${TS}.tar.gz \
    backend/ dashboard/ extension/ corpus/ deploy/ docs/ \
    docker-compose.yml
```

### 1.3 Verify `.env` is Present
```bash
ls -la /home/saber/saberprojects/persian-corpus-toolkit/.env
stat -c '%a' /home/saber/saberprojects/persian-corpus-toolkit/.env
# Expected: -rw------- (600)
```

### 1.4 Record Pre-Deploy Counts (for rollback comparison)
```bash
sqlite3 backend/thesaurus.db "
SELECT 'crawled_data', COUNT(*) FROM crawled_data;
SELECT 'khamenei_speeches', COUNT(*) FROM khamenei_speeches;
SELECT 'project_pages', COUNT(*) FROM project_pages;
SELECT 'eitaa_posts', COUNT(*) FROM eitaa_posts;
SELECT 'knowledge_collection_documents', COUNT(*) FROM knowledge_collection_documents;
"
```

### 1.5 Word Factory Path Verification (CRITICAL for `word_factory` adapter)
The `adapt_word_factory` function in `datasets_api.py` reads `blocks.jsonl` from
the `out_dir` column of `knowledge_collection_documents`. On Linux, this path
must be **absolute** (or relative to the container's working directory).

```bash
# Check what out_dir values look like in production:
sqlite3 backend/thesaurus.db \
  "SELECT file_id, out_dir, status FROM knowledge_collection_documents
   WHERE status='succeeded' AND out_dir IS NOT NULL LIMIT 5;"

# Verify the blocks.jsonl files actually exist:
# (use the out_dir values from the query above)
ls -la /home/saber/saberprojects/persian-corpus-toolkit/backend/<out_dir>/blocks.jsonl
```

**Risk**: If `out_dir` is stored as a relative path (e.g., `out/f-271a413b`),
the `os.path.isdir(out_dir)` check in `adapt_word_factory` will resolve it
relative to the **process CWD** inside the container (which is `/app` per the
Dockerfile). If the factory writes to a different base, the adapter will
silently skip all word_factory records (no error, just 0 records from that
source). **Verify at deploy time** that the paths resolve correctly.

If paths are relative and the container CWD is `/app`, the expected resolution
is `/app/<out_dir>/blocks.jsonl`. Confirm the factory's `out_dir` column
matches the actual file location.

---

## 2. Deploy (on s52)

### 2.1 Upload New Code
```bash
# From local (Windows):
# Pack the changed files:
#   backend/datasets_api.py (NEW)
#   backend/integrate_dump.py (NEW)
#   backend/test_datasets_corpus.py (NEW)
#   backend/server.py (MODIFIED — +4 lines: ensure_datasets_schema wiring)
#   dashboard/index.html (MODIFIED — +178 lines: datasets tab + corpus build cards)
#   docs/openapi/pcm-datasets-corpus.openapi.yaml (NEW)
#   AGENTS.md (MODIFIED — +PCM-DATASETS entry)

# Transfer to s52:
scp -P 22 \
  backend/datasets_api.py backend/integrate_dump.py backend/test_datasets_corpus.py \
  backend/server.py dashboard/index.html \
  docs/openapi/pcm-datasets-corpus.openapi.yaml AGENTS.md \
  saber@172.30.0.133:/home/saber/saberprojects/persian-corpus-toolkit/

# Then on s52, place files in correct locations:
ssh -p 22 saber@172.30.0.133
cd /home/saber/saberprojects/persian-corpus-toolkit
# (files are already in the right relative paths from scp)
```

### 2.2 Build & Restart Backend
```bash
cd /home/saber/saberprojects/persian-corpus-toolkit
docker compose build backend && docker compose up -d backend
```

### 2.3 Health Wait
```bash
# Wait for the container to be ready (up to 30s):
for i in $(seq 1 15); do
  if curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:5055/api/auth/login | grep -q '401'; then
    echo "Backend is up (401 = auth required = healthy)"; break
  fi
  echo "Waiting... ($i/15)"; sleep 2
done
```

---

## 3. Post-Deploy Smoke Tests

### 3.1 Auth Validation (401 without session)
```bash
# All 5 endpoints must return 401 without a session cookie:
for ep in \
  "POST /api/datasets/integrate" \
  "GET /api/datasets" \
  "GET /api/datasets/runs" \
  "POST /api/corpus/build" \
  "GET /api/corpus/registry"; do
  method=$(echo $ep | cut -d' ' -f1)
  path=$(echo $ep | cut -d' ' -f2)
  code=$(curl -s -o /dev/null -w '%{http_code}' -X $method "http://127.0.0.1:5055$path")
  echo "$method $path → $code (expected 401)"
done
```

### 3.2 Login (get session cookie)
```bash
# Login and save the cookie:
COOKIE=$(curl -s -c - -X POST http://127.0.0.1:5055/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"password":"<DASHBOARD_PASSWORD>"}' \
  | grep pct_session | awk '{print $NF}')
echo "Session: $COOKIE"
```

### 3.3 GET /api/datasets (empty state)
```bash
curl -s -b "pct_session=$COOKIE" "http://127.0.0.1:5055/api/datasets" | python3 -m json.tool
# Expected: ok=true, records=[], total=0, stats=[], last_run=null
```

### 3.4 GET /api/datasets/runs (empty state)
```bash
curl -s -b "pct_session=$COOKIE" "http://127.0.0.1:5055/api/datasets/runs" | python3 -m json.tool
# Expected: ok=true, runs=[], total=0
```

### 3.5 GET /api/corpus/registry (empty state)
```bash
curl -s -b "pct_session=$COOKIE" "http://127.0.0.1:5055/api/corpus/registry" | python3 -m json.tool
# Expected: ok=true, corpora=[]
```

### 3.6 POST /api/datasets/integrate (run integration)
```bash
curl -s -b "pct_session=$COOKIE" -X POST \
  http://127.0.0.1:5055/api/datasets/integrate \
  -H 'Content-Type: application/json' -d '{}' | python3 -m json.tool
# Expected: ok=true, run_id=udr-XXXXXXXX, report with counts
# (counts depend on production data; word_factory may be 0 if out_dir paths don't resolve)
```

### 3.7 GET /api/datasets (after integration)
```bash
curl -s -b "pct_session=$COOKIE" "http://127.0.0.1:5055/api/datasets?per_page=5" | python3 -m json.tool
# Expected: ok=true, total > 0 (if any source has data), stats populated, last_run set
```

### 3.8 GET /api/datasets?source=khamenei (filter)
```bash
curl -s -b "pct_session=$COOKIE" "http://127.0.0.1:5055/api/datasets?source=khamenei&per_page=3" | python3 -m json.tool
# Expected: only khamenei records
```

### 3.9 POST /api/datasets/integrate (400 bad source)
```bash
curl -s -b "pct_session=$COOKIE" -X POST \
  http://127.0.0.1:5055/api/datasets/integrate \
  -H 'Content-Type: application/json' -d '{"sources":["invalid_source"]}' | python3 -m json.tool
# Expected: 400, ok=false, message="منابع نامعتبر: ['invalid_source']"
```

### 3.10 POST /api/corpus/build (409 if dataset empty)
```bash
# If dataset is still empty (no sources had data):
curl -s -b "pct_session=$COOKIE" -X POST \
  http://127.0.0.1:5055/api/corpus/build \
  -H 'Content-Type: application/json' -d '{}' | python3 -m json.tool
# Expected: 409 if empty, 202 if dataset has records
```

### 3.11 POST /api/corpus/build (202 async — if dataset non-empty)
```bash
# Only if unified_dataset has records:
curl -s -b "pct_session=$COOKIE" -X POST \
  http://127.0.0.1:5055/api/corpus/build \
  -H 'Content-Type: application/json' -d '{"name":"Smoke Test Corpus"}' | python3 -m json.tool
# Expected: 202, ok=true, corpus_id=crp-XXXXXXXX, status=building
```

### 3.12 Poll /api/corpus/registry (wait for build to complete)
```bash
# Poll until status changes from 'building' (max ~5 min for large datasets):
for i in $(seq 1 60); do
  status=$(curl -s -b "pct_session=$COOKIE" http://127.0.0.1:5055/api/corpus/registry \
    | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['corpora'][0]['status'] if d['corpora'] else 'none')")
  echo "Attempt $i: $status"
  if [ "$status" != "building" ]; then break; fi
  sleep 5
done
# Expected: status=ready (with record_count, char_count, file_count=4, manifest_sha256)
```

### 3.13 Dashboard UI Smoke Test (manual, in-browser)
- Navigate to `https://corpus.ai.ismc.ir/dashboard/` (or equivalent)
- Login with dashboard password
- Verify **📊 دیتاست‌ها** tab is present in the nav bar
- Click the tab → verify:
  - Stats grid loads (per-source counts)
  - "🔗 اجرای یکپارچه‌سازی" button is present
  - Record table loads (paginated)
  - "📜 تاریخچه اجراها" table shows the integration run
- Navigate to **📦 پیکره‌ها** tab → verify:
  - "🏗️ ساخت از دیتاست یکپارچه" button is present
  - "📚 registry پیکره‌های استاندارد" card shows the built corpus (if build completed)

---

## 4. Post-Deploy Verification

### 4.1 Integrity Check (post-deploy)
```bash
sqlite3 backend/thesaurus.db "PRAGMA integrity_check;"
# Expected: "ok"
```

### 4.2 Verify New Tables Exist
```bash
sqlite3 backend/thesaurus.db ".tables" | grep -E 'unified_dataset|corpus_registry'
# Expected: unified_dataset, unified_dataset_runs, corpus_registry
```

### 4.3 Count Comparison (vs pre-deploy)
```bash
sqlite3 backend/thesaurus.db "
SELECT 'unified_dataset', COUNT(*) FROM unified_dataset;
SELECT 'unified_dataset_runs', COUNT(*) FROM unified_dataset_runs;
SELECT 'corpus_registry', COUNT(*) FROM corpus_registry;
"
```

---

## 5. Known Remaining Risks

| # | Risk | Mitigation |
|---|------|------------|
| 1 | **Polling timeout for large builds** — the dashboard JS polls `/api/corpus/registry` every 2s for up to 120 attempts (4 min). A build of a very large unified_dataset (e.g., 50k+ records) may exceed this. The build itself continues in the background; the UI just shows "مهلت انتظار تمام شد". The corpus will eventually be `ready` in the DB. | For large builds, check `GET /api/corpus/registry` manually after the UI times out. The build is not interrupted. |
| 2 | **word_factory `out_dir` path resolution** — if `out_dir` in `knowledge_collection_documents` is a relative path, the adapter resolves it relative to the container CWD (`/app`). If the factory wrote to a different base, word_factory records will be silently 0. | **Step 1.5** in this checklist explicitly verifies this before deploy. |
| 3 | **Pre-existing Windows file-locking (WinError 32)** in `test_studio_api.py` — 10 tests skip on Windows due to open file handles blocking `os.remove`. This is a pre-existing issue, not introduced by PCM-DATASETS. The 10 skips are expected on Windows; on Linux (s52) they should run. | Not a PCM-DATASETS risk. Already documented in AGENTS.md §4. |
| 4 | **Daemon thread crash safety** — the corpus build worker is a daemon thread. If the container restarts mid-build, the thread dies silently and the `corpus_registry` row stays `status='building'` forever. | Check for orphan `building` rows after deploy: `SELECT * FROM corpus_registry WHERE status='building'`. If found, the build was interrupted; re-trigger via `POST /api/corpus/build`. |
| 5 | **No concurrency guard on build** — multiple simultaneous `POST /api/corpus/build` calls will spawn multiple threads and multiple `crp-` entries. This is by design (each build gets a unique `corpus_id`), but operators should avoid spamming. | Documented in the OpenAPI spec. No code change needed. |

---

## 6. Rollback Procedure

If the deploy causes issues:

### 6.1 Stop the Container
```bash
cd /home/saber/saberprojects/persian-corpus-toolkit
docker compose stop backend
```

### 6.2 Restore Code from Snapshot
```bash
# Restore the pre-deploy code snapshot (from step 1.2):
cd /home/saber/saberprojects
rm -rf persian-corpus-toolkit
tar -xzf /home/saber/backups/pct-deploy-${TS}.tar.gz
cd persian-corpus-toolkit
```

### 6.3 Restore DB if Schema Migration Caused Issues
```bash
# Only if the new tables caused DB corruption (should NOT happen —
# the migration is CREATE TABLE IF NOT EXISTS, purely additive):
# cp /home/saber/backups/thesaurus-${TS}.db backend/thesaurus.db
```

### 6.4 Restart
```bash
docker compose up -d backend
```

### 6.5 Verify Rollback
```bash
# All 5 new endpoints should now return 404 (not registered):
for ep in "/api/datasets/integrate" "/api/datasets" "/api/datasets/runs" \
          "/api/corpus/build" "/api/corpus/registry"; do
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:5055$ep")
  echo "$ep → $code (expected 404 after rollback)"
done
```

### 6.6 Note on Additive Schema
The 3 new tables (`unified_dataset`, `unified_dataset_runs`, `corpus_registry`)
are **additive** — they do NOT modify any existing table. Even after rollback,
the tables remain in the DB (harmless, empty, or with data from the test run).
No `DROP TABLE` is needed. If you want to clean up:
```bash
sqlite3 backend/thesaurus.db "
DROP TABLE IF EXISTS unified_dataset;
DROP TABLE IF EXISTS unified_dataset_runs;
DROP TABLE IF EXISTS corpus_registry;
"
```

---

## 7. Files Changed / Added by PCM-DATASETS

| File | Status | Description |
|------|--------|-------------|
| `backend/datasets_api.py` | **NEW** | 5 endpoints + schema + adapters + build worker |
| `backend/integrate_dump.py` | **NEW** | Synthetic d-1 Dump generator from unified_dataset |
| `backend/test_datasets_corpus.py` | **NEW** | 26 tests (DI-01..DI-09 + DC-01..DC-05) |
| `backend/server.py` | **MODIFIED** | +4 lines: `ensure_datasets_schema` + `register_datasets_routes` wiring |
| `dashboard/index.html` | **MODIFIED** | +178 lines: datasets tab + corpus build/registry cards + JS functions |
| `docs/openapi/pcm-datasets-corpus.openapi.yaml` | **NEW** | OpenAPI spec (5 operations, PCM-19 compliant) |
| `AGENTS.md` | **MODIFIED** | +PCM-DATASETS roadmap row + test list + tech structure |
| `docs/PCM-DATASETS-S52-DEPLOY-CHECKLIST.md` | **NEW** | This file |

---

## 8. Tests NOT Run (Flagged)

| Test | Status | Reason |
|------|--------|--------|
| E2E on s52 (live server) | **NOT RUN** | Awaiting owner approval for s52 access |
| In-browser live UI test | **NOT RUN** | Requires s52 + real browser |
| `test_pipeline.py` (39 tests) | **NOT RUN** | Studio pipeline tests; not part of PCM-DATASETS regression |
| `test_run_lock.py` | **NOT RUN** | Extension run-lock tests; not PCM-DATASETS related |
| `test_knowledge_api.py` (40 tests) | **NOT RUN** in this session | Knowledge Studio API; not PCM-DATASETS related (was green in previous regression) |
| `test_word_factory.py` full (27 tests) | **PARTIAL** | Only WF-12 isolation run (2/2 OK); full 27-test module not re-run in this session |
