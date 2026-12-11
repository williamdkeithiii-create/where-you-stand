#!/usr/bin/env python3
"""Probe ND CFRS public Data Download: file list metadata, then one contributions file's format (header, counts)."""
import io, json, re, time, urllib.error, urllib.request, zipfile, csv
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
API = B + '/api/Public-Service'
def call(u, body=None, raw=False, method=None):
    for i in range(5):
        time.sleep(3 + 20 * i)
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': B + '/public/home'}
            data = None
            if body is not None:
                data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
            r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers=h, method=method or ('POST' if body is not None else 'GET')), timeout=600)
            b = r.read()
            print('  ', r.status, u.replace(API, ''), r.headers.get('Content-Type'), r.headers.get('Content-Disposition'), len(b), flush=True)
            return b if raw else json.loads(b.decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            print('HTTP', e.code, u.replace(API, ''), e.read()[:300], 'try', i + 1, flush=True)
            if e.code not in (403, 429, 502, 503, 504):
                return None
    return None
h = call(B + '/public/home', raw=True).decode()
main = re.findall(r'<script[^>]*src="(/assets/index-[^"]+)"', h)[0]
js = call(B + main, raw=True).decode('utf-8', 'replace')
pu = [c for c in sorted(set(re.findall(r'"(assets/[A-Za-z0-9_-]+\.js)"', js))) if 'publicUrl' in c][0]
t = call(B + '/' + pu, raw=True).decode('utf-8', 'replace')
for m in re.finditer(r'\$\{z\}|\$\{K\}', t):
    print('-- url ctx:', t[max(0, m.start()-60):m.end()+60])
lst = None
for body in ({'pageNumber': 1, 'pageSize': 100}, {'pageNumber': 1, 'pageSize': 100, 'dataType': 'CON', 'year': '2026'}):
    lst = call(API + '/AccessReport/getDataDownloadDataList', body)
    print('list body', body, '->', json.dumps(lst)[:2500] if lst else None)
items = []
if lst:
    d = lst.get('responseData', {}).get('data')
    items = d if isinstance(d, list) else (d or {}).get('items') or (d or {}).get('data') or []
con = [x for x in items if isinstance(x, dict) and 'ontribution' in json.dumps(x)]
print('contribution entries', len(con))
if con:
    x = con[0]
    fid = x.get('id') or x.get('dataDownloadID') or x.get('fileID') or next((v for k, v in x.items() if k.lower().endswith('id')), None)
    print('trying id', fid, 'keys', list(x.keys()))
    for u, m in ((f'{API}/AccessReport/getDataDownloadfile/{fid}', 'POST'), (f'{API}/AccessReport/getDataDownloadfile?id={fid}', 'POST')):
        b = call(u, raw=True, method=m, body={})
        if not b:
            continue
        print('first bytes', b[:20])
        if b[:2] == b'PK':
            z = zipfile.ZipFile(io.BytesIO(b)); print('zip', z.namelist())
            b = z.read(z.namelist()[0])
        elif b[:1] in (b'{', b'['):
            j = json.loads(b); print('json keys', list(j.keys()) if isinstance(j, dict) else type(j), json.dumps(j)[:400] if 'http' in json.dumps(j)[:400] else '')
            break
        txt = b.decode('utf-8-sig', 'replace')
        rows = list(csv.reader(io.StringIO(txt)))
        print('header', rows[0]); print('rows', len(rows) - 1)
        hd = rows[0]
        for col in hd:
            if re.search(r'(?i)type|office|date|party|district|status', col):
                i = hd.index(col)
                vals = Counter(r[i] for r in rows[1:] if len(r) > i)
                print('  ', col, vals.most_common(10) if not re.search('(?i)date', col) else (min(vals), max(vals)))
        break
