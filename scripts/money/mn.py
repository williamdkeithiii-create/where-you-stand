#!/usr/bin/env python3
"""MN probe 4: how the office/district viewer calls its api (public page JS)."""
import re, urllib.request, http.cookiejar
BASE = "https://cfb.mn.gov"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u): return op.open(urllib.request.Request(u, headers=UA), timeout=120).read().decode("utf-8", "replace")
for path in ["/reports-and-data/viewers/campaign-finance/districts-constitutional-offices/",
             "/reports-and-data/viewers/campaign-finance/candidates/"]:
    h = get(BASE + path)
    print("=====", path)
    for m in re.finditer(r"<script(?![^>]*src)[^>]*>(.*?)</script>", h, re.S):
        js = m.group(1)
        if "api" in js or "row[" in js or "ng-" in js:
            print("--- inline script", len(js)); print(js[:6000])
    for m in re.finditer(r"\{\{[^}]{0,80}\}\}|ng-[a-z-]+=\"[^\"]{0,120}\"|v-[a-z-]+=\"[^\"]{0,120}\"", h):
        print("  TPL:", m.group(0))
    i = h.find('<section'); print("SECTION HTML:", re.sub(r"\s+", " ", h[i:i+3000]))
