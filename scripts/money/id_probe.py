#!/usr/bin/env python3
"""Probe the Idaho Sunshine public site (structure only: scripts, API routes about export/download). Prints no transaction data."""
import re, urllib.request, urllib.parse
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60)
    return r.status, r.headers.get('Content-Type'), r.read().decode('utf-8', 'replace')
for path in ('', 'robots.txt'):
    st, ct, h = get(BASE + path)
    print('==', path or 'index', st, ct, len(h)); print(h[:2500])
st, ct, h = get(BASE)
srcs = re.findall(r'<script[^>]+src="([^"]+)"', h) + re.findall(r'<link[^>]+href="([^"]+\.js)"', h)
print('scripts:', srcs)
todo = [urllib.parse.urljoin(BASE, s) for s in srcs]
seen_js = set()
while todo and len(seen_js) < 40:
    u = todo.pop(0)
    if u in seen_js: continue
    seen_js.add(u)
    try:
        st, ct, js = get(u)
    except Exception as e:
        print('fail', u, e); continue
    print('== JS', u, st, len(js))
    for m in re.findall(r'["\'`](\./[\w\-./]+\.js|/assets/[\w\-./]+\.js|assets/[\w\-./]+\.js)["\'`]', js):
        nu = urllib.parse.urljoin(u, m)
        if nu not in seen_js: todo.append(nu)
    strs = sorted(set(re.findall(r'["\'`](/?(?:api|public|search|export|download|bulk)[^"\'`\s]{0,150})["\'`]', js, re.I)))
    for s in strs[:300]: print('  str:', s)
    for s in sorted(set(re.findall(r'https?://[\w.\-]+(?:/[^"\'`\s]{0,100})?', js)))[:80]: print('  url:', s)
    for kw in ('xport', 'ownload', 'ulk', 'csv', 'CSV'):
        for mm in list(re.finditer(kw, js))[:12]:
            print('  [%s] ...%s...' % (kw, js[max(0, mm.start()-160):mm.end()+200].replace('\n', ' ')))
