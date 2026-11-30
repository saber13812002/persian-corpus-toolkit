"""API tests for emam.com page storage (EM-A01..EM-A06)."""
import hashlib
import sqlite3
import unittest

import pct_test_support  # noqa: F401  (MUST precede `import server`)
import server  # noqa: E402

PAGE1 = {
    "source_url": "https://emam.com/posts/view/2142/time-interview",
    "title": "مصاحبه با هفته نامه «تایم»",
    "section": "صحیفه امام خمینی",
    "date": "1979-11-30",
    "text": "جنایات شاه بیشمار است و خلاصه‌اش هم به اندازه‌ای است که در یک مصاحبه نمی‌گنجد.",
    "content_hash": hashlib.sha256(
        "جنایات شاه بیشمار است و خلاصه‌اش هم به اندازه‌ای است که در یک مصاحبه نمی‌گنجد."
        .encode("utf-8")).hexdigest()[:16],
}

PAGE2 = {
    "source_url": "https://emam.com/posts/view/29954/faith-power",
    "title": "نیروی ایمان",
    "section": "فیلم امام خمینی",
    "date": "2018-06-03",
    "text": "ما می‌خواهیم به دنیا ثابت کنیم که ابرقدرتها را می‌توان با نیروی ایمان شکست داد.",
    "content_hash": hashlib.sha256(
        "ما می‌خواهیم به دنیا ثابت کنیم که ابرقدرتها را می‌توان با نیروی ایمان شکست داد."
        .encode("utf-8")).hexdigest()[:16],
}


class EmamApiTests(unittest.TestCase):
    def setUp(self):
        pct_test_support.reset_db()
        db = sqlite3.connect(server.DB_PATH)
        server.ensure_emam_schema(db)
        db.close()
        self.client = server.app.test_client()

    def test_em_a01_submit_insert(self):
        r = self.client.post("/api/emam/submit", json=PAGE1)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "inserted")
        db = sqlite3.connect(server.DB_PATH)
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM emam_pages WHERE source_url=?",
                         (PAGE1["source_url"],)).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["title"], PAGE1["title"])
        self.assertEqual(row["section"], PAGE1["section"])
        self.assertEqual(row["date"], PAGE1["date"])
        self.assertEqual(row["content_hash"], PAGE1["content_hash"])
        self.assertEqual(row["char_count"], len(PAGE1["text"]))

    def test_em_a02_submit_idempotent_hash(self):
        """Submitting the same content_hash twice → second is skipped."""
        self.client.post("/api/emam/submit", json=PAGE1)
        r2 = self.client.post("/api/emam/submit", json=PAGE1)
        self.assertEqual(r2.get_json()["status"], "skipped")
        self.assertEqual(r2.get_json()["reason"], "hash_exists")
        db = sqlite3.connect(server.DB_PATH)
        n = db.execute("SELECT COUNT(*) FROM emam_pages").fetchone()[0]
        db.close()
        self.assertEqual(n, 1)

    def test_em_a03_submit_idempotent_url(self):
        """Submitting the same source_url with different hash → skipped."""
        self.client.post("/api/emam/submit", json=PAGE1)
        modified = dict(PAGE1, text="متن تغییر یافته",
                        content_hash="abcdef1234567890")
        r2 = self.client.post("/api/emam/submit", json=modified)
        self.assertEqual(r2.get_json()["status"], "skipped")
        self.assertEqual(r2.get_json()["reason"], "url_exists")

    def test_em_a04_submit_missing_url(self):
        r = self.client.post("/api/emam/submit", json={"title": "no url"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("error", r.get_json())

    def test_em_a05_stats(self):
        self.client.post("/api/emam/submit", json=PAGE1)
        self.client.post("/api/emam/submit", json=PAGE2)
        r = self.client.get("/api/emam/stats")
        data = r.get_json()
        self.assertEqual(data["total"], 2)
        self.assertIn("صحیفه امام خمینی", data["by_section"])
        self.assertIn("فیلم امام خمینی", data["by_section"])
        self.assertEqual(data["by_section"]["صحیفه امام خمینی"], 1)
        self.assertEqual(data["by_section"]["فیلم امام خمینی"], 1)
        self.assertGreater(data["chars"], 0)
        self.assertIsNotNone(data["last_crawled_at"])

    def test_em_a06_reset(self):
        self.client.post("/api/emam/submit", json=PAGE1)
        self.client.post("/api/emam/submit", json=PAGE2)
        r = self.client.post("/api/emam/reset")
        data = r.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["deleted"], 2)
        # Verify empty
        stats = self.client.get("/api/emam/stats").get_json()
        self.assertEqual(stats["total"], 0)

    def test_em_a07_pending(self):
        self.client.post("/api/emam/submit", json=PAGE1)
        self.client.post("/api/emam/submit", json=PAGE2)
        r = self.client.get("/api/emam/pending")
        data = r.get_json()
        # Without unified_dataset table, all pages are pending
        self.assertEqual(data["count"], 2)
        self.assertEqual(len(data["pages"]), 2)


if __name__ == "__main__":
    unittest.main()
