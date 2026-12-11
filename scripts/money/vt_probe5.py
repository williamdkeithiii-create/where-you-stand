#!/usr/bin/env python3
"""Probe: request shapes for Vermont public data-download and contribution search calls. No donor data."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
base = 'https://campaignfinance.vermont.gov/'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=90).read().decode('utf-8', 'replace')
h = get(base)
files = re.findall(r'src="([^"]+\.js[^"]*)"', h)
rt = get(base + [f for f in files if 'runtime' in f][0])
hsh = dict(re.findall(r'(\d+)\s*:\s*"([0-9a-f]{16})"', rt))
t = get(f'{base}3537.{hsh["3537"]}.js')
for kw in ['GetDataDownloadDetails', 'GetDataDownloadInfo', 'PublicFiledReportAndDownload/DownloadDocument',
           'GetContributionsDetails', 'DownloadPublicGridData', 'GetCandidateDetails', 'GetCombinedFinancialTotalsDetails']:
    for m in list(re.finditer(re.escape(kw), t))[:2]:
        print(f'CTX {kw} ::', t[max(0, m.start()-700):m.end()+500].replace('\n', ' '))
        print()
# Find the methods that call those services (by method name) and print usage
for meth in re.findall(r'(\w+)\(\w*\)\{return this\.\w+\.(?:post|get)\([^)]*?(?:GetDataDownload|DownloadDocument|GetContributionsDetails|DownloadPublicGridData)', t):
    for m in list(re.finditer(r'\.' + meth + r'\(', t))[:3]:
        print(f'USE {meth} ::', t[max(0, m.start()-600):m.end()+300].replace('\n', ' '))
        print()
