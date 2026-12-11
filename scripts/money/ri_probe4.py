#!/usr/bin/env python3
"""Probe: organization picker on the public Contributions search, then a search for one sitting statewide
official's committee (PAC-type receipts only). Prints page structure only, no donor names."""
import re, html, urllib.request, urllib.parse, http.cookiejar, time
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
URL = 'https://www.ricampaignfinance.com/RIPublic/Contributions.aspx'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def fetch(url, data=None):
    time.sleep(2)
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    r = op.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA}), timeout=120)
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
f = fields(t); f['lnkSearchOrg'] = 'New Organization Search'
u, t = fetch(URL, f)
show('after New Organization Search', t)
# Fill whatever org-name box appears with a sitting statewide official's last name.
f = fields(t)
box = [k for k in f if re.search(r'org|name|search', k, re.I) and 'txt' in k.lower() and k not in ('txtLastName', 'txtFirstName', 'txtEmployerName')]
print('ORG BOXES', box)
btn = re.findall(r'<input type="submit" name="([^"]+)" value="([^"]+)"', t)
print('BUTTONS', btn)
if box:
    f[box[0]] = 'McKee'
    sb = [n for n, v in btn if re.search(r'search|find|go', v, re.I) and n != 'btnSearch' and n != 'lnkSearchOrg']
    if sb: f[sb[0]] = dict(btn)[sb[0]]
    u, t = fetch(URL, f)
    show('after org name search', t)
    rows = re.findall(r'<a[^>]*href="javascript:__doPostBack\(&#39;([^&]+)&#39;,&#39;([^&]*)&#39;\)"[^>]*>([^<]*)</a>', t)
    print('ORG LINKS', [(a, b, html.unescape(c)) for a, b, c in rows][:10])
