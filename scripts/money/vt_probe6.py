#!/usr/bin/env python3
"""Probe: Vermont public Data Download file list (metadata only) and export path. No donor data."""
import json, re, urllib.request, urllib.error
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
API = 'https://api.campaignfinance.vermont.gov/api'
base = 'https://campaignfinance.vermont.gov/'
def call(path, body):
    req = urllib.request.Request(f'{API}/{path}', data=json.dumps(body).encode(),
                                 headers={'User-Agent': UA, 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        return urllib.request.urlopen(req, timeout=90).read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return f'HTTP {e.code} {e.read()[:400]}'
r = call('PublicFiledReportAndDownload/GetDataDownloadDetails',
         {'DataType': None, 'pageNumber': 1, 'pageSize': 50, 'sortBy': None, 'sortType': None})
try:
    for it in json.loads(r)['data']['items']:
        print('ITEM', {k: v for k, v in it.items() if not isinstance(v, (list, dict))})
except Exception:
    print('RAW', r[:2000])
h = urllib.request.urlopen(urllib.request.Request(base, headers={'User-Agent': UA}), timeout=60).read().decode()
main = urllib.request.urlopen(urllib.request.Request(base + [f for f in re.findall(r'src="([^"]+\.js)"', h) if 'main' in f][0], headers={'User-Agent': UA}), timeout=90).read().decode('utf-8', 'replace')
for kw in ['GetExportPublicDownloadData', 'downloadDocument(', 'webApiUrl:']:
    for m in list(re.finditer(re.escape(kw), main))[:3]:
        print('CTX', kw, '::', main[max(0, m.start()-300):m.end()+600].replace('\n', ' '))
