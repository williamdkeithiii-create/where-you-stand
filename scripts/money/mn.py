#!/usr/bin/env python3
"""Minnesota CFB probe (step 2): locate the candidates contributions file and describe its columns (no names)."""
import csv, io, re, sys, tempfile, os, urllib.request, http.cookiejar
from collections import Counter
BASE = "https://cfb.mn.gov"
PAGE = BASE + "/reports-and-data/self-help/data-downloads/campaign-finance"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(url):
    return op.open(urllib.request.Request(url, headers=UA), timeout=600)
html = get(PAGE).read().decode("utf-8", "replace")
sec = html[html.find("Itemized contributions received"):]
sec = sec[:sec.find("</table>")]
m = re.search(r"<td>\s*Candidates\s*</td>.*?href=\"([^\"]+)\"", sec, re.S)
link = BASE + m.group(1).replace("&amp;", "&")
print("candidates contributions link found on page")
r = get(link)
print("status", r.status, dict((k, v) for k, v in r.headers.items() if k.lower() in ("content-type", "content-disposition", "content-length")))
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "c.csv")
with open(path, "wb") as fh:
    while True:
        b = r.read(1 << 20)
        if not b: break
        fh.write(b)
print("bytes", os.path.getsize(path))
raw = open(path, "rb").read(3)
print("bom", raw)
with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
    rd = csv.reader(fh)
    hdr = next(rd)
    print("HEADER:", hdr)
    cnt = [Counter() for _ in hdr]
    n = 0
    for row in rd:
        n += 1
        for i, v in enumerate(row[:len(hdr)]):
            if len(cnt[i]) < 5000 or v in cnt[i]: cnt[i][v] += 1
print("rows", n)
SKIP = re.compile(r"name|contributor$|contrib$|address|employer|street|city|zip|descr|occup", re.I)
for i, h in enumerate(hdr):
    c = cnt[i]
    print("COL", i, repr(h), "distinct>=", len(c))
    if SKIP.search(h): continue
    if len(c) <= 40: print("   ", c.most_common(40))
    elif re.search(r"date|year", h, re.I):
        ks = [k for k in c if k]; print("    min/max", min(ks), max(ks))
    elif re.search(r"amount", h, re.I):
        print("    sample", list(c)[:5])
