#!/usr/bin/env python3
"""Probe: (download CSV header and type counts) list State Representative organizations, pick one, search all receipt types, export.
Prints headers, counts and type totals only; no donor names.
Earlier: pick one organization from the picker, then run a dated PAC-type search for it.
Previous: organization picker on the public Contributions search, then a search for one sitting statewide
official's committee (PAC-type receipts only). Prints page structure only, no donor names."""
import re, html, urllib.error, urllib.request, urllib.parse, http.cookiejar, time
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
f = fields(t); f['lstOffice'] = '7'; f['lstDisplayResults'] = 'All'; f['lnkSubSearchOrg'] = 'Search'
u, t = fetch(URL, f)
picker = t
rows = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S | re.I)
orgrows = [r for r in rows if 'lnkOrgID' in r]
print('ORG ROWS', len(orgrows))
for r in orgrows[:4]:
    cells = [' '.join(html.unescape(re.sub('<[^>]+>', ' ', c)).split()) for c in re.findall(r'<td[^>]*>(.*?)</td>', r, re.S | re.I)]
    print('  ORG ROW CELLS', cells[0], cells[-1])
hdr = re.search(r'dgdOrgSearchResults.*?</tr>', t, re.S)
print('  ORG HDR', ' '.join(re.sub('<[^>]+>', ' ', hdr.group(0)).split())[:300] if hdr else None)
act = [r for r in orgrows if re.search(r'>\s*Active\s*<', r)]
print('ACTIVE ORG ROWS', len(act))
ctl = re.search(r"__doPostBack\('(dgdOrgSearchResults\$ctl\d+\$lnkOrgID)'", act[0]).group(1)
f = fields(picker); f['__EVENTTARGET'] = ctl; f['__EVENTARGUMENT'] = ''
u, t = fetch(URL, f)
f = fields(t)
f.update({'txtDateFrom': '01/01/2025', 'txtDateTo': '12/11/2026', 'lstContributionType': '0', 'btnSearch': 'Search'})
for k in list(f):
    if k.startswith('lnk'): f.pop(k)
try:
    u, t = fetch(URL, f)
except urllib.error.HTTPError as e:
    print('SEARCH HTTPError', e.code, e.url.split('?')[0], 'query keys', [kv.split('=')[0] for kv in e.url.split('?', 1)[-1].split('&')][:30])
    page = raw.decode('utf-8', 'replace')
    for a in re.finditer(r'<(a|input)\b([^>]*)>', page, re.I):
        print('  DL TAG', a.group(1), ' '.join(a.group(2).split())[:300])
    f2 = fields(page)
    print('  DL FIELDS', list(f2))
    btns = re.findall(r'<input[^>]*type="submit"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', page)
    lk = re.findall(r"__doPostBack\('([^']+)'", page)
    print('  DL BUTTONS', btns, 'POSTBACKS', lk)
    if btns or lk:
        if btns: f2[btns[0][0]] = btns[0][1]
        else: f2['__EVENTTARGET'] = lk[0]; f2['__EVENTARGUMENT'] = ''
        time.sleep(2)
        r = op.open(urllib.request.Request(r.geturl(), data=urllib.parse.urlencode(f2).encode(), headers={'User-Agent': UA}), timeout=120)
        raw = r.read()
        print('CSV2', r.headers.get('Content-Type'), r.headers.get('Content-Disposition'), len(raw))
        lines = raw.decode('utf-8', 'replace').splitlines()
        if 'html' in (r.headers.get('Content-Type') or ''):
            print('HTML2', ' '.join(html.unescape(re.sub(r'<script.*?</script>|<[^>]+>', ' ', raw.decode('utf-8','replace'), flags=re.S|re.I)).split())[:500]); raise SystemExit(0)
    else:
        raise SystemExit(0)
print('CSV lines', len(lines), 'HEADER', lines[0][:800] if lines else None)
print('REPORT URL path', u.split('?')[0], 'has OrgID', 'OrgID=' in u)
summ = re.search(r'Summary Totals(.*?)</table>', t, re.S)
if summ:
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', summ.group(1), re.S | re.I):
        print('  SUMMARY ROW', [' '.join(html.unescape(re.sub('<[^>]+>', ' ', c)).split()) for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S | re.I)])
f = fields(t); f['__EVENTTARGET'] = 'lnkExport'; f['__EVENTARGUMENT'] = ''
for k in list(f):
    if k.startswith('btn'): f.pop(k)
time.sleep(2)
r = op.open(urllib.request.Request(u, data=urllib.parse.urlencode(f).encode(), headers={'User-Agent': UA}), timeout=120)
data = r.read()
print('EXPORT', r.geturl().split('?')[0], r.headers.get('Content-Type'), r.headers.get('Content-Disposition'), len(data))
txt = data.decode('utf-8', 'replace')
m = re.search(r"var txtPage= '([^']+)'", txt)
dl = m.group(1)
# The export link names the bare host over http, which answers 522 (origin unreachable); the same path on the site's own www host.
dl = re.sub(r'^https?://(www\.)?ricampaignfinance\.com', 'https://www.ricampaignfinance.com', dl)
print('DOWNLOAD host/path', dl.split('?')[0])
time.sleep(2)
r = op.open(urllib.request.Request(dl, headers={'User-Agent': UA}), timeout=120)
raw = r.read()
print('CSV', r.headers.get('Content-Type'), len(raw))
lines = raw.decode('utf-8', 'replace').splitlines()
if 'html' in (r.headers.get('Content-Type') or ''):
    print('HTML TEXT', ' '.join(html.unescape(re.sub(r'<script.*?</script>|<style.*?</style>|<[^>]+>', ' ', raw.decode('utf-8','replace'), flags=re.S|re.I)).split())[:1200])
    raise SystemExit(0)
print('CSV lines', len(lines), 'HEADER', lines[0][:800] if lines else None)
import csv, collections
rd = list(csv.DictReader(lines))
for col in (rd[0].keys() if rd else []):
    if re.search(r'(?i)type|status|incomplete|code', col) and not re.search(r'(?i)name|addr|employ|occup', col):
        print('  COL', col, collections.Counter(x[col] for x in rd).most_common(12))
    elif re.search(r'(?i)date', col):
        print('  DATECOL', col, rd[0][col])
    elif re.search(r'(?i)amount', col):
        print('  AMTCOL', col, rd[0][col], round(sum(float((x[col] or '0').replace('$','').replace(',','') or 0) for x in rd), 2))
    else:
        print('  OTHERCOL', col)
