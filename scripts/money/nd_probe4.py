#!/usr/bin/env python3
"""Probe ND CFRS public Data Download API: data types, years, file list metadata. No contributor data printed."""
import json, re, time, urllib.error, urllib.parse, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
API = B + '/api/Public-Service'
def call(u, body=None, raw=False):
    for i in range(5):
        time.sleep(3 + 20 * i)
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': B + '/public/home'}
            data = None
            if body is not None:
                data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
            r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers=h, method='POST' if body is not None else 'GET'), timeout=300)
            b = r.read()
            print('  ', r.status, u.replace(API, ''), r.headers.get('Content-Type'), len(b), flush=True)
            return b if raw else json.loads(b.decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            print('HTTP', e.code, u, e.headers.get('Server'), e.read()[:300], 'try', i + 1, flush=True)
            if e.code not in (403, 429, 500, 502, 503, 504):
                return None
    return None
print('data types', json.dumps(call(API + '/Common/getAllDataType'))[:1500])
print('years', json.dumps(call(API + '/Common/geAllYearForDataDownload'))[:800])
h = call(B + '/public/home', raw=True).decode()
main = re.findall(r'<script[^>]*src="(/assets/index-[^"]+)"', h)[0]
js = call(B + main, raw=True).decode('utf-8', 'replace')
chunks = sorted(set(re.findall(r'"(assets/[A-Za-z0-9_-]+\.js)"', js)))
pr = [c for c in chunks if 'PublicRoutes' in c][0]
t = call(B + '/' + pr, raw=True).decode('utf-8', 'replace')
i = t.find('function ah(){')
seg = t[i:i + 30000]
for w in ('terms', 'Terms', 'agree', 'Agree', 'accept', 'Accept', 'disclaimer', 'Disclaimer', 'captcha', 'Captcha', 'pageNumber', 'pageSize', 'filter', 'dataTypeID', 'year'):
    for m in list(re.finditer(w, seg))[:2]:
        print(f'-- ctx {w}:', seg[max(0, m.start()-250):m.end()+250].replace('\n', ' '))
