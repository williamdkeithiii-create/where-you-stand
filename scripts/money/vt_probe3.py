#!/usr/bin/env python3
"""Probe: Controller/Action strings in the Vermont campaign finance web app, plus context of transaction search/export. No donor data."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
base = 'https://campaignfinance.vermont.gov/'
h = urllib.request.urlopen(urllib.request.Request(base, headers={'User-Agent': UA}), timeout=60).read().decode()
js = [x for x in re.findall(r'src="([^"]+\.js[^"]*)"', h) if 'main' in x][0]
t = urllib.request.urlopen(urllib.request.Request(base + js, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
seen = []
for m in re.finditer(r'["\'`]([A-Z][A-Za-z]+/[A-Z][A-Za-z]+[^"\'`]{0,60})["\'`]', t):
    if m.group(1) not in seen:
        seen.append(m.group(1))
print('ROUTES', len(seen))
for s in seen:
    print('  ', s)
for kw in ['GetTransactionDetails', 'SearchPublicTransaction', 'Export', 'ExportTo', 'Csv', 'csv', 'Download']:
    for m in list(re.finditer(kw, t))[:6]:
        print('CTX', kw, '::', t[max(0, m.start()-250):m.end()+250].replace('\n', ' '))
