"""
Gharaati.ir Crawler — Standalone Python Crawler
===============================================
Crawls https://gharaati.ir/ (درسهایی از قرآن — Persian religious content site).

SITE STRUCTURE (verified live 2026-11-30, evidence/gharaati_recon*.txt):
- Platform: WordPress. robots.txt: only /wp-admin/ disallowed.
- Content pages: /{slug}/ (single-level, ~3543 posts in wp-sitemap)
- Title: <span class="post-title" itemprop="headline"> (also <title>TITLE – درسهایی از قرآن</title>)
- Date: <time datetime="YYYY-MM-DDTHH:MM:SS+03:30">
- Body: <div class="entry-content clearfix single-post-content"> (div-depth-matched)
- Categories: /category/{slug}/ (84 terms, some with year sub-archives /{year}/)
- Listing: /category/{slug}/page/N/ with <article> blocks + rel="next"
- Sitemap: /wp-sitemap.xml → wp-sitemap-posts-post-{1,2}.xml (bulk discovery)

DISCOVERY STRATEGY:
- Default: category walk — for each category, follow /page/N/ via rel="next"
  until exhausted, collecting post URLs (deduplicated).
- --max-listing-pages N limits the number of listing pages fetched per run.
- --start-url: crawl a single content page directly.
- --sitemap: bulk-discover all post URLs from the WordPress sitemap.

IDEMPOTENCY:
- content_hash = sha256(text)[:16] used as stable source_id
- Backend skips pages whose content_hash or source_url already exists

USAGE:
    python scrape_gharaati.py --max-pages 10
    python scrape_gharaati.py --max-pages 20 --backend http://127.0.0.1:5055
    python scrape_gharaati.py --parse-only --start-url /%D8%BA%D8%AF%DB%8C%D8%B1-%D8%AF%D8%B1-%D9%82%D8%B1%D8%A2%D9%86-3/
    python scrape_gharaati.py --sitemap --max-pages 5
"""
import hashlib
import html as html_mod
import json
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.parse

try:
    import requests
    import urllib3
    urllib3.disable_warnings()
except ImportError:
    requests = None
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

BASE = "https://gharaati.ir"
BACKEND_DEFAULT = "http://127.0.0.1:5055"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*",
    "Accept-Language": "fa,en-US;q=0.9,en;q=0.8",
}

SITE_TITLE = "درسهایی از قرآن"

_session = None


def get_session():
    """Create a requests session (lazy, for testability).

    Falls back to a urllib-based shim when `requests` is not installed,
    so the CLI works in minimal environments.
    """
    global _session
    if _session is None:
        if requests is not None:
            _session = requests.Session()
            _session.trust_env = False
            _session.headers.update(HEADERS)
            _session.verify = False
        else:
            _session = _UrllibSession()
    return _session


class _UrllibResp:
    def __init__(self, text, status_code):
        self.text = text
        self.status_code = status_code

    def json(self):
        return json.loads(self.text) if self.text else {}


class _UrllibSession:
    """Minimal requests.Session-compatible shim over urllib (no deps)."""

    def __init__(self):
        self.headers = dict(HEADERS)
        self.verify = True
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self._ctx = ctx

    def get(self, url, timeout=15):
        req = urllib.request.Request(url, headers=self.headers)
        try:
            r = urllib.request.urlopen(req, timeout=timeout, context=self._ctx)
            body = r.read().decode("utf-8", errors="replace")
            return _UrllibResp(body, r.status)
        except urllib.error.HTTPError as e:
            return _UrllibResp("", e.code)
        except Exception:
            raise

    def post(self, url, json=None, timeout=30):
        data = json.dumps(json or {}).encode("utf-8")
        headers = dict(self.headers, **{"Content-Type": "application/json"})
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            r = urllib.request.urlopen(req, timeout=timeout, context=self._ctx)
            body = r.read().decode("utf-8", errors="replace")
            return _UrllibResp(body, r.status)
        except urllib.error.HTTPError as e:
            return _UrllibResp("", e.code)


# ── Pure parsing functions (no network) ──────────────────────────────────────

def content_hash(text):
    """Stable 16-char hash of content text."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def strip_tags(html_fragment):
    """HTML fragment → plain text (br/p/div → newlines, tags removed, entities decoded)."""
    s = re.sub(r'<br\s*/?>', '\n', html_fragment or '', flags=re.I)
    s = re.sub(r'</p>', '\n', s, flags=re.I)
    s = re.sub(r'</div>', '\n', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = html_mod.unescape(s)
    lines = [ln.strip() for ln in s.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _extract_div_body(html, start_match):
    """Given a match on an opening <div>, return inner HTML up to the matching </div>."""
    rest = html[start_match.end():]
    depth = 1
    pos = 0
    while depth > 0 and pos < len(rest):
        next_open = rest.find('<div', pos)
        next_close = rest.find('</div>', pos)
        if next_close == -1:
            break
        if next_open != -1 and next_open < next_close:
            depth += 1
            pos = next_open + 4
        else:
            depth -= 1
            if depth == 0:
                return rest[:next_close]
            pos = next_close + 6
    return rest


def parse_content_page(html):
    """Parse a gharaati.ir content page → dict with all extractable fields.

    Returns:
        {
            "title": str,          # post-title span (headline)
            "section": str,        # primary category name
            "date": str,           # ISO date (YYYY-MM-DD) from <time datetime>
            "text": str,           # full article text (entry-content)
            "content_hash": str,   # sha256[:16] of text
            "url": str,            # canonical URL if extractable
        }
    """
    result = {
        "title": "",
        "section": "",
        "date": "",
        "text": "",
        "content_hash": "",
        "url": "",
    }
    if not html:
        result["content_hash"] = content_hash("")
        return result

    # Title: span.post-title[itemprop=headline], fallback to first h1, then <title>
    t = re.search(r'<span[^>]*class="[^"]*post-title[^"]*"[^>]*>(.*?)</span>', html, re.S)
    if t:
        result["title"] = html_mod.unescape(re.sub(r'<[^>]+>', '', t.group(1))).strip()
    if not result["title"]:
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        if h1:
            result["title"] = html_mod.unescape(re.sub(r'<[^>]+>', '', h1.group(1))).strip()
    if not result["title"]:
        tt = re.search(r'<title>([^<]*)</title>', html)
        if tt:
            full = tt.group(1).strip()
            if SITE_TITLE in full:
                result["title"] = full.rsplit(SITE_TITLE, 1)[0].strip(" -–\u2013")
            else:
                result["title"] = full

    # Section: first category link found on the page (badge / breadcrumb).
    # Look inside <a ...>...</a> and capture the first text run that is
    # not a trailing "→" arrow character.
    c = re.search(r'<a[^>]*href="[^"]*/category/[^"]+"[^>]*>(.*?)</a>', html, re.S)
    if c:
        txt = re.sub(r'<[^>]+>', '', c.group(1))
        txt = re.sub(r'[\u2192\u2190\u2194\u00bb\u00ab\u2026\s]+$', '', txt).strip()
        result["section"] = html_mod.unescape(txt)
    if not result["section"]:
        c = re.search(r'href="[^"]*/category/([^/"]+)/?"[^>]*>([^<]{2,60})<', html)
        if c:
            result["section"] = html_mod.unescape(c.group(2)).strip()
    if not result["section"]:
        # Fallback: site name in <title> "TITLE – درسهایی از قرآن"
        result["section"] = SITE_TITLE

    # Date: <time datetime="..."> → YYYY-MM-DD
    tm = re.search(r'<time[^>]*datetime="([^"]+)"', html, re.I)
    if tm:
        result["date"] = tm.group(1)[:10]

    # Body: div.entry-content (div-depth-matched). Fallbacks: single-post-content, articleBody, largest <p> blocks.
    body = ""
    m = re.search(r'<div[^>]*class="[^"]*entry-content[^"]*"[^>]*>', html)
    if not m:
        m = re.search(r'<div[^>]*class="[^"]*single-post-content[^"]*"[^>]*>', html)
    if not m:
        m = re.search(r'<div[^>]*itemprop="articleBody"[^>]*>', html)
    if m:
        body = strip_tags(_extract_div_body(html, m))
    if len(body) < 40:
        paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.S)
        parts = [strip_tags(p) for p in paras]
        parts = [p for p in parts if len(p) > 20]
        if parts:
            body = "\n".join(parts)
    result["text"] = body

    # Canonical URL
    can = re.search(r'<link[^>]*rel="canonical"[^>]*href="([^"]+)"', html)
    if not can:
        can = re.search(r'<link[^>]*href="([^"]+)"[^>]*rel="canonical"', html)
    if can:
        result["url"] = can.group(1).strip()

    result["content_hash"] = content_hash(result["text"])
    return result


def _post_like_url(url):
    """True if the URL looks like a content post (not category/tag/author/media)."""
    if not url or not url.startswith("http"):
        return False
    path = urllib.parse.urlsplit(url).path
    if re.search(r'\.(jpe?g|png|gif|webp|mp3|mp4|pdf|mov|avi)$', path, re.I):
        return False
    if re.search(r'/(category|tag|author|page|wp-content|wp-includes|feed)\b', path):
        return False
    return True


def parse_listing(html):
    """Parse a category/listing page → list of (url, title, author) article links.

    Primary: <a ... class="post-url post-title" ...>TITLE</a> (WordPress listing
    item titles). Fallback: any post-like <a> inside <article> blocks.
    Deduplicated by URL, DOM order preserved. Non-post URLs excluded.
    """
    if not html:
        return []
    out = []
    seen = set()
    for m in re.finditer(r'<a[^>]*>(.*?)</a>', html, re.S):
        inner = m.group(1)
        am = re.search(r'<a[^>]*class="[^"]*post-url[^"]*"[^>]*href="([^"]+)"',
                       m.group(0))
        if not am:
            am = re.search(r'<a[^>]*href="([^"]+)"[^>]*class="[^"]*post-url[^"]*"',
                           m.group(0))
        if not am:
            continue
        url = am.group(1)
        if not _post_like_url(url):
            continue
        clean = html_mod.unescape(re.sub(r'<[^>]+>', '', inner)).strip()
        out.append((url, clean, ""))
    if not out:
        # Fallback: any post-like <a> inside <article> blocks
        for block in re.finditer(r'<article[^>]*>(.*?)</article>', html, re.S):
            for am in re.finditer(r'<a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>',
                                  block.group(1), re.S):
                url = am.group(1)
                if not _post_like_url(url):
                    continue
                title = html_mod.unescape(re.sub(r'<[^>]+>', '', am.group(2))).strip()
                out.append((url, title, ""))
    # Dedup
    dedup = []
    for url, title, author in out:
        if url in seen:
            continue
        seen.add(url)
        dedup.append((url, title, author))
    return dedup


def parse_next_page_url(html):
    """Extract the /page/N+1/ URL from a listing page (rel="next" or /page/2/ link)."""
    if not html:
        return ""
    m = re.search(r'<link[^>]*rel="next"[^>]*href="([^"]+)"', html, re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r'href="(https?://[^"]*/page/2/)"', html)
    if m:
        return m.group(1).strip()
    return ""


def parse_sitemap_index(xml_text):
    """Parse wp-sitemap.xml → list of post-sitemap URLs."""
    if not xml_text:
        return []
    out = []
    for u in re.findall(r'<loc>([^<]+)</loc>', xml_text):
        if 'posts-post' in u:
            out.append(u)
    return out


def parse_sitemap_posts(xml_text):
    """Parse wp-sitemap-posts-post-N.xml → list of post URLs."""
    if not xml_text:
        return []
    return re.findall(r'<loc>([^<]+)</loc>', xml_text)


# ── Network helpers ──────────────────────────────────────────────────────────

def _get(session, url, retries=3, timeout=15, sleep=time.sleep):
    """GET with retries. Returns text on 200, "" on 404, None on final failure."""
    for attempt in range(max(1, retries)):
        try:
            r = session.get(url, timeout=timeout)
            if r.status_code == 200:
                return r.text
            if r.status_code == 404:
                return ""
        except Exception:
            pass
        if attempt < retries - 1:
            sleep(2 * (attempt + 1))
    return None


def _post_json(session, url, payload, timeout=30):
    """POST JSON. Returns parsed JSON or {"error": ...}."""
    try:
        r = session.post(url, json=payload, timeout=timeout)
        return r.json()
    except Exception as e:
        return {"error": str(e)}


# ── Discovery ────────────────────────────────────────────────────────────────

def discover_categories(session=None, retries=3, timeout=15, sleep=time.sleep):
    """Discover top-level category URLs from the category sitemap taxonomy.

    Falls back to parsing the home page for /category/ links.
    Returns [(decoded_name, category_url), ...]
    """
    sess = session or get_session()
    xml = _get(sess, f"{BASE}/wp-sitemap-taxonomies-category-1.xml",
               retries=retries, timeout=timeout, sleep=sleep)
    out = []
    if xml:
        for u in re.findall(r'<loc>([^<]+)</loc>', xml):
            if '/category/' not in u:
                continue
            slug = u.split('/category/', 1)[1].strip('/').split('/')[0]
            name = urllib.parse.unquote(slug)
            base_url = f"{BASE}/category/{slug}/"
            if (name, base_url) not in out:
                out.append((name, base_url))
    if not out:
        home = _get(sess, f"{BASE}/", retries=retries, timeout=timeout, sleep=sleep)
        if home:
            seen = set()
            for u in re.findall(r'href="(https?://gharaati\.ir/category/[^"/]+/)"', home):
                slug = u.rstrip('/').split('/')[-1]
                name = urllib.parse.unquote(slug)
                if u not in seen:
                    seen.add(u)
                    out.append((name, u))
    return out


def discover_category_listing(cat_url, session=None, page=1, retries=3,
                              timeout=15, sleep=time.sleep):
    """Walk one listing page of a category → (articles, next_page_url)."""
    sess = session or get_session()
    if page == 1:
        url = cat_url if cat_url.endswith('/') else cat_url + '/'
    else:
        base = cat_url if cat_url.endswith('/') else cat_url + '/'
        url = f"{base}page/{page}/"
    html = _get(sess, url, retries=retries, timeout=timeout, sleep=sleep)
    if html is None or not html:
        return [], ""
    articles = parse_listing(html)
    return articles, parse_next_page_url(html)


def discover_from_sitemap(session=None, retries=3, timeout=15, sleep=time.sleep):
    """Bulk-discover all post URLs via the WordPress sitemap."""
    sess = session or get_session()
    idx = _get(sess, f"{BASE}/wp-sitemap.xml", retries=retries,
               timeout=timeout, sleep=sleep)
    urls = []
    if idx:
        for sm in parse_sitemap_index(idx):
            xml = _get(sess, sm, retries=retries, timeout=timeout, sleep=sleep)
            if xml:
                urls.extend(parse_sitemap_posts(xml))
            if sleep and sleep is not time.sleep:
                sleep(0.5)
    # Dedup, preserve order
    seen = set()
    out = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


# ── Crawl orchestration ──────────────────────────────────────────────────────

def crawl_page(page_url, session=None, backend=BACKEND_DEFAULT,
               retries=3, timeout=15, sleep=time.sleep):
    """Fetch and parse one content page, optionally submit to backend.

    Returns (result_dict, submit_response_or_None).
    """
    sess = session or get_session()
    url = page_url if page_url.startswith("http") else f"{BASE}{page_url}"
    # Skip obvious non-content assets (images, media)
    if re.search(r'\.(jpe?g|png|gif|webp|mp3|mp4|pdf|mov|avi)(\?|$)', url, re.I):
        return {"error": "skipped_asset", "url": url}, None
    html = _get(sess, url, retries=retries, timeout=timeout, sleep=sleep)
    if html is None:
        return {"error": "fetch_failed", "url": url}, None
    if not html:
        return {"error": "not_found", "url": url}, None

    result = parse_content_page(html)
    if not result["url"]:
        result["url"] = url

    submit_resp = None
    if backend:
        payload = {
            "source_url": url,
            "title": result["title"],
            "section": result["section"],
            "date": result["date"],
            "text": result["text"],
            "content_hash": result["content_hash"],
        }
        submit_resp = _post_json(sess, f"{backend}/api/gharaati/submit", payload)

    return result, submit_resp


def crawl_gharaati(section=None, max_pages=0, start_url=None,
                   max_listing_pages=20, use_sitemap=False,
                   backend=BACKEND_DEFAULT, session=None, delay=1.0,
                   retries=3, timeout=15, sleep=time.sleep):
    """Main crawl function.

    Args:
        section: optional category filter (decoded name or slug)
        max_pages: max content pages to fetch (0 = unlimited)
        start_url: specific content URL to crawl (single page mode)
        max_listing_pages: listing pages per category (default 20)
        use_sitemap: discover via sitemap instead of category walk
        backend: backend URL for submission
        session: requests session (injectable for tests)
        delay: seconds between content page requests
        retries: retry count per request
        timeout: request timeout
        sleep: sleep function (injectable for tests)

    Returns: stats dict.
    """
    sess = session or get_session()
    if sleep is None:
        sleep = lambda s: None

    stats = {
        "discovered": 0,
        "extracted": 0,
        "submitted": 0,
        "skipped": 0,
        "errors": 0,
        "pages": 0,
        "listing_pages": 0,
    }

    urls = []  # (url, order) — deduplicated
    seen = set()

    def add(url):
        if url and url not in seen:
            seen.add(url)
            urls.append(url)

    if start_url:
        add(start_url if start_url.startswith("http") else f"{BASE}{start_url}")
        stats["discovered"] = 1
    elif use_sitemap:
        for u in discover_from_sitemap(sess, retries, timeout, sleep):
            add(u)
        stats["discovered"] = len(urls)
    else:
        # Category walk
        cats = discover_categories(sess, retries, timeout, sleep)
        if section:
            cats = [(n, u) for n, u in cats
                    if section in (n, u.split('/category/')[1].rstrip('/') if '/category/' in u else '')]
        for cat_name, cat_url in cats:
            if max_pages and stats["pages"] >= max_pages:
                break
            page = 1
            next_url = cat_url
            while next_url and page <= max_listing_pages:
                if max_pages and stats["pages"] >= max_pages:
                    break
                html = _get(sess, next_url, retries=retries, timeout=timeout, sleep=sleep)
                if html is None or not html:
                    break
                stats["listing_pages"] += 1
                articles = parse_listing(html)
                for a_url, _title, _author in articles:
                    add(a_url)
                    stats["discovered"] = len(urls)
                next_url = parse_next_page_url(html)
                page += 1
                if delay:
                    sleep(delay)

    # Crawl each URL
    for url in urls:
        if max_pages and stats["pages"] >= max_pages:
            break
        try:
            result, submit_resp = crawl_page(
                url, sess, backend=backend,
                retries=retries, timeout=timeout, sleep=sleep)
            stats["pages"] += 1
            if "error" in result:
                stats["errors"] += 1
            else:
                stats["extracted"] += 1
                if submit_resp:
                    status = submit_resp.get("status", "")
                    if status == "inserted":
                        stats["submitted"] += 1
                    elif status == "skipped":
                        stats["skipped"] += 1
            print(f"  [{stats['pages']}] {url[:80]} → "
                  f"{'ERR' if 'error' in result else result.get('title', '?')[:50]}")
        except Exception as e:
            stats["errors"] += 1
            print(f"  [{stats['pages']}] {url[:80]} → EXCEPTION: {e}")
        if delay:
            sleep(delay)

    return stats


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(
        description="Crawl gharaati.ir (درسهایی از قرآن) into the toolkit backend.")
    ap.add_argument("--section", default=None,
                    help="Category filter (decoded name or slug, e.g. 'اخبار')")
    ap.add_argument("--max-pages", type=int, default=0,
                    help="Max content pages to fetch (0 = unlimited)")
    ap.add_argument("--max-listing-pages", type=int, default=20,
                    help="Max listing pages per category (default: 20)")
    ap.add_argument("--start-url", default=None,
                    help="Crawl a single content URL")
    ap.add_argument("--sitemap", action="store_true",
                    help="Discover via WordPress sitemap instead of category walk")
    ap.add_argument("--backend", default=BACKEND_DEFAULT,
                    help=f"Backend URL (default: {BACKEND_DEFAULT})")
    ap.add_argument("--delay", type=float, default=1.5,
                    help="Seconds between requests (default: 1.5)")
    ap.add_argument("--parse-only", action="store_true",
                    help="Parse pages without submitting to backend")
    args = ap.parse_args(argv)

    backend = "" if args.parse_only else args.backend

    print(f"gharaati.ir crawler (درسهایی از قرآن)")
    print(f"  backend: {backend or '(parse-only)'}")
    if args.section:
        print(f"  section: {args.section}")
    if args.start_url:
        print(f"  start-url: {args.start_url}")
    if args.sitemap:
        print(f"  discovery: sitemap")
    print(f"  max-pages: {args.max_pages or 'unlimited'}")
    print(f"  max-listing-pages: {args.max_listing_pages}")
    print()

    stats = crawl_gharaati(
        section=args.section,
        max_pages=args.max_pages,
        start_url=args.start_url,
        max_listing_pages=args.max_listing_pages,
        use_sitemap=args.sitemap,
        backend=backend,
        delay=args.delay,
    )

    print()
    print("=" * 50)
    print(f"  Discovered:      {stats['discovered']}")
    print(f"  Listing pages:   {stats['listing_pages']}")
    print(f"  Pages:           {stats['pages']}")
    print(f"  Extracted:       {stats['extracted']}")
    print(f"  Submitted:       {stats['submitted']}")
    print(f"  Skipped:         {stats['skipped']}")
    print(f"  Errors:          {stats['errors']}")
    print("=" * 50)

    if args.parse_only:
        print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
