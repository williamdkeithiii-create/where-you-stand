#!/usr/bin/env python3
"""Kentucky state campaign money (probe stage 4): election dates/types/offices and one ExportContributors file
for State Representative, 2026 general. Prints column headers, counts and recipient names (candidates) only.
No contributor names printed. Exits non-zero.
"""
import collections
import csv
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
K = 'https://secure.kentucky.gov/kref/publicsearch/'


def get(u, raw=False):
    time.sleep(2)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=600)
        print('  ->', r.status, r.headers.get('Content-Type'), r.headers.get('Content-Disposition'))
        b = r.read()
        return b if raw else b.decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        print('HTTP', e.code)
        return b'' if raw else ''


dates = get(K + 'GetAllElectionDates')
print('dates:', dates[:1500])
for d in ('5/19/2026', '11/3/2026', '5/18/2027', '11/2/2027', '11/7/2028'):
    ts = get(K + 'BallotSearch/GetElectionTypeByDate?' + urllib.parse.urlencode({'electionDate': d}))
    print('types', d, ts[:300])
    try:
        tl = json.loads(ts)
    except Exception:
        tl = []
    for t in tl[:3]:
        o = get(K + 'GetOfficeByDate_Type?' + urllib.parse.urlencode({'electionDate': d, 'electionType': t}))
        try:
            ol = json.loads(o)
        except Exception:
            ol = []
        print('offices', d, t, [x for x in ol if any(w in x for w in ('STATE', 'GOVERNOR', 'ATTORNEY', 'SECRETARY', 'TREASURER', 'AUDITOR', 'AGRICULTURE', 'COMMISSIONER OF'))])
q = {'ElectionDate': '11/3/2026', 'ElectionType': 'GENERAL', 'OfficeSought': 'STATE REPRESENTATIVE',
     'MinimalDate': '01/01/2025', 'ContributionSearchType': 'Candidate'}
b = get(K + 'ExportContributors?' + urllib.parse.urlencode(q), raw=True)
print('export bytes', len(b), 'start', b[:4])
t = b.decode('utf-8-sig', 'replace')
rows = list(csv.reader(io.StringIO(t)))
print('header:', rows[0] if rows else None, 'rows', len(rows) - 1)
if rows:
    hd = rows[0]
    recs = [dict(zip(hd, r)) for r in rows[1:]]
    for col in hd:
        lc = col.lower()
        if any(w in lc for w in ('type', 'mode', 'report', 'election', 'office', 'party', 'district', 'code')):
            print(col, collections.Counter(r.get(col, '') for r in recs).most_common(25))
    for col in hd:
        if any(w in col.lower() for w in ('to', 'recipient', 'candidate')) and 'contributor' not in col.lower():
            c = collections.Counter(r.get(col, '') for r in recs)
            print(col, 'distinct', len(c), c.most_common(8))
    dc = [c for c in hd if 'date' in c.lower()]
    for c in dc:
        v = sorted(r[c] for r in recs if r.get(c))
        print(c, v[:2], v[-2:])
sys.exit(3)
