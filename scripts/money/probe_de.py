#!/usr/bin/env python3
"""Probe 5: Delaware CFRS View Committees search form and its CSV export header (committee registry; no donor
data). Exits 1 so nothing is committed."""
import csv, io, re, sys, time, html, urllib.parse, urllib.request, http.cookiejar
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
B = 'https://cfrs.elections.delaware.gov'
def req(u, data=None):
    time.sleep(3)
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA}), timeout=300)
    return r.geturl(), r.headers.get('Content-Type'), r.read()
req(B + '/Public/ViewCommiteesMain')
u0, _, b0 = req(B + '/Public/ViewCommittees')
h0 = b0.decode('utf-8', 'replace')
print('MAIN', u0, len(h0))
for m in re.finditer(r"(window\.location\s*=\s*'[^']+'|location\.href\s*=\s*\"[^\"]+\")", h0): print('LOC', m.group(0))
for m in re.finditer(r'<form[^>]*>', h0): print('FORM', m.group(0))
fs = h0[h0.find('<form'):h0.find('</form>')] if '<form' in h0 else ''
for m in re.finditer(r'<(input|select)\b([^>]*)>', fs, re.I): print('  F', re.sub(r'value="[^"]{60,}"', '', m.group(0))[:200])
for m in re.finditer(r"<select\b[^>]*name\s*=\s*['\"]([^'\"]+)['\"][^>]*>(.*?)</select>", fs, re.I | re.S):
    print('  SELECT', m.group(1), re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))[:40])
ex = re.findall(r'href="(/Public/Export[^"]*)"', h0)
print('EXPORTS', [html.unescape(x) for x in ex])
names = []
for m in re.finditer(r'<(input|select|textarea)\b([^>]*)>', fs, re.I):
    n = re.search(r"name\s*=\s*['\"]([^'\"]+)", m.group(2)); t = re.search(r"type\s*=\s*['\"]([^'\"]+)", m.group(2))
    if n and (t.group(1).lower() if t else '') not in ('checkbox', 'button', 'image'): names.append(n.group(1))
act = re.search(r'<form[^>]*action="([^"]+)"', h0)
print('ACTION', act and act.group(1))
srch = [n for n in names if re.search(r'search', n, re.I)]
data = [(n, '') for n in names if not re.search(r'search', n, re.I)] + [(n, 'Search') for n in srch[:1]]
u, ct, b = req(urllib.parse.urljoin(B, html.unescape(act.group(1)) if act else '/Public/ViewCommittees'), data)
h = b.decode('utf-8', 'replace'); print('RESULT', u, len(h), repr(h[:80]) if len(h) < 500 else '')
ex = re.findall(r'href="(/Public/Export[^"]*CSV[^"]*)"', h)
print('EXPORTS2', [html.unescape(x) for x in ex])
if ex:
    _, ct, f = req(B + html.unescape(ex[0]))
    t = f.decode('utf-8-sig', 'replace'); rd = csv.reader(io.StringIO(t)); hdr = next(rd); rows = list(rd)
    print('HEADER', hdr, 'rows', len(rows))
    for i, hh in enumerate(hdr):
        c = Counter(r[i] for r in rows if i < len(r))
        if re.search(r'type|office|status|party|district|county', hh, re.I): print(f'  {hh}:', c.most_common(30))
sys.exit(1)
