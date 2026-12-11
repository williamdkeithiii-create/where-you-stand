#!/usr/bin/env python3
"""Probe the South Carolina Ethics Commission public reporting site's lazy chunks for public API endpoint names (no data).
Exits 1 so nothing is committed."""
import re, sys, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://ethicsfiling.sc.gov/'
def get(u):
    time.sleep(1.5)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
h = get(B + 'public/home')
rt = [s for s in re.findall(r'src="([^"]+)"', h) if s.startswith('runtime')][0]
r = get(B + rt)
print('RUNTIME', r[:3000])
m = re.search(r'\{((?:\d+:"[0-9a-f]+",?)+)\}\[\w+\]\+"\.js"', r)
pairs = re.findall(r'(\d+):"([0-9a-f]+)"', m.group(1)) if m else []
print('NCHUNKS', len(pairs))
for cid, hh in pairs:
    js = get(f'{B}{cid}.{hh}.js')
    names = sorted(set(re.findall(r'["\'`]([A-Za-z]+/[A-Za-z0-9/]*)["\'`]', js)))
    names = [n for n in names if re.search(r'Public|Search|Export|Download|Contribution|Report|Campaign', n)]
    if names: print('NAMES', cid, names[:120])
    for k in ('recaptcha', 'grecaptcha', 'captcha', 'Terms of', 'disclaimer', 'Disclaimer'):
        for mm in list(re.finditer(k, js))[:2]: print('CTX', cid, k, js[max(0, mm.start()-200): mm.start()+250].replace('\n', ' '))
sys.exit(1)
