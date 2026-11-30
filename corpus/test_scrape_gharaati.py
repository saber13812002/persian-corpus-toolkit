"""Tests for corpus/scrape_gharaati.py — pure parsing + crawl logic, no network.

Test IDs: GH-01..GH-14
"""
import hashlib
import json as json_module
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import scrape_gharaati as gh


# ── Synthetic fixtures (modeled on evidence/gharaati_content_fa.html &
#    evidence/gharaati_category_sample.html) ──────────────────────────────────

CONTENT_HTML = """\
<html><head>
<title>غدیر در قرآن &#8211; درسهایی از قرآن</title>
<link rel="canonical" href="https://gharaati.ir/%d8%ba%d8%af%db%8c%d8%b1-%d8%af%d8%b1-%d9%82%d8%b1%D8%A2%D9%86-3/">
</head><body>
<article class="post-10783 type-post format-standard">
<div class="entry-header clearfix">
<h1 class="entry-title"><span class="post-title" itemprop="headline">غدیر در قرآن</span></h1>
<div class="post-meta">
<time class="post-date" datetime="2007-12-27T00:00:00+03:30">27 بهمن 1356</time>
</div>
</div>
<div class="term-badges floated"><span class="term-badge term-63"><a href="https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/">آخرین اخبار</a></span></div>
<div class="entry-content clearfix single-post-content">
<p>موضوع: غدیر در قرآن</p>
<p>بسم الله الرحمن الرحیم</p>
<p>«الهی انطقنی بالهدی و الهمنی التقوی»</p>
<div class="highlight"><p>این بحث را بینندگان عزیز شبی که می‌بینند</p></div>
</div>
<div class="comments">
<p>دیدگاه ۱: متن دیدگاه نباید در خروجی باشد</p>
</div>
</article>
</body></html>
"""

CONTENT_HTML_NO_ENTRY = """\
<html><head><title>عنوان ساده – درسهایی از قرآن</title></head><body>
<h1>عنوان ساده</h1>
<time datetime="2020-05-04T10:00:00+03:30">۴ اردیبهشت ۱۳۹۹</time>
<p>پاراگراف بلند اول که باید در متن استخراج شده قرار بگیرد و طول کافی دارد.</p>
<p>پاراگراف بلند دوم که نیز باید در متن استخراج شده قرار بگیرد و طول کافی دارد.</p>
</body></html>
"""

# 4 post-url anchors → 3 unique URLs (ceremony appears twice).
# Plus 1 image anchor, 1 author anchor, 1 bare category anchor (all excluded).
LISTING_HTML = """\
<html><body>
<article class="post-10783 type-post format-standard has-post-thumbnail">
<div class="item-content">
<a class="img-cont" href="https://gharaati.ir/wp-content/uploads/2024/10/x.jpg"></a>
<div class="term-badges floated"><span class="term-badge"><a href="https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/">آخرین اخبار</a></span></div>
<h2 class="title"><a href="https://gharaati.ir/ceremony-honoring-the-martyrs-of-resistance/" class="post-url post-title">مراسم گرامیداشت شهدای مقاومت برگزار شد</a></h2>
<div class="post-meta"><a href="https://gharaati.ir/author/darsha/" class="post-author-a">درس هایی از قران</a></div>
</div>
</article>
<article class="post-10782 type-post">
<div class="item-content">
<h2 class="title"><a href="https://gharaati.ir/%d8%aa%d8%b9%d8%a7%d9%85%d9%84-%d8%af%d8%b1-%d9%82%d8%b1%D8%A2%D9%84/" class="post-url post-title">تعامل در قرآن</a></h2>
</div>
</article>
<article class="post-10781 type-post">
<div class="item-content">
<h2 class="title"><a href="https://gharaati.ir/%d8%af%d8%b1%d8%b3-%d8%b3%d8%a7%d9%84%d9%85/" class="post-url post-title">درس سالم</a></h2>
</div>
</article>
<article class="post-10783 type-post">
<h2 class="title"><a href="https://gharaati.ir/ceremony-honoring-the-martyrs-of-resistance/" class="post-url post-title">مراسم گرامیداشت (تکرار)</a></h2>
</article>
<a href="https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/">دسته</a>
<link rel="next" href="https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/page/2/">
</body></html>
"""

LISTING_HTML_PAGE2 = """\
<html><body>
<article class="post-200 type-post">
<h2 class="title"><a href="https://gharaati.ir/%D8%B3%d8%A7%d9%84%d9%85-%d8%a7%d9%88%d9%84/" class="post-url post-title">سالم اول</a></h2>
</article>
</body></html>
"""

CATS_SITEMAP = """\
<?xml version="1.0" encoding="UTF-8"?>
<urlset>
<url><loc>https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/</loc></url>
<url><loc>https://gharaati.ir/category/%d8%a7%d8%b1%d8%a7%d9%85%d8%b4-%d8%af%d9%84%e2%80%8c-%d9%87%d8%a7/</loc></url>
<url><loc>https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/1398/</loc></url>
</urlset>
"""

WP_SITEMAP_INDEX = """\
<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex>
<sitemap><loc>https://gharaati.ir/wp-sitemap-posts-post-1.xml</loc></sitemap>
<sitemap><loc>https://gharaati.ir/wp-sitemap-posts-page-1.xml</loc></sitemap>
<sitemap><loc>https://gharaati.ir/wp-sitemap-taxonomies-category-1.xml</loc></sitemap>
</sitemapindex>
"""

POSTS_SITEMAP = """\
<?xml version="1.0" encoding="UTF-8"?>
<urlset>
<url><loc>https://gharaati.ir/post-one/</loc></url>
<url><loc>https://gharaati.ir/%d9%85%d9%82%d8%a7%d9%84%d8%a9-%d8%af%d9%88/</loc></url>
<url><loc>https://gharaati.ir/post-one/</loc></url>
</urlset>
"""


# ── GH-01..04: parse_content_page ────────────────────────────────────────────

class ParseContentPageTests(unittest.TestCase):

    def test_gh01_parse_content_page(self):
        r = gh.parse_content_page(CONTENT_HTML)
        self.assertEqual(r["title"], "غدیر در قرآن")
        self.assertEqual(r["section"], "آخرین اخبار")
        self.assertEqual(r["date"], "2007-12-27")
        self.assertIn("بسم الله الرحمن الرحیم", r["text"])
        self.assertIn("الهی انطقنی بالهدی", r["text"])
        self.assertNotIn("دیدگاه ۱", r["text"])  # comments outside entry-content
        self.assertEqual(r["url"], "https://gharaati.ir/%d8%ba%d8%af%db%8c%d8%b1-%d8%af%d8%b1-%d9%82%d8%b1%D8%A2%D9%86-3/")
        self.assertTrue(r["content_hash"])
        self.assertEqual(len(r["content_hash"]), 16)
        self.assertEqual(r["content_hash"], gh.content_hash(r["text"]))

    def test_gh02_parse_content_page_no_entry_content(self):
        """Fallback to largest <p> blocks when no entry-content div."""
        r = gh.parse_content_page(CONTENT_HTML_NO_ENTRY)
        self.assertEqual(r["title"], "عنوان ساده")
        self.assertEqual(r["date"], "2020-05-04")
        self.assertIn("پاراگراف بلند اول", r["text"])
        self.assertIn("پاراگراف بلند دوم", r["text"])
        self.assertTrue(r["content_hash"])

    def test_gh03_parse_empty(self):
        r = gh.parse_content_page("")
        self.assertEqual(r["title"], "")
        self.assertEqual(r["text"], "")
        self.assertEqual(r["content_hash"], gh.content_hash(""))
        r2 = gh.parse_content_page(None)
        self.assertEqual(r2["title"], "")

    def test_gh04_content_hash_stable(self):
        h1 = gh.content_hash("متن تست")
        h2 = gh.content_hash("متن تست")
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 16)
        self.assertNotEqual(h1, gh.content_hash("متن متفاوت"))


# ── GH-05..06: parse_listing ─────────────────────────────────────────────────

class ParseListingTests(unittest.TestCase):

    def test_gh05_parse_listing(self):
        items = gh.parse_listing(LISTING_HTML)
        # 4 post-url anchors, 1 duplicate → 3 unique
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0][0], "https://gharaati.ir/ceremony-honoring-the-martyrs-of-resistance/")
        self.assertEqual(items[0][1], "مراسم گرامیداشت شهدای مقاومت برگزار شد")
        self.assertEqual(items[1][0], "https://gharaati.ir/%d8%aa%d8%b9%d8%a7%d9%85%d9%84-%d8%af%d8%b1-%d9%82%d8%b1%D8%A2%D9%84/")
        self.assertEqual(items[1][1], "تعامل در قرآن")
        self.assertEqual(items[2][0], "https://gharaati.ir/%d8%af%d8%b1%d8%b3-%d8%b3%d8%a7%d9%84%d9%85/")
        self.assertEqual(items[2][1], "درس سالم")
        # non-post links excluded
        for url, _, _ in items:
            self.assertNotIn("/category/", url)
            self.assertNotIn("/author/", url)
            self.assertNotIn(".jpg", url)

    def test_gh06_parse_empty_listing(self):
        self.assertEqual(gh.parse_listing(""), [])
        self.assertEqual(gh.parse_listing("<html></html>"), [])


# ── GH-07: parse_next_page_url ───────────────────────────────────────────────

class ParseNextPageTests(unittest.TestCase):

    def test_gh07_rel_next(self):
        u = gh.parse_next_page_url(LISTING_HTML)
        self.assertEqual(u, "https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/page/2/")

    def test_gh07b_page2_fallback(self):
        u = gh.parse_next_page_url('<html><body><a href="https://gharaati.ir/category/x/page/2/">بعدی</a></body></html>')
        self.assertEqual(u, "https://gharaati.ir/category/x/page/2/")

    def test_gh07c_no_next(self):
        self.assertEqual(gh.parse_next_page_url('<html><body>nothing</body></html>'), "")
        self.assertEqual(gh.parse_next_page_url(""), "")


# ── GH-08..09: sitemap parsing ───────────────────────────────────────────────

class SitemapTests(unittest.TestCase):

    def test_gh08_parse_sitemap_index(self):
        urls = gh.parse_sitemap_index(WP_SITEMAP_INDEX)
        self.assertEqual(urls, ["https://gharaati.ir/wp-sitemap-posts-post-1.xml"])

    def test_gh09_parse_sitemap_posts(self):
        urls = gh.parse_sitemap_posts(POSTS_SITEMAP)
        self.assertEqual(len(urls), 3)
        self.assertEqual(urls[0], "https://gharaati.ir/post-one/")


# ── GH-10..14: crawl orchestration with FakeSession ──────────────────────────

class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def json(self):
        return json_module.loads(self.text) if self.text else {}


class FakeSession:
    def __init__(self, pages=None):
        self.pages = dict(pages or {})
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(("GET", url))
        return FakeResponse(self.pages.get(url, ""), 200)

    def post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json))
        return FakeResponse(json_module.dumps({"status": "inserted"}), 200)


class ErrorSession:
    def get(self, url, timeout=None):
        raise RuntimeError("network down")


class CrawlGharaatiTests(unittest.TestCase):

    CATS_URL = "https://gharaati.ir/wp-sitemap-taxonomies-category-1.xml"
    CAT1 = "https://gharaati.ir/category/%d8%a7%d8%ae%d8%a8%d8%a7%d8%b1/"
    POST1 = "https://gharaati.ir/%d8%aa%d8%b9%d8%a7%d9%85%d9%84-%d8%af%d8%b1-%d9%82%d8%b1%D8%A2%D9%84/"
    POST2 = "https://gharaati.ir/%d8%af%d8%b1%d8%b3-%d8%b3%d8%a7%d9%84%d9%85/"
    CEREMONY = "https://gharaati.ir/ceremony-honoring-the-martyrs-of-resistance/"
    PAGE2_POST = "https://gharaati.ir/%D8%B3%d8%A7%d9%84%d9%85-%d8%a7%d9%88%d9%84/"

    def _cat_session(self, content=CONTENT_HTML):
        """FakeSession with category sitemap + listing pages + content for all
        discovered post URLs (page 1: 3 unique, page 2: 1)."""
        return FakeSession({
            self.CATS_URL: CATS_SITEMAP,
            self.CAT1: LISTING_HTML,
            self.CAT1 + "page/2/": LISTING_HTML_PAGE2,
            self.POST1: content,
            self.POST2: content,
            self.CEREMONY: content,
            self.PAGE2_POST: content,
        })

    def test_gh10_crawl_category_walk(self):
        """Category discovery + listing walk + content crawl + submit."""
        content = CONTENT_HTML
        sess = self._cat_session(content)
        stats = gh.crawl_gharaati(
            max_pages=10, backend="http://test:5055",
            session=sess, delay=0, sleep=lambda s: None)
        # 3 unique from page 1 + 1 from page 2 = 4
        self.assertEqual(stats["discovered"], 4)
        self.assertEqual(stats["listing_pages"], 2)
        self.assertEqual(stats["pages"], 4)
        self.assertEqual(stats["extracted"], 4)
        self.assertEqual(stats["submitted"], 4)
        self.assertEqual(stats["errors"], 0)
        posts = [c for c in sess.calls if c[0] == "POST"]
        self.assertEqual(len(posts), 4)
        self.assertEqual(posts[0][1], "http://test:5055/api/gharaati/submit")
        self.assertEqual(posts[0][2]["content_hash"],
                         gh.content_hash(gh.parse_content_page(content)["text"]))

    def test_gh11_crawl_max_pages(self):
        """max_pages limits content pages fetched."""
        sess = self._cat_session()
        stats = gh.crawl_gharaati(
            max_pages=1, backend="",
            session=sess, delay=0, sleep=lambda s: None)
        self.assertEqual(stats["pages"], 1)
        self.assertEqual(stats["extracted"], 1)

    def test_gh12_crawl_start_url(self):
        """start_url crawls a single page directly."""
        sess = FakeSession({
            self.POST1: CONTENT_HTML,
        })
        stats = gh.crawl_gharaati(
            start_url=self.POST1, max_pages=5, backend="",
            session=sess, delay=0, sleep=lambda s: None)
        self.assertEqual(stats["pages"], 1)
        self.assertEqual(stats["extracted"], 1)
        self.assertEqual(stats["discovered"], 1)
        self.assertEqual(stats["listing_pages"], 0)

    def test_gh13_crawl_sitemap_discovery(self):
        """--sitemap discovery path."""
        sess = FakeSession({
            "https://gharaati.ir/wp-sitemap.xml": WP_SITEMAP_INDEX,
            "https://gharaati.ir/wp-sitemap-posts-post-1.xml": POSTS_SITEMAP,
            "https://gharaati.ir/post-one/": CONTENT_HTML,
            "https://gharaati.ir/%d9%85%d9%82%d8%a7%d9%84%d8%a9-%d8%af%d9%88/": CONTENT_HTML_NO_ENTRY,
        })
        stats = gh.crawl_gharaati(
            use_sitemap=True, max_pages=10, backend="",
            session=sess, delay=0, sleep=lambda s: None)
        self.assertEqual(stats["discovered"], 2)  # dedup in POSTS_SITEMAP
        self.assertEqual(stats["pages"], 2)
        self.assertEqual(stats["extracted"], 2)
        self.assertEqual(stats["errors"], 0)

    def test_gh14_crawl_error_isolation(self):
        """One bad page doesn't stop the crawl."""
        content = CONTENT_HTML
        sess = FakeSession({
            self.CATS_URL: CATS_SITEMAP,
            self.CAT1: LISTING_HTML,
            self.CAT1 + "page/2/": "",
            self.POST1: "<<<garbage>>>{not html",
            self.POST2: content,
            self.CEREMONY: content,
        })
        stats = gh.crawl_gharaati(
            max_pages=10, backend="",
            session=sess, delay=0, sleep=lambda s: None)
        # 3 unique posts from page 1; page 2 empty → stop.
        # Garbage page still parsed (empty text, no crash).
        self.assertEqual(stats["pages"], 3)
        self.assertEqual(stats["extracted"], 3)
        self.assertEqual(stats["errors"], 0)


class CrawlPageTests(unittest.TestCase):

    def test_crawl_page_network_error(self):
        result, resp = gh.crawl_page(
            "/post-one/", session=ErrorSession(),
            backend="", sleep=lambda s: None, retries=2)
        self.assertEqual(result.get("error"), "fetch_failed")
        self.assertIsNone(resp)

    def test_crawl_page_404(self):
        sess = FakeSession({})  # all URLs → empty (404 behavior)
        result, resp = gh.crawl_page("/post-one/", session=sess,
                                     backend="", sleep=lambda s: None)
        self.assertEqual(result.get("error"), "not_found")

    def test_crawl_page_submit_payload(self):
        sess = FakeSession({
            "https://gharaati.ir/post-one/": CONTENT_HTML,
        })
        result, resp = gh.crawl_page(
            "https://gharaati.ir/post-one/", session=sess,
            backend="http://test:5055", sleep=lambda s: None)
        self.assertEqual(result["title"], "غدیر در قرآن")
        self.assertEqual(result["section"], "آخرین اخبار")
        self.assertEqual(result["date"], "2007-12-27")
        self.assertTrue(result["content_hash"])
        self.assertIsNotNone(resp)
        self.assertEqual(resp["status"], "inserted")
        posts = [c for c in sess.calls if c[0] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0][1], "http://test:5055/api/gharaati/submit")
        payload = posts[0][2]
        self.assertEqual(payload["source_url"], "https://gharaati.ir/post-one/")
        self.assertEqual(payload["title"], "غدیر در قرآن")
        self.assertEqual(payload["content_hash"], result["content_hash"])


# ── strip_tags / div extraction ──────────────────────────────────────────────

class StripTagsTests(unittest.TestCase):

    def test_strip_tags(self):
        self.assertEqual(gh.strip_tags("<p>Hello</p>"), "Hello")
        self.assertEqual(gh.strip_tags("A<br/>B"), "A\nB")
        self.assertEqual(gh.strip_tags("A</p>B"), "A\nB")
        self.assertEqual(gh.strip_tags("& &laquo;test&raquo;"), "& «test»")
        self.assertEqual(gh.strip_tags("  <p>  line1  </p>  <p>line2</p>  "),
                         "line1\nline2")
        self.assertEqual(gh.strip_tags(""), "")
        self.assertEqual(gh.strip_tags(None), "")

    def test_extract_nested_divs(self):
        html = '<div class="a"><div class="b">inner</div><p>after</p></div><div>other</div>'
        m = gh.re.search(r'<div[^>]*class="a"[^>]*>', html)
        body = gh._extract_div_body(html, m)
        self.assertIn("inner", body)
        self.assertIn("after", body)
        self.assertNotIn("other", body)


if __name__ == "__main__":
    unittest.main()
