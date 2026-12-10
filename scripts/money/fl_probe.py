#!/usr/bin/env python3
"""Probe the shape of the Florida Division of Elections exports (header + masked sample).
Prints no contributor names: only column headers, candidate names, codes and value lengths."""
import sys, time, urllib.parse, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://dos.elections.myflorida.com'

def post(path, data):
    body = urllib.parse.urlencode(data).encode()
    r = urllib.request.Request(BASE + path, data=body, headers={'User-Agent': UA,
        'Content-Type': 'application/x-www-form-urlencoded', 'Referer': BASE + '/campaign-finance/contributions/'})
    with urllib.request.urlopen(r, timeout=600) as f:
        print('status', f.status, f.headers.get('Content-Type'), f.headers.get('Content-Disposition'))
        return f.read().decode('latin-1')

def q(office, election, rowlimit, dfrom=''):
    return {'election': election, 'search_on': '1', 'CanFName': '', 'CanLName': '', 'CanNameSrch': '2',
            'office': office, 'cdistrict': '', 'cgroup': '', 'party': 'All', 'ComName': '', 'ComNameSrch': '2',
            'committee': 'All', 'cfname': '', 'clname': '', 'namesearch': '2', 'ccity': '', 'cstate': '',
            'czipcode': '', 'coccupation': '', 'cdollar_minimum': '', 'cdollar_maximum': '', 'rowlimit': rowlimit,
            'csort1': 'DAT', 'csort2': 'CAN', 'cdatefrom': dfrom, 'cdateto': '', 'queryformat': '2', 'Submit': 'Submit'}

t = post('/cgi-bin/contrib.exe', q('GOV', '20261103-GEN', '8'))
lines = t.splitlines()
print('lines', len(lines)); print('HEADER', lines[0].split('\t') if lines else None)
for ln in lines[1:9]:
    c = ln.split('\t')
    print('ROW', [c[0]] + [('<%d>' % len(x)) for x in c[1:]], 'date/amt/typ guess:', c[1:4])
time.sleep(3)
t = post('/cgi-bin/contrib.exe', q('STR', '20261103-GEN', ''))
lines = t.splitlines()
print('STR 2026 no rowlimit lines', len(lines), 'bytes', len(t))
if lines: print('last line cols', len(lines[-1].split('\t')), 'first col', lines[-1].split('\t')[0][:60])
from collections import Counter
cols = [l.split('\t') for l in lines[1:]]
print('typ counter', Counter(c[3] for c in cols if len(c) > 3).most_common(20))
print('ncols', Counter(len(c) for c in cols))
print('candidates sample', Counter(c[0] for c in cols).most_common(5))
time.sleep(3)
t = post('/candidates/extractCanList.asp', {'elecID': '20261103-GEN', 'office': 'CAB', 'status': 'All', 'cantype': 'STA', 'FormSubmit': 'Download Candidate List'})
lines = t.splitlines(); print('canlist lines', len(lines)); h = lines[0].split('\t'); print('CANHDR', h)
keep = [i for i, x in enumerate(h) if x.strip() in ('AcctNum', 'ElectionID', 'OfficeCode', 'OfficeDesc', 'Juris1num', 'Juris2num', 'StatusDesc', 'PartyCode', 'NameLast', 'NameFirst')]
for ln in lines[1:40]:
    c = ln.split('\t'); print('CAN', [c[i] for i in keep if i < len(c)])
