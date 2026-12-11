#!/usr/bin/env python3
"""Probe the Maryland campaign finance public site's script bundle for the public API endpoint names (no data). Exits 1."""
import re, sys, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def get(u):
    time.sleep(3)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
h = get('https://campaignfinance.maryland.gov/')
for s in re.findall(r'<script[^>]*src="([^"]+)"', h):
    if not s.startswith('main-'): continue
    js = get('https://campaignfinance.maryland.gov/' + s)
    for m in re.finditer(r'(apiUrl|baseUrl|BaseUrl|apiBase|environment)[^;]{0,300}', js):
        print('ENV', m.group(0)[:300]); 
    for m in re.finditer(r'GetPublicDownloadFile', js):
        print('NV', js[max(0, m.start()-3000): m.start()+3000]); break
    names = sorted(set(re.findall(r'["\'`]((?:[A-Za-z]+/)+[A-Za-z]*(?:Public|Contribution|Receipt|Export|Download|Search|Committee|Filing)[A-Za-z/]*)["\'`]', js)))
    print('NAMES', names)
    for k in ('captcha', 'Captcha', 'terms', 'Terms', 'disclaimer'):
        for m in list(re.finditer(k, js))[:3]:
            print('CTX', k, js[max(0, m.start()-150): m.start()+150].replace('\n', ' '))
sys.exit(1)
