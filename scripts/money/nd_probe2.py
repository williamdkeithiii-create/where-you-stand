#!/usr/bin/env python3
"""Probe ND CFRS bundle: API base and public search/export endpoints. No data printed."""
import re, time, urllib.parse, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
import urllib.error
def get(u):
    time.sleep(3)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    except urllib.error.HTTPError as e:
        b = e.read().decode('utf-8', 'replace')
        print('HTTP', e.code, u, 'server', e.headers.get('Server'), 'headers', [k for k in e.headers.keys()])
        print('  body:', ' '.join(re.sub(r'<[^>]+>', ' ', b).split())[:300])
        raise SystemExit(1)
    return r.read().decode('utf-8', 'replace')
h = get(B + '/public/home')
main = re.findall(r'<script[^>]*src="(/assets/index-[^"]+)"', h)[0]
js = get(B + main)
print('bases', sorted(set(re.findall(r'"(https://[a-z0-9.-]*sos\.nd\.gov[^"]*)"', js)))[:20])
paths = sorted(set(re.findall(r'"(/[A-Z][A-Za-z]+/[A-Za-z]+)"', js)))
print('all controller paths', len(paths))
for p in paths:
    if re.search(r'(?i)public|search|contribut|transact|export|receipt|candidate|committee|report|download|anonym', p):
        print('  ', p)
chunks = sorted(set(re.findall(r'"(assets/[A-Za-z0-9_-]+\.js)"', js)))
print('chunks', len(chunks), [c for c in chunks if re.search(r'(?i)public|search|contrib|transact|export', c)][:40])
for c in [c for c in chunks if re.search(r'(?i)publicsearch|public|contribution', c)][:6]:
    t = get(B + '/' + c)
    print('== chunk', c, len(t))
    for p in sorted(set(re.findall(r'"(/[A-Z][A-Za-z]+/[A-Za-z]+)"', t)))[:60]:
        print('    ', p)
for m in list(re.finditer(r'userToken', js))[:6]:
    print('ctx token:', js[max(0, m.start()-200):m.end()+120].replace('\n', ' ')[:330])
for m in list(re.finditer(r'\$t="https', js))[:2]:
    print('ctx base:', js[m.start():m.end()+120])
