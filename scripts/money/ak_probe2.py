#!/usr/bin/env python3
"""Probe APOC exports: header row and counts only (no donor names)."""
import csv, html, urllib.error, http.cookiejar, io, re, sys, time, urllib.parse, urllib.request
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u, data=None):
    time.sleep(3)
    h = {'User-Agent': UA, 'Referer': u, 'Accept': 'text/html,application/xhtml+xml,*/*;q=0.8',
         'Accept-Language': 'en-US,en;q=0.9'}
    if data is not None:
        h['Origin'] = 'https://aws.state.ak.us'
        h['Content-Type'] = 'application/x-www-form-urlencoded'
        data = dict({'__EVENTTARGET': '', '__EVENTARGUMENT': ''}, **data)
    try:
        r = op.open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data is not None else None,
                    headers=h), timeout=600)
    except urllib.error.HTTPError as e:
        b = e.read()
        print('HTTP', e.code, 'server', e.headers.get('Server'), 'type', e.headers.get('Content-Type'))
        t = b.decode('utf-8', 'replace')
        print('  body title:', re.findall(r'<title>(.*?)</title>', t, re.S)[:1], ' '.join(re.sub('<[^>]+>', ' ', t).split())[:400])
        print('  field names sent:', sorted(data)[:40] if data else None)
        raise SystemExit(1)
    return r, r.read()
def fields(h):
    f = {}
    for m in re.finditer(r'<input([^>]*)>', h, re.I):
        a = dict((k.lower(), html.unescape(v)) for k, v in re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1)))
        t = a.get('type', 'text').lower()
        if not a.get('name') or t in ('submit', 'image', 'button', 'reset'): continue
        if t in ('checkbox', 'radio') and 'checked' not in m.group(1).lower(): continue
        f[a['name']] = a.get('value', '')
    for m in re.finditer(r'<select([^>]*)>(.*?)</select>', h, re.S | re.I):
        nm = re.search(r'name="([^"]*)"', m.group(1))
        if not nm: continue
        opts = re.findall(r'<option([^>]*)value="([^"]*)"', m.group(2))
        sel = [v for a, v in opts if 'selected' in a.lower()]
        f[html.unescape(nm.group(1))] = sel[0] if sel else (opts[0][1] if opts else '')
    return f
def show(r, b, label):
    print('==', label, r.headers.get('Content-Type'), r.headers.get('Content-Disposition'), len(b))
    t = b.decode('utf-8-sig', 'replace')
    if t.lstrip().startswith('<'):
        print('  got HTML; messages:', re.findall(r'(?i)[^<>]{0,80}(?:error|no records|too many|maximum)[^<>]{0,80}', t)[:5]); return None
    rows = list(csv.reader(io.StringIO(t)))
    print('  header:', rows[0] if rows else None)
    print('  rows:', len(rows) - 1)
    return rows
U = 'https://aws.state.ak.us/ApocReports/CampaignDisclosure/CDIncome.aspx'
r, b = get(U); h = b.decode('utf-8', 'replace')
f = fields(h)
print('event validation present:', '__EVENTVALIDATION' in f, 'fields', len(f))
p = 'M$C$sCDTransactions$csfFilter$'
for yr in ('2026', '2025'):
    g = dict(f); g[p + 'ddlReportYear'] = yr; g[p + 'btnExport'] = 'Export'
    r, b = get(U, g)
    rows = show(r, b, 'income export report year ' + yr)
    if rows and len(rows) > 1:
        hd = rows[0]
        for col in hd:
            if re.search(r'(?i)filer type|office|type|report year|election|status|result', col):
                i = hd.index(col)
                print('  ', col, Counter(x[i] for x in rows[1:] if len(x) > i).most_common(15))
        i = hd.index('Date') if 'Date' in hd else None
        if i is not None:
            ds = sorted(x[i] for x in rows[1:] if len(x) > i)
            print('   dates', ds[:2], ds[-2:])
C = 'https://aws.state.ak.us/ApocReports/Campaign/AllCandidates.aspx?type=state'
r, b = get(C); f = fields(b.decode('utf-8', 'replace'))
for yr in ('2026', '2024'):
    g = dict(f); g['M$C$ddlYear'] = yr; g['M$C$btnExport'] = 'Export'
    r, b = get(C, g)
    rows = show(r, b, 'candidates ' + yr)
    if rows:
        pass
        hd = rows[0]
        for col in hd:
            if re.search(r'(?i)office|status|party|type', col):
                i = hd.index(col); print('  ', col, Counter(x[i] for x in rows[1:] if len(x) > i).most_common(12))
