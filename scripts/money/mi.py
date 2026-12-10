#!/usr/bin/env python3
"""Michigan -- PROBE stage 2: list MiTN all-transaction export files and look at the contribution file layout.
Prints only file lists, column names, row counts and code counts (never contributor names)."""
import csv, io, json, os, re, sys, tempfile, urllib.parse, urllib.request, zipfile
from collections import Counter

csv.field_size_limit(10 ** 9)
UA = {'User-Agent': 'Mozilla/5.0 (where-you-stand data bot)'}
BASE = 'https://mi-boe.entellitrak.com/etk-mi-boe-prod/'
EXPORT = BASE + 'page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportdownload'


def get(url):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300)
    b = r.read()
    print('GET', url[:150], r.status, r.headers.get('Content-Type'), len(b), r.headers.get('Content-Disposition'), flush=True)
    return b


get(EXPORT)
q = urllib.parse.urlencode({'pageSize': 100, 'pageNumber': 1, 'sortDirection': 'DESC', 'sortBy': 'year', 'type': ''})
j = json.loads(get(BASE + 'page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportresults&' + q))
lst = j['data']['list']
print('total records', j['data'].get('totalRecords'))
for it in lst: print('  ', {k: it.get(k) for k in it})
tmp = tempfile.mkdtemp()
for it in lst:
    if 'contrib' not in str(it.get('transactiontype', '')).lower() or str(it.get('year')) not in ('2025', '2026'): continue
    b = get(BASE + 'page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportfile&id=' + urllib.parse.quote(str(it['download'])))
    z = zipfile.ZipFile(io.BytesIO(b))
    for zi in z.infolist():
        print('  member', zi.filename, zi.file_size)
        with z.open(zi) as raw:
            f = io.TextIOWrapper(raw, encoding='utf-8-sig', errors='replace', newline='')
            head = f.readline()
            delim = '\t' if head.count('\t') >= head.count(',') else ','
            cols = next(csv.reader([head], delimiter=delim))
            print('    delim', repr(delim), 'columns', cols)
            keyc = [c for c in cols if re.search(r'(?i)type|office|district|party|status|form|desc|kind|category|year|county|jurisdiction', c) and not re.search(r'(?i)name|addr|street|employer|occupation', c)]
            cnt = {c: Counter() for c in keyc}; months = Counter(); n = 0; widths = Counter()
            ix = {c: cols.index(c) for c in cols}
            for r in csv.reader(f, delimiter=delim, quoting=csv.QUOTE_NONE):
                n += 1; widths[len(r)] += 1
                for c in keyc:
                    if ix[c] < len(r): cnt[c][r[ix[c]][:50]] += 1
                for c in cols:
                    if re.search(r'(?i)date', c) and ix[c] < len(r): months[(c, r[ix[c]][:7])] += 1
            print('    rows', n, 'row widths', widths.most_common(4))
            for c, k in cnt.items(): print('    ', c, len(k), k.most_common(25))
            ms = sorted(months.items()); print('    date samples (col, first 7 chars):', ms[:5], '...', ms[-25:])
