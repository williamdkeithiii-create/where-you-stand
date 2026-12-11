#!/usr/bin/env python3
"""Probe ND CFRS public data-download feature: endpoint definitions and how the page calls them. No data printed."""
import re, time, urllib.error, urllib.parse, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
def get(u):
    time.sleep(3)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    except urllib.error.HTTPError as e:
        print('HTTP', e.code, u, 'server', e.headers.get('Server')); raise SystemExit(1)
    return r.read().decode('utf-8', 'replace')
h = get(B + '/public/home')
main = re.findall(r'<script[^>]*src="(/assets/index-[^"]+)"', h)[0]
js = get(B + main)
chunks = sorted(set(re.findall(r'"(assets/[A-Za-z0-9_-]+\.js)"', js)))
pe = [c for c in chunks if 'publicEndpoints' in c][0]
t = get(B + '/' + pe)
print('== publicEndpoints chunk:\n', t[:3400])
pu = [c for c in chunks if 'publicUrl' in c]
for c in pu:
    print('== publicUrl chunk:\n', get(B + '/' + c)[:1500])
pr = [c for c in chunks if 'PublicRoutes' in c][0]
t = get(B + '/' + pr)
for key in ('getDataDownloadDataList', 'getDataDownloadfile', 'geAllYearForDataDownload', 'getAllPublicTransactionDataList', 'getAllDataType', 'data-download', 'DataDownload', 'dataDownload'):
    for m in list(re.finditer(key, t))[:3]:
        print(f'-- ctx {key}:', t[max(0, m.start()-500):m.end()+700].replace('\n', ' '))
routes = sorted(set(re.findall(r'path:"([^"]+)"', t)))
print('routes', routes[:120])
