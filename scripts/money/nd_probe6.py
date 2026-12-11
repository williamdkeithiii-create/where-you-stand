#!/usr/bin/env python3
"""Probe ND CFRS data-download CSVs: header and value counts of type/office columns only. No names, no URLs printed."""
import csv, io, json, re, time, urllib.error, urllib.request
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
API = B + '/api/Public-Service'
def call(u, body=None, raw=False, method=None, quiet=False):
    for i in range(5):
        time.sleep(3 + 20 * i)
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': B + '/public/home'}
            data = json.dumps(body).encode() if body is not None else None
            if data: h['Content-Type'] = 'application/json'
            r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers=h, method=method or ('POST' if data else 'GET')), timeout=600)
            b = r.read()
            return b if raw else json.loads(b.decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            print('HTTP', e.code, 'try', i + 1, flush=True)
    raise SystemExit(1)
lst = call(API + '/AccessReport/getDataDownloadDataList', {'pageNumber': 1, 'pageSize': 100})['responseData']['data']
for x in lst:
    if not ((x['dataType'] == 'Contributions' and x['year'] == '2026') or (x['dataType'] == 'Registrations' and x['year'] == '2026')):
        continue
    u = call(f"{API}/AccessReport/getDataDownloadfile/{x['id']}", {}, method='POST')['responseData']['fileUrl']
    b = call(u, raw=True)
    t = b.decode('utf-8-sig', 'replace')
    rows = list(csv.reader(io.StringIO(t)))
    print('==', x['dataType'], x['year'], 'bytes', len(b), 'rows', len(rows) - 1)
    hd = rows[0]
    print('header', hd)
    for col in hd:
        if re.search(r'(?i)type|office|party|district|status|category|jurisdiction|level|source|cycle|election', col) and not re.search(r'(?i)name|address', col):
            i = hd.index(col)
            print('  ', col, Counter(r[i] for r in rows[1:] if len(r) > i).most_common(14))
        if re.search(r'(?i)date', col):
            i = hd.index(col); v = sorted(r[i] for r in rows[1:] if len(r) > i and r[i])
            print('  ', col, v[:1], v[-1:])
