"""Recon for gharaati.ir — fetch home, categories, content pages."""
import re
import ssl
import sys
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
    r = urllib.request.urlopen(req, timeout=25, context=ctx)
    return r.read().decode("utf-8", errors="replace")


def save(name, text):
    path = f"evidence/{name}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"saved {path} ({len(text)} chars)")


def main():
    out = []
    # 1. home
    home = fetch("https://gharaati.ir/")
    save("gharaati_home.html", home)
    out.append(f"home len={len(home)}")

    # Extract internal links from home
    links = set(re.findall(r'href="(https?://gharaati\.ir/[^"]*)"', home))
    if not links:
        links = set(re.findall(r'href="(/[^"]*)"', home))
    out.append(f"home links: {len(links)}")
    # categorize
    cats = sorted({l.split("/")[3] if l.startswith("http") else l.split("/")[1] for l in links if len(l) > 1})
    out.append("link first-segments: " + ", ".join([c for c in cats if c and c != "wp-content" and c != "wp-includes" and c != "wp-json"][:40]))

    # 2. wp-sitemap.xml
    try:
        sitemap = fetch("https://gharaati.ir/wp-sitemap.xml")
        save("gharaati_wp_sitemap.xml", sitemap)
        subs = re.findall(r'<loc>([^<]+)</loc>', sitemap)
        out.append(f"wp-sitemap sub-sitemaps: {subs}")
    except Exception as e:
        out.append(f"wp-sitemap error: {e}")

    with open("evidence/gharaati_recon1.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
