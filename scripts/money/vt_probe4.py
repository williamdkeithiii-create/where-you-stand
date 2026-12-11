#!/usr/bin/env python3
"""Probe: how the Vermont public site calls its export/download and contribution search APIs. No donor data."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
base = 'https://campaignfinance.vermont.gov/'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=90).read().decode('utf-8', 'replace')
h = get(base)
files = re.findall(r'src="([^"]+\.js[^"]*)"', h)
rt = get(base + [f for f in files if 'runtime' in f][0])
print('RUNTIME', rt[:5000])
main = get(base + [f for f in files if 'main' in f][0])
chunks = sorted(set(re.findall(r'["\']?(\d+)["\']?\s*:\s*["\']([0-9a-f]{16})["\']', rt)))
print('CHUNKS', chunks[:200])
texts = {'main': main}
for cid, hsh in chunks:
    try:
        texts[cid] = get(f'{base}{cid}.{hsh}.js')
    except Exception as e:
        print('chunk', cid, 'ERR', e)
for name, t in texts.items():
    for kw in ['GetExportPublicDownloadData', 'DownloadZipFile', 'ExportData/GetExportData', 'contributionDownload',
               'PublicTransaction', 'SearchContribution', 'GetContribution', 'isclaimer', 'Terms', 'commercial']:
        for m in list(re.finditer(kw, t))[:4]:
            print(f'CTX[{name}] {kw} ::', t[max(0, m.start()-400):m.end()+400].replace('\n', ' '))
    for m in re.finditer(r'["\'`]([A-Z][A-Za-z]+/[A-Z][A-Za-z]+[^"\'`]{0,60})["\'`]', t):
        if name != 'main' and m.group(1).startswith(('Public', 'Export', 'Search')):
            print(f'ROUTE[{name}]', m.group(1))
