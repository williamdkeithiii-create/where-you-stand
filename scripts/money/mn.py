#!/usr/bin/env python3
"""MN probe 5: site JS for the public viewers' data calls."""
import re, urllib.request, http.cookiejar
BASE = "https://cfb.mn.gov"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u): return op.open(urllib.request.Request(u, headers=UA), timeout=120).read().decode("utf-8", "replace")
h = get(BASE + "/reports-and-data/viewers/campaign-finance/districts-constitutional-offices/")
for src in re.findall(r'<script\b[^>]*src="([^"]+)"', h):
    if not src.startswith("/"): continue
    js = get(BASE + src)
    print("=====", src, len(js))
    for kw in ["namesearch", "tab_content", "api", "$.post", "$.ajax", "$http"]:
        for m in list(re.finditer(re.escape(kw), js))[:12]:
            s = max(0, m.start() - 300); print("[%s]" % kw, js[s:m.start() + 500].replace("\n", " "))
            print()
