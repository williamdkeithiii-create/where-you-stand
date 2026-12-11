#!/usr/bin/env python3
"""Probe the Maryland campaign finance public site's script bundles for public API endpoint names (no data). Exits 1."""
import re, sys, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://campaignfinance.maryland.gov/'
def get(u):
    time.sleep(2)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
h = get(B)
main = [s for s in re.findall(r'<script[^>]*src="([^"]+)"', h) if s.startswith('main-')][0]
js = get(B + main)
for k in ('GetPublicDownloadFile:', 'GetPublicDownloadFile="', 'https://', 'apiUrl', '/api'):
    for m in list(re.finditer(re.escape(k), js))[:6]:
        print('CTX', k, '|', js[max(0, m.start()-200): m.start()+400].replace('\n', ' '))
chunks = sorted(set(re.findall(r'(chunk-[A-Z0-9]+\.js)', js)))
print('CHUNKS', len(chunks))
seen = 0
for c in chunks:
    cj = get(B + c)
    hits = sorted(set(re.findall(r'[A-Za-z]+:"(api/[^"]+|/api/[^"]+|[A-Za-z]+/[A-Za-z]+(?:Public|Contribut|Receipt|Export|Download|Search)[A-Za-z/]*)"', cj)))
    pub = [x for x in hits if re.search(r'Public|Contribut|Receipt|Export|Download|Search', x)]
    if pub:
        print('CHUNK', c, pub[:80]); seen += 1
    for k in ('captcha', 'Captcha', 'Terms of', 'termsAccepted'):
        for m in list(re.finditer(k, cj))[:2]:
            print('CTXC', c, k, cj[max(0, m.start()-150): m.start()+150].replace('\n', ' '))
sys.exit(1)
