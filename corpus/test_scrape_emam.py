"""Tests for corpus/scrape_emam.py — pure parsing + crawl logic, no network.

Test IDs: EM-01..EM-17
"""
import hashlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import scrape_emam as em


# ── Synthetic fixtures ──────────────────────────────────────────────────────

SAHIFEH_ARTICLE_HTML = """\
<html><head>
<title>مصاحبه با هفته نامه «تایم»؛ (جنایات شاه- گروگانهای امریکایی) - صحیفه امام خمینی - سایت جامع امام خمینی رحمة الله علیه</title>
</head><body>
<div class="container">
<h1 itemprop="headline"><a href="/posts/view/2142/slug" title="جنایات شاه">مصاحبه با هفته نامه «تایم»؛ (جنایات شاه- گروگانهای امریکایی)</a></h1>
<label>تاریخ:</label><div><time datetime="1979-11-30" itemprop="datePublished">۹ آذر ۱۳۵۸/ ۱۰ محرم ۱۴۰۰</time></div>
<label>مکان:</label><div itemprop="contentLocation" itemscope itemtype="http://schema.org/Place"><span itemprop="address">قم</span></div>
<label>موضوع:</label><div>جنایات شاه- انقلاب اسلامی و شکست معادلات جهانی</div>
<label>شناسه ارجاع:</label><div>جلد ۱۱ صحیفه امام خمینی (ره)، از صفحه ۱۵۵ تا صفحه ۱۶۱</div>
<ul class="nav nav-tabs">
<li class="active"><a data-toggle="tab" href="#original-text">فارسی</a></li>
</ul>
<div class="tab-content">
<div data-toggle="original-text" class="tab-pane active" id="original-text">
<div class="text-justify" id="body" itemprop="articleBody">
<p>مصاحبه‌کننده: خبرنگار هفته نامه امریکایی تایم</p>
<p>&laquo;1&raquo; سوال: [شما شاه سابق را به عنوان یک جنایتکار بین المللی شناخته‌اید]</p>
<p>جواب: جنایات شاه بیشمار است و خلاصه‌اش هم به اندازه‌ای است که در یک مصاحبه نمی‌گنجد.</p>
</div>
</div>
</div>
<div class="cmnts"><div class="comments">
<h2>دیدگاه ها</h2>
</div></div>
</div>
</body></html>
"""

VIDEO_ARTICLE_HTML = """\
<html><head>
<title>نیروی ایمان - فیلم امام خمینی - سایت جامع امام خمینی رحمة الله علیه</title>
</head><body>
<h1 itemprop="headline"><a href="/posts/view/29954/slug">نیروی ایمان</a></h1>
<time datetime="2018-06-03" itemprop="datePublished">۱۳ خرداد ۱۳۹۷</time>
<div class="shcont b">
<div class="tab-content">
<div class="tab-pane active" id="original-text">
<div class="text-justify" id="body" itemprop="articleBody">
<p>ما می‌خواهیم به دنیا ثابت کنیم که ابرقدرتها را می‌توان با نیروی ایمان شکست داد.</p>
</div>
</div>
</div>
<div class="tbar">متن فیلم در صحیفه</div>
</div>
</body></html>
"""

LISTING_HTML = """\
<html><body>
<div class="col-si-r">
<a href="/posts/view/2142/%D9%85%D8%B5%D8%A7%D8%AD%D8%A8%D9%87">سال ۵۸/مصاحبه با هفته نامه «تایم»</a>
<a href="/posts/view/11031/%D8%B5%D8%AD%D9%81%D9%8A%D8%A9">العربیة</a>
<a href="/posts/view/15786/Interview">English</a>
<a href="/posts/view/2142/%D9%85%D8%B5%D8%A7%D8%AD%D8%A8%D9%87">دوباره</a>
</div>
</body></html>
"""

RSS_XML = """\
<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<item>
<title>&#x627;&#x639;&#x62A;&#x631;&#x627;&#x636; &#x6CC;&#x627; &#x627;&#x6AF;&#x62A;&#x634;&#x627;&#x634;</title>
<link>https://emam.com/posts/view/30051/acknowledgments</link>
<pubDate>Sun, 29 Nov 2026 19:20:30 +0330</pubDate>
<description>&#x627;&#x646;&#x62A;&#x642;&#x627;&#x62F; &#x63A;&#x6CC;&#x631;</description>
</item>
<item>
<title>هر 500 سال</title>
<link>https://emam.com/posts/view/30050/every-500-years</link>
<pubDate>Sun, 29 Nov 2026 19:12:40 +0330</pubDate>
<description>هر 500 سالی یک پیامبر</description>
</item>
</channel></rss>
"""


# ── EM-01: parse_content_page — sahideh article ─────────────────────────────

class ParseContentPageTests(unittest.TestCase):

    def test_em01_parse_sahifeh_article(self):
        r = em.parse_content_page(SAHIFEH_ARTICLE_HTML)
        self.assertEqual(r["title"], "مصاحبه با هفته نامه «تایم»؛ (جنایات شاه- گروگانهای امریکایی)")
        self.assertEqual(r["section"], "صحیفه امام خمینی")
        self.assertEqual(r["date"], "1979-11-30")
        self.assertEqual(r["date_display"], "۹ آذر ۱۳۵۸/ ۱۰ محرم ۱۴۰۰")
        self.assertEqual(r["location"], "قم")
        self.assertEqual(r["subject"], "جنایات شاه- انقلاب اسلامی و شکست معادلات جهانی")
        self.assertIn("جلد ۱۱", r["reference"])
        self.assertEqual(r["post_id"], "2142")
        self.assertIn("مصاحبه‌کننده", r["text"])
        self.assertIn("جنایات شاه بیشمار است", r["text"])
        self.assertTrue(r["content_hash"])
        self.assertEqual(len(r["content_hash"]), 16)

    def test_em02_parse_video_article(self):
        r = em.parse_content_page(VIDEO_ARTICLE_HTML)
        self.assertEqual(r["title"], "نیروی ایمان")
        self.assertEqual(r["section"], "فیلم امام خمینی")
        self.assertEqual(r["post_id"], "29954")
        self.assertIn("نیروی ایمان", r["text"])
        self.assertTrue(r["content_hash"])

    def test_em03_parse_empty(self):
        r = em.parse_content_page("")
        self.assertEqual(r["title"], "")
        self.assertEqual(r["text"], "")
        self.assertEqual(r["content_hash"], em.content_hash(""))

    def test_em04_content_hash_stable(self):
        h1 = em.content_hash("متن تست")
        h2 = em.content_hash("متن تست")
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 16)
        h3 = em.content_hash("متن متفاوت")
        self.assertNotEqual(h1, h3)

    def test_em05_parse_garbage_html_no_crash(self):
        """Error isolation: malformed HTML must not crash."""
        r = em.parse_content_page("<html><body><div><p>ok</p></div></body>")
        self.assertIsInstance(r["title"], str)
        self.assertIsInstance(r["text"], str)
        r2 = em.parse_content_page("<<<>>>not html at all{{{")
        self.assertIsInstance(r2["title"], str)
        r3 = em.parse_content_page(None)
        self.assertEqual(r3["title"], "")


# ── EM-06: parse_sahifeh_list ────────────────────────────────────────────────

class ParseListingTests(unittest.TestCase):

    def test_em06_parse_sahifeh_list(self):
        items = em.parse_sahifeh_list(LISTING_HTML)
        self.assertEqual(len(items), 3)  # deduplicated (4 links, 1 dup)
        self.assertEqual(items[0][0], "2142")
        self.assertEqual(items[1][0], "11031")
        self.assertEqual(items[2][0], "15786")
        self.assertIn("مصاحبه", items[0][2])

    def test_em07_parse_empty_list(self):
        self.assertEqual(em.parse_sahifeh_list(""), [])
        self.assertEqual(em.parse_sahifeh_list("<html></html>"), [])


# ── EM-08: parse_rss ─────────────────────────────────────────────────────────

class ParseRssTests(unittest.TestCase):

    def test_em08_parse_rss(self):
        items = em.parse_rss(RSS_XML)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["post_id"], "30051")
        self.assertEqual(items[0]["title"], "اعتراض یا اگتشاش")
        self.assertIn("2026", items[0]["date"])
        self.assertEqual(items[1]["post_id"], "30050")
        self.assertEqual(items[1]["title"], "هر 500 سال")

    def test_em09_parse_empty_rss(self):
        self.assertEqual(em.parse_rss(""), [])
        self.assertEqual(em.parse_rss("<rss></rss>"), [])


# ── EM-10: Crawl with FakeSession ────────────────────────────────────────────

class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def json(self):
        return json.loads(self.text) if self.text else {}


class FakeSession:
    def __init__(self, pages=None):
        self.pages = dict(pages or {})
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(("GET", url))
        return FakeResponse(self.pages.get(url, ""), 200)

    def post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json))
        import json as _json
        return FakeResponse(_json.dumps({"status": "inserted"}), 200)


class ErrorSession:
    def get(self, url, timeout=None):
        raise RuntimeError("network down")


class CrawlEmamTests(unittest.TestCase):

    def _sahifeh_content_page(self, title="مقاله یک", body="متن مقاله یک برای تست",
                              pid="100", date="1980-01-15", date_disp="۱۵ اسفند ۱۳۵۸"):
        """A sahifehbydate content page — matches real emam.com structure.

        Real sahifehbydate pages ARE content pages (not listing pages).
        They contain h1, time, articleBody div, and mainEntityOfPage link.
        """
        return f"""<html><head>
<title>{title} - صحیفه امام خمینی جلد 1 صفحه 100 تا 105 - سایت جامع امام خمینی رحمة الله علیه</title>
</head><body>
<link itemprop="mainEntityOfPage" href="/posts/view/{pid}/slug" />
<h1 itemprop="headline"><a href="/posts/view/{pid}/slug" itemprop="name">{title}</a></h1>
<label>تاریخ:</label><div><time datetime="{date}" itemprop="datePublished">{date_disp}</time></div>
<label>شناسه ارجاع:</label><div>جلد ۱ صحیفه امام خمینی (ره)، از صفحه ۱۰۰ تا صفحه ۱۰۵</div>
<div class="text-justify" id="body" itemprop="articleBody"><p>{body}</p></div>
</body></html>"""

    def _content_page(self, pid, title, body):
        """A /posts/view/ content page."""
        return f"""<html><head><title>{title} - صحیفه امام خمینی - سایت جامع امام خمینی رحمة الله علیه</title></head>
<body><h1 itemprop="headline">{title}</h1>
<time datetime="1980-01-15" itemprop="datePublished">۱۵ اسفند ۱۳۵۸</time>
<div class="text-justify" id="body" itemprop="articleBody"><p>{body}</p></div>
</body></html>"""

    def test_em10_crawl_single_page(self):
        sess = FakeSession({
            "https://emam.com/posts/view/100/art-one":
                self._content_page("100", "مقاله یک", "متن مقاله یک برای تست"),
        })
        result, resp = em.crawl_page(
            "/posts/view/100/art-one", session=sess,
            backend="http://test:5055", sleep=lambda s: None)
        self.assertEqual(result["post_id"], "100")
        self.assertEqual(result["title"], "مقاله یک")
        self.assertEqual(result["section"], "صحیفه امام خمینی")
        self.assertEqual(result["date"], "1980-01-15")
        self.assertIn("متن مقاله یک", result["text"])
        self.assertTrue(result["content_hash"])
        # Verify POST was made
        posts = [c for c in sess.calls if c[0] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0][1], "http://test:5055/api/emam/submit")
        self.assertEqual(posts[0][2]["source_url"], "https://emam.com/posts/view/100/art-one")

    def test_em11_crawl_error_isolation(self):
        """One bad page doesn't stop the crawl."""
        sess = FakeSession({
            "https://emam.com/posts/view/1/bad": "<<<garbage>>>{not html",
            "https://emam.com/posts/view/2/good":
                self._content_page("2", "خوب", "متن خوب"),
        })
        # First page: garbage (should not crash)
        r1, _ = em.crawl_page("/posts/view/1/bad", session=sess, backend="", sleep=lambda s: None)
        # Should not have crashed; text may be empty or partial
        self.assertIsInstance(r1, dict)
        # Second page: good
        r2, _ = em.crawl_page("/posts/view/2/good", session=sess, backend="", sleep=lambda s: None)
        self.assertEqual(r2["title"], "خوب")
        self.assertIn("متن خوب", r2["text"])

    def test_em12_crawl_network_error(self):
        result, resp = em.crawl_page(
            "/posts/view/999/x", session=ErrorSession(),
            backend="", sleep=lambda s: None, retries=2)
        self.assertEqual(result.get("error"), "fetch_failed")
        self.assertIsNone(resp)

    def test_em13_crawl_404(self):
        sess = FakeSession({})  # all URLs return empty (404 behavior)
        result, resp = em.crawl_page(
            "/posts/view/999/x", session=sess, backend="", sleep=lambda s: None)
        # FakeSession returns "" for missing URLs, which means 404
        self.assertEqual(result.get("error"), "not_found")

    def test_em14_crawl_sahifeh_date(self):
        """Crawl a specific sahideh date — content pages parsed directly."""
        # sahifehbydate page 1: has_next (links to page 2)
        page1 = self._sahifeh_content_page(
            title="مقاله یک", body="متن یک", pid="100")
        page1 = page1.replace("</body>",
            '<a href="/posts/sahifehbydate/58/09/09/2">بعدی</a></body>')
        # sahifehbydate page 2: no next
        page2 = self._sahifeh_content_page(
            title="مقاله دو", body="متن دو", pid="200")

        sess = FakeSession({
            "https://emam.com/posts/sahifehbydate/58/09/09/1": page1,
            "https://emam.com/posts/sahifehbydate/58/09/09/2": page2,
        })
        stats = em.crawl_emam(
            year=58, month=9, day=9,
            max_pages=10, backend="http://test:5055",
            session=sess, delay=0, sleep=lambda s: None)
        self.assertEqual(stats["discovered"], 2)
        self.assertEqual(stats["pages"], 2)
        self.assertEqual(stats["extracted"], 2)
        self.assertEqual(stats["submitted"], 2)
        self.assertEqual(stats["errors"], 0)

    def test_em15_crawl_max_pages(self):
        """max_pages limits the crawl."""
        page1 = self._sahifeh_content_page(
            title="یک", body="متن", pid="100")
        page1 = page1.replace("</body>",
            '<a href="/posts/sahifehbydate/58/09/09/2">بعدی</a></body>')
        sess = FakeSession({
            "https://emam.com/posts/sahifehbydate/58/09/09/1": page1,
        })
        stats = em.crawl_emam(
            year=58, month=9, day=9,
            max_pages=1, backend="",
            session=sess, delay=0, sleep=lambda s: None)
        self.assertEqual(stats["pages"], 1)
        self.assertEqual(stats["extracted"], 1)

    def test_em16_crawl_start_url(self):
        """start_url crawls a single page."""
        sess = FakeSession({
            "https://emam.com/posts/view/42/test":
                self._content_page("42", "تست", "متن تست مستقیم"),
        })
        stats = em.crawl_emam(
            start_url="/posts/view/42/test",
            max_pages=5, backend="",
            session=sess, delay=0, sleep=lambda s: None)
        self.assertEqual(stats["pages"], 1)
        self.assertEqual(stats["extracted"], 1)
        self.assertEqual(stats["discovered"], 1)


# ── EM-17: strip_tags ────────────────────────────────────────────────────────

class StripTagsTests(unittest.TestCase):

    def test_em17_strip_tags(self):
        self.assertEqual(em.strip_tags("<p>Hello</p>"), "Hello")
        self.assertEqual(em.strip_tags("A<br/>B"), "A\nB")
        self.assertEqual(em.strip_tags("A</p>B"), "A\nB")
        self.assertEqual(em.strip_tags("& &laquo;test&raquo;"), "& «test»")
        self.assertEqual(em.strip_tags("  <p>  line1  </p>  <p>line2</p>  "),
                         "line1\nline2")
        self.assertEqual(em.strip_tags(""), "")
        self.assertEqual(em.strip_tags(None), "")


if __name__ == "__main__":
    unittest.main()
