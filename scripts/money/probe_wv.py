#!/usr/bin/env python3
"""Probe the West Virginia CFRS public site (no results requested): page, script bundles and API names. Exits 1."""
import re, ssl, sys, time, urllib.request, urllib.parse
CTX = ssl.create_default_context(cafile='/tmp/wv_ca.pem')
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def get(u):
    time.sleep(2)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60, context=CTX)
        return r.geturl(), r.status, r.read().decode('utf-8', 'replace')
    except Exception as e:
        return u, getattr(e, 'code', None), str(e)
B = 'https://cfrs.wvsos.gov/'
url, st, h = get(B)
print('==', url, st, len(h)); print(h[:1200])
print('ROBOTS', get(B + 'robots.txt')[2][:500])
for s in re.findall(r'<script[^>]*src="([^"]+)"', h):
    su = urllib.parse.urljoin(url, s)
    _, st2, js = get(su)
    print('SCRIPT', su, st2, len(js))
    if len(js) < 50000: continue
    chunks = sorted(set(re.findall(r'["\'](chunk-[A-Za-z0-9]+\.js|[0-9]+\.[0-9a-f]+\.js)["\']', js))); print('CHUNKS', len(chunks), chunks[:10])
    for m in re.finditer(r'(apiUrl|baseUrl|BaseUrl|webApiUrl|apiEndpoint)\s*[:=]\s*["\'][^"\']+["\']', js): print('ENV', m.group(0))
    names = sorted(set(re.findall(r'["\'`]((?:/?api/)?[A-Za-z]+/[A-Za-z/]*(?:Export|Download|Csv|CSV|Contribution|Receipt|Search)[A-Za-z/]*)["\'`]', js)))
    print('NAMES', names[:150])
    for k in ('recaptcha', 'grecaptcha', 'captcha', 'disclaimer', 'Disclaimer'):
        for m in list(re.finditer(k, js))[:2]: print('CTX', k, js[max(0, m.start()-200): m.start()+200].replace('\n', ' '))
sys.exit(1)
