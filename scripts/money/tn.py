#!/usr/bin/env python3
"""Tennessee state campaign money (probe stage): read the structure of the Registry of Election Finance public
contribution search (https://apps.tn.gov/tncamp/public/cesearch.htm). Prints only page structure. Exits non-zero.
"""
import re
import sys
import urllib.error
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
for u in ('https://apps.tn.gov/tncamp/public/cesearch.htm', 'https://apps.tn.gov/tncamp/public/cpsearch.htm'):
    try:
        h = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        b = e.read().decode('utf-8', 'replace')
        print('HTTP', e.code, e.headers.get('Server'), re.findall(r'<title>(.*?)</title>', b, re.S)[:1])
        sys.exit(4)
    print('==', u, len(h))
    print('forms:', re.findall(r'<form[^>]*>', h)[:6])
    for t in re.findall(r'<(?:input|button)[^>]*>', h)[:120]:
        print('input:', t[:220])
    for sel in re.findall(r'<select([^>]*)>(.*?)</select>', h, re.S)[:20]:
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel[1])
        print('select', sel[0].strip()[:120], len(opts), opts[:25])
    for m in sorted(set(re.findall(r'(?:href|src|action)\s*=\s*["\']([^"\']+)["\']', h))):
        print('link:', m[:200])
sys.exit(3)
