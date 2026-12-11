#!/usr/bin/env python3
"""Probe the blank NJ ELEC search forms (no results are requested): print form fields, select options and the
page scripts that run the search and download. Exits 1 so nothing is committed."""
import re, sys, time, urllib.request, html
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAGES = ['https://www.njelecefilesearch.com/SearchContributionToEntity',
         'https://www.njelecefilesearch.com/SearchEntityList',
         'https://www.njelecefilesearch.com/Searchcandidatemetrics']
for u in PAGES:
    time.sleep(3)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
        h = r.read().decode('utf-8', 'replace')
    except Exception as e:
        print('FAIL', u, type(e).__name__, e); continue
    print('=' * 20, u, len(h), r.headers.get('Content-Type'))
    for m in re.finditer(r'<form[^>]*>', h, re.I): print('FORM', m.group(0))
    for m in re.finditer(r'<(input|select|textarea|button)\b[^>]*>', h, re.I):
        t = m.group(0)
        if 'hidden' in t.lower() and 'value' in t.lower():
            t = re.sub(r'value="[^"]{60,}"', 'value="<long>"', t)
        print('  FIELD', t[:300])
    for m in re.finditer(r'<select\b[^>]*name="([^"]+)"[^>]*>(.*?)</select>', h, re.I | re.S):
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))
        print('  SELECT', m.group(1), len(opts), opts[:40])
    for m in re.finditer(r'<script[^>]*src="([^"]+)"', h, re.I): print('  SCRIPT', m.group(1))
    for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.I | re.S):
        s = m.group(1)
        if re.search(r'ajax|url|download|fetch|post|\.aspx|api', s, re.I):
            print('  INLINE ---\n', s[:6000])
sys.exit(1)
