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
for m in re.finditer(r'<form[^>]*>', h, re.I): print('FORM', m.group(0)[:300])
for m in re.finditer(r'<input\b[^>]*>', h, re.I):
    t = re.sub(r'value="[^"]{80,}"', 'value="<long>"', m.group(0)); print('  INPUT', t[:260])
for m in re.finditer(r'<select\b[^>]*(?:name|id)="([^"]+)"[^>]*>(.*?)</select>', h, re.I | re.S):
    opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))
    print('  SELECT', m.group(1), len(opts), opts[:70])
body = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', h, flags=re.S | re.I)
print('TEXT', ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', body)).split())[:2500])
for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.I | re.S):
    s = m.group(1)
    for k in re.finditer(r'function\s+(\w+)', s):
        if re.search(r'search|export|csv|excel|grid|bind|submit|get', k.group(1), re.I):
            print('  FN', k.group(1), '\n', s[k.start():k.start() + 1800])
for m in re.finditer(r'(/Public/[A-Za-z]+|\.\./[A-Za-z]+/[A-Za-z]+)', h): print('REF', m.group(0))
if re.search(r'captcha', h, re.I): print('NOTE: captcha mentioned')
sys.exit(1)
