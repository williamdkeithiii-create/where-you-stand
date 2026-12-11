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
allj = {'main': js}
todo = sorted(set(re.findall(r'(chunk-[A-Z0-9]+\.js)', js)))
while todo:
    c = todo.pop()
    if c in allj: continue
    allj[c] = get(B + c)
    todo += [x for x in set(re.findall(r'(chunk-[A-Z0-9]+\.js)', allj[c])) if x not in allj]
print('NCHUNKS', len(allj))
def show(tag, pat, n=3, before=600, after=900):
    for c, cj in allj.items():
        for mm in list(re.finditer(pat, cj))[:n]:
            print(tag, c, '|', cj[max(0, mm.start()-before): mm.start()+after].replace('\n', ' '))
show('CALL1', r'\.getDataDownloadDetails\(', 2, 2500, 1200)
show('CALL2', r'\.(?:GetExportPublicDownloadData|exportPublicDownloadData)\(', 3, 2500, 600)
show('CALL3', r'\.downloadPublicGridData\(', 2, 2500, 600)
show('CALL4', r'GetContributionList', 4, 1500, 600)
show('RC', r'grecaptcha|ReCaptcha|recaptcha(?!PublicKey)', 4, 300, 300)
sys.exit(1)
