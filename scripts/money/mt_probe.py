#!/usr/bin/env python3
"""Probe the Montana CERS public search pages (form structure only). Prints no transaction data."""
import re, urllib.request, urllib.parse, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://cers-ext.mt.gov/CampaignTracker/'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u):
    r = op.open(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60)
    return r.status, r.geturl(), r.headers.get('Content-Type'), r.read().decode('utf-8', 'replace')
for path in ('https://cers-ext.mt.gov/robots.txt', BASE + 'public/search/searchCandidateContributions'):
    try:
        st, fu, ct, h = get(path)
    except Exception as e:
        print('fail', path, e); continue
    print('==', path, st, fu, ct, len(h))
    if 'robots' in path:
        print(h[:2000]); continue
    for f in re.finditer(r'<form\b.*?</form>', h, re.S):
        fh = f.group(0)
        print('FORM', re.search(r'<form[^>]*>', fh).group(0))
        for el in re.findall(r'<(?:input|select|button|textarea)\b[^>]*>', fh):
            print('   ', el[:300])
        for s in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', fh, re.S):
            opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', s.group(2))
            print('   SELECT', s.group(1), len(opts), opts[:120])
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', h)
    print('scripts', srcs)
    for blk in re.findall(r'<script(?![^>]*src)[^>]*>(.*?)</script>', h, re.S):
        if re.search(r'ajax|url|download|export', blk, re.I):
            print('INLINE', blk[:6000])
    for s in srcs:
        u = urllib.parse.urljoin(BASE + 'public/search/', s)
        if 'jquery' in s.lower() and 'min' in s.lower(): continue
        try:
            st, fu, ct, js = get(u)
        except Exception as e:
            print('fail', u, e); continue
        print('== JS', u, len(js))
        for kw in ('ajax', 'url:', 'ownload', 'xport', 'xcel', '.xls', 'csv'):
            for mm in list(re.finditer(kw, js))[:15]:
                print('  [%s] ...%s...' % (kw, js[max(0, mm.start()-200):mm.end()+300].replace('\n', ' ')))
