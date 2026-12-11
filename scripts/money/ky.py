#!/usr/bin/env python3
"""Kentucky state campaign money (probe stage 3): run one contributions-to-candidates search (page size 10) and print
the results page structure (headers, counts, links); list the contribution type options and offices for 2026.
No contributor names printed. Exits non-zero.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
K = 'https://secure.kentucky.gov/kref/publicsearch/'


def get(u):
    time.sleep(2)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=300)
        print('  ->', r.status, r.headers.get('Content-Type'), r.headers.get('Content-Disposition'))
        return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        print('HTTP', e.code)
        return ''


h = get(K + 'ToCandidateSearch')
sel = re.search(r'id="ContributionTypes"[^>]*>(.*?)</select>', h, re.S)
print('contribution types:', re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel.group(1)))
print('election types 11/3/2026:', get(K + 'BallotSearch/GetElectionTypeByDate?' + urllib.parse.urlencode({'electionDate': '11/3/2026'}))[:500])
for et in ('GENERAL', 'General', 'G'):
    print('offices', et, get(K + 'GetOfficeByDate_Type?' + urllib.parse.urlencode({'electionDate': '11/3/2026', 'electionType': et}))[:800])
q = {'ContributionSearchType': 'Candidate', 'MinimalDate': '2025-01-01', 'PageSize': '10', 'PageIndex': '0',
     'ElectionDate': '01/01/0001'}
h = get(K + 'ToCandidateSearch?' + urllib.parse.urlencode(q))
print('bytes', len(h))
print('headers:', [re.sub(r'<[^>]+>|\s+', ' ', x).strip() for x in re.findall(r'<th[^>]*>(.*?)</th>', h, re.S)][:30])
print('rows:', len(re.findall(r'<tr', h)))
for m in re.findall(r'(?i)[^<>]{0,100}(?:records|results|total|export|csv|download|excel|page \d+ of)[^<>]{0,100}', h)[:25]:
    print('text:', ' '.join(m.split())[:220])
for m in sorted(set(re.findall(r'(?:href|action|formaction)\s*=\s*["\']([^"\']+)["\']', h))):
    if 'assets' not in m and not m.endswith(('.css', '.js')):
        print('link:', m[:250])
sys.exit(3)
