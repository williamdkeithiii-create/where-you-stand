#!/usr/bin/env python3
"""Probe 3: Delaware CFRS receipts search form (no results requested). Exits 1."""
import re, sys, time, html, urllib.request, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
B = 'https://cfrs.elections.delaware.gov/Public/'
def get(u):
    time.sleep(3)
    r = op.open(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    return r.geturl(), r.read().decode('utf-8', 'replace')
_, h0 = get(B + 'ViewReceiptsMain')
i = h0.find('function showReceiptsListDetails'); print('FN', h0[i:i + 800])
url, h = get(B + 'ViewReceipts')
print('URL', url, len(h))
for k in ['<select', 'function showReceiptsList', 'Export', 'export', 'FilingPeriodName', 'ddlOffice', 'Jurisdiction']:
    for m in list(re.finditer(re.escape(k), h))[:4]:
        print('>>>', k, '\n', h[m.start():m.start() + (2500 if 'function' in k else 900)])
sys.exit(1)
