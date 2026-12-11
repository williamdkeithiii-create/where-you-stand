#!/usr/bin/env python3
"""Probe the Idaho Sunshine public data-download flow (static code only). Prints code context, no transaction data."""
import re, time, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
main = get(BASE + 'main.d9f11cdb491e2a85.js')
rt = get(BASE + 'runtime.09030fe23891844a.js')
print('runtime head:', rt[:200])
m = re.search(r'\.u=\w+=>\(?(\{[^}]*\})\[\w+\]\|\|\w+\)\+"\."\+(\{[^}]*\})\[\w+\]\+"\.js"', rt) or re.search(r'\.u=\w+=>(.{0,40})"\."\+(\{[^}]*\})\[\w+\]\+"\.js"', rt)
print('chunk map found:', bool(m))
hashes = dict(re.findall(r'(\d+):"([0-9a-f]{16})"', m.group(2))) if m else {}
names = dict(re.findall(r'(\d+):"([\w-]+)"', m.group(1))) if m and m.group(1).startswith('{') else {}
print('chunks:', len(hashes))
def show(js, kw, before=1200, after=2000, n=2, tag=''):
    for mm in list(re.finditer(re.escape(kw), js))[:n]:
        print('[%s%s @%d] ...%s...' % (tag, kw, mm.start(), js[max(0, mm.start()-before):mm.end()+after]))
        print()
show(main, 'getTempUserToken', 300, 600, 3)
show(main, 'TempUserToken', 600, 900, 4)
show(main, 'HnCode', 200, 300, 2)
KW = ['DownloadNonRegisteredUser', 'getDataDownloadDetails(', 'getDownloadDataDocument(', 'exportPublicDownloadData(', 'TempUserToken', 'recaptcha', 'captcha']
for cid, h in hashes.items():
    fn = (names.get(cid, cid)) + '.' + h + '.js'
    try:
        js = get(BASE + fn)
    except Exception as e:
        print('fail', fn, e); continue
    time.sleep(0.3)
    hit = [k for k in KW if k in js]
    if hit:
        print('== chunk', fn, len(js), hit)
        for k in hit:
            show(js, k, 1500, 2500, 2, fn + ' ')
