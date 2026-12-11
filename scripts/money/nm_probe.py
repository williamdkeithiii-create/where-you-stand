#!/usr/bin/env python3
"""Probe New Mexico CFIS public candidate search (office/district per candidate). Prints candidate/office fields only."""
import re, json, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://login.cfis.sos.state.nm.us/'
def get(u, data=None):
    h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*'}
    if data is not None:
        h['Content-Type'] = 'application/json;charset=UTF-8'
        data = json.dumps(data).encode()
    r = urllib.request.urlopen(urllib.request.Request(u, data=data, headers=h), timeout=300)
    return r.read().decode('utf-8', 'replace')
js = get(BASE + 'build/gcrControllers.js?version=20261201.1')
for kw in ('exploreCandidate(', 'publicSpace.exploreCandidate', '.exploreCandidate('):
    for mm in list(re.finditer(re.escape(kw), js))[:3]:
        print('[%s] ...%s...' % (kw, js[max(0, mm.start()-3500):mm.end()+600]))
        print()
for path, body in [('api/Organization/SearchCandidates', {'ElectionYear': '2026', 'pageNumber': 1, 'pageSize': 5, 'sortDir': 'asc', 'sortedBy': ''})]:
    try:
        t = get(BASE + path, body)
        print('CALL', path, len(t)); print(t[:3000])
    except Exception as e:
        print('CALL fail', path, e)
for path in ('api/Search/GetOfficeAll?jurisdictionId=', 'api/Organization/GetPublicOfficeSought?isCandidate=true'):
    try:
        t = get(BASE + path); print('CALL', path, len(t)); print(t[:3000])
    except Exception as e:
        print('CALL fail', path, e)
