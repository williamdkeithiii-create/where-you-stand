#!/usr/bin/env python3
"""Indiana state campaign money (probe stage): read the structure of the Indiana Election Division campaign finance
site (https://campaignfinance.in.gov, named in the 2026 Campaign Finance Manual). Prints page structure only.
Exits non-zero.
"""
import re
import sys
import urllib.error
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'


def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
        print('  ->', r.status, r.geturl())
        return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        b = e.read().decode('utf-8', 'replace')
        print('HTTP', e.code, e.headers.get('Server'), re.findall(r'<title>(.*?)</title>', b, re.S)[:1], ' '.join(re.sub(r'<[^>]+>', ' ', b).split())[:200])
        return ''
    except Exception as e:  # noqa: BLE001
        print('ERR', type(e).__name__, e)
        return ''


for u in ('https://campaignfinance.in.gov/PublicSite/Reporting/DataDownload.aspx',):
    h = get(u)
    print('==', u, len(h), re.findall(r'<title>(.*?)</title>', h, re.S)[:1])
    for m in sorted(set(re.findall(r'(?:href|src|action)\s*=\s*["\']([^"\']+)["\']', h))):
        if not m.endswith(('.css', '.png', '.gif', '.jpg', '.ico', '.svg')):
            print('link:', m[:200])
    for sel in re.findall(r'<select([^>]*)>(.*?)</select>', h, re.S)[:20]:
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel[1])
        print('select', sel[0].strip()[:150], len(opts), opts[:60])
    for t in re.findall(r'<input[^>]*>', h)[:60]:
        if '__VIEWSTATE' not in t and '__EVENTVALIDATION' not in t:
            print('input:', t[:200])
    txt = ' '.join(re.sub(r'<script.*?</script>|<style.*?</style>|<[^>]+>', ' ', h, flags=re.S).split())
    print('text:', txt[:4000])
sys.exit(3)
