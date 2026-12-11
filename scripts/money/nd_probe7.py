#!/usr/bin/env python3
"""Probe ND CFRS candidate-committee list: keys and counts of office/district/party fields only. No names, no URLs."""
import json, re, time, urllib.error, urllib.request
from collections import Counter
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://cfrs.sos.nd.gov'
API = B + '/api/Public-Service'
def call(path, body=None, method=None):
    for i in range(4):
        time.sleep(3 + 15 * i)
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': B + '/public/home'}
            data = json.dumps(body).encode() if body is not None else None
            if data is not None: h['Content-Type'] = 'application/json'
            r = urllib.request.urlopen(urllib.request.Request(API + path, data=data, headers=h, method=method or ('POST' if data is not None else 'GET')), timeout=300)
            return json.loads(r.read().decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            print('  HTTP', e.code, path, 'try', i + 1, e.read()[:200], flush=True)
    return None
def show(tag, j):
    if j is None:
        print(tag, 'no answer'); return
    print(tag, 'top keys', list(j)[:10] if isinstance(j, dict) else type(j))
    rd = j.get('responseData') if isinstance(j, dict) else j
    recs = rd.get('data') if isinstance(rd, dict) and 'data' in rd else rd
    if isinstance(rd, dict):
        print('  responseData keys', list(rd)[:12], {k: v for k, v in rd.items() if isinstance(v, (int, float))})
    if isinstance(recs, list) and recs:
        print('  n', len(recs), 'record keys', list(recs[0]) if isinstance(recs[0], dict) else type(recs[0]))
        if isinstance(recs[0], dict):
            for k in recs[0]:
                if re.search(r'(?i)office|district|party|year|status|type|election|level', k) and not re.search(r'(?i)name$|address', k):
                    print('   ', k, Counter(str(r.get(k)) for r in recs).most_common(12))
    elif isinstance(recs, list):
        print('  empty list')
for tag, path, body in [
    ('office list', '/Common/getOfficeList', None),
    ('public offices', '/Committee/getAllPublicOfficeDataList', {'pageNumber': 1, 'pageSize': 20}),
    ('cand A', '/Committee/getPublicCandidatesCommitteeDataList', {'pageNumber': 1, 'pageSize': 500}),
    ('cand B', '/Committee/getPublicCandidatesCommitteeDataList', {'pageNumber': 1, 'pageSize': 500, 'searchText': ''}),
]:
    show(tag, call(path, body))
