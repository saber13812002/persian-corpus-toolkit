"""Recon 2 for gharaati.ir — sitemaps, categories, content page structure."""
import re
import ssl
import urllib.parse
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
    # 1. posts sitemap (2 sub-sitemaps)
    post_urls = []
    for i in (1, 2):
        try:
            xml = fetch(f"https://gharaati.ir/wp-sitemap-posts-post-{i}.xml")
            urls = re.findall(r"<loc>([^<]+)</loc>", xml)
            post_urls.extend(urls)
            if i == 1:
                save("gharaati_sitemap_posts1.xml", xml)
        except Exception as e:
            out.append(f"posts-{i} error: {e}")
    out.append(f"total post URLs in sitemap: {len(post_urls)}")
    out.append("sample posts: " + " | ".join(post_urls[:5]))
    out.append("last posts: " + " | ".join(post_urls[-3:]))

    # 2. categories sitemap
    try:
        cat_xml = fetch("https://gharaati.ir/wp-sitemap-taxonomies-category-1.xml")
        save("gharaati_sitemap_categories.xml", cat_xml)
        cats = re.findall(r"<loc>([^<]+)</loc>", cat_xml)
        out.append(f"categories: {len(cats)}")
        out.append("category URLs: " + " | ".join(cats))
    except Exception as e:
        out.append(f"categories error: {e}")

    # 3. fetch one content page and inspect structure
    sample = post_urls[0] if post_urls else "https://gharaati.ir/"
    page = fetch(sample)
    save("gharaati_content_sample.html", page)
    out.append(f"content sample: {sample} ({len(page)} chars)")
    # key structural markers
    for pat, name in [
        (r'<title>([^<]*)</title>', "title-tag"),
        (r'<h1[^>]*>(.*?)</h1>', "h1"),
        (r'<time[^>]*datetime="([^"]+)"', "time-datetime"),
        (r'class="[^"]*entry-content[^"]*"', "entry-content"),
        (r'class="[^"]*post-content[^"]*"', "post-content"),
        (r'class="[^"]*article-content[^"]*"', "article-content"),
        (r'itemprop="articleBody"', "articleBody"),
        (r'rel="canonical" href="([^"]+)"', "canonical"),
    ]:
        m = re.search(pat, page, re.S)
        out.append(f"  [{name}] -> {m.group(1)[:120] if m and m.lastindex else (bool(m))}")

    # 4. fetch a category listing page
    cat_url = "https://gharaati.ir/category/tafsir-nour/" if False else None
    # use first category from list above if any
    try:
        first_cat = re.findall(r"<loc>([^<]+)</loc>", open("evidence/gharaati_sitemap_categories.xml", encoding="utf-8").read())[0]
        listing = fetch(first_cat)
        save("gharaati_category_sample.html", listing)
        out.append(f"category listing: {first_cat} ({len(listing)} chars)")
        # pagination markers
        for pat, name in [
            (r'/page/2/', "page2-link"),
            (r'class="[^"]*pagination[^"]*"', "pagination"),
            (r'<a[^>]*rel="next"', "rel-next"),
        ]:
            m = re.search(pat, listing)
            out.append(f"  [cat:{name}] -> {m.group(0)[:100] if m else None}")
        # article links in listing
        art = re.findall(r'href="(https://gharaati\.ir/[^"]+)"[^>]*class="[^"]*post-title[^"]*"|class="[^"]*post-title[^"]*"[^>]*href="(https://gharaati\.ir/[^"]+)"', listing)
        out.append(f"  cat article links: {len(art)}")
    except Exception as e:
        out.append(f"category listing error: {e}")

    with open("evidence/gharaati_recon2.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
