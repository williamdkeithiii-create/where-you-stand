#!/usr/bin/env python3
"""Probe 3: the contribution search page's own search-button code and dropdown codes (no results requested).
Exits 1 so nothing is committed."""
import re, sys, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://www.njelecefilesearch.com'
time.sleep(2)
h = urllib.request.urlopen(urllib.request.Request(B + '/SearchContributionToEntity', headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
i = h.find("$('#btnSearch').on('click'")
print(h[i:i + 7000])
for m in re.finditer(r'<select\b[^>]*id="([^"]+)"[^>]*>(.*?)</select>', h, re.I | re.S):
    if m.group(1) in ('ddlOccupationCodes', 'ddlLocationCodes1'):
        continue
    opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))
    if m.group(1) == 'ddlLocationCodes':
        opts = [o for o in opts if 'DISTRICT' in o[1] or 'STATE' in o[1] or o[0] in ('', '0')]
    print('SELECT', m.group(1), len(opts), opts[:80])
sys.exit(1)
