"""Reconnaissance phase 4: extract content from sahifeh article HTML."""
import re
import sys
import html as html_mod

sys.stdout.reconfigure(encoding='utf-8')

out = []

with open("evidence/emam_sahifeh_article.html", encoding="utf-8") as f:
    html = f.read()

out.append(f"Total length: {len(html)}")

# Find all divs and their classes
divs = re.findall(r'<div[^>]*class="([^"]*)"', html)
out.append(f"\nAll div classes ({len(divs)}):")
seen = set()
for d in divs:
    if d not in seen:
        seen.add(d)
        out.append(f"  .{d}")

# Look for the main content area
# The title is in h1, let's find what comes after it
h1_pos = html.find('<h1')
if h1_pos > 0:
    # Find the next major content after h1
    after_h1 = html[h1_pos:h1_pos+5000]
    out.append(f"\nContent after H1 (first 3000 chars):")
    out.append(after_h1[:3000])

# Look for specific content patterns
out.append("\n\n=== Looking for text paragraphs ===")
# Find all <p> tags with substantial content
paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.S)
for i, p in enumerate(paras):
    text = re.sub(r'<[^>]+>', '', p).strip()
    if len(text) > 30:
        out.append(f"  P[{i}] ({len(text)} chars): {text[:150]}")

# Look for the "print version" link pattern (نمایش نسخه چاپی)
# This suggests the content might be in a specific container
out.append("\n=== 'نمایش نسخه چاپی' context ===")
print_pos = html.find('نمایش نسخه چاپی')
if print_pos > 0:
    out.append(html[max(0, print_pos-200):print_pos+500])

# Look for the actual text content - try finding large blocks of Persian text
out.append("\n=== Large text blocks ===")
# Remove all tags and find text segments
text_only = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.S)
text_only = re.sub(r'<style[^>]*>.*?</style>', '', text_only, flags=re.S)
text_only = re.sub(r'<[^>]+>', '\n', text_only)
text_only = html_mod.unescape(text_only)
lines = [l.strip() for l in text_only.splitlines() if l.strip()]
# Find consecutive lines that form paragraphs
long_lines = [(i, l) for i, l in enumerate(lines) if len(l) > 40]
out.append(f"  Lines >40 chars: {len(long_lines)}")
for i, l in long_lines[:15]:
    out.append(f"  [{i}] ({len(l)}): {l[:150]}")

# Check for specific content divs by looking at the raw HTML around the title
out.append("\n=== Raw HTML around content area ===")
# Find "مصاحبه با هفته نامه" (the article title) and show surrounding HTML
title_pos = html.find('مصاحبه با هفته نامه')
if title_pos > 0:
    # Go back to find the containing div
    chunk = html[title_pos:title_pos+8000]
    out.append(chunk[:6000])

result = "\n".join(out)
with open("evidence/emam_recon4.txt", "w", encoding="utf-8") as f:
    f.write(result)
print(result[:5000])
