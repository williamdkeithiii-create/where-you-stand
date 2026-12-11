#!/usr/bin/env python3
"""Probe: download CT SEEC receipt files and print the header and the values of code-like columns only
(no contributor names, addresses, employers or occupations). Exits 1 so nothing is committed."""
import csv, io, re, sys, tempfile, time, urllib.request
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
URLS = ['https://seec.ct.gov/ecrisreporting/Data/eCrisDownloads/exportdatafiles/Receipts2026ElectionYearCandidateExploratoryCommittees.csv',
        'https://seec.ct.gov/ecrisreporting/Data/eCrisDownloads/exportdatafiles/Receipts2025ElectionYearCandidateExploratoryCommittees.csv']
SAFE = re.compile(r'type|office|district|party|report|method|election|year|status|code|period|form|sched|catego|source|filed|seat|position', re.I)
UNSAFE = re.compile(r'name|addr|street|city|zip|employ|occup|first|last|middle|contributor|payee|lender|phone|email|memo|descr|purpose', re.I)
csv.field_size_limit(1 << 30)
for u in URLS:
    time.sleep(3)
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=300)
    b = r.read()
    print('URL', u.rsplit('/', 1)[1], 'bytes', len(b), 'ctype', r.headers.get('Content-Type'))
    t = b.decode('utf-8-sig', 'replace')
    rd = csv.reader(io.StringIO(t))
    hdr = next(rd)
    print('HEADER', hdr)
    cols = {h: Counter() for h in hdr}
    n = 0
    for row in rd:
        n += 1
        for h, v in zip(hdr, row):
            cols[h][v.strip()] += 1
    print('rows', n)
    for h in hdr:
        c = cols[h]
        if UNSAFE.search(h) and not SAFE.search(h):
            print(f'  {h!r}: distinct={len(c)} (values not shown)')
        elif SAFE.search(h) and not UNSAFE.search(h) and len(c) <= 80:
            print(f'  {h!r}: distinct={len(c)}', c.most_common(80))
        elif re.search(r'date', h, re.I):
            vals = sorted(v for v in c if v)
            print(f'  {h!r}: distinct={len(c)} sample', vals[:3], vals[-3:])
        elif re.search(r'amount|amt|total', h, re.I):
            print(f'  {h!r}: distinct={len(c)} sample', list(c)[:5])
        else:
            print(f'  {h!r}: distinct={len(c)} (values not shown)')
sys.exit(1)
