#!/usr/bin/env python3
"""Probe: Rhode Island public contribution search pages (form fields, option labels, page text). No donor data."""
import re, sys, html, urllib.request, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
for url in sys.argv[1:]:
    print('=====', url)
    t = op.open(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', t, re.S | re.I):
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)</option>', m.group(2), re.I)
        print('SELECT', m.group(1), [(v, html.unescape(l).strip()) for v, l in opts][:60])
    for m in re.finditer(r'<input[^>]*>', t, re.I):
        a = m.group(0)
        if 'VIEWSTATE' in a or 'EVENTVALIDATION' in a:
            continue
        print('INPUT', ' '.join(a.split())[:250])
    for m in re.finditer(r'<a[^>]*href="([^"]+)"[^>]*>([^<]*)<', t, re.I):
        if 'UcMenu' not in m.group(0):
            print('LINK', m.group(1)[:150], '|', m.group(2).strip()[:80])
    txt = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', t, flags=re.S | re.I)
    print('TEXT:', ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', txt)).split())[:5000])
