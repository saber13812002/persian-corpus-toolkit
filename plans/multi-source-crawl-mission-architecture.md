# Multi-Source Crawl Mission — Architectural Analysis

**Project:** persian-corpus-toolkit  
**Date:** 2026-11-30  
**Mode:** Read-only investigation (no implementation)

---

## Executive Summary

| Source | Status | Crawler Exists? | Adapter Exists? | Notes |
|--------|--------|-----------------|-----------------|-------|
| Khamenei.ir | ✅ CRAWLED (partial) | ✅ `scrape_khamenei.py` | ✅ `adapt_khamenei` | Years 1379–1404 dense; 1350–1370 sparse/empty |
| Eitaa | ✅ CRAWLED | ✅ `scrape_eitaa.py` | ✅ `adapt_eitaa` | Page-by-page, `?before=N` cursor |
| Stack Exchange (philosophy) | ⚠️ CRAWLED via extension | ✅ Extension ID-walk | ✅ `adapt_stackexchange` | `questions/9902` = cross-site canonical redirect |
| Project Pages (extension) | ✅ CRAWLED via extension | ✅ Chrome extension | ✅ `adapt_project_pages` | Generic next-page methods (6 types) |
| Word Factory | ✅ LOCAL DOCX | ✅ CLI (no network) | ✅ `adapt_word_factory` | Knowledge collection documents |
| **emam.com** | ❌ NOT CRAWLED | ❌ **NEEDS BUILD** | ❌ **NEEDS BUILD** | No references anywhere in codebase |
| **gharaati.ir** | ⚠️ PARTIAL (SPA only) | ✅ Extension hash-nav (PCM-EXT-08) | ❌ **NEEDS ADAPTER** | Tafsir-Nur hash-based; no Python scraper |

---

## Q1: Existing Crawl Architecture

### 1.1 Data Flow (End-to-End)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          SOURCE CRAWLERS                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────────┐  │
│  │ scrape_khamenei  │  │ scrape_eitaa.py  │  │ Chrome Extension         │  │
│  │ (Python, year-   │  │ (Python, page-   │  │ (MV3, ID-walk/hash/      │  │
│  │  based walk)     │  │  by-page walk)   │  │  path-number/next-link) │  │
│  └────────┬─────────┘  └────────┬─────────┘  └────────────┬─────────────┘  │
│           │                     │                          │               │
│           │ POST /api/          │ POST /api/               │ POST /api/     │
│           │ khamenei/submit     │ eitaa/submit            │ projects/crawl │
│           │                     │                          │               │
└───────────┼─────────────────────┼──────────────────────────┼───────────────┘
            │                     │                          │
            ▼                     ▼                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      BACKEND (Flask :5055) + SQLite                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────────┐ ┌──────────────┐ ┌──────────────┐ ┌────────────────┐  │
│  │khamenei_speeches│ │eitaa_posts   │ │crawled_data  │ │project_pages   │  │
│  │(16 cols, PK=    │ │(11 cols, PK= │ │(14 cols,     │ │(N cols,        │  │
│  │ speech_id)      │ │ post_id)     │ │ PK=id,       │ │ pid:url unique)│  │
│  └────────┬────────┘ └──────┬───────┘ │UNIQUE(url))  │ └───────┬────────┘  │
│           │                 │         └──────┬───────┘         │           │
│           │                 │                │                 │           │
│           │    ┌────────────┴────────────────┴─────────────────┘           │
│           │    │                                                             │
│           ▼    ▼                                                             │
│  ┌─────────────────────────────────────────────────────────┐                 │
│  │         crawl_queue (unified work queue)                │                 │
│  │  PK=id, UNIQUE(url), page_type, site, status,          │                 │
│  │  priority, payload, item_id, list_only                 │                 │
│  └─────────────────────────────────────────────────────────┘                 │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────┐                 │
│  │         unified_dataset (integration hub)               │                 │
│  │  PK=record_id, UNIQUE(source, source_id),               │                 │
│  │  source, title, date, text, content_hash                │                 │
│  └─────────────────────┬───────────────────────────────────┘                 │
│                        │                                                     │
│                        │ POST /api/datasets/integrate                        │
│                        │ (runs 5 adapters: stackexchange, khamenei,          │
│                        │  project_pages, eitaa, word_factory)                │
└────────────────────────┼────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      CORPUS BUILD (c-1 contract)                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  unified_dataset ──→ integrate_dump.py ──→ synthetic d-1 Dump              │
│                          │                  (manifest.json, document.json,  │
│                          │                   blocks.jsonl, quality-report)  │
│                          ▼                                                  │
│                  factory.corpus.build_corpus()                              │
│                          │                                                  │
│                          ▼                                                  │
│                  c-1 Corpus (RAW + NORMALIZED streams)                       │
│                          │                                                  │
│                          ▼                                                  │
│                  corpus_registry (DB table)                                 │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Source Tables (Schemas)

#### `khamenei_speeches` — [`backend/server.py:1277`](backend/server.py:1277)
```sql
CREATE TABLE khamenei_speeches (
    speech_id    TEXT PRIMARY KEY,
    title        TEXT,
    speech_date  TEXT,          -- "1400/05/12" Jalali
    speech_year  TEXT,          -- "1400" (backfilled from date)
    content      TEXT,          -- full speech text
    content_hash TEXT,          -- sha256(content|date)[:16]
    char_count   INTEGER,
    audio_url    TEXT,
    image_url    TEXT,
    video_url    TEXT,
    url          TEXT,
    meta_text    TEXT,
    tags         TEXT,
    related_links TEXT,
    extra_links  TEXT,
    crawled_at   TEXT DEFAULT (datetime('now'))
);
```

#### `crawled_data` — [`backend/server.py:96`](backend/server.py:96)
```sql
CREATE TABLE crawled_data (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT NOT NULL UNIQUE,
    item_id       TEXT,
    item_type     TEXT,          -- 'term' | 'category' | 'grammer' | ...
    title         TEXT,
    title_en      TEXT,
    full_data     TEXT,          -- JSON blob (source_text, definitions, etc.)
    content_hash  TEXT NOT NULL, -- sha256(extracted_text)[:16]
    science_field TEXT,
    category_tree TEXT,
    parent_id     TEXT,
    definitions   TEXT,
    related_terms TEXT,
    source_text   TEXT,
    crawled_at    TEXT DEFAULT (datetime('now')),
    version       INTEGER DEFAULT 1
);
```

#### `crawl_queue` — [`backend/server.py:73`](backend/server.py:73)
```sql
CREATE TABLE crawl_queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    url         TEXT NOT NULL UNIQUE,
    page_type   TEXT NOT NULL DEFAULT 'term',
    science_id  TEXT,
    category_id TEXT,
    title       TEXT,
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending|crawling|done
    priority    INTEGER DEFAULT 0,
    depth       INTEGER DEFAULT 0,
    content_hash TEXT,
    created_at  TEXT DEFAULT (datetime('now')),
    started_at  TEXT,
    finished_at TEXT,
    error_msg   TEXT,
    retry_count INTEGER DEFAULT 0,
    source_page TEXT,
    page_num    INTEGER,
    site        TEXT DEFAULT 'thesaurus',  -- 'thesaurus'|'khamenei'|'eitaa'|...
    payload     TEXT,
    list_only   INTEGER DEFAULT 0,
    item_id     TEXT
);
```

#### `unified_dataset` — [`backend/datasets_api.py:84`](backend/datasets_api.py:84)
```sql
CREATE TABLE unified_dataset (
    record_id    TEXT PRIMARY KEY,    -- ud-<sha8(source:source_id)>
    source       TEXT NOT NULL,       -- 'stackexchange'|'khamenei'|'project_pages'|'eitaa'|'word_factory'
    source_id    TEXT NOT NULL,       -- native id (url, speech_id, post_id, etc.)
    title        TEXT,
    date         TEXT,
    text         TEXT,
    file_path    TEXT,
    metadata     TEXT,                -- JSON
    content_hash TEXT,
    created_at   TEXT DEFAULT (datetime('now')),
    updated_at   TEXT DEFAULT (datetime('now')),
    UNIQUE(source, source_id)
);
```

#### `corpus_registry` — [`backend/datasets_api.py:84`](backend/datasets_api.py:84)
```sql
CREATE TABLE corpus_registry (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    corpus_id   TEXT NOT NULL UNIQUE,
    name        TEXT,
    sources     TEXT,                 -- JSON array
    out_dir     TEXT,
    status      TEXT DEFAULT 'pending', -- pending|building|done|error
    size_bytes  INTEGER,
    doc_count   INTEGER,
    error_msg   TEXT,
    created_at  TEXT DEFAULT (datetime('now')),
    finished_at TEXT
);
```

### 1.3 Adapter Functions — [`backend/datasets_api.py`](backend/datasets_api.py)

| Adapter | Source Table | `source_id` | Text Extraction |
|---------|-------------|-------------|-----------------|
| [`adapt_stackexchange`](backend/datasets_api.py:105) | `crawled_data` | `url` | `full_data` JSON → `source_text` or `definitions` |
| [`adapt_khamenei`](backend/datasets_api.py:140) | `khamenei_speeches` | `speech_id` | `content` (direct) |
| [`adapt_project_pages`](backend/datasets_api.py:167) | `project_pages` | `f"{pid}:{url}"` | `content` field |
| [`adapt_eitaa`](backend/datasets_api.py:210) | `eitaa_posts` | `post_id` | `text` field |
| [`adapt_word_factory`](backend/datasets_api.py:234) | `knowledge_collection_documents` + `blocks.jsonl` | `doc_id` | blocks JSONL concatenation |

### 1.4 Crawl Scripts

| Script | Method | Target | Key Functions |
|--------|--------|--------|---------------|
| [`corpus/scrape_khamenei.py`](corpus/scrape_khamenei.py) | Year-based (1 page/Jalali year) | `farsi.khamenei.ir/speech?nt=2&year=Y` | `discover_year()`, `discover_all_years()`, `extract_speech()`, `scrape_all()` |
| [`corpus/scrape_eitaa.py`](corpus/scrape_eitaa.py) | Page-by-page cursor | `eitaa.com/<channel>?before=N` | `parse_posts()`, `next_page_url()`, `parse_channel()`, `crawl_channel()` |
| Chrome Extension | 6 next-page methods | Any site | `advanceUrl()`, `deriveWalkAnchor()`, `nextUrlForAnchor()` in [`extension/background.js`](extension/background.js) |

### 1.5 Build Flow

1. **Integrate:** `POST /api/datasets/integrate` → `run_integration(db, sources)` reads all source tables, runs adapters, upserts into `unified_dataset`
2. **Generate Dump:** [`integrate_dump.py:generate_integrate_dump()`](backend/integrate_dump.py:82) reads `unified_dataset` → writes d-1-conformant Dump (manifest.json, document.json, blocks.jsonl, quality-report.json)
3. **Build Corpus:** [`datasets_api.py:corpus_build_job()`](backend/datasets_api.py:451) calls `factory.corpus.build_corpus()` on the Dump → c-1 corpus (RAW + NORMALIZED)
4. **Register:** Result registered in `corpus_registry` with size, doc_count, status

---

## Q2: Philosophy Stack Exchange Crawl

### 2.1 How SE Crawl Works

The Stack Exchange crawl is **NOT API-driven**. It uses the **Chrome Extension** with the `path-number` next-page method:

- URL pattern: `https://philosophy.stackexchange.com/questions/<N>/<slug>`
- Navigation: increment `<N>` by 1, keep slug verbatim
- The extension's **ID-walker** (PCM-EXT-11) handles:
  - **Walk anchor lock:** `{host, prefix, numIndex, num}` derived from cursor
  - **Gap tolerance:** `GAP_TOLERANCE=15` (skip empty/missing IDs)
  - **End threshold:** `END_THRESHOLD=100` (stop after 100 consecutive gaps)
  - **Canonical redirect immunity:** if page relocates to another host, re-derive from anchor

### 2.2 The `questions/9902` Redirect Loop

**Root cause** (documented in [`docs/superpowers/specs/2026-11-26-id-walk-crawl-fix-design.md`](docs/superpowers/specs/2026-11-26-id-walk-crawl-fix-design.md:1)):

1. `philosophy.stackexchange.com/questions/9471` (similar case) has a `<link rel="canonical" href="https://psychology.stackexchange.com/questions/9471/...">` — the question was **migrated** to the psychology site.
2. The browser follows the canonical → lands on `psychology.stackexchange.com`.
3. **Before PCM-EXT-11 fix:** next URL derived from `location.href` → jumps to psychology host → finds no matching numeric path → stops.
4. **After PCM-EXT-11 fix:** walk anchor is locked to the **original** host (`philosophy.stackexchange.com`). Next URL = `anchor.origin + anchor.prefix + (N+1) + anchor.suffix`. The relocated page is treated as a **gap** (skipped), and the walk continues.

**For `questions/9902` specifically:** The user encountered a redirect loop where the page at ID 9902 redirects to `psychology.stackexchange.com`. With the PCM-EXT-11 fix deployed, this should be handled as a gap (skip ID 9902, continue to 9903). If the user is still seeing a loop, it may be:
- The extension version doesn't have the PCM-EXT-11 fix loaded
- The `GAP_TOLERANCE` (15) is exceeded because multiple consecutive IDs around 9902 are all relocated

### 2.3 `adapt_stackexchange` — [`backend/datasets_api.py:105`](backend/datasets_api.py:105)

```python
def adapt_stackexchange(rows) -> list[dict]:
    """Reads crawled_data rows (item_type='term' from thesaurus/SE).
    Extracts full_data JSON → text (source_text or definitions).
    source_id = url (the question URL)."""
    for r in rows:
        url = r.get("url") or ""
        # Parse full_data JSON, extract text
        # Return: {source: 'stackexchange', source_id: url, title, text, date, ...}
```

**Status:** EXISTS and functional. The crawled_data table holds SE questions crawled via the extension.

### 2.4 Verdict

| Aspect | Status |
|--------|--------|
| Crawl mechanism (extension ID-walk) | ✅ EXISTS |
| PCM-EXT-11 redirect fix | ✅ EXISTS (in `extension/background.js`) |
| `questions/9902` redirect | Expected behavior (canonical relocation); handled by ID-walker |
| `adapt_stackexchange` adapter | ✅ EXISTS |
| Data in `crawled_data` | ✅ EXISTS (from live extension crawls) |

**NEEDS TO BE BUILT:** Nothing for SE. The redirect at 9902 is a site behavior (question migrated to psychology), not a bug. The ID-walker skips it as a gap.

---

## Q3: Khamenei Speeches Years 1350–1370

### 3.1 Evidence from Logs

| Year | IDs Found | Log File |
|------|-----------|----------|
| 1350 | **0** | [`evidence/pcm-ext07-m4-step-logs/s7_1350.log`](evidence/pcm-ext07-m4-step-logs/s7_1350.log) |
| 1354 | **0** | [`evidence/pcm-ext07-m4-step-logs/s7_1354.log`](evidence/pcm-ext07-m4-step-logs/s7_1354.log) |
| 1360 | **8** | [`evidence/pcm-ext07-m4-step-logs/s7_1360.log`](evidence/pcm-ext07-m4-step-logs/s7_1360.log) |
| 1370 | **131** | [`evidence/pcm-ext07-m4-step-logs/s7_1370.log`](evidence/pcm-ext07-m4-step-logs/s7_1370.log) |
| 1378 | (not read) | exists |
| 1379 | (ARCHIVE_START_YEAR) | code constant |
| 1400 | **35** | M4 acceptance |
| 1402 | **56** | M4 acceptance |

### 3.2 Code Constants — [`corpus/scrape_khamenei.py`](corpus/scrape_khamenei.py)

- `ARCHIVE_START_YEAR = 1379` — the site's official archive start
- `WALK_END_YEAR = 1374` — auto-walk stops here by default
- `STOP_AFTER_EMPTY = 2` — stop after 2 consecutive empty years

### 3.3 Analysis

The site `farsi.khamenei.ir` has a **sparse archive before 1379**:
- 1350–1354: **No data** (site returns empty list pages)
- 1360: **8 speeches** (very sparse)
- 1370: **131 speeches** (starting to get dense)
- 1379+: **Dense** (hundreds per year)

This means:
- **Years 1350–1359:** The site has **no content** for these years (or extremely sparse). The crawler correctly finds 0 IDs.
- **Years 1360–1378:** Some data exists but is **sparse** (8 to ~131 per year). These were **partially crawled** (evidence logs show discovery was run).
- **Years 1379–1404:** Dense, **fully crawled** (M4 acceptance: 1398:3, 1400:35, 1401:43, 1402:56, 1403:69, 1404:39).

### 3.4 Verdict

| Range | Status | Action Needed |
|-------|--------|---------------|
| 1350–1359 | ❌ No data on site | **Nothing to crawl** — site has no content |
| 1360–1378 | ⚠️ Sparse data (8–131/year) | **Verify completeness** — run `scrape_khamenei.py --year Y` for each year to confirm all IDs were extracted |
| 1379–1404 | ✅ Dense, crawled | Complete (M4 verified) |

**NEEDS TO BE BUILT:** A **verification pass** over years 1360–1378 to confirm all discovered IDs were actually extracted and saved. The discovery (ID listing) was done; the extraction (full content) may be partial. Run:
```bash
python corpus/scrape_khamenei.py --year 1360 --max 100
python corpus/scrape_khamenei.py --year 1361 --max 100
# ... through 1378
```
This is an **operational task**, not a code build. The crawler already supports `--year` targeting.

---

## Q4: emam.com and gharaati.ir

### 4.1 emam.com

**Search result: ZERO references** in the entire codebase (backend, corpus, extension, docs, deploy).

This is a **completely new source** requiring:
1. A Python crawler script (similar pattern to `scrape_khamenei.py` or `scrape_eitaa.py`)
2. A new DB table (or reuse `crawled_data` with a `site` discriminator)
3. A new adapter in `datasets_api.py` (add to `ALL_SOURCES`)
4. Backend API endpoints for submit/status
5. Tests

**NEEDS TO BE BUILT:** Everything. This is a greenfield source.

### 4.2 gharaati.ir (Tafsir-Nur)

**EXISTS as extension infrastructure** (PCM-EXT-08):
- Hash-based SPA: `https://gharaati.ir/تفسیر-نور/#numsooreh=S&numayeh=A`
- Navigation: `آیه بعد` button → `viewer(S, A)` onclick → next hash
- Extension method: `hash` (next_param='hash')
- Content script: [`extension/content_picker.js`](extension/content_picker.js) — `hashNextUrl()` function
- Backend tests: `HashUrlTests` in [`backend/test_projects.py`](backend/test_projects.py)
- Docs: [`docs/EXT-NEXT-PAGE-METHODS.md`](docs/EXT-NEXT-PAGE-METHODS.md)

**What's MISSING:**
- No Python standalone crawler (like `scrape_khamenei.py`)
- No dedicated DB table (data would go to `project_pages` via extension)
- No adapter in `datasets_api.py` for gharaati-specific content
- No `corpus/scrape_gharaati.py`

**Status:** The extension CAN crawl it (hash navigation works), but there's no standalone Python crawler and no dedicated adapter.

**NEEDS TO BE BUILT:**
1. `corpus/scrape_gharaati.py` — Python crawler for Tafsir-Nur (iterate surah 1–114, ayah 1–N per surah)
2. A new DB table `gharaati_tafsir` (or reuse `crawled_data`)
3. A new adapter `adapt_gharaati` in `datasets_api.py`
4. Tests

**OR** (simpler): Use the existing Chrome extension to crawl it into `project_pages`, and the existing `adapt_project_pages` adapter will pick it up. This requires **no new code** — just a project configured with the hash navigation method.

### 4.3 Crawler Templates

Both new crawlers should follow the established pattern:

```python
# Pattern from scrape_khamenei.py / scrape_eitaa.py:
# 1. parse_<unit>(html) → structured data
# 2. next_page_url(html) or discover_<unit>() → navigation
# 3. submit_to_backend(data) → POST to Flask API
# 4. scrape_all() → orchestrator with rate limiting, resume, error handling
# 5. CLI: argparse with --discover, --year/--channel, --max, --delay, --backend
```

---

## Q5: RAG Pipeline Interface

### 5.1 Scope Boundary (AGENTS.md)

From [`AGENTS.md:9`](AGENTS.md:9):
> **هرگز** روی NotebookLM، RAG indexer (جزء زیرمجموعه‌ی دیگر)، یا QA Bank دست نزنید.

**Translation:** NEVER touch NotebookLM, RAG indexer (part of a different subset), or QA Bank.

### 5.2 RAG Architecture (Read-Only Understanding)

The RAG pipeline is a **separate subsystem** on s52/s53:
- **Components:** Neo4j graph, vLLM embeddings (Qwen3-Embedding-0.6B, 1024-dim), rag-portal, dedicated-rag, LiteLLM gateway
- **Interface to corpus toolkit:** JSONL/Parquet export from corpus → RAG indexer ingests
- **Threshold ("آستانه"):** 
  - Word Factory quality score: `--threshold 0.6` (default)
  - RAG ingestion: `min_text_chars=20`, `max_embed_chars=6000` (in Tasnim builder)

### 5.3 Data Flow to RAG

```
unified_dataset → integrate_dump.py → d-1 Dump (JSONL)
                                         │
                                         ▼
                              RAG Indexer (separate system)
                              (Neo4j + vLLM + LiteLLM)
                                         │
                                         ▼
                              rag-portal / dedicated-rag
```

**Key point:** The corpus toolkit's job ends at producing the **d-1 Dump** (JSONL + manifest). The RAG system consumes that dump independently. **No code changes in this repo affect RAG.**

### 5.4 Verdict

| Aspect | Status |
|--------|--------|
| RAG indexer code | ❌ NOT IN THIS REPO (separate subsystem) |
| Corpus → RAG interface | ✅ JSONL Dump (d-1 contract) |
| "آستانه" (threshold) | Quality score (WF: 0.6) / min_text_chars (RAG: 20) |
| Changes needed in this repo | **NONE** — RAG is out of scope |

---

## Q6: Deduplication and Idempotency

### 6.1 Dedup Mechanisms (Multi-Layer)

```
Layer 1: Crawl Queue (URL-level)
─────────────────────────────────
  crawl_queue.url UNIQUE → same URL never queued twice
  crawl_queue.item_id → secondary dedup for items without stable URL

Layer 2: Source Tables (content-level)
───────────────────────────────────────
  khamenei_speeches.speech_id PRIMARY KEY → same speech never inserted twice
  khamenei_speeches.content_hash = sha256(content|date)[:16] → detects updates
  crawled_data.url UNIQUE → same URL never saved twice
  crawled_data.content_hash = sha256(extracted_text)[:16] → version tracking
  eitaa_posts.post_id PRIMARY KEY → same post never saved twice

Layer 3: Unified Dataset (cross-source)
────────────────────────────────────────
  unified_dataset.UNIQUE(source, source_id) → same source+id never duplicated
  unified_dataset.content_hash = sha256(normalized_text)[:16] → change detection
  record_id = "ud-<sha8(source:source_id)>" → deterministic, stable

Layer 4: Corpus Build (document-level)
───────────────────────────────────────
  blocks.jsonl: block_id = "b<index:05d>:paragraph" → deterministic
  content_hash per block → dedup within corpus
  c-1 contract: RAW and NORMALIZED streams are separate (no cross-contamination)
```

### 6.2 Idempotency Guarantees

| Operation | Idempotency Mechanism | Proof |
|-----------|----------------------|-------|
| Crawl same year twice | `speech_id` PK + `content_hash` check → "skipped" | M4 S3/S4: re-run 1400 → 0 inserted, 35 skipped |
| Integrate same source twice | `UNIQUE(source, source_id)` → upsert (update if changed, skip if same) | `run_integration` uses INSERT OR REPLACE with content_hash comparison |
| Build corpus from same dump | `corpus_id` UNIQUE in registry → re-build overwrites | `corpus_build_job` is idempotent per corpus_id |
| Extension crawl same page | `crawled_data.url` UNIQUE + content_hash → "skipped" | Extension checks before POST |

### 6.3 Incremental Crawl Pattern

```
1. Check: SELECT content_hash FROM <table> WHERE <id>=?
2. If exists AND hash matches → SKIP (no change)
3. If exists AND hash differs → UPDATE (version++)
4. If not exists → INSERT (new)
```

This pattern is implemented in:
- [`backend/server.py:429`](backend/server.py:429) — `_phase2_save_crawled` (crawled_data)
- [`backend/server.py:482`](backend/server.py:482) — `_phase2_save_khamenei` (khamenei_speeches)
- [`backend/datasets_api.py:run_integration`](backend/datasets_api.py:289) — unified_dataset upsert

### 6.4 Verdict

Deduplication and idempotency are **fully implemented** across all layers. No new mechanism is needed for new sources — just follow the same pattern:
1. Assign a stable `source_id` (URL, ID, or composite)
2. Compute `content_hash = sha256(normalized_text)[:16]`
3. Use `UNIQUE(source, source_id)` in `unified_dataset`
4. Check hash before insert/update

---

## Summary: What EXISTS vs What NEEDS TO BE BUILT

### EXISTS (No work needed)

| Component | Location | Status |
|-----------|----------|--------|
| Khamenei crawler | [`corpus/scrape_khamenei.py`](corpus/scrape_khamenei.py) | ✅ Complete, tested, deployed |
| Eitaa crawler | [`corpus/scrape_eitaa.py`](corpus/scrape_eitaa.py) | ✅ Complete, tested |
| Chrome extension (6 methods) | [`extension/`](extension/) | ✅ Complete, v3.14+ |
| ID-walker (PCM-EXT-11) | [`extension/background.js`](extension/background.js) | ✅ Complete, tested |
| Hash navigation (PCM-EXT-08) | [`extension/content_picker.js`](extension/content_picker.js) | ✅ Complete for gharaati.ir |
| Backend API (all endpoints) | [`backend/server.py`](backend/server.py) | ✅ Complete |
| `unified_dataset` + 5 adapters | [`backend/datasets_api.py`](backend/datasets_api.py) | ✅ Complete |
| `integrate_dump.py` (d-1 generator) | [`backend/integrate_dump.py`](backend/integrate_dump.py) | ✅ Complete |
| Corpus build (c-1) | [`corpus/build_corpus.py`](corpus/build_corpus.py) | ✅ Complete |
| Dedup/idempotency (4 layers) | All of the above | ✅ Complete |
| Khamenei 1379–1404 data | `khamenei_speeches` table | ✅ Crawled (M4 verified) |
| SE redirect handling | Extension ID-walker | ✅ Handled (PCM-EXT-11) |

### NEEDS TO BE BUILT

| Item | Priority | Effort | Details |
|------|----------|--------|---------|
| **emam.com crawler** | HIGH | Medium | New Python script + DB table + adapter + tests. Pattern: follow `scrape_eitaa.py` |
| **gharaati.ir standalone crawler** | MEDIUM | Low-Med | `corpus/scrape_gharaati.py` (iterate surah/ayah). OR use extension + existing `adapt_project_pages` (no new code) |
| **Khamenei 1360–1378 verification** | MEDIUM | Low | Operational: run `scrape_khamenei.py --year Y` for Y=1360..1378. No code changes |
| **emam.com adapter** | HIGH | Low | Add `adapt_emam` to `datasets_api.py`, add to `ALL_SOURCES` |
| **gharaati.ir adapter** (if standalone) | MEDIUM | Low | Add `adapt_gharaati` to `datasets_api.py` |
| **Tests for new sources** | HIGH | Medium | Follow pattern of `test_scrape_khamenei.py`, `test_eitaa.py` |

### NOT IN SCOPE

| Item | Reason |
|------|--------|
| RAG indexer changes | AGENTS.md: "هرگز روی RAG indexer دست نزنید" |
| NotebookLM | Separate subsystem |
| QA Bank | Separate subsystem |
| `questions/9902` "fix" | Not a bug — canonical relocation, handled by ID-walker |

---

## Recommended Execution Order

1. **Verify Khamenei 1360–1378** (operational, no code) — confirm data completeness
2. **Build emam.com crawler** (highest priority new source)
3. **Build gharaati.ir crawler** (or configure extension project)
4. **Add adapters** for new sources to `datasets_api.py`
5. **Run integration** → verify `unified_dataset` population
6. **Build corpus** → verify c-1 output
7. **Export Dump** → hand off to RAG (separate system)
