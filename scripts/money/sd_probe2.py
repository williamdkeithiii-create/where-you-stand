#!/usr/bin/env python3
"""Probe SD CFR committee search by type: forms, links, words. No donor names printed."""
import html, http.cookiejar, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, 'scripts/money')
from probe import P
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://sdcfr.sdsos.gov'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u, data=None):
    time.sleep(3)
    r = op.open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data is not None else None,
                headers={'User-Agent': UA, 'Referer': u}), timeout=120)
    return r.read().decode('utf-8', 'replace')
def fields(h):
    f = {}
    for m in re.finditer(r'<input([^>]*)>', h, re.I):
        a = dict((k.lower(), html.unescape(v)) for k, v in re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1)))
        t = a.get('type', 'text').lower()
        if not a.get('name') or t in ('submit', 'image', 'button', 'reset', 'password'): continue
        if t in ('checkbox', 'radio') and 'checked' not in m.group(1).lower(): continue
        f[a['name']] = a.get('value', '')
    for m in re.finditer(r'<select([^>]*)>(.*?)</select>', h, re.S | re.I):
        nm = re.search(r'name="([^"]*)"', m.group(1))
        if not nm: continue
        opts = re.findall(r'<option([^>]*)value="([^"]*)"', m.group(2))
        sel = [v for a, v in opts if 'selected' in a.lower()]
        f[html.unescape(nm.group(1))] = sel[0] if sel else (opts[0][1] if opts else '')
    return f
def show(h, label):
    print('=====', label, len(h))
    p = P(); p.feed(h)
    skip = ('/elections', '/business', '/services', '/general', '/contact', '/account', '/Payment', 'SCRIPT', 'txtUserN', 'txtPassword', 'rm1', 'cdn-cgi', 'ClientState')
    for l in p.out:
        if not any(s in l for s in skip): print(l)
    t = ' '.join(re.sub(r'<[^>]+>', ' ', h).split())
    for w in ('Download', 'Export', 'CSV', 'Excel', 'records', 'Contribution', 'Itemized'):
        print(f'  word {w!r}:', t.count(w))
U = B + '/Search/Search.aspx'
h = get(U)
f = fields(h); f['ctl00$MainContent$rblCommittee'] = 'Other'; f['__EVENTTARGET'] = 'ctl00$MainContent$rblCommittee$1'; f['__EVENTARGUMENT'] = ''
h = get(U, f)
show(h, 'search by type form')
