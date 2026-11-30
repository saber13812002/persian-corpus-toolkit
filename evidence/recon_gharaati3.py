"""Recon 3: verify content page structure + category listing + pagination."""
import re
import ssl
import urllib.request

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*",
    "Accept-Language": "fa,en-US;q=0.9,en;q=0.8",
}


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    r = urllib.request.urlopen(req, timeout=30, context=ctx)
    return r.read().decode("utf-8", errors="replace")


def save(name, text):
    path = f"evidence/{name}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"saved {path} ({len(text)} chars)")


def main():
    out = []
    # Read a real Persian post URL from the sitemap (already downloaded)
    xml = open("evidence/gharaati_sitemap_posts1.xml", encoding="utf-8").read()
    urls = re.findall(r"<loc>([^<]+)</loc>", xml)
    fa_urls = [u for u in urls if "%d8" in u or "%d9" in u]
    if not fa_urls:
        fa_urls = urls
    url = fa_urls[-1]  # last = most recent
    out.append(f"trying: {url}")
    page = fetch(url)
    save("gharaati_content_fa.html", page)
    out.append(f"content fa ({len(page)} chars)")
    title = re.search(r"<title>([^<]*)</title>", page)
    out.append("  title: " + (title.group(1) if title else "NONE"))
    h1 = re.search(r'<span class="post-title" itemprop="headline">(.*?)</span>', page, re.S)
    out.append("  h1-span: " + (re.sub(r"<[^>]+>", "", h1.group(1)).strip()[:100] if h1 else "NONE"))
    t = re.search(r'<time[^>]*datetime="([^"]+)"[^>]*>', page)
    out.append("  time: " + (t.group(1) if t else "NONE"))
    # entry-content div: find start and match closing
    m = re.search(r'<div[^>]*class="[^"]*entry-content[^"]*"[^>]*>', page)
    out.append("  entry-content tag: " + (m.group(0)[:150] if m else "NONE"))
    if m:
        rest = page[m.end():]
        depth, pos = 1, 0
        body_html = ""
        while depth > 0 and pos < len(rest):
            no = rest.find("<div", pos)
            nc = rest.find("</div>", pos)
            if nc == -1:
                break
            if no != -1 and no < nc:
                depth += 1
                pos = no + 4
            else:
                depth -= 1
                if depth == 0:
                    body_html = rest[:nc]
                pos = nc + 6
        text = re.sub(r"<br\s*/?>", "\n", body_html)
        text = re.sub(r"</p>", "\n", text)
        text = re.sub(r"<[^>]+>", "", text)
        text = "\n".join(ln.strip() for ln in text.splitlines() if ln.strip())
        out.append(f"  extracted text len: {len(text)}")
        out.append("  text head: " + text[:300])
    # categories of this post
    catlink = re.search(r'href="(https://gharaati\.ir/category/[^"]+)"', page)
    out.append("  post category link: " + (catlink.group(1) if catlink else "NONE"))

    # 2. category listing
    cat_url = catlink.group(1) if catlink else None
    if cat_url:
        out.append(f"cat url: {cat_url}")
        try:
            listing = fetch(cat_url)
            save("gharaati_category_sample.html", listing)
            out.append(f"category listing ({len(listing)} chars)")
            for pat, name in [(r"href=\"(https://gharaati\.ir/category/[^\"]*/page/2/)\"", "page2"),
                              (r'class="[^"]*pagination[^"]*"', "pagination"),
                              (r'rel="next"', "rel-next")]:
                mm = re.search(pat, listing)
                out.append(f"  [{name}] -> {mm.group(1)[:100] if mm and mm.lastindex else bool(mm)}")
            arts = re.findall(r'href="(https://gharaati\.ir/[^"]+)"', listing)
            arts = [a for a in arts if "/category/" not in a and "/page/" not in a and "/tag/" not in a and a.rstrip("/") != "https://gharaati.ir"]
            out.append(f"  article-ish links: {len(set(arts))}")
            # post titles in listing
            pts = re.findall(r'class="post-title"[^>]*>(.*?)</(?:h[1-6]|a|div|span)', listing, re.S)
            out.append(f"  listing post-titles: {len(pts)}; sample: " + (re.sub(r'<[^>]+>', '', pts[0]).strip()[:60] if pts else 'NONE'))
        except Exception as e:
            out.append(f"category listing error: {e}")

    with open("evidence/gharaati_recon3.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("done -> evidence/gharaati_recon3.txt")


if __name__ == "__main__":
    main()
