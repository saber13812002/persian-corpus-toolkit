# -*- coding: utf-8 -*-
"""datasets_api — Datasets Integration Job + Corpus Registry (PCM-DATASETS).

Provides:
- POST /api/datasets/integrate   — run the integration job (aggregate all sources)
- GET  /api/datasets             — list unified dataset (paginated, filterable)
- GET  /api/datasets/runs        — list integration runs (audit trail)
- POST /api/corpus/build         — build standard corpus (c-1) from unified dataset
- GET  /api/corpus/registry      — list registered corpora

New tables (additive):
- unified_dataset        — the integrated dataset
- unified_dataset_runs   — integration job audit
- corpus_registry        — DB-backed corpus list

All endpoints behind @require_auth (read-only dashboard namespace rule).
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import threading

from flask import jsonify, request

from auth import make_require_auth

# ---------------------------------------------------------------------------
# Schema (additive — called from server.init_db or on first access)
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS unified_dataset (
    record_id      TEXT PRIMARY KEY,
    source         TEXT NOT NULL,
    source_id      TEXT NOT NULL,
    title          TEXT,
    date           TEXT,
    text           TEXT,
    file_path      TEXT,
    metadata       TEXT,
    content_hash   TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_ud_source ON unified_dataset(source);
CREATE INDEX IF NOT EXISTS idx_ud_hash ON unified_dataset(content_hash);

CREATE TABLE IF NOT EXISTS unified_dataset_runs (
    run_id         TEXT PRIMARY KEY,
    sources        TEXT NOT NULL,
    total_input    INTEGER NOT NULL,
    added          INTEGER NOT NULL,
    updated        INTEGER NOT NULL,
    duplicates     INTEGER NOT NULL,
    rejected       INTEGER NOT NULL,
    errors         INTEGER NOT NULL,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL DEFAULT 'running'
);

CREATE TABLE IF NOT EXISTS corpus_registry (
    corpus_id      TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    corpus_version TEXT NOT NULL,
    status         TEXT NOT NULL,
    record_count   INTEGER,
    char_count     INTEGER,
    file_count     INTEGER,
    total_size     INTEGER,
    out_dir        TEXT,
    manifest_sha256 TEXT,
    sources        TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
"""

def ensure_datasets_schema(db):
    """Create tables if they don't exist (idempotent)."""
    db.executescript(SCHEMA)
    db.commit()


# ---------------------------------------------------------------------------
# Source adapters (pure functions: rows → normalized record dicts)
# ---------------------------------------------------------------------------

def _compute_record_id(source: str, source_id: str) -> str:
    """Deterministic record_id: ud-<sha8(source:source_id)>."""
    h = hashlib.sha256(f"{source}:{source_id}".encode("utf-8")).hexdigest()
    return f"ud-{h[:8]}"


def _content_hash(text: str) -> str:
    """sha256(text)[:16] — dedup key."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def adapt_stackexchange(rows) -> list[dict]:
    """crawled_data rows → normalized records (Stack Exchange philosophy)."""
    out = []
    for r in rows:
        url = r.get("url") or ""
        if not url:
            continue
        full_data = r.get("full_data") or ""
        text = full_data
        try:
            fd = json.loads(full_data)
            if isinstance(fd, dict):
                text = fd.get("source_text") or fd.get("definitions") or full_data
            elif isinstance(fd, list) and fd:
                text = str(fd)
        except (json.JSONDecodeError, TypeError):
            pass
        out.append({
            "source": "stackexchange",
            "source_id": url,
            "title": r.get("title") or r.get("title_en") or "",
            "date": r.get("crawled_at") or "",
            "text": text,
            "file_path": None,
            "metadata": json.dumps({
                "title_en": r.get("title_en"),
                "science_field": r.get("science_field"),
                "category_tree": r.get("category_tree"),
                "item_type": r.get("item_type"),
                "item_id": r.get("item_id"),
            }, ensure_ascii=False),
        })
    return out


def adapt_khamenei(rows) -> list[dict]:
    """khamenei_speeches rows → normalized records."""
    out = []
    for r in rows:
        sid = r.get("speech_id") or ""
        if not sid:
            continue
        out.append({
            "source": "khamenei",
            "source_id": sid,
            "title": r.get("title") or "",
            "date": r.get("speech_date") or r.get("speech_year") or "",
            "text": r.get("content") or "",
            "file_path": None,
            "metadata": json.dumps({
                "speech_year": r.get("speech_year"),
                "char_count": r.get("char_count"),
                "audio_url": r.get("audio_url"),
                "image_url": r.get("image_url"),
                "video_url": r.get("video_url"),
                "url": r.get("url"),
                "tags": r.get("tags"),
            }, ensure_ascii=False),
        })
    return out


def adapt_project_pages(rows, projects_map: dict) -> list[dict]:
    """project_pages rows → normalized records (qaraati, beyanat, tasnim, etc.).
    
    projects_map: {project_id: project_name}
    """
    out = []
    for r in rows:
        pid = r.get("project_id")
        url = r.get("url") or ""
        if not url:
            continue
        source_id = f"{pid}:{url}"
        values = {}
        try:
            values = json.loads(r.get("values_json") or "{}")
        except (json.JSONDecodeError, TypeError):
            pass
        # Concatenate all text values as the main text
        text_parts = []
        title = ""
        for k, v in values.items():
            if isinstance(v, str):
                if k.lower() in ("title", "عنوان", "heading"):
                    title = v
                text_parts.append(v)
        text = "\n".join(text_parts) if text_parts else ""
        out.append({
            "source": "project_pages",
            "source_id": source_id,
            "title": title or projects_map.get(pid, f"project-{pid}"),
            "date": r.get("captured_at") or "",
            "text": text,
            "file_path": None,
            "metadata": json.dumps({
                "project_id": pid,
                "project_name": projects_map.get(pid, ""),
                "url": url,
                "values": values,
            }, ensure_ascii=False),
        })
    return out


def adapt_eitaa(rows) -> list[dict]:
    """eitaa_posts rows → normalized records."""
    out = []
    for r in rows:
        pid = r.get("post_id") or ""
        if not pid:
            continue
        text = r.get("text") or ""
        out.append({
            "source": "eitaa",
            "source_id": pid,
            "title": (text[:60] + "…") if len(text) > 60 else text,
            "date": r.get("date") or "",
            "text": text,
            "file_path": None,
            "metadata": json.dumps({
                "username": r.get("username"),
                "media": r.get("media"),
                "url": r.get("url"),
            }, ensure_ascii=False),
        })
    return out


def adapt_emam(rows) -> list[dict]:
    """emam_pages rows → normalized records."""
    out = []
    for r in rows:
        source_id = r.get("content_hash") or r.get("source_url") or ""
        if not source_id:
            continue
        text = r.get("text") or ""
        out.append({
            "source": "emam",
            "source_id": source_id,
            "title": r.get("title") or "",
            "date": r.get("date") or "",
            "text": text,
            "file_path": None,
            "metadata": json.dumps({
                "section": r.get("section"),
                "url": r.get("source_url"),
            }, ensure_ascii=False),
        })
    return out


def adapt_gharaati(rows) -> list[dict]:
    """gharaati_pages rows → normalized records."""
    out = []
    for r in rows:
        source_id = r.get("content_hash") or r.get("source_url") or ""
        if not source_id:
            continue
        text = r.get("text") or ""
        out.append({
            "source": "gharaati",
            "source_id": source_id,
            "title": r.get("title") or "",
            "date": r.get("date") or "",
            "text": text,
            "file_path": None,
            "metadata": json.dumps({
                "section": r.get("section"),
                "url": r.get("source_url"),
            }, ensure_ascii=False),
        })
    return out


def adapt_word_factory(rows, db_path: str) -> list[dict]:
    """knowledge_collection_documents with status='succeeded' → records.
    
    Reads blocks.jsonl from the factory output dir (out_dir column).
    """
    out = []
    for r in rows:
        out_dir = r.get("out_dir") or ""
        if not out_dir or not os.path.isdir(out_dir):
            continue
        blocks_path = os.path.join(out_dir, "blocks.jsonl")
        if not os.path.isfile(blocks_path):
            continue
        file_id = r.get("file_id") or f"f-{r.get('document_id', '')}"
        try:
            with open(blocks_path, encoding="utf-8") as f:
                for i, line in enumerate(f):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        b = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    text = b.get("raw_text") or ""
                    if not text.strip():
                        continue
                    source_id = f"{file_id}:{b.get('block_id', i)}"
                    out.append({
                        "source": "word_factory",
                        "source_id": source_id,
                        "title": r.get("file_name") or "",
                        "date": "",
                        "text": text,
                        "file_path": r.get("relative_path") or out_dir,
                        "metadata": json.dumps({
                            "document_id": r.get("document_id"),
                            "collection_id": r.get("collection_id"),
                            "block_id": b.get("block_id"),
                            "block_type": b.get("type"),
                        }, ensure_ascii=False),
                    })
        except OSError:
            continue
    return out


# ---------------------------------------------------------------------------
# Integration job core logic
# ---------------------------------------------------------------------------

ALL_SOURCES = ("stackexchange", "khamenei", "project_pages", "eitaa", "emam",
               "gharaati", "word_factory")
_integration_seq = 0


def run_integration(db, sources: list[str] | None = None) -> dict:
    """Run the dataset integration job. Returns the report dict.
    
    db: active SQLite connection (the caller's).
    sources: optional list of source names (default: all).
    """
    global _integration_seq
    ensure_datasets_schema(db)
    sources = sources or list(ALL_SOURCES)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _integration_seq += 1
    run_id = "udr-" + hashlib.sha256(
        (now + json.dumps(sorted(sources)) + str(_integration_seq)).encode()).hexdigest()[:8]

    # Read source rows (missing tables → empty, not an error)
    all_rows = {"stackexchange": [], "khamenei": [], "project_pages": [],
                "eitaa": [], "emam": [], "gharaati": [], "word_factory": []}

    def _safe_read(query, params=None):
        try:
            return [dict(r) for r in db.execute(query, params or []).fetchall()]
        except sqlite3.OperationalError:
            return []

    if "stackexchange" in sources:
        all_rows["stackexchange"] = _safe_read("SELECT * FROM crawled_data")
    if "khamenei" in sources:
        all_rows["khamenei"] = _safe_read("SELECT * FROM khamenei_speeches")
    if "project_pages" in sources:
        all_rows["project_pages"] = _safe_read("SELECT * FROM project_pages")
        projs = _safe_read("SELECT id, name FROM projects")
        all_rows["__projects_map"] = {r["id"]: r["name"] for r in projs}
    if "eitaa" in sources:
        all_rows["eitaa"] = _safe_read("SELECT * FROM eitaa_posts")
    if "emam" in sources:
        all_rows["emam"] = _safe_read("SELECT * FROM emam_pages")
    if "gharaati" in sources:
        all_rows["gharaati"] = _safe_read("SELECT * FROM gharaati_pages")
    if "word_factory" in sources:
        all_rows["word_factory"] = _safe_read(
            "SELECT * FROM knowledge_collection_documents "
            "WHERE status='succeeded' AND out_dir IS NOT NULL")

    # Run adapters
    adapter_results = {}
    if "stackexchange" in sources:
        adapter_results["stackexchange"] = adapt_stackexchange(all_rows["stackexchange"])
    if "khamenei" in sources:
        adapter_results["khamenei"] = adapt_khamenei(all_rows["khamenei"])
    if "project_pages" in sources:
        pmap = all_rows.get("__projects_map", {})
        adapter_results["project_pages"] = adapt_project_pages(
            all_rows["project_pages"], pmap)
    if "eitaa" in sources:
        adapter_results["eitaa"] = adapt_eitaa(all_rows["eitaa"])
    if "emam" in sources:
        adapter_results["emam"] = adapt_emam(all_rows["emam"])
    if "gharaati" in sources:
        adapter_results["gharaati"] = adapt_gharaati(all_rows["gharaati"])
    if "word_factory" in sources:
        db_path = db.execute("PRAGMA database_list").fetchone()[2]
        adapter_results["word_factory"] = adapt_word_factory(
            all_rows["word_factory"], db_path)

    # Upsert into unified_dataset
    total_input = 0
    added = 0
    updated = 0
    duplicates = 0
    rejected = 0
    errors = 0
    by_source = {}

    for src, records in adapter_results.items():
        src_added = 0
        src_dup = 0
        src_rej = 0
        src_err = 0
        for rec in records:
            total_input += 1
            try:
                text = rec.get("text") or ""
                if not text.strip():
                    rejected += 1
                    src_rej += 1
                    continue
                chash = _content_hash(text)
                rid = _compute_record_id(rec["source"], rec["source_id"])
                existing = db.execute(
                    "SELECT content_hash FROM unified_dataset "
                    "WHERE source=? AND source_id=?",
                    (rec["source"], rec["source_id"])).fetchone()
                if existing:
                    if existing["content_hash"] != chash:
                        db.execute(
                            "UPDATE unified_dataset SET title=?, date=?, text=?, "
                            "file_path=?, metadata=?, content_hash=?, updated_at=? "
                            "WHERE source=? AND source_id=?",
                            (rec.get("title"), rec.get("date"), text,
                             rec.get("file_path"), rec.get("metadata"), chash,
                             now, rec["source"], rec["source_id"]))
                        updated += 1
                    else:
                        duplicates += 1
                        src_dup += 1
                else:
                    db.execute(
                        "INSERT INTO unified_dataset "
                        "(record_id, source, source_id, title, date, text, "
                        "file_path, metadata, content_hash, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (rid, rec["source"], rec["source_id"],
                         rec.get("title"), rec.get("date"), text,
                         rec.get("file_path"), rec.get("metadata"),
                         chash, now, now))
                    added += 1
                    src_added += 1
            except Exception:
                errors += 1
                src_err += 1
        by_source[src] = {
            "input": len(records),
            "added": src_added,
            "duplicates": src_dup,
            "rejected": src_rej,
            "errors": src_err,
        }

    db.commit()

    # Write run record
    db.execute(
        "INSERT INTO unified_dataset_runs "
        "(run_id, sources, total_input, added, updated, duplicates, rejected, "
        "errors, started_at, finished_at, status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'succeeded')",
        (run_id, json.dumps(sorted(sources)), total_input, added, updated,
         duplicates, rejected, errors, now, now))
    db.commit()

    return {
        "run_id": run_id,
        "report": {
            "total_input": total_input,
            "added": added,
            "updated": updated,
            "duplicates": duplicates,
            "rejected": rejected,
            "errors": errors,
            "by_source": by_source,
        },
    }


# ---------------------------------------------------------------------------
# Corpus build job (c-1) from unified dataset
# ---------------------------------------------------------------------------

_build_threads: list[threading.Thread] = []


def wait_for_builds(timeout: float = 30.0) -> None:
    """Wait for all spawned corpus-build threads to finish (test helper)."""
    deadline = time.time() + timeout
    for t in _build_threads:
        remaining = max(0.1, deadline - time.time())
        t.join(remaining)
    _build_threads.clear()


def corpus_build_job(db_path: str, corpus_id: str, name: str,
                     sources: list[str] | None, out_base: str):
    """Worker function: unified_dataset → synthetic Dump → build_corpus (c-1).
    
    Runs in a background thread with its own DB connection.
    """
    from integrate_dump import generate_integrate_dump
    from factory.corpus import build_corpus, CorpusError
    from factory.dump import validate_dump

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        out_dir = os.path.join(out_base, corpus_id)
        dump_dir = os.path.join(out_dir, "_synthetic_dump")

        # Step 1: generate synthetic dump
        dm = generate_integrate_dump(db_path, dump_dir, sources=sources, name=name)

        # Step 2: validate
        ok, errs, warns = validate_dump(dump_dir)
        if not ok:
            raise CorpusError(f"Synthetic dump failed validation: {'; '.join(errs[:5])}")

        # Step 3: build corpus (c-1)
        manifest = build_corpus([dump_dir], out_dir)

        # Step 4: cleanup synthetic dump
        import shutil
        shutil.rmtree(dump_dir, ignore_errors=True)

        # Step 5: register in corpus_registry
        manifest_path = os.path.join(out_dir, "corpus-manifest.json")
        with open(manifest_path, "rb") as mf:
            manifest_sha = hashlib.sha256(mf.read()).hexdigest()
        c = manifest.get("counts", {})
        conn.execute(
            "UPDATE corpus_registry SET status='ready', record_count=?, "
            "char_count=?, file_count=?, total_size=?, manifest_sha256=?, "
            "updated_at=? WHERE corpus_id=?",
            (c.get("blocks_total", 0), c.get("normalized_chars", 0),
             len(CANONICAL_DATA_FILES), _dir_size(out_dir), manifest_sha,
             _now_iso(), corpus_id))
        conn.commit()
    except Exception as e:
        conn.execute(
            "UPDATE corpus_registry SET status='failed', updated_at=? "
            "WHERE corpus_id=?", (_now_iso(), corpus_id))
        conn.commit()
        raise
    finally:
        conn.close()


CANONICAL_DATA_FILES = ("raw.jsonl", "normalized.jsonl",
                        "raw.unique.jsonl", "normalized.unique.jsonl")


def _dir_size(path: str) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            fp = os.path.join(root, f)
            try:
                total += os.path.getsize(fp)
            except OSError:
                pass
    return total


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---------------------------------------------------------------------------
# Flask Blueprint registration
# ---------------------------------------------------------------------------

def register_datasets_routes(app, get_db, DB_PATH):
    """Register datasets + corpus registry routes on the Flask app."""
    require_auth = make_require_auth(get_db)

    @app.route("/api/datasets/integrate", methods=["POST"])
    @require_auth
    def datasets_integrate():
        """Run the dataset integration job."""
        data = request.get_json(silent=True) or {}
        sources = data.get("sources") or None
        if sources:
            unknown = set(sources) - set(ALL_SOURCES)
            if unknown:
                return jsonify({"ok": False,
                                "message": f"منابع نامعتبر: {sorted(unknown)}"}), 400
        db = get_db()
        result = run_integration(db, sources)
        return jsonify({"ok": True, **result})

    @app.route("/api/datasets", methods=["GET"])
    @require_auth
    def datasets_list():
        """List the unified dataset (paginated, filterable)."""
        db = get_db()
        ensure_datasets_schema(db)
        page = request.args.get("page", 1, type=int)
        per_page = min(request.args.get("per_page", 50, type=int), 200)
        source = request.args.get("source")
        search = request.args.get("search")

        where = []
        params = []
        if source:
            where.append("source=?")
            params.append(source)
        if search:
            where.append("(title LIKE ? OR text LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""

        total = db.execute(
            f"SELECT COUNT(*) AS n FROM unified_dataset {where_sql}",
            params).fetchone()["n"]
        rows = db.execute(
            f"SELECT record_id, source, source_id, title, date, content_hash, "
            f"created_at, updated_at FROM unified_dataset {where_sql} "
            f"ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (*params, per_page, (page - 1) * per_page)).fetchall()

        # Stats
        stats = db.execute(
            "SELECT source, COUNT(*) AS n, SUM(LENGTH(COALESCE(text,''))) AS chars "
            "FROM unified_dataset GROUP BY source").fetchall()
        total_records = db.execute(
            "SELECT COUNT(*) AS n FROM unified_dataset").fetchone()["n"]
        last_run = db.execute(
            "SELECT run_id, sources, total_input, added, updated, duplicates, "
            "rejected, errors, started_at, finished_at, status "
            "FROM unified_dataset_runs ORDER BY started_at DESC LIMIT 1").fetchone()

        return jsonify({
            "ok": True,
            "records": [dict(r) for r in rows],
            "total": total_records,
            "page": page,
            "per_page": per_page,
            "total_pages": (total_records - 1) // per_page + 1 if total_records else 0,
            "stats": [dict(r) for r in stats],
            "last_run": dict(last_run) if last_run else None,
        })

    @app.route("/api/datasets/runs", methods=["GET"])
    @require_auth
    def datasets_runs():
        """List integration runs (audit trail)."""
        db = get_db()
        ensure_datasets_schema(db)
        page = request.args.get("page", 1, type=int)
        per_page = min(request.args.get("per_page", 20, type=int), 100)
        total = db.execute(
            "SELECT COUNT(*) AS n FROM unified_dataset_runs").fetchone()["n"]
        rows = db.execute(
            "SELECT * FROM unified_dataset_runs "
            "ORDER BY started_at DESC LIMIT ? OFFSET ?",
            (per_page, (page - 1) * per_page)).fetchall()
        return jsonify({
            "ok": True,
            "runs": [dict(r) for r in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
        })

    @app.route("/api/corpus/build", methods=["POST"])
    @require_auth
    def corpus_build():
        """Build a standard corpus (c-1) from the unified dataset."""
        data = request.get_json(silent=True) or {}
        name = data.get("name") or "پیکره یکپارچه"
        sources = data.get("sources") or None
        if sources:
            unknown = set(sources) - set(ALL_SOURCES)
            if unknown:
                return jsonify({"ok": False,
                                "message": f"منابع نامعتبر: {sorted(unknown)}"}), 400

        db = get_db()
        ensure_datasets_schema(db)

        # Check dataset is not empty
        n = db.execute("SELECT COUNT(*) AS n FROM unified_dataset").fetchone()["n"]
        if n == 0:
            return jsonify({"ok": False,
                            "message": "دیتاست یکپارچه خالی است — ابتدا یکپارچه‌سازی را اجرا کنید"}), 409

        corpus_id = "crp-" + hashlib.sha256(
            (_now_iso() + name + json.dumps(sources or [])).encode()).hexdigest()[:8]
        out_base = os.path.join(os.path.dirname(DB_PATH), "..", "data", "corpora")
        out_base = os.path.abspath(out_base)

        db.execute(
            "INSERT INTO corpus_registry "
            "(corpus_id, name, corpus_version, status, sources, out_dir, "
            "created_at, updated_at) VALUES (?, ?, 'c-1', 'building', ?, ?, ?, ?)",
            (corpus_id, name, json.dumps(sources or list(ALL_SOURCES)),
             out_base, _now_iso(), _now_iso()))
        db.commit()

        # Spawn worker thread
        t = threading.Thread(
            target=corpus_build_job,
            args=(DB_PATH, corpus_id, name, sources, out_base),
            daemon=True)
        _build_threads.append(t)
        t.start()

        return jsonify({"ok": True, "corpus_id": corpus_id,
                        "status": "building"}), 202

    @app.route("/api/corpus/registry", methods=["GET"])
    @require_auth
    def corpus_registry_list():
        """List registered corpora from the DB."""
        db = get_db()
        ensure_datasets_schema(db)
        rows = db.execute(
            "SELECT corpus_id, name, corpus_version, status, record_count, "
            "char_count, file_count, total_size, manifest_sha256, sources, "
            "created_at, updated_at FROM corpus_registry "
            "ORDER BY created_at DESC").fetchall()
        return jsonify({"ok": True, "corpora": [dict(r) for r in rows]})
