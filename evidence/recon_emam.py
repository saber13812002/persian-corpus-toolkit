"""Reconnaissance script for emam.com structure."""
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

# 1. Homepage
html = fetch(f"{BASE}/")
out.append(f"=== HOMEPAGE ({len(html)} chars) ===")

# Extract all links with text
links = re.findall(r'href="([^"]+)"[^>]*>([^<]{2,80})</a>', html)
seen = set()
for url, text in links:
    key = (url, text.strip())
    if key in seen:
        continue
    seen.add(key)
    if len(seen) > 80:
        break
    out.append(f"  {url[:80]:80s} | {text.strip()[:60]}")

# 2. Look for common structural patterns
out.append("\n=== STRUCTURAL PATTERNS ===")
# Title
m = re.search(r'<title>([^<]+)</title>', html)
if m:
    out.append(f"Title: {m.group(1).strip()}")

# Meta description
m = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html)
if m:
    out.append(f"Meta desc: {m.group(1)[:200]}")

# Look for nav/menu structures
navs = re.findall(r'<(nav|ul)[^>]*class="([^"]*(?:nav|menu|categor|section)[^"]*)"', html, re.I)
for tag, cls in navs[:10]:
    out.append(f"Nav: <{tag} class='{cls}'>")

# 3. Try common section URLs
out.append("\n=== SECTION PROBES ===")
for path in ["/tafsir", "/ketab", "/article", "/articles", "/content",
             "/category", "/categories", "/news", "/news/", "/tafsir/",
             "/ketab/", "/serat", "/serat/", "/speech", "/speech/",
             "/sermon", "/sermon/", "/video", "/video/", "/audio", "/audio/",
             "/question", "/question/", "/faq", "/faq/", "/library", "/library/",
             "/magazine", "/magazine/", "/podcast", "/podcast/",
             "/about", "/about/", "/blog", "/blog/"]:
    try:
        h = fetch(f"{BASE}{path}", timeout=10)
        status = "200"
        title_m = re.search(r'<title>([^<]+)</title>', h)
        title = title_m.group(1).strip()[:80] if title_m else "?"
        out.append(f"  200 {path:25s} ({len(h)} chars) | {title}")
    except urllib.error.HTTPError as e:
        out.append(f"  {e.code} {path:25s}")
    except Exception as e:
        out.append(f"  ERR {path:25s} | {str(e)[:60]}")

# 4. Try a content page if we found any
out.append("\n=== SAMPLE CONTENT PAGE ===")
# Look for article/content links in homepage
content_links = re.findall(r'href="(/(?:article|content|post|page|item|detail|tafsir|ketab|serat|speech|question)[^"]*)"', html, re.I)
if content_links:
    sample = content_links[0]
    out.append(f"Trying: {BASE}{sample}")
    try:
        ch = fetch(f"{BASE}{sample}")
        out.append(f"  Status: 200, {len(ch)} chars")
        # Save for inspection
        with open("evidence/emam_content_sample.html", "w", encoding="utf-8") as f:
            f.write(ch)
        # Extract key elements
        cm = re.search(r'<title>([^<]+)</title>', ch)
        if cm:
            out.append(f"  Title: {cm.group(1).strip()}")
        # Look for date
        date_m = re.search(r'(\d{4}/\d{2}/\d{2}|\d{4}[-/]\d{2}[-/]\d{2}|[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2})', ch)
        if date_m:
            out.append(f"  Date found: {date_m.group(1)}")
        # Look for main content div
        for div_class in ["content", "article", "post", "text", "body-content", "entry", "detail"]:
            dm = re.search(rf'<div[^>]*class="[^"]*{div_class}[^"]*"[^>]*>', ch, re.I)
            if dm:
                out.append(f"  Content div: {dm.group(0)[:120]}")
                break
    except Exception as e:
        out.append(f"  Error: {e}")
else:
    out.append("  No content links found in homepage. Looking for any internal links...")
    internal = re.findall(r'href="(/[^"]+)"', html)
    out.append(f"  Internal links found: {len(internal)}")
    for l in internal[:20]:
        out.append(f"    {l}")

result = "\n".join(out)
with open("evidence/emam_recon.txt", "w", encoding="utf-8") as f:
    f.write(result)
print(result)
