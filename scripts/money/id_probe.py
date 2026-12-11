#!/usr/bin/env python3
"""Probe Idaho Sunshine public Data Download: list of files and the CSV layout (column names + category counts only)."""
import csv, io, re, json, os, tempfile, urllib.request, urllib.parse
from collections import Counter
csv.field_size_limit(1 << 30)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
API = 'https://api-sunshine.voteidaho.gov/api/'
H = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Origin': 'https://sunshine.voteidaho.gov', 'Referer': BASE}
def call(path, body=None, method='POST', raw=False):
    data = json.dumps(body).encode() if (body is not None and method == 'POST') else None
    h = dict(H)
    if data: h['Content-Type'] = 'application/json'
    u = API + path + ('?' + urllib.parse.urlencode(body) if (method == 'GET' and body) else '')
    r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers=h, method=method), timeout=900)
    b = r.read()
    return r.status, dict(r.headers), b
main = urllib.request.urlopen(urllib.request.Request(BASE + 'main.d9f11cdb491e2a85.js', headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
for mm in list(re.finditer(r'downloadDocument\((\w+),(\w+)\)\{', main))[:3]:
    print('[def downloadDocument]', main[mm.start():mm.start()+1500]); print()
for mm in list(re.finditer(r'downloadCSVDocument\(\w+,\w+\)\{', main))[:2]:
    print('[def downloadCSVDocument]', main[mm.start():mm.start()+1200]); print()
st, hd, b = call('PublicFiledReportAndDownload/GetDataDownloadDetails', {'DataType': None, 'pageNumber': 1, 'pageSize': 100, 'sortBy': None, 'sortType': None})
print('LIST', st, len(b)); print(b[:6000].decode('utf-8', 'replace'))
