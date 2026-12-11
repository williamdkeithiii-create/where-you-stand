#!/usr/bin/env python3
"""Probe the New Mexico CFIS public Data Download page (structure only). Prints no transaction rows."""
import json, re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://login.cfis.sos.state.nm.us/'
def get(u, n=None):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'application/json, text/plain, */*'}), timeout=120)
    b = r.read(n) if n else r.read()
    return r.status, dict(r.headers), b.decode('utf-8', 'replace')
st, hd, p = get(BASE + 'modules/partials/public/dataDownload.html')
print('partial', st, len(p)); print(re.sub(r'\n\s*\n', '\n', p)[:12000])
st, hd, js = get(BASE + 'build/gcrControllers.js?version=20261201.1')
for m in re.finditer(r'dataDownloadController', js):
    print('--- controller at', m.start()); print(js[m.start()-100:m.start()+7000])
    break
st, hd, cj = get(BASE + 'build/cfis.js?version=20261201.1')
i = cj.find('serviceUrl')
for m in list(re.finditer(r'serviceUrl\s*=', cj))[:5]:
    print('serviceUrl def:', cj[m.start()-200:m.start()+200].replace('\n', ' '))
for path in ['api/DataDownload/GetCheckDatadownload?pageNumber=1&pageSize=50&sortDir=desc&sortedBy=',
             'api///DataDownload/GetCheckDatadownload?pageNumber=1&pageSize=50&sortDir=desc&sortedBy=']:
    try:
        st, hd, t = get(BASE + path)
        print('LIST', path, st, hd.get('Content-Type'), len(t)); print(t[:6000])
        break
    except Exception as e:
        print('LIST fail', path, e)
