#!/usr/bin/env python3
"""Probe the Rhode Island Board of Elections campaign finance public site layout (links, forms). Prints no donor data."""
import re, sys, html, urllib.request, urllib.error, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
for url in sys.argv[1:]:
    print('=====', url)
    try:
        r = op.open(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60)
        b = r.read(3_000_000)
        print('status', r.status, 'final', r.geturl(), 'type', r.headers.get('content-type'), 'bytes', len(b))
        t = b.decode('utf-8', 'replace')
        for m in re.finditer(r'<(a|form|input|select|option|button|iframe|script)\b([^>]*)>', t, re.I):
            print(' ', m.group(1).lower(), ' '.join(m.group(2).split())[:300])
        txt = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', t, flags=re.S | re.I)
        txt = html.unescape(re.sub(r'<[^>]+>', ' ', txt))
        print('TEXT:', ' '.join(txt.split())[:4000])
    except urllib.error.HTTPError as e:
        print('ERROR', e.code, dict(e.headers))
        print('BODY:', ' '.join(e.read(3000).decode('utf-8','replace').split())[:1500])
    except Exception as e:
        print('ERROR', type(e).__name__, e)
