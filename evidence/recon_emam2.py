"""Reconnaissance phase 2: content pages, categories, pagination."""
import re
import sys
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = "https://emam.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    r = urllib.request.urlopen(req, timeout=timeout)
    return r.read().decode("utf-8", errors="replace")

out = []

# 1. Categories page
out.append("=== /categories ===")
try:
    html = fetch(f"{BASE}/categories")
    with open("evidence/emam_categories.html", "w", encoding="utf-8") as f:
        f.write(html)
    links = re.findall(r'href="([^"]+)"[^>]*>([^<]{2,80})</a>', html)
    for url, text in links[:40]:
        out.append(f"  {url[:80]:80s} | {text.strip()[:60]}")
except Exception as e:
    out.append(f"  Error: {e}")

# 2. Sahifeh by date - a specific page
out.append("\n=== /posts/sahifehbydate/58/09/09/1 (sahifeh listing) ===")
try:
    html = fetch(f"{BASE}/posts/sahifehbydate/58/09/09/1")
    with open("evidence/emam_sahifeh_bydate.html", "w", encoding="utf-8") as f:
        f.write(html)
    out.append(f"  Length: {len(html)}")
    links = re.findall(r'href="([^"]*sahifeh[^"]*)"[^>]*>([^<]{2,100})</a>', html)
    for url, text in links[:20]:
        out.append(f"  {url[:80]:80s} | {text.strip()[:70]}")
    # Look for pagination
    pags = re.findall(r'(?:page|صفحه)[^"]*"[^>]*>([^<]{1,20})', html, re.I)
    out.append(f"  Pagination hints: {pags[:10]}")
    # Look for next/prev links
    nav = re.findall(r'href="(/posts/sahifehbydate/[^"]+)"', html)
    out.append(f"  Sahifeh nav links: {nav[:10]}")
except Exception as e:
    out.append(f"  Error: {e}")

# 3. A content page (sahifeh entry)
out.append("\n=== Content page: /posts/sahifehbydate/58/09/09/1 ===")
# Try to find an actual article link from the sahifeh page
try:
    with open("evidence/emam_sahifeh_bydate.html", encoding="utf-8") as f:
        sh = f.read()
    # Find article/view links
    art_links = re.findall(r'href="(/posts/view/\d+/[^"]*)"', sh)
    out.append(f"  Article links found: {len(art_links)}")
    for l in art_links[:5]:
        out.append(f"    {l[:100]}")
    if art_links:
        sample_url = f"{BASE}{art_links[0]}"
        out.append(f"  Fetching: {sample_url[:100]}")
        ch = fetch(sample_url)
        with open("evidence/emam_article_sample.html", "w", encoding="utf-8") as f:
            f.write(ch)
        out.append(f"  Length: {len(ch)}")
        # Title
        m = re.search(r'<title>([^<]+)</title>', ch)
        if m:
            out.append(f"  <title>: {m.group(1).strip()[:100]}")
        # h1/h2
        for tag in ['h1', 'h2', 'h3']:
            m = re.search(rf'<{tag}[^>]*>(.*?)</{tag}>', ch, re.S)
            if m:
                out.append(f"  <{tag}>: {re.sub(r'<[^>]+>', '', m.group(1)).strip()[:100]}")
        # Date patterns
        dates = re.findall(r'(\d{4}/\d{2}/\d{2}|[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2}|\d{1,2} \w+ \d{4})', ch)
        out.append(f"  Dates found: {dates[:5]}")
        # Content structure
        divs = re.findall(r'<div[^>]*class="([^"]*)"[^>]*>', ch)
        out.append(f"  Div classes: {divs[:20]}")
except Exception as e:
    out.append(f"  Error: {e}")

# 4. Try /posts/view/ with a known ID from homepage
out.append("\n=== /posts/view/24374 (podcast from homepage) ===")
try:
    ch = fetch(f"{BASE}/posts/view/24374/%D9%BE%D8%A7%D8%AF%DA%A9%D8%B3%D8%AA-%D8%B3%D8%A7%D8%B2%D8%B4")
    with open("evidence/emam_post_sample.html", "w", encoding="utf-8") as f:
        f.write(ch)
    out.append(f"  Length: {len(ch)}")
    m = re.search(r'<title>([^<]+)</title>', ch)
    if m:
        out.append(f"  <title>: {m.group(1).strip()[:100]}")
    # Look for content containers
    for cls in ['content', 'post-body', 'article', 'detail', 'text-content', 'entry-content', 'news-content']:
        m = re.search(rf'<div[^>]*class="[^"]*{cls}[^"]*"[^>]*>(.{0,200})', ch, re.S | re.I)
        if m:
            out.append(f"  Content div '{cls}': {m.group(1)[:150]}")
except Exception as e:
    out.append(f"  Error: {e}")

# 5. Try the sahifeh main listing (by date)
out.append("\n=== /posts/sahifehlistbydate/0909 (sahifeh list for a date) ===")
try:
    html = fetch(f"{BASE}/posts/sahifehlistbydate/0909")
    with open("evidence/emam_sahifeh_list.html", "w", encoding="utf-8") as f:
        f.write(html)
    out.append(f"  Length: {len(html)}")
    m = re.search(r'<title>([^<]+)</title>', html)
    if m:
        out.append(f"  <title>: {m.group(1).strip()[:100]}")
    links = re.findall(r'href="([^"]+)"[^>]*>([^<]{2,100})</a>', html)
    for url, text in links[:25]:
        out.append(f"  {url[:80]:80s} | {text.strip()[:70]}")
except Exception as e:
    out.append(f"  Error: {e}")

# 6. Check for RSS feeds
out.append("\n=== RSS feeds ===")
for feed in ["/posts/index.rss", "/rss", "/feed", "/atom", "/feed.rss"]:
    try:
        h = fetch(f"{BASE}{feed}", timeout=10)
        out.append(f"  200 {feed} ({len(h)} chars)")
        if 'rss' in feed or 'feed' in feed:
            # Extract a few items
            items = re.findall(r'<title>([^<]+)</title>', h)
            out.append(f"    Items: {items[:5]}")
    except urllib.error.HTTPError as e:
        out.append(f"  {e.code} {feed}")
    except Exception as e:
        out.append(f"  ERR {feed}: {str(e)[:50]}")

result = "\n".join(out)
with open("evidence/emam_recon2.txt", "w", encoding="utf-8") as f:
    f.write(result)
print(result)
