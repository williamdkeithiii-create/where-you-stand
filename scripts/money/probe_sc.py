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
show('C1', r'\.getPublicCampaignDisclosureReports\(', 2, 2500, 900)
show('C2', r'Candidate/Contribution/Get/All/Campaign/(?:Contributions|Grid)', 2, 400, 600)
show('C3', r'Contribution Total:', 1, 300, 50)
show('C4', r'class \w+\{[^}]{0,200}static fromJson\(\w+\)\{return\(0,\w+\.k\)\(new \w+,\w+,\["candidateFilerId', 2, 50, 900)
show('C5', r'getPublicOfficeAndName|getPublicCampaignReportDetails\(', 3, 200, 700)
sys.exit(1)
