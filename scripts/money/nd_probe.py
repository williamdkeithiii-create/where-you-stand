#!/usr/bin/env python3
"""Probe ND CFRS public site (a JavaScript app): script bundles and the API paths they call. No data printed."""
import re, time, urllib.parse, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
def get(u):
    time.sleep(2)
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    return r.status, r.headers.get('Content-Type'), r.read().decode('utf-8', 'replace')
st, ct, h = get(B + '/public/home')
print('home', st, ct, len(h))
srcs = re.findall(r'<script[^>]*src="([^"]+)"', h) + re.findall(r'<link[^>]*href="([^"]+\.js)"', h)
print('scripts', srcs)
print('captcha words', h.lower().count('captcha'), 'recaptcha', h.lower().count('recaptcha'))
for s in srcs:
    u = urllib.parse.urljoin(B + '/public/home', s)
    try:
        st, ct, js = get(u)
    except Exception as e:
        print('  fail', u, e); continue
    print('==', u, len(js), 'captcha', js.lower().count('captcha'), 'recaptcha', js.lower().count('recaptcha'), 'turnstile', js.lower().count('turnstile'))
    paths = sorted(set(re.findall(r'["\'`](/?(?:api|Api|API)/[A-Za-z0-9_/{}\-$.]+)', js)))
    print('  api paths', paths[:200])
    for w in ('export', 'Export', 'csv', 'CSV', 'download', 'baseUrl', 'apiUrl', 'environment'):
        for m in list(re.finditer(re.escape(w), js))[:4]:
            print(f'  ctx {w}:', js[max(0, m.start()-80):m.end()+80].replace('\n', ' ')[:200])
