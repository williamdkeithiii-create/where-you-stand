#!/usr/bin/env python3
"""Discovery: list the files on the official PeachFile public Data Download page and inspect the
contribution CSV layout (headers, codes, date range). Uses the same public, no-login requests the
page itself makes. Prints no names."""
import csv, io, json, re, time, urllib.request, zipfile
from collections import Counter
HOST = 'https://peachfile.ethics.ga.gov'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
csv.field_size_limit(1 << 30)
def req(url, body=None):
    h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*'}
    data = None
    if body is not None:
        data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=300) as r:
            b = r.read()
            print(f'{url} -> {r.status} {len(b)} bytes {r.headers.get("Content-Type")} {r.headers.get("Content-Disposition")}', flush=True)
            return b
    except urllib.error.HTTPError as e:
        print(f'{url} -> HTTP {e.code} {e.read()[:300]!r}', flush=True); return b''
    except Exception as e:
        print(f'{url} -> {type(e).__name__}: {e}', flush=True); return b''
def api_base():
    h = req(HOST + '/').decode('utf-8', 'replace')
    level = [s.lstrip('./') for s in re.findall(r'src="([^"]+\.js)"', h) if 'chunk-' in s or 'main-' in s]
    seen = set()
    for _ in range(2):
        nxt = []
        for s in level:
            if s in seen: continue
            seen.add(s); js = req(HOST + '/' + s).decode('utf-8', 'replace'); time.sleep(0.3)
            m = re.search(r'webApiUrl:"(https://[^"]+)"', js)
            if m: return m.group(1)
            nxt += re.findall(r'\./(chunk-[A-Z0-9]+\.js)', js)
        level = nxt
def show_csv(b, label):
    if b[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(b)); print(label, 'zip members', z.namelist()); b = z.read(z.namelist()[0])
    rows = list(csv.reader(io.StringIO(b.decode('utf-8-sig', 'replace'))))
    if not rows: print(label, 'empty'); return
    hdr = rows[0]; print(label, 'rows', len(rows) - 1, 'columns', hdr)
    for i, c in enumerate(hdr):
        vals = Counter(r[i] for r in rows[1:] if len(r) > i); lc = c.lower()
        if 'date' in lc:
            v = sorted(x for x in vals if x); print(f'  {c}: min {v[:1]} max {v[-1:]}')
        elif len(vals) <= 60 and not re.search(r'name|address|street|employer|occupation|city|zip', lc):
            print(f'  {c}: {vals.most_common(60)}')
        else:
            print(f'  {c}: {len(vals)} distinct')
base = api_base(); print('webApiUrl', base)
b = req(base + '/PublicFiledReportAndDownload/GetDataDownloadDetails',
        {'DataType': None, 'pageNumber': 1, 'pageSize': 100, 'sortBy': None, 'sortType': None})
try:
    for it in json.loads(b)['data']['items']: print('  item', json.dumps(it)[:400])
except Exception as e:
    print('  list parse', e, b[:300])
time.sleep(2)
b = req(base + '/PublicFiledReportAndDownload/DownloadFileTemplate/', {'transactionTypeCode': 'TCON', 'fileName': 'DataKeyDetail', 'openInNewTab': True})
print('  data key head', b[:8])
if b[:4] == b'%PDF':
    print('  pdf strings', [x.decode('latin1') for x in re.findall(rb'\(([^)]{2,80})\)', b)[:200]])
for yr in ('2025', '2026'):
    time.sleep(3)
    b = req(base + '/ExportPublicData/GetExportPublicDownloadData', {'transactionTypeCode': 'TCON', 'type': 'CSV', 'filingYear': yr, 'openInNewTab': False})
    if b: show_csv(b, f'TCON {yr}')
