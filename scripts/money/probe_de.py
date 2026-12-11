#!/usr/bin/env python3
"""Probe 2: Delaware CFRS receipts intro page text and its Continue button (no results requested). Exits 1."""
import re, sys, time, html, urllib.request, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
u = 'https://cfrs.elections.delaware.gov/Public/ViewReceiptsMain'
time.sleep(2)
h = op.open(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
i = h.find('btnContinue')
print('BUTTON CONTEXT:', h[max(0, i - 400): i + 600])
body = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', h, flags=re.S | re.I)
txt = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', body)).split())
j = txt.find('Contribution')
print('PAGE TEXT:', txt[:4000])
for m in re.finditer(r'(ViewReceipts[A-Za-z]*|Receipts[A-Za-z/]*\?[^"\']*|location\.href\s*=\s*[^;]+)', h):
    print('REF', m.group(0)[:200])
sys.exit(1)
