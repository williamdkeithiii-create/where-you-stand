#!/usr/bin/env python3
"""Probe the Idaho Sunshine public data-download feature (code context + download list metadata). Prints no transaction rows."""
import re, json, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
API = 'https://api-sunshine.voteidaho.gov/api/'
def get(u, data=None, ct=None):
    h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Origin': BASE.rstrip('/'), 'Referer': BASE}
    if ct: h['Content-Type'] = ct
    r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers=h), timeout=120)
    return r.status, dict(r.headers), r.read()
st, hd, b = get(BASE + 'main.d9f11cdb491e2a85.js')
js = b.decode('utf-8', 'replace')
for kw in ('GetDataDownloadInfo', 'GetDataDownloadDetails', 'DownloadZipFile', 'GetExportPublicDownloadData', 'DownloadPublicGridData',
           'downloadnonregistereduser', 'downLoadBulk', 'api-sunshine', 'PublicDownloadPageSize', 'GetPublicTransactionLookup'):
    for mm in list(re.finditer(kw, js))[:4]:
        print('[%s] ...%s...' % (kw, js[max(0, mm.start()-700):mm.end()+900].replace('\n', ' ')))
        print()
for path in ('PublicFiledReportAndDownload/GetDataDownloadInfo', 'PublicFiledReportAndDownload/GetDataDownloadDetails'):
    for meth in ('GET', 'POST'):
        try:
            st, hd, b = get(API + path, data=(b'{}' if meth == 'POST' else None), ct=('application/json' if meth == 'POST' else None))
            print('CALL', meth, path, st, hd.get('Content-Type'), len(b)); print(b[:5000].decode('utf-8', 'replace'))
            break
        except Exception as e:
            print('CALL fail', meth, path, e)
