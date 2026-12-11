#!/usr/bin/env python3
"""Probe Idaho Sunshine: API endpoint names and category columns (no names)."""
import csv, io, re, json, urllib.request
from collections import Counter
csv.field_size_limit(1 << 30)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
API = 'https://api-sunshine.voteidaho.gov/api/'
H = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Origin': 'https://sunshine.voteidaho.gov', 'Referer': BASE}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
idx = get(BASE)
scripts = re.findall(r'src="([^"]+\.js)"', idx)
print('index scripts', scripts)
main = ''.join(get(BASE + s) for s in scripts)
# lazy chunk file names
names = set(re.findall(r'(\d{2,5})\s*:\s*"([0-9a-f]{16,20})"', main))
print('chunk names', len(names))
allsrc = main
for cid, h in sorted(names)[:200]:
    try:
        allsrc += get(f'{BASE}{cid}.{h}.js')
    except Exception as e:
        pass
eps0 = Counter(re.findall(r'["`/]((?:Public\w*|Candidate\w*|Search\w*|Lookup\w*|Common\w*|Office\w*|Election\w*|Filer\w*|Registration\w*)/[A-Za-z]+)', allsrc))
for m in list(re.finditer(r'PublicSearch|publicSearch|searchCandidate|SearchCandidate', allsrc))[:5]:
    print('[ctx]', allsrc[max(0, m.start()-300):m.start()+400].replace('\n', ' ')); print()


for ep in ('.GetCandidateDetails', '.GetCandidateAndCommitteeDetails'):
    for m in list(re.finditer(re.escape(ep) + r'\b', allsrc))[:3]:
        print('[use]', ep, '::', allsrc[max(0, m.start()-900):m.start()+200].replace('\n', ' ')); print()
H2 = dict(H, **{'Content-Type': 'application/json'})
def post(path, body):
    try:
        r = urllib.request.urlopen(urllib.request.Request(API + path, data=json.dumps(body).encode(), headers=H2, method='POST'), timeout=300)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300]
for path in ('PublicFilerDetails/GetCandidateDetails', 'PublicFilerDetails/GetCandidateCommitteDetails'):
    st, b = post(path, {'pageNumber': 1, 'pageSize': 20, 'sortBy': None, 'sortType': None})
    print('TRY', path, st, len(b))
    try:
        d = json.loads(b); dd = d.get('data') if isinstance(d, dict) else None
        items = (dd or {}).get('items') if isinstance(dd, dict) else dd
        print(' keys', list(d.keys()), 'data type', type(dd).__name__, 'total', (dd or {}).get('totalItems') if isinstance(dd, dict) else None)
        if items:
            print(' item keys', list(items[0].keys()))
            for k in items[0]:
                if re.search(r'office|district|party|year|election|type|status', k, re.I):
                    print('  ', k, Counter(str(i.get(k)) for i in items).most_common(8))
    except Exception as e:
        print(' not json', b[:200])
