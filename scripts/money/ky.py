#!/usr/bin/env python3
"""Kentucky state campaign money (probe stage): read the structure of the Registry of Election Finance public search
(https://secure.kentucky.gov/kref/publicsearch/CandidateSearch). Prints page structure only. Exits non-zero.
"""
import re
import sys
import urllib.error
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'


def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
        return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        b = e.read().decode('utf-8', 'replace')
        print('HTTP', e.code, e.headers.get('Server'), re.findall(r'<title>(.*?)</title>', b, re.S)[:1], ' '.join(re.sub(r'<[^>]+>', ' ', b).split())[:200])
        return ''


K = 'https://secure.kentucky.gov/kref/publicsearch/'
js = get(K + 'js/kref.js')
print('== kref.js', len(js))
for m in re.findall(r'[^\n]*(?:url|ajax|Export|export|csv|Csv|download|Download|href)[^\n]*', js)[:80]:
    print('  js:', m.strip()[:220])
print('election dates:', get(K + 'GetAllElectionDates')[:1500])
for u in (K + 'AllContributors', K + 'ToCandidateSearch', K + 'OfficeSearch'):
    h = get(u)
    print('==', u, len(h))
    print('forms:', re.findall(r'<form[^>]*>', h)[:6])
    for t in re.findall(r'<(?:input|button)[^>]*>', h)[:80]:
        print('input:', t[:200])
    for sel in re.findall(r'<select([^>]*)>(.*?)</select>', h, re.S)[:20]:
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel[1])
        print('select', sel[0].strip()[:120], len(opts), opts[:40])
    for m in sorted(set(re.findall(r'(?:href|src|action)\s*=\s*["\']([^"\']+)["\']', h))):
        if not m.endswith(('.css', '.png', '.gif', '.jpg', '.ico', '.svg')):
            print('link:', m[:200])
    for m in sorted(set(re.findall(r'["\'](/kref/[^"\'\s]+)["\']', h)))[:80]:
        if 'assets' not in m and 'css' not in m:
            print('path:', m)
    for m in re.findall(r'<script>(.*?)</script>', h, re.S)[:5]:
        print('inline script:', ' '.join(m.split())[:1500])
sys.exit(3)
