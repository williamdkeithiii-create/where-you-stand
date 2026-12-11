#!/usr/bin/env python3
"""Kentucky state campaign money, 2026 cycle (contributions received on or after 2025-01-01).

Source: Kentucky Registry of Election Finance (KREF) public search, https://secure.kentucky.gov/kref/publicsearch/
For each election (2026 primary and general; 2027 statewide primary; 2028 if listed) and each state office on that
ballot, the script downloads the search site's own CSV export ("ExportContributors") of contributions to candidates,
then totals them per candidate. Loans, loan repayments, interest, carry-forward balances and debt assumptions are
left out. Contributor person names are never written: top_groups lists only organization names (From Organization
Name), filtered by the privacy check.
Run: python3 -I scripts/money/ky.py <repo root>
"""
import collections
import csv
import datetime
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_ky import likely_person  # noqa: E402

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
K = 'https://secure.kentucky.gov/kref/publicsearch/'
SRC = K + 'ToCandidateSearch'
CYCLE = datetime.date(2025, 1, 1)
ELECTIONS = ['5/19/2026', '11/3/2026', '5/18/2027', '11/2/2027', '5/16/2028', '11/7/2028']
OFFICES = {
    'STATE REPRESENTATIVE': 'State House', 'STATE SENATOR (EVEN)': 'State Senate', 'STATE SENATOR (ODD)': 'State Senate',
    'STATE SENATOR': 'State Senate', 'GOVERNOR': 'Governor', 'ATTORNEY GENERAL': 'Attorney General',
    'SECRETARY OF STATE': 'Secretary of State', 'STATE TREASURER': 'Treasurer',
    'AUDITOR OF PUBLIC ACCOUNTS': 'Auditor', 'COMMISSIONER OF AGRICULTURE': 'Commissioner of Agriculture',
}
TYPE_MAP = {
    'INDIVIDUAL': 'individuals',
    'KYPAC': 'pacs_orgs', 'FEDERALPAC': 'pacs_orgs', 'OUT_OF_STATE_PACS': 'pacs_orgs', 'CONTRIBUTINGORGANIZATION': 'pacs_orgs',
    'AFFILIATE': 'pacs_orgs', 'AUTHORIZED_ENTITY': 'pacs_orgs', 'OTHER_CANDIDATES': 'pacs_orgs', 'OTHER_CAMP_COMM': 'pacs_orgs',
    'DUES': 'pacs_orgs',
    'EXECUTIVECOMM': 'party', 'EXEC_COMM_CASH': 'party', 'EXEC_COMM_UNITEM': 'party', 'CAUCUS_CAMP_COMM': 'party',
    'CAUCUS_CAMP_CASH': 'party', 'CAUCUS_CAMP_UNITEM': 'party', 'NATIONAL_EXECUTIVE_COMMITTEE': 'party',
    'CANDIDATE': 'self', 'GOVERNOR': 'self', 'LT_GOVERNOR': 'self',
    'UNITEMIZED': 'other', 'ANONYMOUS': 'other', 'CASH': 'other', 'OTHER': 'other', 'COLLECTIONS': 'other',
}
SKIP_TYPES = {'BALANCE_CARRYFORWARD', 'INTEREST', 'CANDIDATE_DEBT_ASSUMPTION', 'ECF_TRANSFER', 'GENERAL_FUNDS',
              'INCOME_TAX_CHECKOFF'}
SKIP_MODES = {'LOAN', 'LOAN_REPAYMENT'}
MAX_REQ = 120
nreq = 0


def get(u, raw=False):
    global nreq
    nreq += 1
    if nreq > MAX_REQ:
        raise SystemExit('request cap reached; nothing written')
    time.sleep(2)
    for i in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=900)
            b = r.read()
            return b if raw else b.decode('utf-8', 'replace')
        except (urllib.error.URLError, TimeoutError) as e:
            print('retry', i, getattr(e, 'code', e))
            time.sleep(20 * (i + 1))
    raise SystemExit('download failed: ' + u)


def jget(u):
    try:
        return json.loads(get(u))
    except ValueError:
        return []


def pdate(s):
    try:
        m, d, y = s.strip().split(' ')[0].split('/')
        return datetime.date(int(y), int(m), int(d))
    except (ValueError, AttributeError):
        return None


def money(s):
    try:
        return float(re.sub(r'[^0-9.\-]', '', s or '') or 0)
    except ValueError:
        return 0.0


def nkey(s):
    return re.sub(r'[^A-Z]', '', (s or '').upper())


def main(root):
    jobs = []
    for d in ELECTIONS:
        for t in jget(K + 'BallotSearch/GetElectionTypeByDate?' + urllib.parse.urlencode({'electionDate': d})):
            if t not in ('PRIMARY', 'GENERAL'):
                continue
            for o in jget(K + 'GetOfficeByDate_Type?' + urllib.parse.urlencode({'electionDate': d, 'electionType': t})):
                if o in OFFICES:
                    jobs.append((d, t, o))
    print('exports:', jobs)
    if not jobs:
        raise SystemExit('no state offices found; nothing written')
    filers = {}
    shape = collections.Counter()
    amt_shape = collections.Counter()
    through = None
    for d, t, o in jobs:
        q = {'ElectionDate': d, 'ElectionType': t, 'OfficeSought': o, 'MinimalDate': '01/01/2025',
             'ContributionSearchType': 'Candidate'}
        url = K + 'ExportContributors?' + urllib.parse.urlencode(q)
        b = get(url, raw=True)
        rows = list(csv.DictReader(io.StringIO(b.decode('utf-8-sig', 'replace'))))
        print(d, t, o, 'rows', len(rows))
        if rows and 'Recipient Last Name' not in rows[0]:
            raise SystemExit('unexpected export columns; nothing written')
        for r in rows:
            dt = pdate(r.get('Receipt Date', ''))
            if not dt or dt < CYCLE:
                continue
            ctype = (r.get('Contribution Type') or '').strip()
            mode = (r.get('Contribution Mode') or '').strip()
            amt = money(r.get('Amount'))
            shape[(ctype, mode)] += 1
            amt_shape[(ctype, mode)] += amt
            if ctype in SKIP_TYPES or mode in SKIP_MODES or amt <= 0:
                continue
            last = ' '.join((r.get('Recipient Last Name') or '').split())
            first = ' '.join((r.get('Recipient First Name') or '').split())
            if not last:
                continue
            loc = (r.get('Location') or '').strip()
            office = OFFICES[o]
            dm = re.search(r'\d+', loc)
            dist = str(int(dm.group())) if office in ('State House', 'State Senate') and dm else None
            key = (nkey(last), nkey(first), office, dist)
            org = ' '.join((r.get('From Organization Name') or '').split())
            clast, cfirst = nkey(r.get('Contributor Last Name')), nkey(r.get('Contributor First Name'))
            bucket = TYPE_MAP.get(ctype, 'other')
            if bucket == 'individuals' and clast and clast == key[0] and cfirst and cfirst[:3] == key[1][:3]:
                bucket = 'self'
            if mode == 'TRANSFER' and (not org and clast == key[0]):
                continue  # transfer from the candidate's own account/committee
            f = filers.setdefault(key, {'cand': (first + ' ' + last).strip().title(), 'office': office,
                                        'district': dist, 'n': 0, 'total': 0.0,
                                        'by_type': dict.fromkeys(('individuals', 'pacs_orgs', 'party', 'self', 'other'), 0.0),
                                        'groups': collections.Counter(), 'src': url})
            f['n'] += 1
            f['total'] += amt
            f['by_type'][bucket] += amt
            if bucket in ('pacs_orgs', 'party', 'other') and org and not likely_person(org):
                f['groups'][org] += amt
            if through is None or dt > through:
                through = dt
    print('type/mode shape (rows, amount):')
    for k, v in shape.most_common():
        print('  ', k, v, round(amt_shape[k], 2))
    out = []
    for f in filers.values():
        if f['total'] <= 0:
            continue
        out.append({
            'cand': f['cand'], 'office': f['office'], 'district': f['district'], 'committee': None,
            'committee_id': None, 'party': None, 'total': round(f['total'], 2), 'n_contrib': f['n'],
            'by_type': {k: round(v, 2) for k, v in f['by_type'].items()},
            'top_groups': [{'n': n, 'amt': round(a, 2)} for n, a in f['groups'].most_common(5)],
            'src': f['src'],
        })
    out.sort(key=lambda x: (x['office'], int(x['district'] or 0), -x['total']))
    doc = {
        'st': 'KY', 'source': 'Kentucky Registry of Election Finance (KREF) public search, contributions to candidates (CSV export)',
        'src': SRC, 'through': through.isoformat() if through else None, 'cycle_from': CYCLE.isoformat(),
        'notes': ('Contributions to candidates for State Representative, State Senator and the statewide offices on the '
                  '2026-2028 ballots, as reported to KREF, received on or after 2025-01-01. Primary and general '
                  'election accounts are added together. Loans, loan repayments, interest, carried-forward balances '
                  'and debt assumptions are excluded. Unitemized, anonymous and cash receipts count as other. Party '
                  'and caucus committees count as party. Party affiliation is not in the export.'),
        'filers': out,
    }
    p = os.path.join(root, 'data', 'state_money', 'KY.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    print(json.dumps({'filers': len(out), 'through': doc['through'], 'requests': nreq,
                      'by_office': collections.Counter(x['office'] for x in out),
                      'total_raised': round(sum(x['total'] for x in out), 2)}))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
