#!/usr/bin/env python3
"""Probe Idaho Sunshine: API endpoint names and category columns (no names)."""
import csv, io, re, json, urllib.request
from collections import Counter
csv.field_size_limit(1 << 30)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
API = 'https://api-sunshine.voteidaho.gov/api/'
H = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Origin': 'https://sunshine.voteidaho.gov', 'Referer': BASE}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
idx = get(BASE)
scripts = re.findall(r'src="([^"]+\.js)"', idx)
print('index scripts', scripts)
main = ''.join(get(BASE + s) for s in scripts)
# lazy chunk file names
names = set(re.findall(r'(\d{2,5})\s*:\s*"([0-9a-f]{16,20})"', main))
print('chunk names', len(names))
allsrc = main
for cid, h in sorted(names)[:200]:
    try:
        allsrc += get(f'{BASE}{cid}.{h}.js')
    except Exception as e:
        pass
eps = Counter(re.findall(r'["`/]((?:Public\w*|Candidate\w*|Search\w*|Lookup\w*|Common\w*|Office\w*|Election\w*|Filer\w*|Registration\w*)/[A-Za-z]+)', allsrc))
for e, n in sorted(eps.items()):
    print('EP', e)
for m in list(re.finditer(r'PublicSearch|publicSearch|searchCandidate|SearchCandidate', allsrc))[:5]:
    print('[ctx]', allsrc[max(0, m.start()-300):m.start()+400].replace('\n', ' ')); print()
req = urllib.request.Request(API + 'ExportData/GetExportPublicDownloadData', data=json.dumps({'transactionTypeCode': 'TCON', 'type': 'CSV', 'filingYear': 2025}).encode(), headers=dict(H, **{'Content-Type': 'application/json'}), method='POST')
b = urllib.request.urlopen(req, timeout=1800).read()
rows = list(csv.reader(io.StringIO(b.decode('utf-8-sig', 'replace'))))
hdr = rows[0]; ix = {c: i for i, c in enumerate(hdr)}
print('2025 rows', len(rows), 'cols', len(hdr), 'row widths', Counter(len(r) for r in rows).most_common(5))
ok = [r for r in rows[1:] if len(r) == len(hdr)]
for c in ('Registration Type', 'Transaction Type', 'Transaction Sub Type', 'Contributor Type', 'Election Type', 'Election Year', 'Amended', 'Timed Report Name', 'Report Name'):
    print('COL', c, Counter(r[ix[c]] for r in ok).most_common(25))
d = sorted(r[ix['Transaction Date']] for r in ok if re.fullmatch(r'\d\d/\d\d/\d{4}', r[ix['Transaction Date']]))
print('2025 date sample', d[:1], d[-1:], Counter(x[-4:] for x in d).most_common())
