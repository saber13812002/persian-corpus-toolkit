"""API tests for gharaati.ir page storage (GH-A01..GH-A07)."""
import hashlib
import sqlite3
import unittest

import pct_test_support  # noqa: F401  (MUST precede `import server`)
import server  # noqa: E402
import datasets_api  # noqa: E402


def _chash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


PAGE1 = {
    "source_url": "https://gharaati.ir/%d8%ba%d8%af%db%8c%d8%b1-%d8%af%d8%b1-%d9%82%d8%b1%D8%A2%D9%86-3/",
    "title": "غدیر در قرآن",
    "section": "آخرین اخبار",
    "date": "2007-12-27",
    "text": "بسم الله الرحمن الرحیم. «الهی انطقنی بالهدی و الهمنی التقوی»",
    "content_hash": _chash(
        "بسم الله الرحمن الرحیم. «الهی انطقنی بالهدی و الهمنی التقوی»"),
}

PAGE2 = {
    "source_url": "https://gharaati.ir/ceremony-honoring-the-martyrs-of-resistance/",
    "title": "مراسم گرامیداشت شهدای مقاومت برگزار شد",
    "section": "درس‌هایی از قرآن",
    "date": "2024-10-12",
    "text": "مراسم گرامیداشت شهدای مقاومت در آستانه دهه فجر برگزار شد.",
    "content_hash": _chash(
        "مراسم گرامیداشت شهدای مقاومت در آستانه دهه فجر برگزار شد."),
}


class GharaatiApiTests(unittest.TestCase):
    def setUp(self):
        pct_test_support.reset_db()
        db = sqlite3.connect(server.DB_PATH)
        server.ensure_gharaati_schema(db)
        db.close()
        self.client = server.app.test_client()

    def test_gh_a01_submit_insert(self):
        r = self.client.post("/api/gharaati/submit", json=PAGE1)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "inserted")
        db = sqlite3.connect(server.DB_PATH)
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM gharaati_pages WHERE source_url=?",
                         (PAGE1["source_url"],)).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["title"], PAGE1["title"])
        self.assertEqual(row["section"], PAGE1["section"])
        self.assertEqual(row["date"], PAGE1["date"])
        self.assertEqual(row["content_hash"], PAGE1["content_hash"])
        self.assertEqual(row["char_count"], len(PAGE1["text"]))

    def test_gh_a02_submit_idempotent_hash(self):
        """Submitting the same content_hash twice → second is skipped."""
        self.client.post("/api/gharaati/submit", json=PAGE1)
        r2 = self.client.post("/api/gharaati/submit", json=PAGE1)
        self.assertEqual(r2.get_json()["status"], "skipped")
        self.assertEqual(r2.get_json()["reason"], "hash_exists")
        db = sqlite3.connect(server.DB_PATH)
        n = db.execute("SELECT COUNT(*) FROM gharaati_pages").fetchone()[0]
        db.close()
        self.assertEqual(n, 1)

    def test_gh_a03_submit_idempotent_url(self):
        """Submitting the same source_url with different hash → skipped."""
        self.client.post("/api/gharaati/submit", json=PAGE1)
        modified = dict(PAGE1, text="متن تغییر یافته",
                        content_hash="abcdef1234567890")
        r2 = self.client.post("/api/gharaati/submit", json=modified)
        self.assertEqual(r2.get_json()["status"], "skipped")
        self.assertEqual(r2.get_json()["reason"], "url_exists")

    def test_gh_a04_submit_missing_url(self):
        r = self.client.post("/api/gharaati/submit", json={"title": "no url"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("error", r.get_json())

    def test_gh_a05_stats(self):
        self.client.post("/api/gharaati/submit", json=PAGE1)
        self.client.post("/api/gharaati/submit", json=PAGE2)
        r = self.client.get("/api/gharaati/stats")
        data = r.get_json()
        self.assertEqual(data["total"], 2)
        self.assertIn("آخرین اخبار", data["by_section"])
        self.assertIn("درس‌هایی از قرآن", data["by_section"])
        self.assertEqual(data["by_section"]["آخرین اخبار"], 1)
        self.assertEqual(data["by_section"]["درس‌هایی از قرآن"], 1)
        self.assertGreater(data["chars"], 0)
        self.assertIsNotNone(data["last_crawled_at"])

    def test_gh_a06_reset(self):
        self.client.post("/api/gharaati/submit", json=PAGE1)
        self.client.post("/api/gharaati/submit", json=PAGE2)
        r = self.client.post("/api/gharaati/reset")
        data = r.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["deleted"], 2)
        stats = self.client.get("/api/gharaati/stats").get_json()
        self.assertEqual(stats["total"], 0)

    def test_gh_a07_pending(self):
        self.client.post("/api/gharaati/submit", json=PAGE1)
        self.client.post("/api/gharaati/submit", json=PAGE2)
        r = self.client.get("/api/gharaati/pending")
        data = r.get_json()
        # Without unified_dataset table, all pages are pending
        self.assertEqual(data["count"], 2)
        self.assertEqual(len(data["pages"]), 2)


class GharaatiAdapterTests(unittest.TestCase):
    """adapt_gharaati + run_integration with gharaati source."""

    def setUp(self):
        pct_test_support.reset_db()
        self.db = sqlite3.connect(server.DB_PATH)
        self.db.row_factory = sqlite3.Row
        server.ensure_gharaati_schema(self.db)
        datasets_api.ensure_datasets_schema(self.db)

    def tearDown(self):
        self.db.close()

    def test_gh_b01_adapt_gharaati(self):
        rows = [
            {"content_hash": "aaa1111111111111",
             "source_url": "https://gharaati.ir/p1/", "title": "عنوان ۱",
             "section": "اخبار", "date": "2020-01-01", "text": "متن یک"},
            {"content_hash": "bbb2222222222222",
             "source_url": "https://gharaati.ir/p2/", "title": "عنوان ۲",
             "section": "حکمت‌ها", "date": "2021-02-02", "text": "متن دو"},
            {"content_hash": None, "source_url": "", "title": "بی‌شناسه",
             "section": "", "date": "", "text": "ignored"},
        ]
        recs = datasets_api.adapt_gharaati(rows)
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["source"], "gharaati")
        self.assertEqual(recs[0]["source_id"], "aaa1111111111111")
        self.assertEqual(recs[0]["title"], "عنوان ۱")
        self.assertEqual(recs[0]["date"], "2020-01-01")
        self.assertEqual(recs[0]["text"], "متن یک")
        import json as _json
        meta = _json.loads(recs[0]["metadata"])
        self.assertEqual(meta["section"], "اخبار")
        self.assertEqual(meta["url"], "https://gharaati.ir/p1/")
        # source used as fallback id when hash missing
        recs2 = datasets_api.adapt_gharaati(
            [{"content_hash": None, "source_url": "https://gharaati.ir/x/",
              "title": "x", "section": "", "date": "", "text": "t"}])
        self.assertEqual(recs2[0]["source_id"], "https://gharaati.ir/x/")

    def test_gh_b02_integration_runs_gharaati(self):
        self.db.execute(
            "INSERT INTO gharaati_pages (source_url, title, section, date, text, content_hash, char_count) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("https://gharaati.ir/it1/", "یک", "اخبار", "2020-01-01",
             "متن تست یک", _chash("متن تست یک"), 11))
        self.db.commit()
        report = datasets_api.run_integration(self.db, sources=["gharaati"])
        by = report["report"]["by_source"]
        self.assertIn("gharaati", by)
        self.assertEqual(by["gharaati"]["input"], 1)
        self.assertEqual(by["gharaati"]["added"], 1)
        row = self.db.execute(
            "SELECT * FROM unified_dataset WHERE source='gharaati'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["source_id"], _chash("متن تست یک"))
        self.assertEqual(row["title"], "یک")

    def test_gh_b03_integration_idempotent(self):
        self.db.execute(
            "INSERT INTO gharaati_pages (source_url, title, section, date, text, content_hash, char_count) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("https://gharaati.ir/it1/", "یک", "اخبار", "2020-01-01",
             "متن تست یک", _chash("متن تست یک"), 11))
        self.db.commit()
        datasets_api.run_integration(self.db, sources=["gharaati"])
        report2 = datasets_api.run_integration(self.db, sources=["gharaati"])
        self.assertEqual(report2["report"]["by_source"]["gharaati"]["added"], 0)
        self.assertEqual(report2["report"]["by_source"]["gharaati"]["duplicates"], 1)
        n = self.db.execute(
            "SELECT COUNT(*) FROM unified_dataset WHERE source='gharaati'").fetchone()[0]
        self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main()
