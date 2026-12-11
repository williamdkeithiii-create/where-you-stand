#!/usr/bin/env python3
"""Probe Maryland's public Download Data feature: the contributions file for 2026 and the current-cycle committee file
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
        'Origin': 'https://campaignfinance.maryland.gov', 'Referer': B}), timeout=900)
    return r.headers.get('Content-Type'), r.read()
cj = get(B + 'chunk-MHFTOXPA.js')
m = re.search(r'info:\{title:"Data Usage Information"', cj)
print('INFO', cj[m.start(): m.start()+2500])
def shape(code, yr, skip_rx):
    ct, b = post('ExportPublicData/GetExportPublicDownloadData', {'filingYear': yr, 'transactionTypeCode': code, 'type': 'CSV', 'fileName': 'x'})
    print('DL', code, yr, ct, len(b))
    rows = list(csv.reader(io.StringIO(b.decode('utf-8-sig', 'replace'), newline='')))
    hdr = rows[0]; print('HEADER', hdr, 'NROWS', len(rows) - 1)
    for i, col in enumerate(hdr):
        if re.search(skip_rx, col): continue
        c = collections.Counter(r[i] for r in rows[1:] if len(r) > i)
        print('COL', col, len(c), c.most_common(30) if len(c) < 400 or re.search(r'Date|Year|ID', col) else '(many)')
    return hdr, rows
hdr, rows = shape('TCON', '2026', r'Name|Address|City|Zip|Description|Amount|TransactionID|Campaign|EntityName')
di = hdr.index('Transaction Date') if 'Transaction Date' in hdr else None
hdr2, rows2 = shape('TCMC', '0', r'Name|Address|City|Zip|Email|Phone|Treasurer|Chair|Candidate$|Website')
sys.exit(1)
