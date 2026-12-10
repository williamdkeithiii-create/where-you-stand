#!/usr/bin/env python3
"""Discovery only: read the official PeachFile / records-search front pages and their JS bundles,
and print API paths related to public data download. No data is downloaded."""
import re, sys, urllib.request, time
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def get(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
            print(f'GET {url} -> {r.status} {len(b)} bytes {r.headers.get("Content-Type")}', flush=True)
            return b.decode('utf-8', 'replace')
    except Exception as e:
        print(f'GET {url} -> {type(e).__name__}: {e}', flush=True)
        return ''
for host in ('https://peachfile.ethics.ga.gov', 'https://recordsearch.ethics.ga.gov'):
    print('=' * 20, host)
    rb = get(host + '/robots.txt'); print(rb[:1500])
    h = get(host + '/')
    print(h[:3000])
    srcs = re.findall(r'(?:src|href)="([^"]+\.(?:js|json))"', h)
    print('scripts:', srcs)
    for s in srcs:
        u = s if s.startswith('http') else host + '/' + s.lstrip('/')
        js = get(u); time.sleep(1)
        urls = sorted(set(re.findall(r'https?://[A-Za-z0-9.\-]+(?:/[A-Za-z0-9_./\-]*)?', js)))
        print('  absolute urls:', [x for x in urls if 'ethics' in x or 'api' in x.lower()][:80])
        paths = sorted(set(re.findall(r'["\'`](/?(?:api/)?[A-Za-z]+/[A-Za-z0-9_/\-]*(?:Download|Export|DataDownload|Transaction|Search|Filer|Candidate|Committee)[A-Za-z0-9_/\-]*)["\'`]', js)))
        print('  api-ish paths:', paths[:300])
        for kw in ('DataDownload', 'ExportPublic', 'GetDataDownloadDetails', 'apiUrl', 'baseUrl', 'BASE_URL', 'apiBase'):
            for m in re.finditer(kw, js):
                print(f'  ctx[{kw}]:', js[max(0, m.start()-200):m.end()+300].replace('\n', ' '))
                break
