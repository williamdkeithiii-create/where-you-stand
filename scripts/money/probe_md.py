#!/usr/bin/env python3
"""Probe the Maryland campaign finance public site (no results requested): page titles, script bundles and the
API paths the bundles call. Exits 1 so nothing is committed."""
import re, sys, time, urllib.request, urllib.parse, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u):
    time.sleep(3)
    try:
        r = op.open(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
        return r.geturl(), r.status, r.headers.get('Content-Type'), r.read().decode('utf-8', 'replace')
    except Exception as e:
        return u, getattr(e, 'code', None), None, str(e)
for u in ['https://campaignfinance.maryland.gov/', 'https://campaignfinance.maryland.gov/Public/ViewReceipts',
          'https://campaignfinance.maryland.gov/Public/ViewCommiteesMain']:
    url, st, ct, h = get(u)
    t = re.search(r'<title>(.*?)</title>', h or '', re.S)
    print('==', u, '->', url, st, ct, len(h or ''), t and t.group(1).strip())
    if 'Public/' in u:
        print('   ', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', h))[:600])
    if u.endswith('.gov/'):
        print(h[:1500])
        for s in re.findall(r'<script[^>]*src="([^"]+)"', h):
            su = urllib.parse.urljoin(url, s)
            _, st2, _, js = get(su)
            print('  SCRIPT', su, st2, len(js))
            paths = sorted(set(re.findall(r'["\'`](/?api/[A-Za-z0-9_/\-{}$.]+|https?://[a-z0-9.\-]+\.(?:gov|us|com|net)[A-Za-z0-9_/\-.]*)["\'`]', js)))
            print('   PATHS', paths[:200])
            for k in ('export', 'Export', 'csv', 'CSV', 'download', 'Download', 'captcha', 'recaptcha', 'contribution', 'Contribution'):
                i = js.find(k)
                if i >= 0: print('   CTX', k, js[max(0, i - 200): i + 300].replace('\n', ' '))
sys.exit(1)
