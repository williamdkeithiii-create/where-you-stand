#!/usr/bin/env python3
"""Probe: pick one organization from the picker, then run a dated PAC-type search for it.
Previous: organization picker on the public Contributions search, then a search for one sitting statewide
official's committee (PAC-type receipts only). Prints page structure only, no donor names."""
import re, html, urllib.request, urllib.parse, http.cookiejar, time
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
URL = 'https://www.ricampaignfinance.com/RIPublic/Contributions.aspx'
LAST = ['']
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def fetch(url, data=None):
    time.sleep(2)
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    r = op.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA}), timeout=120)
    LAST[0] = r.geturl()
    return r.geturl(), r.read().decode('utf-8', 'replace')
def fields(t):
    f = {}
    for m in re.finditer(r'<input([^>]*)>', t, re.I):
        a = m.group(1)
        n = re.search(r'name="([^"]+)"', a); v = re.search(r'value="([^"]*)"', a); ty = re.search(r'type="([^"]+)"', a)
        if not n: continue
        ty = ty.group(1).lower() if ty else 'text'
        if ty in ('submit', 'button', 'image'): continue
        if ty in ('radio', 'checkbox') and 'checked' not in a: continue
        f[n.group(1)] = html.unescape(v.group(1)) if v else ''
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', t, re.S | re.I):
        s = re.search(r'<option[^>]*selected[^>]*value="([^"]*)"', m.group(2)) or re.search(r'<option[^>]*value="([^"]*)"', m.group(2))
        f[m.group(1)] = s.group(1) if s else ''
    return f
def show(tag, t):
    print('URL', LAST[0])
    print('-----', tag, len(t))
    for m in re.finditer(r'<(a|input|select)\b([^>]*)>', t, re.I):
        a = ' '.join(m.group(2).split())
        if any(x in a for x in ('VIEWSTATE', 'EVENTVALIDATION', 'UcMenu', 'lnkTab', 'HypMenuHelp')): continue
        print(' ', m.group(1).lower(), a[:220])
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', t, re.S | re.I):
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)</option>', m.group(2), re.I)
        print('  SELECT', m.group(1), len(opts), [(v, html.unescape(l).strip()) for v, l in opts][:15])
    print('  TH', [' '.join(re.sub('<[^>]+>', ' ', x).split()) for x in re.findall(r'<th[^>]*>(.*?)</th>', t, re.S | re.I)][:30])
    for x in re.findall(r'(?:Export|CSV|Excel|Download|Print)[^<]{0,80}', t)[:10]:
        print('  EXPORTWORD', x.strip())
u, t = fetch(URL)
f = fields(t); f['lnkSearchOrg'] = 'Use All Organizations'
u, t = fetch(URL, f)
f = fields(t); f['txtOrgLastName'] = 'McKee'; f['lstOffice'] = '1'; f['lnkSubSearchOrg'] = 'Search'
u, t = fetch(URL, f)
labels = re.findall(r'id="dgdOrgSearchResults_ctl0(\d)_lnkOrgID"[^>]*>([^<]*)<', t)
print('ORG LINK LABELS', [(a, html.unescape(b).strip()[:60]) for a, b in labels])
print('ORG TABLE TH', [' '.join(re.sub('<[^>]+>', ' ', x).split()) for x in re.findall(r'<th[^>]*>(.*?)</th>', t, re.S | re.I)][:20])
f = fields(t); f['__EVENTTARGET'] = 'dgdOrgSearchResults$ctl02$lnkOrgID'; f['__EVENTARGUMENT'] = ''
u, t = fetch(URL, f)
show('after picking org', t)
for m in re.finditer(r'(?i)(selected organi[sz]ation|organization:)[^<]{0,120}', t):
    print('  SELECTED', m.group(0)[:150])
f = fields(t)
f.update({'txtDateFrom': '01/01/2025', 'txtDateTo': '12/11/2026', 'lstContributionType': '4', 'btnSearch': 'Search'})
for k in list(f):
    if k.startswith('lnk'): f.pop(k)
u, t = fetch(URL, f)
show('after dated PAC search', t)
rows = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S | re.I)
print('TR count', len(rows))
for m in re.finditer(r'(?i)(total|records? found|no records|page \d+ of|of \d+ records)[^<]{0,80}', t):
    print('  COUNTWORD', m.group(0)[:120])
for m in re.finditer(r'(?i)(error|required|must)[^<]{0,150}', t):
    print('  MSG', m.group(0)[:170])
