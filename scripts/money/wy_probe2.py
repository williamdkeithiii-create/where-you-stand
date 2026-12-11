#!/usr/bin/env python3
"""Probe WYCFIS redirect behaviour: status, redirect target, cookie names. No page content printed."""
import http.cookiejar, time, urllib.request
UA = 'Mozilla/5.0 (X11; Linux x86_64) where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
cj = http.cookiejar.CookieJar()
class NoRedir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj), NoRedir)
H = {'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'en-US,en;q=0.9'}
for u in ['https://www.wycampaignfinance.gov/', 'https://www.wycampaignfinance.gov/WYCFWebApplication/',
          'https://www.wycampaignfinance.gov/WYCFWebApplication/GSF_Authentication/Default.aspx',
          'https://www.wycampaignfinance.gov/WYCFWebApplication/GSF_Authentication/Default.aspx',
          'https://www.wycampaignfinance.gov/WYCFWebApplication/GSF_SystemConfiguration/SearchContributions.aspx']:
    time.sleep(3)
    try:
        r = op.open(urllib.request.Request(u, headers=H), timeout=60); st, hd, b = r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        st, hd, b = e.code, e.headers, e.read()
    print(u, '->', st, 'Location', hd.get('Location'), 'Server', hd.get('Server'), 'bytes', len(b),
          'title', (b.decode('utf-8', 'replace').split('<title>')[1].split('</title>')[0].strip()[:60] if b'<title>' in b else None))
    print('   cookies now:', sorted(c.name for c in cj))
