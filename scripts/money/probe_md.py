#!/usr/bin/env python3
"""Probe Maryland's public Download Data feature: list cards/codes, years, and the shape of the contributions CSV
(headers, row counts, code-like column values only; no names printed). Exits 1 so nothing is committed."""
import csv, io, json, re, sys, time, urllib.request, collections
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://campaignfinance.maryland.gov/'
API = 'https://api-campaignfinance.maryland.gov/api/'
def get(u):
    time.sleep(2)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
def post(path, body):
    time.sleep(3)
    r = urllib.request.urlopen(urllib.request.Request(API + path, data=json.dumps(body).encode(), headers={
        'User-Agent': UA, 'Content-Type': 'application/json', 'Accept': 'application/json, text/plain, */*',
        'Origin': 'https://campaignfinance.maryland.gov', 'Referer': B}), timeout=600)
    return r.headers.get('Content-Type'), r.read()
cj = get(B + 'chunk-MHFTOXPA.js')
for m in list(re.finditer(r'id:"contrib"', cj))[:2]:
    print('CARD', cj[max(0, m.start()-300): m.start()+2500].replace('\n', ' '))
for m in list(re.finditer(r'TRANSACTION_TYPE_MAP', cj))[:1]:
    print('MAP', cj[m.start(): m.start()+600])
ct, b = post('PublicHomeScreen/GetAdditionalYears', {})
print('YEARS', ct, b[:600])
codes = sorted(set(re.findall(r'code:"([A-Z]{2,6})"', cj)))
print('CODES', codes)
for code in [c for c in codes if c in ('CON', 'COC', 'CONT', 'TCOC', 'CO', 'CONL', 'TCON')][:1] or codes[:0]:
    for yr in ('2026',):
        ct, b = post('ExportPublicData/GetExportPublicDownloadData', {'filingYear': yr, 'transactionTypeCode': code, 'type': 'CSV', 'fileName': 'x'})
        print('DL', code, yr, ct, len(b), b[:4])
        if b[:2] == b'PK':
            import zipfile
            z = zipfile.ZipFile(io.BytesIO(b)); print('ZIP', z.namelist()); b = z.read(z.namelist()[0])
        t = b.decode('utf-8-sig', 'replace')
        rows = list(csv.reader(io.StringIO(t)))
        print('HEADER', rows[0] if rows else None, 'NROWS', len(rows))
        if len(rows) > 1:
            hdr = rows[0]
            for col in hdr:
                if re.search(r'Type|Desc|Office|Election|Year|Amended|Report', col) and not re.search(r'Name|Address', col):
                    i = hdr.index(col)
                    print('COL', col, collections.Counter(r[i] for r in rows[1:] if len(r) > i).most_common(25))
            di = [i for i, c in enumerate(hdr) if 'TransactionDate' in c.replace(' ', '')]
            if di: print('DATES', min(r[di[0]] for r in rows[1:] if len(r) > di[0]), max(r[di[0]] for r in rows[1:] if len(r) > di[0]))
sys.exit(1)
