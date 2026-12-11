#!/usr/bin/env python3
"""Probe 2: read the ELEC search site's own JavaScript (no results requested) to see how the contribution search
and its CSV download are called. Exits 1 so nothing is committed."""
import re, sys, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://www.njelecefilesearch.com'
def get(u):
    time.sleep(3)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
h = get(B + '/SearchContributionToEntity')
srcs = re.findall(r'<script[^>]*src="(/js/[^"]+)"', h)
for s in srcs:
    js = get(B + s.replace('&amp;', '&'))
    print('=' * 10, s, len(js))
    for m in re.finditer(r'function\s+(\w+)\s*\(', js):
        name = m.group(1)
        if re.search(r'ajax|download|search|contrib|entity|code|load|populate|getarr|object|param', name, re.I):
            i = m.start()
            print('--- fn', name, '\n', js[i:i + 2500])
    for m in re.finditer(r'/api/[A-Za-z0-9_/]+', js):
        print('API', m.group(0))
# Rest of the page's inline scripts that build the search object
for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.I | re.S):
    s = m.group(1)
    for k in re.finditer(r'(btnSearch|SearchContribution|DisplayContributionWithEntityData\(|ddlOfficeCodes|ElectionYear|GetCodes|Codes)', s):
        i = max(0, k.start() - 300)
        print('--- inline near', k.group(1), '\n', s[i:i + 2500])
        break
sys.exit(1)
