#!/usr/bin/env python3
"""Mississippi state campaign money (probe stage): read the structure of the Secretary of State's public
campaign finance search (https://cfportal.sos.ms.gov/online/portal/cf/page/cf-search/Portal.aspx).
Prints only page structure (form fields, script and service URLs). Exits non-zero so nothing is committed.
"""
import re
import sys
import urllib.error
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAGE = 'https://cfportal.sos.ms.gov/online/portal/cf/page/cf-search/Portal.aspx'


def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    return r.read().decode('utf-8', 'replace')


try:
    h = get(PAGE)
except urllib.error.HTTPError as e:
    body = e.read().decode('utf-8', 'replace')
    print('HTTP', e.code, 'server:', e.headers.get('Server'), '| headers:', [k for k in e.headers.keys()])
    print('body title:', re.findall(r'<title>(.*?)</title>', body, re.S)[:1], '| body start:', ' '.join(re.sub(r'<[^>]+>', ' ', body).split())[:300])
    sys.exit(4)
print('page bytes', len(h))
print('forms:', re.findall(r'<form[^>]*>', h)[:5])
print('inputs:', sorted(set(re.findall(r'<(?:input|select|textarea)[^>]*?(?:name|id)="([^"]+)"', h)))[:200])
print('scripts:', re.findall(r'<script[^>]*src="([^"]+)"', h)[:60])
for m in sorted(set(re.findall(r'["\']([^"\']*(?:Service|service|\.asmx|\.ashx|/api/|Export|export|Search|search)[^"\']*)["\']', h)))[:120]:
    print('url-ish:', m[:200])
for src in re.findall(r'<script[^>]*src="([^"]+)"', h):
    if 'cf' in src.lower() or 'search' in src.lower() or 'portal' in src.lower():
        u = src if src.startswith('http') else 'https://cfportal.sos.ms.gov' + (src if src.startswith('/') else '/online/portal/cf/page/cf-search/' + src)
        try:
            js = get(u)
        except Exception as e:  # noqa: BLE001
            print('script fail', u, e)
            continue
        print('== script', u, len(js))
        for m in sorted(set(re.findall(r'["\']([^"\']*(?:Service|\.asmx|\.ashx|/api/|Export|Search)[^"\']{0,120})["\']', js)))[:80]:
            print('   js url-ish:', m[:200])
sys.exit(3)
