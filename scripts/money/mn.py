#!/usr/bin/env python3
"""MN probe 6: print the viewer app script (public)."""
import re, urllib.request, http.cookiejar
BASE = "https://cfb.mn.gov"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u): return op.open(urllib.request.Request(u, headers=UA), timeout=120).read().decode("utf-8", "replace")
h = get(BASE + "/reports-and-data/viewers/campaign-finance/districts-constitutional-offices/")
for src in re.findall(r'<script\b[^>]*src="([^"]+)"', h):
    if "/app." in src or "/site." in src:
        js = get(BASE + src)
        print("=====", src, len(js))
        if "/app." in src: print(js)
        else:
            for m in re.finditer(r"tab_content", js):
                print(js[max(0, m.start()-200): m.start()+3000]); break
