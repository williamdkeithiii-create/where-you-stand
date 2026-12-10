#!/usr/bin/env python3
"""Discovery only: crawl the official PeachFile web app's JS chunks and print API paths and
config related to the public Data Download page. No data is downloaded."""
import re, urllib.request, time
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def get(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
            return b.decode('utf-8', 'replace'), r.status, r.headers.get('Content-Type')
    except Exception as e:
        return '', str(e), None
KW = ('api-', 'ethics.ga.gov', 'apiEndPoint', 'apiEndpoint', 'ApiUrl', 'apiUrl', 'baseApi', 'BaseApi', 'location.host',
      'location.origin', 'GetDataDownloadDetails:', 'DownloadFileTemplate:', 'exportPublicDownloadData(',
      'getDataDownloadDetails(', 'filingYear', 'downloadDocument(', 'Bulk Data Download', 'disclaimer', 'Disclaimer',
      'Terms of Use', 'termsOfUse')
for host in ('https://peachfile.ethics.ga.gov',):
    h, st, ct = get(host + '/')
    todo = re.findall(r'(?:src|href)="([^"]+\.js)"', h)
    seen = set()
    while todo:
        s = todo.pop(0).lstrip('./')
        if s in seen or 'wave-fix' in s or 'scripts-' in s or 'polyfills' in s:
            continue
        seen.add(s)
        js, st, ct = get(host + '/' + s)
        time.sleep(0.5)
        todo += re.findall(r'["\'(]\.?/?(chunk-[A-Z0-9]+\.js)', js)
        hits = []
        for kw in KW:
            for m in list(re.finditer(re.escape(kw), js))[:2]:
                hits.append((kw, js[max(0, m.start()-300):m.end()+500].replace('\n', ' ')))
        if hits:
            print(f'== {s} ({len(js)} bytes)')
            for kw, c in hits:
                print(f'  [{kw}] {c}')
    print('chunks crawled:', len(seen))
    for p in ('assets/config.json', 'assets/appsettings.json', 'assets/env.json', 'config.json'):
        b, st, ct = get(host + '/' + p)
        print(p, st, ct, b[:400].replace('\n', ' ') if 'json' in str(ct) else '')
