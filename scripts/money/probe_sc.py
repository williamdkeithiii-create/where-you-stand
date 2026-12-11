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
js = {cid: get(f'{B}{cid}.{hh}.js') for cid, hh in pairs}
def show(tag, pat, n=2, before=1500, after=800):
    for cid, j in js.items():
        for mm in list(re.finditer(pat, j))[:n]:
            print(tag, cid, '|', j[max(0, mm.start()-before): mm.start()+after].replace('\n', ' '))
show('S1', r'\.getPublicSearchByFilerName\(', 2, 2200, 1200)
show('F1', r'Contribution Total:', 1, 0, 6000)
show('F2', r'Ethics/Get/Public/Candidate/(?!Report)[A-Za-z/]+', 6, 150, 350)
show('F3', r'class \w+\{static fromJson\(\w+\)\{return\(0,\w+\.k\)\(new \w+,\w+,\["(?:lastName|firstName|name|officeId|office)', 6, 0, 500)
sys.exit(1)
