#!/usr/bin/env python3
"""Probe Idaho Sunshine public Data Download: CSV layout (column names + category counts only, no names)."""
import csv, io, re, json, os, sys, zipfile, urllib.request, urllib.parse
from collections import Counter
csv.field_size_limit(1 << 30)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
API = 'https://api-sunshine.voteidaho.gov/api/'
H = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Origin': 'https://sunshine.voteidaho.gov', 'Referer': BASE}
SKIP = re.compile(r'name|first|last|middle|suffix|address|street|city|employ|occup|desc|memo|payee|contributor|zip|phone|email|purpose|explan|lender|vendor|agent|treasurer|title', re.I)

def call(path, body):
    h = dict(H); h['Content-Type'] = 'application/json'
    r = urllib.request.urlopen(urllib.request.Request(API + path, data=json.dumps(body).encode(), headers=h, method='POST'), timeout=1800)
    return r.status, dict(r.headers), r.read()

main = urllib.request.urlopen(urllib.request.Request(BASE + 'main.d9f11cdb491e2a85.js', headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
print('main.js size', len(main))
# find chunk(s) mentioning GetExportPublicDownloadData
idx = urllib.request.urlopen(urllib.request.Request(BASE, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
chunks = set(re.findall(r'"?(\d+)"?:"([0-9a-f]{16})"', main))
print('chunk map entries', len(chunks))
for cid, h in sorted(chunks):
    if cid != '9576':
        continue
    js = urllib.request.urlopen(urllib.request.Request(BASE + f'{cid}.{h}.js', headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
    for m in re.finditer(r'GetExportPublicDownloadData', js):
        print('[ctx]', js[max(0, m.start()-700):m.start()+300]); print()

for year in (2026,):
    body = {'transactionTypeCode': 'TCON', 'type': 'CSV', 'filingYear': year}
    try:
        st, hd, b = call('ExportData/GetExportPublicDownloadData', body)
    except Exception as e:
        print('EXPORT', year, 'error', e); continue
    print('EXPORT', year, st, len(b), {k: v for k, v in hd.items() if k.lower() in ('content-type', 'content-disposition', 'content-length')})
    if b[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(b)); print('zip members', [(i.filename, i.file_size) for i in z.infolist()])
        b = z.read(z.infolist()[0])
    if b[:1] in (b'{', b'['):
        print('JSON head', b[:300]); continue
    text = b.decode('utf-8-sig', 'replace')
    rows = list(csv.reader(io.StringIO(text)))
    print('rows', len(rows)); hdr = rows[0]; print('HEADER', hdr)
    for i, c in enumerate(hdr):
        vals = Counter(r[i] for r in rows[1:] if len(r) > i)
        if SKIP.search(c):
            print('COL', i, c, 'distinct', len(vals), '(values not shown)'); continue
        if len(vals) <= 40:
            print('COL', i, c, 'distinct', len(vals), vals.most_common(40))
        else:
            ex = [v for v, _ in vals.most_common(200) if re.fullmatch(r'[-0-9./: $,TZ]*', v)][:3]
            print('COL', i, c, 'distinct', len(vals), 'numeric/date examples', ex)
