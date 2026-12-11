#!/usr/bin/env python3
"""Probe 5: Delaware CFRS View Committees search form and its CSV export header (committee registry; no donor
data). Exits 1 so nothing is committed."""
import csv, io, re, sys, time, html, urllib.parse, urllib.request, http.cookiejar
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
B = 'https://cfrs.elections.delaware.gov'
def req(u, data=None):
    time.sleep(3)
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA}), timeout=300)
    return r.geturl(), r.headers.get('Content-Type'), r.read()
u0, _, b0 = req(B + '/Public/ViewCommiteesMain')
h0 = b0.decode('utf-8', 'replace')
print('MAIN', u0, len(h0))
for m in re.finditer(r"(window\.location\s*=\s*'[^']+'|location\.href\s*=\s*\"[^\"]+\")", h0): print('LOC', m.group(0))
for m in re.finditer(r'<form[^>]*>', h0): print('FORM', m.group(0))
fs = h0[h0.find('<form'):h0.find('</form>')] if '<form' in h0 else ''
for m in re.finditer(r'<(input|select)\b([^>]*)>', fs, re.I): print('  F', re.sub(r'value="[^"]{60,}"', '', m.group(0))[:200])
for m in re.finditer(r"<select\b[^>]*name\s*=\s*['\"]([^'\"]+)['\"][^>]*>(.*?)</select>", fs, re.I | re.S):
    print('  SELECT', m.group(1), re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))[:40])
sys.exit(1)
