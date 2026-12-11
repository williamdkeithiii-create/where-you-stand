#!/usr/bin/env python3
"""Probe 4: one Delaware CFRS receipts search (State Office, since 2025-01-01) and its export link. Prints the
header, row count and code-like column values only. Exits 1 so nothing is committed."""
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
req(B + '/Public/ViewReceiptsMain')
_, _, b0 = req(B + '/Public/ViewReceipts')
h0 = b0.decode('utf-8','replace')
for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', h0): print('HIDDEN', re.sub(r'value="[^"]{80,}"', 'value="<long>"', m.group(0))[:200])
print('COOKIES', [c.name for c in op.handlers[-1].cookiejar] if hasattr(op.handlers[-1],'cookiejar') else '')
form = {'hdnTP': '', 'txtContributorName': '', 'txtFirstName': '', 'txtStreet': '', 'txtTown': '', 'MemberId': '',
        'txtZipCode': '', 'txtZipExt': '', 'dtStartDate': '01/01/2025', 'dtEndDate': '12/11/2026',
        'txtAmountRangeFrom': '', 'txtAmountRangeTo': '', 'txtReceivingRegistrant': '', 'hdnFixedAssets': '',
        'btnSearch': 'Search', 'hdnddlOffice': 'SO', 'hdnddlCounty': '', 'hdnddlOfficeSought': '', 'hdnddljurisdiction': '',
        'FilingYear': '', 'FilingPeriodName': '', 'ContributorType': '', 'ContributionType': '', 'ddlOffice': 'SO',
        'ddlCounty': '', 'ddlOfficeSought': '', 'ddljurisdiction': ''}
fs = h0[h0.find('<form'):h0.find('</form>')]
names = []
for m in re.finditer(r'<(input|select|textarea)\b([^>]*)>', fs, re.I):
    n = re.search(r"name\s*=\s*['\"]([^'\"]+)", m.group(2))
    t = re.search(r"type\s*=\s*['\"]([^'\"]+)", m.group(2))
    if n: names.append((n.group(1), (t.group(1) if t else m.group(1)).lower()))
print('FORM NAMES', names)
full = []
for n, t in names:
    if t in ('checkbox', 'button', 'image'): continue
    if t == 'submit' and n != 'btnSearch': continue
    full.append((n, form.get(n, '')))
for n in form:
    if n not in dict(full): full.append((n, form[n]))
url, ct, b = req(B + '/Public/ViewReceipts?theme=vista', full)
h = b.decode('utf-8', 'replace')
print('RESULT', url, ct, len(h), repr(h[:200]))
for m in re.finditer(r'<a[^>]*id="export"[^>]*>', h): print('EXPORT', m.group(0))
for m in re.finditer(r'(\d[\d,]*)\s*(items|records|Records|Items)', h): print('COUNT', m.group(0)); break
for m in re.finditer(r'href="([^"]*(Export|export|Csv|CSV|Excel)[^"]*)"', h): print('HREF', html.unescape(m.group(1)))
i = h.find('t-grid'); print('GRIDHEAD', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '|', h[i:i + 3000]))[:1200] if i > 0 else 'no grid')
m = re.search(r'<a[^>]*id="export"[^>]*href="([^"]+)"', h) or re.search(r'href="([^"]*Export[^"]*)"', h)
if m:
    eu = urllib.parse.urljoin(url, html.unescape(m.group(1)))
    eu2 = re.sub(r'page=[^&]*', 'page=1', eu)
    u2, ct2, f = req(eu2)
    print('EXPORTED', u2.split('?')[0], ct2, len(f))
    t = f.decode('utf-8-sig', 'replace')
    rd = csv.reader(io.StringIO(t)); hdr = next(rd); rows = list(rd)
    print('HEADER', hdr); print('rows', len(rows))
    for i, hh in enumerate(hdr):
        c = Counter(r[i] for r in rows if i < len(r))
        safe = re.search(r'type|office|district|period|year|date|amount|status|county|jurisdiction', hh, re.I) and not re.search(r'name|addr|employ|occup', hh, re.I)
        print(f'  {hh}: distinct={len(c)}', (c.most_common(25) if safe and len(c) < 300 else '(values not shown)'))
sys.exit(1)
