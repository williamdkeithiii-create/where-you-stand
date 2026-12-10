#!/usr/bin/env python3
"""Minnesota CFB probe (step 1): print the data page's download wiring (no personal data)."""
import re, sys, urllib.request
PAGE = "https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance"
UA = {"User-Agent": "where-you-stand-data/1.0"}
html = urllib.request.urlopen(urllib.request.Request(PAGE, headers=UA), timeout=60).read().decode("utf-8", "replace")
print("page bytes", len(html))
for m in re.finditer(r'<a\b[^>]*>', html):
    t = m.group(0)
    if 'href="#' in t or 'mailto' in t: continue
    if re.search(r'download|csv|data|export|api', t, re.I): print("A:", t[:300])
for m in re.finditer(r'<script\b[^>]*src="([^"]+)"', html): print("SCRIPT:", m.group(1))
i = html.find("Itemized contributions received")
print("----- section html -----")
print(html[i-200:i+4000])
for m in re.finditer(r'(fetch|ajax|\.get|\.post|XMLHttpRequest|download)[^;\n]{0,200}', html):
    print("JS:", m.group(0)[:250])
