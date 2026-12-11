#!/usr/bin/env python3
"""Probe the blank Delaware CFRS receipts search form (no results requested): print form, fields, select options
and the page's search/export scripts. Exits 1 so nothing is committed."""
import re, sys, time, urllib.request, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
for u in ['https://cfrs.elections.delaware.gov/Public/ViewReceiptsMain']:
    time.sleep(3)
    r = op.open(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    h = r.read().decode('utf-8', 'replace')
    print('=' * 10, u, r.geturl(), len(h))
    for m in re.finditer(r'<form[^>]*>', h, re.I): print('FORM', m.group(0)[:300])
    for m in re.finditer(r'<(input|button|a)\b[^>]*>', h, re.I):
        t = m.group(0)
        if re.search(r'export|csv|excel|download|search|submit|hidden|captcha|terms|agree', t, re.I):
            print('  EL', re.sub(r'value="[^"]{80,}"', 'value="<long>"', t)[:300])
    for m in re.finditer(r'<input\b[^>]*>', h, re.I):
        n = re.search(r'(name|id)="([^"]+)"', m.group(0))
        if n: print('  INPUT', n.group(2), re.search(r'type="([^"]+)"', m.group(0)).group(1) if 'type=' in m.group(0) else '')
    for m in re.finditer(r'<select\b[^>]*(?:name|id)="([^"]+)"[^>]*>(.*?)</select>', h, re.I | re.S):
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))
        print('  SELECT', m.group(1), len(opts), opts[:60])
    for m in re.finditer(r'<script[^>]*src="([^"]+)"', h, re.I): print('  SCRIPT', m.group(1))
    for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.I | re.S):
        s = m.group(1)
        if re.search(r'ajax|url|export|search|\.post|action', s, re.I):
            print('  INLINE ---\n', s[:5000])
    if re.search(r'captcha|recaptcha|hcaptcha|turnstile', h, re.I): print('NOTE: page mentions a captcha')
sys.exit(1)
