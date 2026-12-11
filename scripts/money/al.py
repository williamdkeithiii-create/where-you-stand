#!/usr/bin/env python3
"""Alabama state campaign money (probe stage): read the structure of the FCPA Reporting System's public
"Download Data" page (https://fcpa.alabamavotes.gov/page.request.do?page=page.acfPublicDownloadData) and the
Principal Campaign Committee search. Prints only page structure (links, form fields). Exits non-zero.
"""
import re
import sys
import urllib.error
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://fcpa.alabamavotes.gov'


def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
        return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        b = e.read().decode('utf-8', 'replace')
        print('HTTP', e.code, e.headers.get('Server'), re.findall(r'<title>(.*?)</title>', b, re.S)[:1])
        sys.exit(4)


for page in ('page.acfPublicDownloadData', 'page.acfPublicPrincipalCampaignCommitteeSearch'):
    h = get(BASE + '/page.request.do?page=' + page)
    print('==', page, len(h))
    print('forms:', re.findall(r'<form[^>]*>', h)[:6])
    print('fields:', sorted(set(re.findall(r'<(?:input|select|textarea)[^>]*?name="([^"]+)"', h)))[:120])
    for sel in re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', h, re.S)[:12]:
        print('select', sel[0], re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel[1])[:60])
    for m in sorted(set(re.findall(r'(?:href|src|action|url)\s*[=:]\s*["\']([^"\']+)["\']', h))):
        if not m.endswith(('.css', '.png', '.gif', '.jpg', '.ico')):
            print('link:', m[:200])
    for m in sorted(set(re.findall(r'["\']([^"\'\s]*(?:download|Download|\.zip|getResource|ajax|\.do\?)[^"\'\s]*)["\']', h)))[:80]:
        print('url-ish:', m[:200])
    i = h.find('Download data')
    if i >= 0:
        print('around table:', ' '.join(re.sub(r'\s+', ' ', h[i:i + 3000]).split())[:3000])
sys.exit(3)
