#!/usr/bin/env python3
"""Probe the New Mexico CFIS public site (structure only: script files, API routes). Prints no transaction data."""
import re, sys, urllib.request, urllib.parse
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://login.cfis.sos.state.nm.us/'
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60)
    return r.status, r.headers.get('Content-Type'), r.read().decode('utf-8', 'replace')
st, ct, h = get(BASE)
print('index', st, ct, len(h))
print(h[:1500])
srcs = re.findall(r'<script[^>]+src="([^"]+)"', h)
print('scripts:', srcs)
seen = set()
for s in srcs:
    u = urllib.parse.urljoin(BASE, s)
    try:
        st, ct, js = get(u)
    except Exception as e:
        print('fail', u, e); continue
    print('==', u, st, len(js))
    for m in sorted(set(re.findall(r'["\'`]([^"\'`\s]{0,80}(?:api|Api|API)[^"\'`\s]{0,120})["\'`]', js)))[:200]:
        print('  str:', m)
    for kw in ('ataDownload', 'ownload', 'Export', 'CSV', 'csv'):
        for mm in list(re.finditer(kw, js))[:25]:
            snip = js[max(0, mm.start()-200):mm.end()+250].replace('\n', ' ')
            key = snip[150:300]
            if key in seen: continue
            seen.add(key)
            print('  [%s] ...%s...' % (kw, snip))
