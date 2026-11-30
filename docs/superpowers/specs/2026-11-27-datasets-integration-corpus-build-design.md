# Datasets Integration + Standard Corpus Build (design)

## 1. Intent / why

Two jobs are missing from the pipeline between "raw crawl" and "standard corpus (c-1)":

1. **Datasets Integration Job** — aggregates all collected records from every
   source (Stack Exchange philosophy, imam.com/khamenei, qaraati, beyanat
   1350–1370, Ghaemiyeh Word files, Eitaa posts) into ONE unified,
   idempotent, deduplicated dataset visible in a new "Datasets" section.
2. **Standard Corpus Build Job** — transforms the unified dataset into the
   existing c-1 corpus contract (`factory/corpus.py`), registers it in the
   Corpora list (backend + UI), with job status tracking.

## 2. What exists today (recon findings)

### Source tables (where collected data lives)

| Table | Source | Key fields |
|-------|--------|------------|
| `crawled_data` | The Stack Exchange philosophy crawl (via thesaurus pipeline) | `url`, `title`, `title_en`, `full_data` (JSON), `definitions`, `source_text`, `content_hash`, `science_field`, `category_tree` |
| `khamenei_speeches` | imam.com / farsi.khamenei.ir | `speech_id`, `title`, `speech_date`, `speech_year`, `content`, `content_hash`, `char_count`, `audio_url`, `image_url`, `video_url`, `url`, `tags` |
| `project_pages` | Generic crawl (any project: qaraati, beyanat, tasnim, etc.) | `project_id`, `url`, `values_json`, `content_hash`, `captured_at` |
| `eitaa_posts` | Eitaa channel | `post_id`, `username`, `text`, `media`, `date`, `url` |
| `knowledge_collection_documents` | Ghaemiyeh Word files (via Word Factory) | `document_id`, `collection_id`, `file_name`, `sha256`, `status`, `out_dir` (points to factory output) |

### Existing corpus structure (c-1, `factory/corpus.py`)

- Input: list of **Dump dirs** (each with `dump-manifest.json` + `blocks.jsonl`).
- Output: `corpus-manifest.json` + `raw.jsonl` + `normalized.jsonl` +
  `raw.unique.jsonl` + `normalized.unique.jsonl` + `corpus-data.zip` +
  `hf-package/`.
- Contract: `CORPUS_VERSION = "c-1"`, deterministic, idempotent, no DB/network.
- Each block record: `record_id`, `block_id`, `block_index`, `type`,
  `raw_text`, `normalized_text`, `norm_version`, `content_hash`, `provenance`,
  `document`.

### Existing job/queue model (`knowledge_api.py`)

- `knowledge_jobs` table: `job_id`, `job_key` (unique), `kind`, `collection_id`,
  `batch_id`, `status` (pending/running/succeeded/failed/interrupted),
  `progress`, `total`, `idempotency_key`, `created_at`, `updated_at`, `error`.
- `_submit_job()` — idempotent submission (same `idempotency_key` → same job).
- `_start_worker()` — spawns daemon thread running `_job_worker()`.
- `_job_progress()` — updates progress/stage.
- Job kinds registered in `_JOB_KINDS` dict.

### Existing Corpora UI

- `GET /api/corpus/list` — lists file-based artifacts from
  `corpus/output/*` (legacy) + `data/tasnim/<root>/{corpus,datasets,dumps}/`
  (versioned tasnim). Returns `{files: [{name, size, entries, description, ...}]}`.
- `dashboard/index.html` tab "📦 پیکره‌ها" renders this list.

### What does NOT exist

- No "Datasets" section in the UI or API.
- No unified/integrated dataset table.
- No corpus registry table (corpora are file-based, not DB-tracked).
- No integration job or corpus-build job in the job system.

## 3. Design

### 3.1 New DB tables (additive — `ALTER TABLE` / `CREATE TABLE IF NOT EXISTS`)

#### `unified_dataset` — the integrated dataset (Job 1 output)

```sql
CREATE TABLE IF NOT EXISTS unified_dataset (
    record_id      TEXT PRIMARY KEY,   -- deterministic: ud-<sha8(source:url|id)>
    source         TEXT NOT NULL,      -- 'stackexchange' | 'khamenei' | 'project_pages' | 'eitaa' | 'word_factory'
    source_id      TEXT NOT NULL,      -- native id in source table (url, speech_id, post_id, etc.)
    title          TEXT,
    date           TEXT,               -- ISO 8601 or Jalali string (normalized if possible)
    text           TEXT,               -- main content (full text / definitions / content)
    file_path      TEXT,               -- relative path to source file (for Word Factory)
    metadata       TEXT,               -- JSON: source-specific extra fields
    content_hash   TEXT NOT NULL,      -- sha256(text)[:16] — dedup key
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_ud_source ON unified_dataset(source);
CREATE INDEX IF NOT EXISTS idx_ud_hash ON unified_dataset(content_hash);
```

**Idempotency**: `UNIQUE(source, source_id)` + `INSERT OR IGNORE` (or
upsert on `content_hash` change → update). Re-running the job on the same
source data creates **zero** new rows; changed content updates the row.

**Dedup**: `content_hash = sha256(text)[:16]`. Records with the same
`content_hash` but different `(source, source_id)` are NOT merged — they are
distinct records from different sources. Dedup within the same source is
handled by the `UNIQUE(source, source_id)` constraint. Cross-source dedup is
reported (count) but not enforced (a passage may legitimately appear in both
a speech and a Q&A).

#### `unified_dataset_runs` — integration job runs (audit + report)

```sql
CREATE TABLE IF NOT EXISTS unified_dataset_runs (
    run_id         TEXT PRIMARY KEY,  -- udr-<sha8(timestamp+sources)>
    sources        TEXT NOT NULL,     -- JSON array of source names
    total_input    INTEGER NOT NULL,
    added          INTEGER NOT NULL,
    updated        INTEGER NOT NULL,
    duplicates     INTEGER NOT NULL,  -- same content_hash already present
    rejected       INTEGER NOT NULL,  -- failed validation
    errors         INTEGER NOT NULL,  -- per-record exceptions
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL DEFAULT 'running'  -- running / succeeded / failed
);
```

#### `corpus_registry` — DB-backed corpus list (Job 2 output)

```sql
CREATE TABLE IF NOT EXISTS corpus_registry (
    corpus_id      TEXT PRIMARY KEY,  -- crp-<sha8(dataset_version+timestamp)>
    name           TEXT NOT NULL,
    corpus_version TEXT NOT NULL,     -- "c-1"
    status         TEXT NOT NULL,     -- building / ready / failed
    record_count   INTEGER,
    char_count     INTEGER,
    file_count     INTEGER,
    total_size     INTEGER,           -- bytes
    out_dir        TEXT,              -- absolute path to corpus output
    manifest_sha256 TEXT,             -- sha256 of corpus-manifest.json
    sources        TEXT,              -- JSON: which unified_dataset sources fed this
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
```

This table is what the Corpora list UI reads (alongside the existing
file-based tasnim artifacts).

### 3.2 Source adapters (pure functions, no DB write)

Each adapter reads from one source table and yields normalized records:

```python
def adapt_stackexchange(rows) -> Iterator[dict]:
    """crawled_data rows where source='thesaurus' (Stack Exchange philosophy).
    title, text=full_data (parsed JSON → source_text or definitions),
    date=crawled_at, source='stackexchange', source_id=url."""

def adapt_khamenei(rows) -> Iterator[dict]:
    """khamenei_speeches rows.
    title, text=content, date=speech_date, source='khamenei', source_id=speech_id."""

def adapt_project_pages(rows, projects) -> Iterator[dict]:
    """project_pages rows (qaraati, beyanat, tasnim, etc.).
    title=values_json['title'] (or project name), text=concatenated values,
    date=captured_at, source='project_pages', source_id=f'{project_id}:{url}'."""

def adapt_eitaa(rows) -> Iterator[dict]:
    """eitaa_posts rows.
    title=first 60 chars of text, text=text, date=date, source='eitaa', source_id=post_id."""

def adapt_word_factory(rows) -> Iterator[dict]:
    """knowledge_collection_documents with status='succeeded' + out_dir.
    Reads blocks.jsonl from out_dir, yields one record per block.
    title=document metadata, text=raw_text, source='word_factory', source_id=file_id:block_id."""
```

All adapters are **pure** (input rows → output dicts) and **testable** in
isolation with fixture data.

### 3.3 Job 1: Datasets Integration

**Endpoint**: `POST /api/datasets/integrate` (auth required)

**Request body** (optional): `{"sources": ["stackexchange", "khamenei", ...]}`
— omit to integrate ALL sources.

**Execution** (synchronous for now — dataset is in local SQLite, fast):
1. For each source adapter: read all rows from the source table.
2. For each row: normalize → compute `record_id` + `content_hash`.
3. `INSERT OR IGNORE` into `unified_dataset`. If row exists:
   - if `content_hash` changed → `UPDATE` (count as "updated").
   - if unchanged → skip (count as "duplicate").
4. Per-record try/except: log error, increment `errors`, continue.
5. Write a `unified_dataset_runs` row with the full report.
6. Return the report JSON.

**Response**:
```json
{
  "ok": true,
  "run_id": "udr-abc12345",
  "report": {
    "total_input": 52341,
    "added": 48200,
    "updated": 120,
    "duplicates": 3800,
    "rejected": 5,
    "errors": 3,
    "by_source": {
      "stackexchange": {"input": 12000, "added": 11500, "duplicates": 500},
      "khamenei": {"input": 9000, "added": 9000, "duplicates": 0},
      ...
    }
  }
}
```

**Idempotency guarantee**: running the job twice with the same source data
→ second run: `added=0`, `updated=0`, `duplicates=total_input`.

**GET /api/datasets** — list the unified dataset with pagination + filters
(source, search) + stats (total records, by_source counts, last_run).

**GET /api/datasets/runs** — list integration runs (audit trail).

### 3.4 Job 2: Standard Corpus Build (c-1)

**Challenge**: `factory/corpus.py` `build_corpus()` expects **Dump dirs**
(each with `dump-manifest.json` + `blocks.jsonl`). The unified dataset is a
flat SQLite table, not a set of Dump dirs.

**Solution**: An **intermediate "synthetic Dump" generator** that reads the
`unified_dataset` table and writes a temporary Dump dir conforming to d-1,
then calls the existing `build_corpus()`.

#### `backend/factory/integrate_dump.py` (new module)

```python
def generate_dump_from_dataset(db_path, out_dir, sources=None) -> str:
    """Read unified_dataset, write a d-1-conformant Dump dir.
    
    Creates:
      <out_dir>/dump-manifest.json  (valid per d-1: V1..V11)
      <out_dir>/blocks.jsonl        (one line per unified_dataset record)
    
    Each block record maps:
      block_id       = record_id
      block_index    = rowid
      type           = 'paragraph'
      raw_text       = text
      normalized_text = text  (no normalization — raw == normalized for now)
      norm_version   = "none"
      content_hash   = content_hash
      provenance     = {source, source_id, file_path, metadata}
      document       = {title, language='fa'}
    
    The dump-manifest.json carries:
      integrity.input_sha256 = sha256 of all text concatenated
      identifiers.file_id    = "ud-<sha8>"
      versions = {dump: "d-1", factory: "integrate/1.0"}
      quality = {status: "ok", quality_status: "ok"}
    """
```

This makes `validate_dump()` pass (V1..V11) because the manifest is
structurally identical to a Word Factory dump — just the provenance points
to the unified dataset instead of a DOCX.

#### Job worker: `_job_kind_dataset_corpus_build`

```python
def _job_kind_dataset_corpus_build(conn, job_id):
    """Job 2: unified_dataset → synthetic Dump → build_corpus (c-1).
    
    Steps:
    1. Generate synthetic Dump dir (temp, cleaned after).
    2. Call factory.corpus.build_corpus([dump_dir], out_dir).
    3. Register in corpus_registry (corpus_id, name, version, counts, out_dir).
    4. Cleanup temp dump dir.
    """
```

**Endpoint**: `POST /api/corpus/build` (auth required)

**Request body** (optional): `{"name": "پیکره جامع v1", "sources": [...]}`

**Response**: `{"ok": true, "job": {...}}` (202 — async job).

**GET /api/corpus/registry** — list corpora from `corpus_registry` table
(merged with existing file-based tasnim artifacts in `/api/corpus/list`).

### 3.5 UI changes

#### `dashboard/index.html` — new "📊 دیتاست‌ها" tab

- Nav button between "📦 پیکره‌ها" and "⏳ صف کراول".
- Shows: total records, by-source breakdown, last integration run report.
- "اجرای یکپارچه‌سازی" button → `POST /api/datasets/integrate`.
- Record list (paginated, filterable by source).
- Integration run history.

#### `dashboard/index.html` — enhanced "📦 پیکره‌ها" tab

- New section: "پیکره‌های ثبت‌شده (registry)" from `corpus_registry`.
- "ساخت پیکره استاندارد" button → `POST /api/corpus/build`.
- Job status polling (like the studio corpus build).
- Existing tasnim + legacy file listings remain below.

### 3.6 Tests

New test file: `backend/test_datasets_corpus.py`

| Test ID | What | Type |
|---------|------|------|
| DI-01 | Adapter: stackexchange rows → normalized records | unit |
| DI-02 | Adapter: khamenei rows → normalized records | unit |
| DI-03 | Adapter: project_pages → normalized records | unit |
| DI-04 | Adapter: eitaa → normalized records | unit |
| DI-05 | Adapter: word_factory blocks → normalized records | unit |
| DI-06 | Idempotency: run integrate twice → 0 added on second | integration |
| DI-07 | Dedup: same content_hash from different sources → both kept | integration |
| DI-08 | Error isolation: one bad record doesn't stop the job | integration |
| DI-09 | Report accuracy: added/updated/duplicates/errors match DB | integration |
| DC-01 | Synthetic dump: `validate_dump()` passes on generated dump | unit |
| DC-02 | `build_corpus()` on synthetic dump → valid c-1 output | integration |
| DC-03 | `corpus_registry` row created after successful build | integration |
| DC-04 | `GET /api/corpus/registry` returns the registered corpus | integration |
| DC-05 | Job idempotency: second `POST /api/corpus/build` → same job | integration |

### 3.7 Non-goals / constraints

- **No production deploy** — all changes are local (new tables, new
  endpoints, new UI tab). No migration of production data.
- **No change to existing c-1 contract** — `factory/corpus.py` is used
  as-is; the synthetic dump generator produces valid d-1 input.
- **No change to existing crawl APIs** — `project_pages`, `khamenei_speeches`,
  `eitaa_posts`, etc. are read-only for the integration job.
- **No network access** in the integration or corpus-build job.
- **Word Factory adapter** reads `blocks.jsonl` from the factory output dir
  (already on disk); it does NOT re-process DOCX files.

### 3.8 File list (new/modified)

| File | Action |
|------|--------|
| `backend/datasets_api.py` | NEW — integration job + dataset endpoints |
| `backend/factory/integrate_dump.py` | NEW — synthetic dump generator |
| `backend/server.py` | MODIFY — wire datasets_api + corpus registry into `/api/corpus/list` |
| `backend/knowledge_api.py` | MODIFY — add `_job_kind_dataset_corpus_build` + register |
| `dashboard/index.html` | MODIFY — add Datasets tab + enhance Corpora tab |
| `backend/test_datasets_corpus.py` | NEW — DI-01..DC-05 tests |
| `docs/PCM-DATASETS-CORPUS-REPORT.md` | NEW — 12-section final report |
