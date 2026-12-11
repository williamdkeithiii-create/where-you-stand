#!/usr/bin/env python3
"""Probe New Mexico CFIS: category codes in the contributions CSV and public endpoint list. Prints no donor names."""
import csv, re, tempfile, os, urllib.request, json
from collections import Counter
csv.field_size_limit(1 << 30)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://login.cfis.sos.state.nm.us/'
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'application/json, text/plain, */*'}), timeout=600)
    return r.read().decode('utf-8', 'replace')
js = get(BASE + 'build/cfis.js?version=20261201.1')
i = js.find('publicSpace')
print('publicSpace at', i)
for m in re.finditer(r'(\w+)\s*:\s*\{\s*method:\s*\'(GET|POST)\',\s*url:\s*serviceUrl\s*\+\s*"([^"]+)"', js):
    if re.search(r'Search|Candidate|Office|Committee|Election|Public|Explore|Lookup', m.group(3), re.I):
        print('EP', m.group(1), m.group(2), m.group(3))
for m in re.finditer(r'publicSpace\s*[:=]', js):
    print('PS', js[m.start():m.start()+200].replace('\n', ' '))
p = os.path.join(tempfile.mkdtemp(), 'c.csv')
open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request(BASE + 'api/DataDownload/GetCSVDownloadReport?year=2025&transactionType=CON&reportFormat=csv&fileName=CON_2025.csv', headers={'User-Agent': UA}), timeout=600).read())
cols = ['Report Name', 'Contributor Code', 'Contribution Type', 'Report Entity Type', 'Election', 'Prefix', 'Suffix']
cnt = {c: Counter() for c in cols}
cross = Counter()
with open(p, encoding='utf-8-sig', errors='replace', newline='') as f:
    for r in csv.DictReader(f):
        for c in cols: cnt[c][r[c]] += 1
        cross[(r['Contributor Code'], r['Contribution Type'], r['Report Entity Type'])] += 1
for c in cols: print('CAT', c, cnt[c].most_common())
for k, v in cross.most_common(60): print('X', k, v)
