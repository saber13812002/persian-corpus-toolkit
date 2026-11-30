# -*- coding: utf-8 -*-
"""Tests for Datasets Integration + Standard Corpus Build (PCM-DATASETS).

DI-01..DI-05: Source adapters (unit)
DI-06..DI-09: Integration job (idempotency, dedup, error isolation, report)
DC-01..DC-05: Corpus build (synthetic dump, c-1 build, registry, API)
"""
import json
import os
import sqlite3
import tempfile
import time
import unittest

import pct_test_support  # noqa: F401  (must precede `import server`)
import server
from datasets_api import (
    ensure_datasets_schema,
    adapt_stackexchange,
    adapt_khamenei,
    adapt_project_pages,
    adapt_eitaa,
    run_integration,
    _content_hash,
    _compute_record_id,
    wait_for_builds,
)

PW = "test-secret-123"


def _login(client):
    r = client.post("/api/auth/login", json={"password": PW})
    assert r.status_code == 200, f"login failed: {r.status_code}"
    return r


# ─────────────────────────────────────────────────────────────────────────────
# DI-01..DI-05: Source adapters (pure unit tests)
# ─────────────────────────────────────────────────────────────────────────────

class TestDI01_StackexchangeAdapter(unittest.TestCase):
    """DI-01: crawled_data rows → normalized records."""

    def test_basic_row(self):
        rows = [{
            "url": "https://philosophy.stackexchange.com/q/123",
            "title": "What is free will?",
            "title_en": "Free will",
            "full_data": json.dumps({"source_text": "Free will is the..."}),
            "crawled_at": "2024-01-15T10:00:00Z",
            "science_field": "philosophy",
            "category_tree": "Free will",
            "item_type": "question",
            "item_id": "123",
        }]
        out = adapt_stackexchange(rows)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual(r["source"], "stackexchange")
        self.assertEqual(r["source_id"], "https://philosophy.stackexchange.com/q/123")
        self.assertEqual(r["title"], "What is free will?")
        self.assertEqual(r["text"], "Free will is the...")
        self.assertEqual(r["date"], "2024-01-15T10:00:00Z")
        meta = json.loads(r["metadata"])
        self.assertEqual(meta["science_field"], "philosophy")

    def test_empty_url_skipped(self):
        rows = [{"url": "", "title": "x", "full_data": "{}",
                 "crawled_at": "", "science_field": None, "category_tree": None,
                 "item_type": None, "item_id": None, "title_en": None}]
        out = adapt_stackexchange(rows)
        self.assertEqual(len(out), 0)

    def test_invalid_json_falls_back_to_raw(self):
        rows = [{
            "url": "http://x.com/1",
            "title": "T",
            "title_en": None,
            "full_data": "not-json",
            "crawled_at": "2024-01-01",
            "science_field": None, "category_tree": None,
            "item_type": None, "item_id": None,
        }]
        out = adapt_stackexchange(rows)
        self.assertEqual(out[0]["text"], "not-json")


class TestDI02_KhameneiAdapter(unittest.TestCase):
    """DI-02: khamenei_speeches rows → normalized records."""

    def test_basic_row(self):
        rows = [{
            "speech_id": "sp-001",
            "title": "بیانیه سالانه",
            "speech_date": "1402/01/01",
            "speech_year": "1402",
            "content": "متن کامل بیان",
            "content_hash": "abc123",
            "char_count": 100,
            "audio_url": "http://x/audio.mp3",
            "image_url": None,
            "video_url": None,
            "url": "http://x/sp-001",
            "tags": "tag1,tag2",
        }]
        out = adapt_khamenei(rows)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual(r["source"], "khamenei")
        self.assertEqual(r["source_id"], "sp-001")
        self.assertEqual(r["title"], "بیانیه سالانه")
        self.assertEqual(r["date"], "1402/01/01")
        self.assertEqual(r["text"], "متن کامل بیان")
        meta = json.loads(r["metadata"])
        self.assertEqual(meta["speech_year"], "1402")

    def test_empty_sid_skipped(self):
        rows = [{"speech_id": "", "title": "x", "speech_date": None,
                 "speech_year": None, "content": "t", "content_hash": None,
                 "char_count": 0, "audio_url": None, "image_url": None,
                 "video_url": None, "url": None, "tags": None}]
        out = adapt_khamenei(rows)
        self.assertEqual(len(out), 0)


class TestDI03_ProjectPagesAdapter(unittest.TestCase):
    """DI-03: project_pages rows → normalized records."""

    def test_basic_row(self):
        rows = [{
            "project_id": 5,
            "url": "https://qaraati.com/book/123",
            "values_json": json.dumps({"title": "کتاب ۱", "text": "متن کتاب"}),
            "content_hash": "h1",
            "captured_at": "2024-03-01",
        }]
        projects_map = {5: "قرائتی"}
        out = adapt_project_pages(rows, projects_map)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual(r["source"], "project_pages")
        self.assertEqual(r["source_id"], "5:https://qaraati.com/book/123")
        self.assertEqual(r["title"], "کتاب ۱")
        self.assertIn("متن کتاب", r["text"])
        meta = json.loads(r["metadata"])
        self.assertEqual(meta["project_name"], "قرائتی")

    def test_empty_url_skipped(self):
        rows = [{"project_id": 1, "url": "", "values_json": "{}",
                 "content_hash": None, "captured_at": ""}]
        out = adapt_project_pages(rows, {})
        self.assertEqual(len(out), 0)


class TestDI04_EitaaAdapter(unittest.TestCase):
    """DI-04: eitaa_posts rows → normalized records."""

    def test_basic_row(self):
        rows = [{
            "post_id": "ch1/post1",
            "username": "ch1",
            "text": "متن پست ایتا",
            "media": "image",
            "date": "1403/05/01",
            "url": "https://eitaa.com/ch1/post1",
        }]
        out = adapt_eitaa(rows)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual(r["source"], "eitaa")
        self.assertEqual(r["source_id"], "ch1/post1")
        self.assertEqual(r["text"], "متن پست ایتا")

    def test_empty_pid_skipped(self):
        rows = [{"post_id": "", "username": "x", "text": "t",
                 "media": None, "date": None, "url": None}]
        out = adapt_eitaa(rows)
        self.assertEqual(len(out), 0)


class TestDI05_RecordIdAndHash(unittest.TestCase):
    """DI-05: deterministic record_id and content_hash."""

    def test_record_id_deterministic(self):
        r1 = _compute_record_id("khamenei", "sp-001")
        r2 = _compute_record_id("khamenei", "sp-001")
        self.assertEqual(r1, r2)
        self.assertTrue(r1.startswith("ud-"))

    def test_record_id_differs_by_source(self):
        r1 = _compute_record_id("khamenei", "sp-001")
        r2 = _compute_record_id("eitaa", "sp-001")
        self.assertNotEqual(r1, r2)

    def test_content_hash(self):
        h = _content_hash("hello")
        self.assertEqual(len(h), 16)
        self.assertEqual(h, _content_hash("hello"))
        self.assertNotEqual(h, _content_hash("world"))


# ─────────────────────────────────────────────────────────────────────────────
# DI-06..DI-09: Integration job (API-level integration tests)
# ─────────────────────────────────────────────────────────────────────────────

class BaseIntegration(unittest.TestCase):
    def setUp(self):
        pct_test_support.reset_db()
        self.client = server.app.test_client()
        _login(self.client)
        # Ensure source tables exist (init_db doesn't create khamenei_speeches)
        db = sqlite3.connect(pct_test_support.DB_PATH)
        db.row_factory = sqlite3.Row
        server.ensure_khamenei_schema(db)
        # Seed source data
        db.execute(
            "INSERT INTO khamenei_speeches (speech_id, title, speech_date, "
            "speech_year, content, content_hash, char_count, url) "
            "VALUES ('sp-test', 'بیان آزمایش', '1400/01/01', '1400', "
            "'متن کامل بیان آزمایشی', 'h1', 20, 'http://x/sp-test')")
        # crawled_data (stackexchange)
        db.execute(
            "INSERT INTO crawled_data (url, title, title_en, full_data, "
            "content_hash, science_field, category_tree, item_type, item_id) "
            "VALUES ('http://se.com/q/1', 'Q1', 'Q1 en', "
            "'{\"source_text\": \"Answer text here\"}', 'h2', "
            "'philosophy', 'Free will', 'question', '1')")
        # project_pages
        db.execute(
            "INSERT INTO projects (id, name, host) VALUES (99, 'قرائتی تست', 'qaraati.com')")
        db.execute(
            "INSERT INTO project_pages (project_id, url, values_json, content_hash) "
            "VALUES (99, 'http://qaraati.com/1', "
            "'{\"title\": \"کتاب تست\", \"text\": \"محتوای کتاب\"}', 'h3')")
        db.commit()
        db.close()

    def tearDown(self):
        # Wait for any async corpus-build threads to finish before
        # the next test's reset_db() tries to delete the DB file.
        wait_for_builds(timeout=15)


class TestDI06_Idempotency(BaseIntegration):
    """DI-06: run integrate twice → 0 added on second run."""

    def test_double_run(self):
        r1 = self.client.post("/api/datasets/integrate",
                              json={"sources": ["khamenei", "stackexchange", "project_pages"]})
        self.assertEqual(r1.status_code, 200)
        j1 = r1.get_json()
        self.assertTrue(j1["ok"])
        self.assertEqual(j1["report"]["added"], 3)

        r2 = self.client.post("/api/datasets/integrate",
                              json={"sources": ["khamenei", "stackexchange", "project_pages"]})
        j2 = r2.get_json()
        self.assertTrue(j2["ok"])
        self.assertEqual(j2["report"]["added"], 0)
        self.assertEqual(j2["report"]["duplicates"], 3)


class TestDI07_CrossSourceDedup(BaseIntegration):
    """DI-07: same content from different sources → both kept."""

    def test_both_kept(self):
        # Add a khamenei speech with same text as the crawled_data entry
        db = sqlite3.connect(pct_test_support.DB_PATH)
        db.execute(
            "INSERT INTO khamenei_speeches (speech_id, title, speech_date, "
            "speech_year, content, content_hash, char_count, url) "
            "VALUES ('sp-dup', 'تکراری', '1401/01/01', '1401', "
            "'Answer text here', 'h2', 18, 'http://x/sp-dup')")
        db.commit()
        db.close()

        r = self.client.post("/api/datasets/integrate",
                             json={"sources": ["khamenei", "stackexchange"]})
        j = r.get_json()
        # Both records have text "Answer text here" but different (source, source_id)
        self.assertEqual(j["report"]["added"], 3)  # sp-test, sp-dup, se q/1
        self.assertEqual(j["report"]["duplicates"], 0)


class TestDI08_ErrorIsolation(BaseIntegration):
    """DI-08: one bad record doesn't stop the job."""

    def test_bad_record_isolated(self):
        # Insert a khamenei row with NULL content (will produce empty text → rejected)
        db = sqlite3.connect(pct_test_support.DB_PATH)
        db.execute(
            "INSERT INTO khamenei_speeches (speech_id, title, speech_date, "
            "speech_year, content, content_hash, char_count, url) "
            "VALUES ('sp-empty', 'خالی', '1400/01/01', '1400', NULL, 'h9', 0, NULL)")
        db.commit()
        db.close()

        r = self.client.post("/api/datasets/integrate",
                             json={"sources": ["khamenei"]})
        j = r.get_json()
        self.assertTrue(j["ok"])
        # sp-test has content, sp-empty has NULL text → rejected
        self.assertEqual(j["report"]["added"], 1)
        self.assertEqual(j["report"]["rejected"], 1)
        self.assertEqual(j["report"]["errors"], 0)


class TestDI09_ReportAccuracy(BaseIntegration):
    """DI-09: report counts match actual DB state."""

    def test_report_matches_db(self):
        r = self.client.post("/api/datasets/integrate",
                             json={"sources": ["khamenei", "stackexchange", "project_pages"]})
        j = r.get_json()
        report = j["report"]

        db = sqlite3.connect(pct_test_support.DB_PATH)
        db.row_factory = sqlite3.Row
        total_db = db.execute("SELECT COUNT(*) AS n FROM unified_dataset").fetchone()["n"]
        by_src = {row["source"]: row["n"] for row in db.execute(
            "SELECT source, COUNT(*) AS n FROM unified_dataset GROUP BY source")}
        db.close()

        self.assertEqual(report["added"], total_db)
        self.assertEqual(report["added"], 3)
        self.assertEqual(by_src.get("khamenei"), 1)
        self.assertEqual(by_src.get("stackexchange"), 1)
        self.assertEqual(by_src.get("project_pages"), 1)

    def test_list_endpoint(self):
        self.client.post("/api/datasets/integrate", json={})
        r = self.client.get("/api/datasets")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["total"], 3)
        self.assertEqual(len(j["records"]), 3)
        self.assertIsNotNone(j["last_run"])
        self.assertEqual(j["last_run"]["status"], "succeeded")

    def test_runs_endpoint(self):
        self.client.post("/api/datasets/integrate", json={})
        self.client.post("/api/datasets/integrate", json={})
        r = self.client.get("/api/datasets/runs")
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["total"], 2)
        self.assertEqual(len(j["runs"]), 2)


# ─────────────────────────────────────────────────────────────────────────────
# DC-01..DC-05: Corpus build
# ─────────────────────────────────────────────────────────────────────────────

class TestDC01_SyntheticDump(BaseIntegration):
    """DC-01: validate_dump passes on the synthetic dump."""

    def test_validate_passes(self):
        from integrate_dump import generate_integrate_dump
        from factory.dump import validate_dump

        # First integrate
        self.client.post("/api/datasets/integrate",
                         json={"sources": ["khamenei", "stackexchange"]})

        with tempfile.TemporaryDirectory() as tmp:
            dump_dir = os.path.join(tmp, "dump")
            dm = generate_integrate_dump(
                pct_test_support.DB_PATH, dump_dir,
                sources=["khamenei", "stackexchange"], name="تست")
            self.assertIsNotNone(dm)
            ok, errors, warnings = validate_dump(dump_dir)
            self.assertTrue(ok, f"Validation failed: {errors}")


class TestDC02_BuildCorpus(BaseIntegration):
    """DC-02: build_corpus on synthetic dump → valid c-1 output."""

    def test_build_produces_c1(self):
        from integrate_dump import generate_integrate_dump
        from factory.corpus import build_corpus

        self.client.post("/api/datasets/integrate",
                         json={"sources": ["khamenei", "stackexchange"]})

        with tempfile.TemporaryDirectory() as tmp:
            dump_dir = os.path.join(tmp, "dump")
            generate_integrate_dump(pct_test_support.DB_PATH, dump_dir,
                                    sources=["khamenei", "stackexchange"])
            out_dir = os.path.join(tmp, "corpus")
            manifest = build_corpus([dump_dir], out_dir)
            self.assertEqual(manifest["corpus_contract_version"], "c-1")
            self.assertEqual(manifest["counts"]["dumps"], 1)
            # Files exist
            for fn in ("raw.jsonl", "normalized.jsonl",
                       "raw.unique.jsonl", "normalized.unique.jsonl",
                       "corpus-manifest.json"):
                self.assertTrue(os.path.isfile(os.path.join(out_dir, fn)),
                                f"Missing {fn}")
            # Record count
            self.assertEqual(manifest["counts"]["blocks_total"], 2)


class TestDC03_RegistryRow(BaseIntegration):
    """DC-03: corpus_registry row created after successful build."""

    def test_registry_row(self):
        # Integrate first
        self.client.post("/api/datasets/integrate",
                         json={"sources": ["khamenei"]})

        # Trigger corpus build (async — poll for completion)
        r = self.client.post("/api/corpus/build",
                             json={"name": "پیکره تست", "sources": ["khamenei"]})
        self.assertEqual(r.status_code, 202)
        j = r.get_json()
        corpus_id = j["corpus_id"]
        self.assertTrue(corpus_id.startswith("crp-"))

        # Poll until done (max 15s)
        for _ in range(30):
            time.sleep(0.5)
            r2 = self.client.get("/api/corpus/registry")
            j2 = r2.get_json()
            if j2["corpora"]:
                row = j2["corpora"][0]
                if row["status"] in ("ready", "failed"):
                    break

        db = sqlite3.connect(pct_test_support.DB_PATH)
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT * FROM corpus_registry WHERE corpus_id=?",
            (corpus_id,)).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["corpus_version"], "c-1")
        self.assertEqual(row["status"], "ready")
        self.assertGreater(row["record_count"], 0)


class TestDC04_RegistryEndpoint(BaseIntegration):
    """DC-04: GET /api/corpus/registry returns registered corpora."""

    def test_list(self):
        r = self.client.get("/api/corpus/registry")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["corpora"], [])

    def test_unauthenticated_401(self):
        client = server.app.test_client()
        r = client.get("/api/corpus/registry")
        self.assertEqual(r.status_code, 401)


class TestDC05_BuildValidation(BaseIntegration):
    """DC-05: build validation (empty dataset → 409, bad sources → 400)."""

    def test_empty_dataset_409(self):
        r = self.client.post("/api/corpus/build", json={"name": "خالی"})
        self.assertEqual(r.status_code, 409)

    def test_bad_sources_400(self):
        # Integrate first so dataset is not empty
        self.client.post("/api/datasets/integrate", json={"sources": ["khamenei"]})
        r = self.client.post("/api/corpus/build",
                             json={"name": "x", "sources": ["nonexistent"]})
        self.assertEqual(r.status_code, 400)

    def test_build_idempotency(self):
        """Two builds → two different corpus entries (different IDs)."""
        self.client.post("/api/datasets/integrate", json={"sources": ["khamenei"]})
        r1 = self.client.post("/api/corpus/build", json={"name": "v1"})
        r2 = self.client.post("/api/corpus/build", json={"name": "v2"})
        self.assertEqual(r1.status_code, 202)
        self.assertEqual(r2.status_code, 202)
        id1 = r1.get_json()["corpus_id"]
        id2 = r2.get_json()["corpus_id"]
        self.assertNotEqual(id1, id2)


if __name__ == "__main__":
    unittest.main()
