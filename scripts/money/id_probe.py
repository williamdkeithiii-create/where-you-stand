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

for ep in ('GetPublicFilingReports', 'GetCandidateDetails', 'GetCandidateCommitteDetails', 'GetAllCandidateDetails', 'GetOfficeSoughtLookup', 'GetPublicFilerProfileFiling', 'GetFilerDetailsById', 'GetCombinedFinancialTotalsDetails'):
    for m in list(re.finditer(ep, allsrc))[:2]:
        print('[ep]', ep, '::', allsrc[max(0, m.start()-250):m.start()+250].replace('\n', ' ')); print()
for kw in ('candidateProfile', 'CandidateProfile', 'searchCandidate'):
    for m in list(re.finditer(kw, allsrc))[:6]:
        print('[kw]', kw, '::', allsrc[max(0, m.start()-200):m.start()+300].replace('\n', ' ')); print()
