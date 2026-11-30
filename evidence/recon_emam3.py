"""Reconnaissance phase 3: deep-dive into content page structure."""
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

out = []

# 1. Article sample (video page)
out.append("=== emam_article_sample.html (video article) ===")
with open("evidence/emam_article_sample.html", encoding="utf-8") as f:
    html = f.read()

# h1 title
m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
if m:
    out.append(f"H1: {re.sub(r'<[^>]+>', '', m.group(1)).strip()}")

# Look for the main content area
# Common patterns: div with class containing 'content', 'detail', 'news', 'article'
for pattern in [
    r'<div[^>]*class="[^"]*(?:shcont|content|detail|article|news|post)[^"]*"[^>]*>',
    r'<div[^>]*id="[^"]*(?:content|detail|article|news|post)[^"]*"[^>]*>',
]:
    matches = re.findall(pattern, html, re.I)
    if matches:
        out.append(f"Content container matches for {pattern[:40]}: {matches[:5]}")

# Find the main text content - look for large text blocks
# Try to find where the actual article text is
segments = re.split(r'<div[^>]*>', html)
for i, seg in enumerate(segments):
    text = re.sub(r'<[^>]+>', '', seg).strip()
    if len(text) > 100:
        # Find the preceding div tag
        div_start = html.rfind('<div', 0, html.find(seg[:50]) if seg[:50] in html else 0)
        if div_start > 0:
            div_tag = html[div_start:html.find('>', div_start)+1]
            out.append(f"  Large text block ({len(text)} chars): div={div_tag[:80]}... text={text[:80]}...")

# 2. Sahifeh by date page (listing with articles)
out.append("\n=== emam_sahifeh_bydate.html (sahifeh listing) ===")
with open("evidence/emam_sahifeh_bydate.html", encoding="utf-8") as f:
    sh = f.read()

# Find the list items
# The pattern from recon2: /posts/view/ID/SLUG
art_links = re.findall(r'<a[^>]*href="(/posts/view/\d+/[^"]*)"[^>]*>(.*?)</a>', sh, re.S)
out.append(f"Article links: {len(art_links)}")
for url, text in art_links[:5]:
    clean_text = re.sub(r'<[^>]+>', '', text).strip()
    out.append(f"  {url[:70]} | {clean_text[:80]}")

# 3. Check the post sample (podcast)
out.append("\n=== emam_post_sample.html (podcast page) ===")
with open("evidence/emam_post_sample.html", encoding="utf-8") as f:
    ps = f.read()

m = re.search(r'<h1[^>]*>(.*?)</h1>', ps, re.S)
if m:
    out.append(f"H1: {re.sub(r'<[^>]+>', '', m.group(1)).strip()}")

# Find content areas
for pattern in [
    r'<div[^>]*class="[^"]*shcont[^"]*"[^>]*>(.*?)</div>\s*</div>',
    r'<div[^>]*class="[^"]*content[^"]*"[^>]*>(.*?)</div>\s*</div>',
]:
    matches = re.findall(pattern, ps, re.S | re.I)
    for m in matches[:3]:
        text = re.sub(r'<[^>]+>', ' ', m).strip()
        text = re.sub(r'\s+', ' ', text)
        if len(text) > 50:
            out.append(f"  Content: {text[:200]}")

# 4. Look for the "sahifeh" (writing) content specifically
# Try fetching a sahifeh article directly
out.append("\n=== Probing sahifeh article content ===")
import urllib.request
BASE = "https://emam.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    r = urllib.request.urlopen(req, timeout=timeout)
    return r.read().decode("utf-8", errors="replace")

# From the sahifeh listing, find an actual sahifeh article
# /posts/sahifehbydate/58/09/09/1 should have sahifeh entries
# Let's look at what's on that page more carefully
# The article links we found: /posts/view/29954, /posts/view/29959, /posts/view/2142
# Let's check what type each is

for art_id in [29954, 2142, 11031]:
    try:
        # Try to find the full URL from the listing
        full_url = re.search(rf'href="(/posts/view/{art_id}/[^"]*)"', sh)
        if full_url:
            url = f"{BASE}{full_url.group(1)}"
        else:
            url = f"{BASE}/posts/view/{art_id}"
        h = fetch(url)
        title_m = re.search(r'<title>([^<]+)</title>', h)
        title = title_m.group(1).strip()[:80] if title_m else "?"
        h1_m = re.search(r'<h1[^>]*>(.*?)</h1>', h, re.S)
        h1 = re.sub(r'<[^>]+>', '', h1_m.group(1)).strip()[:60] if h1_m else "?"
        # Find the main content
        # Look for divs with substantial text
        content_text = ""
        # Try the shcont div (seen in div classes)
        sc = re.search(r'class="shcont[^"]*"[^>]*>(.*?)</div>\s*</div>\s*</div>', h, re.S)
        if sc:
            content_text = re.sub(r'<[^>]+>', ' ', sc.group(1)).strip()[:100]
        else:
            # Try to find the largest text block
            divs = re.findall(r'<div[^>]*>(.*?)</div>', h, re.S)
            for d in divs:
                t = re.sub(r'<[^>]+>', ' ', d).strip()
                if len(t) > len(content_text) and len(t) > 50:
                    content_text = t[:100]
        out.append(f"  {art_id}: title={title}")
        out.append(f"    h1={h1}")
        out.append(f"    content_preview={content_text}")
        # Save the full HTML for the most promising one
        if art_id == 2142:
            with open("evidence/emam_sahifeh_article.html", "w", encoding="utf-8") as f:
                f.write(h)
    except Exception as e:
        out.append(f"  {art_id}: Error {e}")

# 5. Check the RSS feed structure
out.append("\n=== RSS feed structure ===")
try:
    rss = fetch(f"{BASE}/posts/index.rss")
    with open("evidence/emam_rss.xml", "w", encoding="utf-8") as f:
        f.write(rss)
    # Parse items
    items = re.findall(r'<item>(.*?)</item>', rss, re.S)
    out.append(f"  Items in feed: {len(items)}")
    for item in items[:3]:
        t = re.search(r'<title>([^<]+)</title>', item)
        l = re.search(r'<link>([^<]+)</link>', item)
        d = re.search(r'<pubDate>([^<]+)</pubDate>', item)
        desc = re.search(r'<description>([^<]*)</description>', item)
        out.append(f"  Title: {t.group(1)[:60] if t else '?'}")
        out.append(f"  Link: {l.group(1)[:80] if l else '?'}")
        out.append(f"  Date: {d.group(1)[:30] if d else '?'}")
        out.append(f"  Desc: {desc.group(1)[:80] if desc else '?'}")
        out.append("")
except Exception as e:
    out.append(f"  Error: {e}")

result = "\n".join(out)
with open("evidence/emam_recon3.txt", "w", encoding="utf-8") as f:
    f.write(result)
print(result)
