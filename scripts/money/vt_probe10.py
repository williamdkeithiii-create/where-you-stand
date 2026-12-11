#!/usr/bin/env python3
"""Probe: Vermont public JSON search calls (counts, field names, non-person fields). Prints no donor names."""
import json, urllib.request, urllib.error, time
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
API = 'https://api.campaignfinance.vermont.gov/api'
def post(path, body):
    time.sleep(1.5)
    req = urllib.request.Request(f'{API}/{path}', data=json.dumps(body).encode(),
                                 headers={'User-Agent': UA, 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        return {'ERR': e.code, 'body': e.read()[:300].decode('utf-8', 'replace')}
base = {'pageNumber': 1, 'pageSize': 5, 'sortBy': None, 'sortType': None}
for code in ['TCON', 'CON', None]:
    for fd in [None, '2025-01-01', '01/01/2025']:
        r = post('PublicTransactionDetails/GetContributionsDetails', dict(base, transactionTypeCode=code, fromDate=fd))
        if 'ERR' in r:
            print('CON', code, fd, r); continue
        d = r.get('data') or {}
        items = d.get('items') or []
        print('CON', code, fd, 'total', d.get('totalItems'), 'keys', list(items[0].keys()) if items else None)
        if items:
            safe = {k: v for k, v in items[0].items() if not any(x in k.lower() for x in ('name', 'address', 'city', 'zip', 'employer', 'occupation', 'street', 'source'))}
            print('   sample non-person fields', safe)
for ft in ['CAND', 'CA', 'Candidate', 'C', None]:
    r = post('PublicFilerDetails/GetCandidateDetails', dict(base, pageSize=3, filerTypeCode=ft))
    if 'ERR' in r:
        print('CAND', ft, r); continue
    d = r.get('data') or {}
    items = d.get('items') or []
    print('CAND', ft, 'total', d.get('totalItems'), 'keys', list(items[0].keys()) if items else None)
    for it in items[:3]:
        print('   ', {k: v for k, v in it.items() if not isinstance(v, (list, dict))})
r = post('PublicLookup/GetOfficeSoughtLookup', {})
print('OFFICES', json.dumps(r)[:3000])
