#!/usr/bin/env python3
"""Probe 4: one contribution export (Governor, 2025, since 2025-01-01) through the page's own Download Data call.
Prints the header, row count and code-like column values only. Exits 1 so nothing is committed."""
import csv, io, json, re, sys, time, urllib.parse, urllib.request, http.cookiejar
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://www.njelecefilesearch.com'
CODES = 'F,B,D,Q,O,T,U,J,A,K,R,S,L,Y,Z,E,C,P,V,G,M,N,X,W,H,I'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(u, data=None):
    time.sleep(3)
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA, 'X-Requested-With': 'XMLHttpRequest'}), timeout=300)
    return r.read(), r.headers.get('Content-Type')
req(B + '/SearchContributionToEntity')
for codes in (CODES, 'A'):
    arr = {"ENTITY_S": "", "NONPACOnly": "true", "FirstName": "", "LastName": "", "NonIndName": "", "OfficeCodes": "0",
           "PartyCodes": "", "LocationCodes": "", "ElectionTypeCodes": "", "ElectionYears": "2025", "ContributorFirstName": "",
           "ContributorLastName": "", "ContributorMI": "", "ContributorSuffix": "", "ContributorNonIndName": "",
           "ContributorTypeCodes": codes, "EMP_NAME": "", "OccupationCodes": "", "DateFrom": "01/01/2025", "DateTo": "",
           "AmountFrom": "", "AmountTo": ""}
    b, ct = req(B + '/api/VWContributionDetail/DownlodDataCSV', arr)
    print('download call ->', ct, b[:300])
    try:
        u = json.loads(b)
    except Exception:
        u = b.decode().strip().strip('"')
    if isinstance(u, dict):
        print('keys', list(u)); continue
    if u.startswith('/'):
        u = B + u
    f, ct = req(u)
    print('file', ct, len(f), 'host', urllib.parse.urlparse(u).netloc)
    t = f.decode('utf-8-sig', 'replace')
    rd = csv.reader(io.StringIO(t))
    hdr = next(rd); print('HEADER', hdr)
    rows = list(rd); print('rows', len(rows))
    for i, h in enumerate(hdr):
        c = Counter(r[i] for r in rows if i < len(r))
        if re.search(r'type|office|party|year|elect|location|district|entity|recip|date', h, re.I) and not re.search(r'contributor$|name|addr|employ|occup', h, re.I):
            print(f'  {h}: distinct={len(c)}', c.most_common(15) if len(c) < 200 else '')
        else:
            print(f'  {h}: distinct={len(c)} (values not shown)')
sys.exit(1)
