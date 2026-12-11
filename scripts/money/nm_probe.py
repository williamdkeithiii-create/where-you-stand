#!/usr/bin/env python3
"""Probe the New Mexico CFIS Data Download CSV layout. Prints column names and category counts only, never donor names."""
import csv, io, re, tempfile, os, urllib.request
from collections import Counter
csv.field_size_limit(1 << 30)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://login.cfis.sos.state.nm.us/'
tmp = tempfile.mkdtemp()
p = os.path.join(tmp, 'c.csv')
for pre in ('api/', 'api///'):
    u = BASE + pre + 'DataDownload/GetCSVDownloadReport?year=2025&transactionType=CON&reportFormat=csv&fileName=CON_2025.csv'
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=600)
        print(pre, r.status, dict(r.headers))
        with open(p, 'wb') as f:
            f.write(r.read())
        break
    except Exception as e:
        print('fail', pre, e)
print('bytes', os.path.getsize(p))
with open(p, 'rb') as f:
    print('first bytes', f.read(3))
SKIP = re.compile(r'contrib|donor|payee|lender|individual|entity|source|from|name|address|street|city|zip|employer|occupation|description|memo|purpose|first|last|middle|suffix|prefix', re.I)
OK = re.compile(r'committee name|candidate name|filer name|office|district|party', re.I)
with open(p, encoding='utf-8-sig', errors='replace', newline='') as f:
    rd = csv.reader(f)
    hdr = next(rd)
    print('columns', len(hdr), hdr)
    cnt = [Counter() for _ in hdr]
    n = 0
    for r in rd:
        n += 1
        for i, v in enumerate(r[:len(hdr)]):
            cnt[i][v] += 1
print('rows', n)
for h, c in zip(hdr, cnt):
    allow = (not SKIP.search(h)) or (OK.search(h) and not re.search(r'contrib|donor|payee|lender|individual|entity|source|from', h, re.I))
    if allow and len(c) > 3000 and not re.search('office|type|district|party|committee|candidate', h, re.I):
        allow = False
    if allow:
        print('COL', h, 'distinct', len(c), c.most_common(25) if len(c) < 5000 or re.search('office|type|district|party', h, re.I) else '(many)')
    else:
        print('COL', h, 'distinct', len(c), '(hidden)')
