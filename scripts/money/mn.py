#!/usr/bin/env python3
"""MN probe 3: find where candidate office/district is published (public pages only)."""
import re, urllib.request, http.cookiejar
BASE = "https://cfb.mn.gov"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u): return op.open(urllib.request.Request(u, headers=UA), timeout=120).read().decode("utf-8", "replace")
for path in ["/reports-and-data/viewers/campaign-finance/candidates/",
             "/reports-and-data/viewers/campaign-finance/districts-constitutional-offices/",
             "/reports-and-data/searches-and-lists/other-reports-and-lists/current-lists/"]:
    try: h = get(BASE + path)
    except Exception as e: print(path, "ERR", e); continue
    print("=====", path, len(h))
    for m in re.finditer(r'<a\b[^>]*href="([^"#]+)"[^>]*>(.{0,80}?)</a>', h, re.S):
        href, txt = m.group(1), re.sub(r"<[^>]+>|\s+", " ", m.group(2)).strip()
        if re.search(r"download|csv|json|xls|api|list|candidate|office|district", href + txt, re.I) and "/self-help/" not in href:
            print("  A:", href[:160], "|", txt[:60])
    for m in re.finditer(r'(https?:)?//?[^"\'\s<>]*(api|json|ajax|service|handler)[^"\'\s<>]*', h, re.I):
        print("  URL:", m.group(0)[:200])
    i = h.find("<main"); j = h.find("</main>")
    body = re.sub(r"<script.*?</script>", "", h[i:j] if i >= 0 else h, flags=re.S)
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
    print("  TEXT:", txt[:2500])
