"""Recon 4: listing article-link structure, RSS, category decoding."""
import re
import ssl
import urllib.request

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(req, timeout=30, context=ctx).read().decode("utf-8", errors="replace")


def main():
    out = []
    listing = open("evidence/gharaati_category_sample.html", encoding="utf-8").read()

    # Find anchor tags whose href is a post URL, and show surrounding context
    posts = re.findall(r'<a[^>]+href="(https://gharaati\.ir/(?!/category/|/page/|/tag/|/author/)[^"]+)"[^>]*>', listing)
    out.append(f"post anchors in listing: {len(posts)}")
    out.append("first 3: " + " | ".join(posts[:3]))

    # Show one full <article ...> block if present
    art = re.search(r"<article[^>]*>.*?</article>", listing, re.S)
    if art:
        out.append("article block sample (first 1500 chars):")
        out.append(art.group(0)[:1500])
    else:
        # find a snippet around the first post link
        idx = listing.find(posts[0]) if posts else -1
        if idx >= 0:
            out.append("context around first post link:")
            out.append(listing[max(0, idx - 800):idx + 400])

    # RSS feed?
    for rss in ["https://gharaati.ir/feed/", "https://gharaati.ir/comments/feed/"]:
        try:
            xml = fetch(rss)
            items = re.findall(r"<item>", xml)
            first_link = re.search(r"<link>([^<]+)</link>", xml)
            out.append(f"RSS {rss}: {len(items)} items, first link: {first_link.group(1) if first_link else '?'}")
            if len(items) and rss == "https://gharaati.ir/feed/":
                save_rss(xml)
        except Exception as e:
            out.append(f"RSS {rss}: {e}")

    # Decode all category names from sitemap
    catxml = open("evidence/gharaati_sitemap_categories.xml", encoding="utf-8").read()
    import urllib.parse
    cats = re.findall(r"<loc>([^<]+)</loc>", catxml)
    decoded = []
    for c in cats:
        slug = c.split("/category/")[1].split("/")[0] if "/category/" in c else ""
        decoded.append((urllib.parse.unquote(slug), c))
    out.append(f"categories decoded: {len(decoded)}")
    top = [d for d in decoded if "/" not in d[0]]
    out.append("top-level categories: " + ", ".join(d[0] for d in top[:30]))
    with open("evidence/gharaati_categories_decoded.txt", "w", encoding="utf-8") as f:
        for name, url in decoded:
            f.write(f"{name}\t{url}\n")

    with open("evidence/gharaati_recon4.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("done")


def save_rss(xml):
    with open("evidence/gharaati_feed.xml", "w", encoding="utf-8") as f:
        f.write(xml)


if __name__ == "__main__":
    main()
