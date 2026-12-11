#!/usr/bin/env python3
"""Probe: contribution search parameter builder and grid enum values (Vermont web app). No donor data."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
base = 'https://campaignfinance.vermont.gov/'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=90).read().decode('utf-8', 'replace')
h = get(base)
files = re.findall(r'src="([^"]+\.js)"', h)
rt = get(base + [f for f in files if 'runtime' in f][0])
hsh = dict(re.findall(r'(\d+)\s*:\s*"([0-9a-f]{16})"', rt))
t = get(f'{base}7139.{hsh["7139"]}.js')
i = t.find('selectors:[["app-public-contribution"]]')
seg = t[max(0, i-30000):i]
for m in re.finditer(r'(buildParms\(e,n\)\{|getContributionDetails\(e,n\)\{)', seg):
    print('CTX', m.group(1), '::', seg[m.start():m.start()+2500].replace('\n', ' '))
    print()
main = get(base + [f for f in files if 'main' in f][0])
for kw in ['ContributionsPublicGrid=', 'ContributionsPublicGrid:', 'isLargePublicDownloadBlocked(', 'Contributions="', 'CSV="CSV"']:
    for m in list(re.finditer(re.escape(kw), main + t))[:2]:
        s = (main + t)
        print('ENUM', kw, '::', s[max(0, m.start()-300):m.end()+300].replace('\n', ' '))
