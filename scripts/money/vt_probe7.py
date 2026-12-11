#!/usr/bin/env python3
"""Probe: Vermont bulk contribution CSV shape (header, row counts, value counts of type columns only)
and the public contribution search request shape. Prints no donor names."""
import csv, io, json, re, urllib.request, urllib.error
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
API = 'https://api.campaignfinance.vermont.gov/api'
base = 'https://campaignfinance.vermont.gov/'
def post(path, body):
    req = urllib.request.Request(f'{API}/{path}', data=json.dumps(body).encode(),
                                 headers={'User-Agent': UA, 'Content-Type': 'application/json', 'Accept': '*/*'})
    try:
        r = urllib.request.urlopen(req, timeout=300)
        return r.headers.get('content-type'), r.headers.get('content-disposition'), r.read()
    except urllib.error.HTTPError as e:
        return 'ERR', e.code, e.read()[:500]
for y in ['2025', '2026']:
    ct, cd, b = post('ExportData/GetExportPublicDownloadData', {'transactionTypeCode': 'TCON', 'type': 'CSV', 'filingYear': y})
    print('EXPORT', y, ct, cd, len(b) if isinstance(b, bytes) else b)
    if ct == 'ERR' or not b:
        print('  body', b[:300]); continue
    t = b.decode('utf-8-sig', 'replace')
    rows = list(csv.DictReader(io.StringIO(t)))
    print('  header', list(rows[0].keys()) if rows else t[:300])
    print('  rows', len(rows))
    for col in rows[0].keys() if rows else []:
        vals = Counter(r[col] for r in rows)
        if len(vals) <= 40 and not re.search(r'name|address|city|zip|employer|occupation|first|last|street', col, re.I):
            print('  COL', col, vals.most_common(40))
    for col in rows[0].keys() if rows else []:
        if re.search(r'date', col, re.I):
            ds = sorted(r[col] for r in rows if r[col])
            print('  DATE', col, ds[:1], ds[-1:])
h = urllib.request.urlopen(urllib.request.Request(base, headers={'User-Agent': UA}), timeout=60).read().decode()
files = re.findall(r'src="([^"]+\.js)"', h)
rt = urllib.request.urlopen(urllib.request.Request(base + [f for f in files if 'runtime' in f][0], headers={'User-Agent': UA})).read().decode()
hsh = dict(re.findall(r'(\d+)\s*:\s*"([0-9a-f]{16})"', rt))
ch = urllib.request.urlopen(urllib.request.Request(f'{base}3537.{hsh["3537"]}.js', headers={'User-Agent': UA})).read().decode('utf-8', 'replace')
for kw in ['getContributionsDetails(', 'GetContributionsDetails,', 'downloadPublicGridData(', 'ecaptcha']:
    for m in list(re.finditer(re.escape(kw), ch))[:4]:
        print('CTX', kw, '::', ch[max(0, m.start()-900):m.end()+400].replace('\n', ' '))
