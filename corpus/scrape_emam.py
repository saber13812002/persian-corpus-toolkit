"""
Emam.com Scraper — Standalone Python Crawler
=============================================
Crawls https://emam.com/ (سایت جامع امام خمینی) for Persian religious content.

SITE STRUCTURE (verified live 2026-11-30):
- Content pages: /posts/view/{id}/{slug}
- Main content: <div class="text-justify" id="body" itemprop="articleBody">
- Title: <h1 itemprop="headline">
- Date: <time datetime="1979-11-30" itemprop="datePublished">
- Section: from <title> tag (e.g., "صحیفه امام خمینی")
- Sahifeh by date: /posts/sahifehbydate/{year}/{month}/{day}/{page}
- Sahifeh list: /posts/sahifehlistbydate/{MMDD} (all years for a date)
- RSS: /posts/index.rss (20 latest items)
- robots.txt: only disallows /admin/people/login

DISCOVERY STRATEGY:
- Year-by-year walk (like khamenei.ir): for each Jalali year (36..64),
  check each day (or sample days) via /posts/sahifehlistbydate/{MMDD}.
- Alternatively: walk /posts/sahifehbydate/{year}/{month}/{day}/1 pages.
- RSS feed provides the 20 newest items as a seed.

IDEMPOTENCY:
- content_hash = sha256(text)[:16] used as stable source_id
- Backend skips pages whose content_hash already exists

USAGE:
    python scrape_emam.py --year 58 --max-pages 10
    python scrape_emam.py --parse-only --start-url /posts/view/2142/...
    python scrape_emam.py --section sahideh --backend http://127.0.0.1:5055
"""
import hashlib
import html as html_mod
import json
import re
import sys
import time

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

BASE = "https://emam.com"
BACKEND_DEFAULT = "http://127.0.0.1:5055"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*",
    "Accept-Language": "fa,en-US;q=0.9,en;q=0.8",
}

# Sahifeh archive spans Jalali years 36–64 (from recon: 41..64 confirmed)
SAHIFEH_YEAR_MIN = 36
SAHIFEH_YEAR_MAX = 64
# Persian calendar: 12 months, 31 days (months 1-6: 31d, 7-11: 30d, 12: 29/30d)
MONTH_DAYS = {1: 31, 2: 31, 3: 31, 4: 31, 5: 31, 6: 31,
              7: 30, 8: 30, 9: 30, 10: 30, 11: 30, 12: 30}

_session = None


def get_session():
    """Create a requests session (lazy, for testability)."""
    global _session
    if _session is None:
        if requests is None:
            raise RuntimeError("requests library not available")
        _session = requests.Session()
        _session.trust_env = False
        _session.headers.update(HEADERS)
        _session.verify = False
    return _session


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


def parse_content_page(html):
    """Parse an emam.com content page → dict with all extractable fields.

    Returns:
        {
            "post_id": str,        # numeric ID from URL or page
            "title": str,          # h1 title
            "section": str,        # category from <title> tag
            "date": str,           # ISO date from <time datetime>
            "date_display": str,   # display date text
            "text": str,           # full article text (articleBody)
            "content_hash": str,   # sha256[:16] of text
            "location": str,       # contentLocation if present
            "subject": str,        # موضوع field
            "reference": str,      # شناسه ارجاع (book reference)
            "url": str,            # canonical URL if extractable
        }
    """
    result = {
        "post_id": "",
        "title": "",
        "section": "",
        "date": "",
        "date_display": "",
        "text": "",
        "content_hash": "",
        "location": "",
        "subject": "",
        "reference": "",
        "url": "",
    }
    if not html:
        result["content_hash"] = content_hash("")
        return result

    # Title from h1
    h1 = re.search(r'<h1[^>]*itemprop="headline"[^>]*>(.*?)</h1>', html, re.S)
    if h1:
        result["title"] = re.sub(r'<[^>]+>', '', h1.group(1)).strip()
        result["title"] = html_mod.unescape(result["title"])
    else:
        # Fallback: first h1
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        if h1:
            result["title"] = re.sub(r'<[^>]+>', '', h1.group(1)).strip()
            result["title"] = html_mod.unescape(result["title"])

    # Section from <title> tag: "TITLE - SECTION - سایت جامع امام خمینی..."
    title_tag = re.search(r'<title>([^<]+)</title>', html)
    if title_tag:
        full_title = title_tag.group(1).strip()
        # Remove the site suffix first, then rsplit on " - " to get section
        site_suffix = "سایت جامع امام خمینی"
        if site_suffix in full_title:
            # Strip the site suffix and any trailing " - " separator
            without_site = full_title.rsplit(site_suffix, 1)[0]
            # Remove trailing separator: "TITLE - SECTION - " → "TITLE - SECTION"
            without_site = without_site.rstrip()
            if without_site.endswith(" - "):
                without_site = without_site[:-3]
            elif without_site.endswith(" -"):
                without_site = without_site[:-2]
            without_site = without_site.strip()
            if " - " in without_site:
                result["section"] = without_site.rsplit(" - ", 1)[1].strip()
        else:
            # Fallback: take last part after " - "
            parts = full_title.rsplit(" - ", 1)
            if len(parts) >= 2:
                result["section"] = parts[1].strip()

    # Date from <time datetime="...">
    time_tag = re.search(
        r'<time\s+datetime="([^"]+)"[^>]*itemprop="datePublished"[^>]*>([^<]*)</time>',
        html, re.I)
    if time_tag:
        result["date"] = time_tag.group(1).strip()
        result["date_display"] = time_tag.group(2).strip()
    else:
        # Fallback: any time with datetime
        time_tag = re.search(r'<time\s+datetime="([^"]+)"', html, re.I)
        if time_tag:
            result["date"] = time_tag.group(1).strip()

    # Main content: div with id="body" and itemprop="articleBody"
    # Strategy: find the opening tag, then extract up to the matching close
    body_start = re.search(
        r'<div[^>]*id="body"[^>]*itemprop="articleBody"[^>]*>', html)
    if not body_start:
        body_start = re.search(
            r'<div[^>]*itemprop="articleBody"[^>]*>', html)
    if body_start:
        # From the opening tag, find content up to </div> that ends the body
        rest = html[body_start.end():]
        # Count nested divs to find the matching close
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
                    result["text"] = strip_tags(rest[:next_close])
                pos = next_close + 6
    else:
        # Last resort: find the largest text block
        paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.S)
        text_parts = [strip_tags(p) for p in paras]
        text_parts = [t for t in text_parts if len(t) > 20]
        if text_parts:
            result["text"] = "\n".join(text_parts)

    result["content_hash"] = content_hash(result["text"])

    # Location
    loc = re.search(r'itemprop="contentLocation"[^>]*>.*?<span[^>]*itemprop="address">([^<]+)</span>',
                    html, re.S)
    if loc:
        result["location"] = loc.group(1).strip()

    # Subject (موضوع)
    subj = re.search(r'<label>موضوع:</label>\s*<div>([^<]+)</div>', html)
    if subj:
        result["subject"] = subj.group(1).strip()

    # Reference (شناسه ارجاع)
    # Note: the <div> may contain an HTML comment with itemprop metadata.
    # Strip comments first, then extract text.
    ref = re.search(r'<label>شناسه ارجاع:</label>\s*<div>(.*?)</div>', html, re.S)
    if ref:
        ref_text = re.sub(r'<!--.*?-->', '', ref.group(1), flags=re.S)
        ref_text = re.sub(r'<[^>]+>', '', ref_text)
        result["reference"] = html_mod.unescape(ref_text).strip()

    # Post ID: prefer mainEntityOfPage (the article's own canonical link)
    # over the first /posts/view/ occurrence (which may be a sidebar link).
    pid = re.search(r'itemprop="mainEntityOfPage"\s+href="/posts/view/(\d+)/', html)
    if not pid:
        pid = re.search(r'href="/posts/view/(\d+)/[^"]*"\s+itemprop="name"', html)
    if not pid:
        pid = re.search(r'/posts/view/(\d+)/', html)
    if pid:
        result["post_id"] = pid.group(1)

    return result


def parse_sahifeh_list(html):
    """Parse /posts/sahifehlistbydate/{MMDD} page → list of article URLs.

    Returns [(post_id, url, title_text), ...] in DOM order.
    """
    if not html:
        return []
    out = []
    seen = set()
    for m in re.finditer(
            r'<a[^>]*href="(/posts/view/(\d+)/[^"]*)"[^>]*>(.*?)</a>', html, re.S):
        url, pid, text = m.group(1), m.group(2), m.group(3)
        if pid in seen:
            continue
        seen.add(pid)
        clean = re.sub(r'<[^>]+>', '', text).strip()
        clean = html_mod.unescape(clean)
        out.append((pid, url, clean))
    return out


def parse_sahifeh_bydate_page(html):
    """Parse /posts/sahifehbydate/{y}/{m}/{d}/{page} → the article content.

    IMPORTANT: sahifehbydate URLs are CONTENT pages, not listing pages.
    Each URL serves one sahideh article directly (title, date, body text,
    reference). There are NO /posts/view/{id}/ links to follow.

    Returns a dict (same shape as parse_content_page) with:
        "sahifeh_url": True  — marker that this is a direct content page
    plus all fields from parse_content_page.
    """
    result = parse_content_page(html)
    result["sahifeh_url"] = True
    # Try to extract post_id from the mainEntityOfPage link
    if not result["post_id"]:
        m = re.search(r'itemprop="mainEntityOfPage"\s+href="/posts/view/(\d+)/', html)
        if m:
            result["post_id"] = m.group(1)
    return result


def parse_rss(xml_text):
    """Parse /posts/index.rss → list of (post_id, url, title, date, description)."""
    if not xml_text:
        return []
    items = re.findall(r'<item>(.*?)</item>', xml_text, re.S)
    out = []
    for item in items:
        t = re.search(r'<title>([^<]+)</title>', item)
        l = re.search(r'<link>([^<]+)</link>', item)
        d = re.search(r'<pubDate>([^<]+)</pubDate>', item)
        desc = re.search(r'<description>([^<]*)</description>', item)
        pid = ""
        url = ""
        if l:
            url = l.group(1).strip()
            pid_m = re.search(r'/posts/view/(\d+)/', url)
            if pid_m:
                pid = pid_m.group(1)
        out.append({
            "post_id": pid,
            "url": url,
            "title": html_mod.unescape(t.group(1)) if t else "",
            "date": d.group(1).strip() if d else "",
            "description": html_mod.unescape(desc.group(1)) if desc else "",
        })
    return out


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

def discover_sahifeh_year(year, month, day, session=None, page=1,
                          retries=3, timeout=15, sleep=time.sleep):
    """Fetch sahideh content for one Jalali date via /posts/sahifehbydate/{y}/{m}/{d}/{page}.

    Returns (article_dict_or_None, has_next_page).
    article_dict: dict from parse_sahifeh_bydate_page (direct content page)
    has_next_page: whether page+1 exists for this date.
    """
    sess = session or get_session()
    url = f"{BASE}/posts/sahifehbydate/{year}/{month:02d}/{day:02d}/{page}"
    html = _get(sess, url, retries=retries, timeout=timeout, sleep=sleep)
    if html is None:
        return None, False
    if not html:
        return None, False
    article = parse_sahifeh_bydate_page(html)
    article["url"] = f"{BASE}/posts/sahifehbydate/{year}/{month:02d}/{day:02d}/{page}"
    # Check for next page (next entry for same date)
    has_next = bool(re.search(rf'/posts/sahifehbydate/{year}/{month:02d}/{day:02d}/{page + 1}', html))
    return article, has_next


def discover_sahifeh_list_by_date(month, day, session=None, retries=3,
                                  timeout=15, sleep=time.sleep):
    """Discover all sahideh articles for a MM/DD date across all years.

    Uses /posts/sahifehlistbydate/{MMDD}.
    Returns [(post_id, url, title), ...]
    """
    sess = session or get_session()
    url = f"{BASE}/posts/sahifehlistbydate/{month:02d}{day:02d}"
    html = _get(sess, url, retries=retries, timeout=timeout, sleep=sleep)
    if not html:
        return []
    return parse_sahifeh_list(html)


def discover_from_rss(session=None, retries=3, timeout=15, sleep=time.sleep):
    """Discover articles from the RSS feed (20 newest)."""
    sess = session or get_session()
    xml = _get(sess, f"{BASE}/posts/index.rss", retries=retries,
               timeout=timeout, sleep=sleep)
    if not xml:
        return []
    return parse_rss(xml)


# ── Crawl orchestration ──────────────────────────────────────────────────────

def crawl_page(post_url, session=None, backend=BACKEND_DEFAULT,
               retries=3, timeout=15, sleep=time.sleep):
    """Fetch and parse one content page, optionally submit to backend.

    Returns (result_dict, submit_response_or_None).
    """
    sess = session or get_session()
    url = post_url if post_url.startswith("http") else f"{BASE}{post_url}"
    html = _get(sess, url, retries=retries, timeout=timeout, sleep=sleep)
    if html is None:
        return {"error": "fetch_failed", "url": url}, None
    if not html:
        return {"error": "not_found", "url": url}, None

    result = parse_content_page(html)
    result["url"] = url
    # Ensure post_id from URL if not found in page
    if not result["post_id"]:
        m = re.search(r'/posts/view/(\d+)/', url)
        if m:
            result["post_id"] = m.group(1)

    # Submit to backend if provided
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
        submit_resp = _post_json(sess, f"{backend}/api/emam/submit", payload)

    return result, submit_resp


def _submit_article(sess, backend, result):
    """Submit a parsed article dict to the backend. Returns submit response or None."""
    if not backend:
        return None
    url = result.get("url", "")
    if not url:
        return None
    payload = {
        "source_url": url,
        "title": result.get("title", ""),
        "section": result.get("section", ""),
        "date": result.get("date", ""),
        "text": result.get("text", ""),
        "content_hash": result.get("content_hash", ""),
    }
    return _post_json(sess, f"{backend}/api/emam/submit", payload)


def _process_result(result, sess, backend, stats):
    """Update stats and print for one processed result dict."""
    stats["pages"] += 1
    if "error" in result:
        stats["errors"] += 1
        print(f"  [{stats['pages']}] ERR: {result.get('url', '?')}")
        return
    stats["extracted"] += 1
    submit_resp = _submit_article(sess, backend, result)
    if submit_resp:
        status = submit_resp.get("status", "")
        if status == "inserted":
            stats["submitted"] += 1
        elif status == "skipped":
            stats["skipped"] += 1
    url = result.get("url", "?")
    print(f"  [{stats['pages']}] {url[:80]} → {result.get('title', '?')[:50]}")


def crawl_emam(section=None, year=None, month=None, day=None,
               max_pages=0, start_url=None, backend=BACKEND_DEFAULT,
               session=None, delay=1.0, retries=3, timeout=15,
               sleep=time.sleep):
    """Main crawl function.

    Two-track design:
    - sahifehbydate URLs are CONTENT pages (parse directly, no second fetch)
    - /posts/view/ URLs from listings/RSS use crawl_page (fetch + parse)

    Args:
        section: optional section filter (e.g., "sahideh")
        year: Jalali year to crawl (36-64)
        month: Jalali month (1-12)
        day: Jalali day (1-31)
        max_pages: max content pages to fetch (0 = unlimited)
        start_url: specific URL to start from
        backend: backend URL for submission
        session: requests session (injectable for tests)
        delay: seconds between requests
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
    }

    def _limit_reached():
        return max_pages > 0 and stats["pages"] >= max_pages

    if start_url:
        # Single URL — fetch and parse via crawl_page
        url = start_url if start_url.startswith("http") else f"{BASE}{start_url}"
        stats["discovered"] = 1
        result, _ = crawl_page(url, sess, backend=backend,
                               retries=retries, timeout=timeout, sleep=sleep)
        _process_result(result, sess, backend, stats)
        return stats

    if year is not None:
        # ── Sahifeh by-date walk ──────────────────────────────────────────
        # sahifehbydate URLs are content pages: parse directly, no second fetch.
        if month is not None and day is not None:
            # Specific date: walk all entries (page 1, 2, 3...)
            page = 1
            while page <= 20 and not _limit_reached():
                article, has_next = discover_sahifeh_year(
                    year, month, day, sess, page=page,
                    retries=retries, timeout=timeout, sleep=sleep)
                if article is None:
                    break
                stats["discovered"] += 1
                _process_result(article, sess, backend, stats)
                if not has_next:
                    break
                page += 1
                if delay:
                    sleep(delay)
        elif month is not None:
            # Specific month: walk all days, each with their entries
            max_day = MONTH_DAYS.get(month, 30)
            for d in range(1, max_day + 1):
                if _limit_reached():
                    break
                page = 1
                while page <= 20 and not _limit_reached():
                    article, has_next = discover_sahifeh_year(
                        year, month, d, sess, page=page,
                        retries=retries, timeout=timeout, sleep=sleep)
                    if article is None:
                        break
                    stats["discovered"] += 1
                    _process_result(article, sess, backend, stats)
                    if not has_next:
                        break
                    page += 1
                    if delay:
                        sleep(delay)
                if delay:
                    sleep(delay)
        else:
            # Full year: walk all months and days
            for m in range(1, 13):
                if _limit_reached():
                    break
                max_day = MONTH_DAYS.get(m, 30)
                for d in range(1, max_day + 1):
                    if _limit_reached():
                        break
                    page = 1
                    while page <= 20 and not _limit_reached():
                        article, has_next = discover_sahifeh_year(
                            year, m, d, sess, page=page,
                            retries=retries, timeout=timeout, sleep=sleep)
                        if article is None:
                            break
                        stats["discovered"] += 1
                        _process_result(article, sess, backend, stats)
                        if not has_next:
                            break
                        page += 1
                        if delay:
                            sleep(delay)
                    if delay:
                        sleep(delay)
    else:
        # ── RSS discovery → /posts/view/ URLs (need second fetch) ─────────
        items = discover_from_rss(sess, retries=retries, timeout=timeout, sleep=sleep)
        stats["discovered"] = len(items)
        for item in items:
            if _limit_reached():
                break
            if item["url"]:
                result, _ = crawl_page(
                    item["url"], sess, backend=backend,
                    retries=retries, timeout=timeout, sleep=sleep)
                _process_result(result, sess, backend, stats)
                if delay:
                    sleep(delay)

    return stats


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(
        description="Crawl emam.com (سایت جامع امام خمینی) into the toolkit backend.")
    ap.add_argument("--section", default=None,
                    help="Section filter (e.g., 'sahideh', 'video', 'audio')")
    ap.add_argument("--year", type=int, default=None,
                    help="Jalali year to crawl (36-64)")
    ap.add_argument("--month", type=int, default=None, help="Jalali month (1-12)")
    ap.add_argument("--day", type=int, default=None, help="Jalali day (1-31)")
    ap.add_argument("--max-pages", type=int, default=0,
                    help="Max content pages to fetch (0 = unlimited)")
    ap.add_argument("--start-url", default=None,
                    help="Start from a specific URL")
    ap.add_argument("--backend", default=BACKEND_DEFAULT,
                    help=f"Backend URL (default: {BACKEND_DEFAULT})")
    ap.add_argument("--delay", type=float, default=1.5,
                    help="Seconds between requests (default: 1.5)")
    ap.add_argument("--parse-only", action="store_true",
                    help="Parse pages without submitting to backend")
    args = ap.parse_args(argv)

    backend = "" if args.parse_only else args.backend

    print(f"emam.com crawler")
    print(f"  backend: {backend or '(parse-only)'}")
    if args.year:
        print(f"  year: {args.year} month: {args.month or 'all'} day: {args.day or 'all'}")
    if args.start_url:
        print(f"  start-url: {args.start_url}")
    print(f"  max-pages: {args.max_pages or 'unlimited'}")
    print()

    stats = crawl_emam(
        section=args.section,
        year=args.year,
        month=args.month,
        day=args.day,
        max_pages=args.max_pages,
        start_url=args.start_url,
        backend=backend,
        delay=args.delay,
    )

    print()
    print("=" * 50)
    print(f"  Discovered: {stats['discovered']}")
    print(f"  Pages:      {stats['pages']}")
    print(f"  Extracted:  {stats['extracted']}")
    print(f"  Submitted:  {stats['submitted']}")
    print(f"  Skipped:    {stats['skipped']}")
    print(f"  Errors:     {stats['errors']}")
    print("=" * 50)

    if args.parse_only:
        print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
