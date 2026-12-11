#!/usr/bin/env python3
"""Probe Maryland campaign finance public site: where the public contribution grid / data download endpoints are used
and whether reCAPTCHA gates them (no data requested). Exits 1."""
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
# endpoint constant names
ep = allj['chunk-ZQB5ICH3.js']
for k in ('PublicGrid/GetContributionList', 'PublicGrid/DownloadPublicGridData', 'PublicFiledReportAndDownload/GetDataDownloadInfo',
          'PublicFiledReportAndDownload/GetDataDownloadDetails', 'ExportPublicData/GetExportPublicDownloadData'):
    m = re.search(r'([A-Za-z0-9_$]+):"' + re.escape(k) + '"', ep)
    print('CONST', k, m and m.group(1))
    if m:
        name = m.group(1)
        for c, cj in allj.items():
            for mm in list(re.finditer(r'\.' + re.escape(name) + r'\b', cj))[:3]:
                print('  USE', c, cj[max(0, mm.start()-700): mm.start()+500].replace('\n', ' '))
for c, cj in allj.items():
    for mm in list(re.finditer(r'recaptcha|grecaptcha|Recaptcha|captchaToken|CaptchaToken', cj))[:4]:
        print('RC', c, cj[max(0, mm.start()-250): mm.start()+250].replace('\n', ' '))
sys.exit(1)
