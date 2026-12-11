#!/usr/bin/env python3
"""Probe: the public contribution search component's request object (Vermont web app). No donor data."""
import json, re, urllib.request, urllib.error
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
base = 'https://campaignfinance.vermont.gov/'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=90).read().decode('utf-8', 'replace')
h = get(base)
files = re.findall(r'src="([^"]+\.js)"', h)
rt = get(base + [f for f in files if 'runtime' in f][0])
hsh = dict(re.findall(r'(\d+)\s*:\s*"([0-9a-f]{16})"', rt))
for cid, hh in hsh.items():
    try:
        t = get(f'{base}{cid}.{hh}.js')
    except Exception:
        continue
    for kw in ['.getContributionsDetails(', '.getPublicContribution', 'downloadPublicGridData(', 'contributionDownload']:
        for m in list(re.finditer(re.escape(kw), t))[:3]:
            if 'apiService' in t[m.start():m.end()+60]:
                continue
            print(f'CTX[{cid}]', kw, '::', t[max(0, m.start()-1500):m.end()+700].replace('\n', ' '))
            print()
