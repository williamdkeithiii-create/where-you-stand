#!/usr/bin/env python3
"""Probe Maryland campaign finance public site: how the public Data Download page builds its request (no data). Exits 1."""
import re, sys, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://campaignfinance.maryland.gov/'
def get(u):
    time.sleep(2)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
h = get(B)
main = [s for s in re.findall(r'<script[^>]*src="([^"]+)"', h) if s.startswith('main-')][0]
js = get(B + main)
chunks = sorted(set(re.findall(r'(chunk-[A-Z0-9]+\.js)', js)))
allj = {c: get(B + c) for c in chunks}
allj['main'] = js
def show(tag, pat, n=3, before=600, after=900):
    for c, cj in allj.items():
        for mm in list(re.finditer(pat, cj))[:n]:
            print(tag, c, '|', cj[max(0, mm.start()-before): mm.start()+after].replace('\n', ' '))
show('FORM', r'getDownloadForm\(\)\{return', 1, 3000, 200)
show('CALL1', r'\.getDataDownloadDetails\(', 2, 1500, 800)
show('CALL2', r'\.(?:GetExportPublicDownloadData|exportPublicDownloadData)\(', 2, 1500, 600)
show('DLDOC', r'downloadDocument\(\w+,\w+\)\{', 2, 100, 900)
show('DLCSV', r'downloadCSVDocument\(\w+,\w+,\w+\)\{', 1, 100, 900)
show('POST', r'post\(\w+,\w+\)\{return this\.http', 1, 300, 500)
show('ROUTE', r'path:"[^"]*(?:[Dd]ownload|PublicSearch|Contribution)[^"]*"', 10, 50, 150)
sys.exit(1)
