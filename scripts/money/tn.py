#!/usr/bin/env python3
"""Tennessee state campaign money (probe stage 2): run one contribution search and one candidate search the way the
public pages do, and print only the results pages' structure (links, table headers, row counts). Exits non-zero.
"""
import http.cookiejar
import re
import sys
import time
import urllib.parse
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def req(u, data=None):
    time.sleep(3)
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA}), timeout=300)
    print('  ->', r.status, r.geturl(), r.headers.get('Content-Type'), r.headers.get('Content-Disposition'))
    return r.read().decode('utf-8', 'replace')


def shape(h):
    print('  bytes', len(h), 'title', re.findall(r'<title>(.*?)</title>', h, re.S)[:1])
    print('  headers:', [re.sub(r'<[^>]+>|\s+', ' ', x).strip() for x in re.findall(r'<th[^>]*>(.*?)</th>', h, re.S)][:30])
    print('  rows:', len(re.findall(r'<tr', h)))
    for m in sorted(set(re.findall(r'(?:href|action)\s*=\s*["\']([^"\']+)["\']', h))):
        if 'css' not in m and not m.startswith('https://www.tn.gov'):
            print('  link:', m[:200])
    for m in re.findall(r'(?i)[^<>]{0,80}(?:download|csv|export|records|results|of \d+)[^<>]{0,80}', h)[:20]:
        print('  text:', ' '.join(m.split())[:200])
    print('  forms:', re.findall(r'<form[^>]*>', h)[:4])
    print('  inputs:', [t[:160] for t in re.findall(r'<input[^>]*>', h)][:30])


B = 'https://apps.tn.gov/tncamp/public/'
js = req(B.replace('public/', 'js/cesearch.js'))
print('cesearch.js:', js[:3000])
req(B + 'cesearch.htm')
h = req(B + 'cesearch.htm', [
    ('searchType', 'contributions'), ('toType', 'candidate'), ('fromCandidate', 'true'), ('fromPAC', 'true'),
    ('fromIndividual', 'true'), ('fromOrganization', 'true'), ('electionYearSelection', '234'), ('yearSelection', '2026'),
    ('typeOf', 'all'), ('amountSelection', 'equal'), ('typeField', 'true'), ('amountField', 'true'),
    ('dateField', 'true'), ('electionYearField', 'true'), ('recipientNameField', 'true'),
    ('contributorNameField', 'true'), ('candidatePACNameField', 'true'), ('_continue', 'Search')])
print('== contribution search')
shape(h)
req(B + 'cpsearch.htm')
h = req(B + 'cpsearch.htm', [('searchType', 'candidate'), ('officeSelection', '2'), ('electionYearSelection', '234'),
                             ('nameField', 'true'), ('partyField', 'true'), ('officeField', 'true'),
                             ('districtField', 'true'), ('electionYearField', 'true'), ('committeeField', 'true'),
                             ('_continue', 'Search')])
print('== candidate search (Governor, 2026)')
shape(h)
print('  sample cells:', [re.sub(r'<[^>]+>|\s+', ' ', x).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', h, re.S)][:24])
sys.exit(3)
