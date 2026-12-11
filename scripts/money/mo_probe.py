#!/usr/bin/env python3
"""Read-only probe of the Missouri Ethics Commission contributions search forms (public page, no login).
Prints only the form's structure (actions, field names, option lists, export links) so a fetcher can be written.
Run: python3 -I scripts/money/ar_probe.py
"""
import html
import re
import sys
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAGES = ['https://mec.mo.gov/MEC/Campaign_Finance/CF12_ContrExpend.aspx',
         'https://mec.mo.gov/MEC/Campaign_Finance/CF_SearchLrgContr.aspx',
         'https://mec.mo.gov/MEC/Campaign_Finance/CF12_SearchElection.aspx']


def get(url):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=120)
    print('GET', url, '->', r.status, r.geturl(), r.headers.get('Content-Type'))
    return r.read().decode('utf-8', 'replace')


def show(h):
    for m in re.finditer(r'<form\b[^>]*>', h, re.I):
        print('FORM', m.group(0)[:300])
    for m in re.finditer(r'<select\b([^>]*)>(.*?)</select>', h, re.I | re.S):
        name = re.search(r'name="([^"]*)"', m.group(1))
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(2), re.I | re.S)
        print('SELECT', name.group(1) if name else m.group(1)[:80], 'n=%d' % len(opts),
              [(v, html.unescape(re.sub('<[^>]+>', '', t)).strip()) for v, t in opts[:40]])
    for m in re.finditer(r'<(input|button)\b[^>]*>', h, re.I):
        print('FIELD', m.group(0)[:200])
    for m in re.finditer(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', h, re.I | re.S):
        if re.search(r'csv|export|download|excel|xls', m.group(0), re.I):
            print('LINK', m.group(1), re.sub('<[^>]+>', '', m.group(2)).strip()[:80])
    for m in re.finditer(r'<script\b[^>]*src="([^"]*)"', h, re.I):
        print('SCRIPT', m.group(1))
    for m in re.finditer(r'(url\s*:\s*["\'][^"\']+["\']|\.(?:post|get|ajax)\(\s*["\'][^"\']+["\'])', h, re.I):
        print('JS-ENDPOINT', m.group(0)[:200])


for u in PAGES:
    try:
        show(get(u))
    except Exception as e:  # noqa: BLE001
        print('ERR', u, type(e).__name__, e)
sys.exit(0)
