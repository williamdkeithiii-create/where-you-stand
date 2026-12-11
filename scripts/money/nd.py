#!/usr/bin/env python3
"""North Dakota state campaign money, from the Secretary of State's Campaign Finance Reporting System (CFRS).

CFRS (https://cfrs.sos.nd.gov/public/home, linked from
https://www.sos.nd.gov/elections/campaign-finance-statement-interests/search-reports) has a public "Data Download"
page that offers each year's contributions as a CSV with no login. This script asks the public site for the 2025 and
2026 contribution files and the public candidate-committee list (office, district, party), keeps contributions dated
on or after 2025-01-01 to candidates for state legislative and statewide executive offices, and sums them per
committee. Reports for 2024 and earlier are in the older archive and are not read here.

Writes data/state_money/ND.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/nd.py <repo root>
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_check import looks_personal  # noqa: E402

B = 'https://cfrs.sos.nd.gov'
API = B + '/api/Public-Service'
PAGE = 'https://www.sos.nd.gov/elections/campaign-finance-statement-interests/search-reports'
CYCLE_FROM = dt.date(2025, 1, 1)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
OFFICES = {'Governor and Lt. Governor': 'Governor', 'State Senator': 'State Senate', 'State Representative': 'State House',
           'Attorney General': 'Attorney General', 'Secretary of State': 'Secretary of State', 'State Auditor': 'State Auditor',
           'State Treasurer': 'State Treasurer', 'Agriculture Commissioner': 'Agriculture Commissioner',
           'Insurance Commissioner': 'Insurance Commissioner', 'Public Service Commissioner': 'Public Service Commissioner',
           'Tax Commissioner': 'Tax Commissioner', 'Superintendent of Public Instruction': 'Superintendent of Public Instruction'}
ORDER = ['Governor', 'Attorney General', 'Secretary of State', 'State Auditor', 'State Treasurer', 'Agriculture Commissioner',
         'Insurance Commissioner', 'Public Service Commissioner', 'Tax Commissioner', 'Superintendent of Public Instruction',
         'State Senate', 'State House']
PARTY = {'North Dakota Republican Party': 'Republican', 'North Dakota Democratic-NPL Party': 'Democratic-NPL',
         'Independent': 'Independent'}
KIND = {'Individual': 'individuals', 'Committee/PAC': 'pacs_orgs', 'Federal PAC': 'pacs_orgs',
        'Business or Organization': 'pacs_orgs', 'Party Committee': 'party', 'Self': 'self'}
CONTRIB_CATS = {'Monetary', 'In-Kind', 'Total - $200 or less', 'Total - $100 or less'}
SKIP = re.compile(r'(?i)loan|refund|return|reimburse|transfer|interest|rebate|forgiv')
ORGWORD = re.compile(r'(?i)\b(PAC|committee|inc|llc|union|association|assn|party|corp|co\.|company|fund|council|federation|'
                     r'coalition|club|society|league|caucus|alliance|chamber|cooperative|coop|trust|bank|group|partners)\b')
SUFFIX = {'JR', 'SR', 'II', 'III', 'IV', 'MD', 'DR', 'MR', 'MRS', 'MS', 'HON'}
_n = 0


def call(path, body=None, raw_url=None):
    global _n
    url = raw_url or API + path
    for i in range(5):
        time.sleep(3 + 20 * i)
        _n += 1
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': B + '/public/home'}
            data = json.dumps(body).encode() if body is not None else None
            if data is not None:
                h['Content-Type'] = 'application/json'
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=600) as r:
                b = r.read()
            return b if raw_url else json.loads(b.decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            print(f'  HTTP {e.code} on {path or "file download"}, try {i + 1}', flush=True)
            if e.code == 403 and i >= 2:
                break
        except Exception as e:  # noqa: BLE001
            print(f'  {type(e).__name__} on {path or "file download"}, try {i + 1}', flush=True)
    raise SystemExit(f'could not fetch {path or "file download"} after {_n} requests')


def toks(n):
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        a, b = n.split(',', 1)
        n = b + ' ' + a
    return [x for x in re.sub(r'[^A-Z ]', ' ', n.upper().replace("'", '')).split() if x not in SUFFIX and len(x) > 1]


HONOR = re.compile(r'(?i)(?<![\w.])(?:mr|mrs|ms|miss|dr|hon|rep|sen)\.?(?![\w])')


def cand_name(n):
    n = ' '.join(HONOR.sub(' ', n or '').split())
    if ',' in n:
        a, b = n.split(',', 1)
        n = (b.strip() + ' ' + a.strip()).strip()
    return n


def norm(s):
    return ' '.join(re.sub(r'[^a-z0-9 ]', ' ', (s or '').lower()).split())


def ddate(s):
    s = (s or '').strip().split(' ')[0].split('T')[0]
    for f in ('%Y-%m-%d', '%m/%d/%Y', '%m/%d/%y'):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def money(s):
    s = (s or '').replace('$', '').replace(',', '').strip()
    neg = s.startswith('(') and s.endswith(')')
    try:
        v = float(s.strip('()'))
    except ValueError:
        return 0.0
    return -v if neg else v


def load_roster(root):
    out = []
    try:
        s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
        m = re.search(r"const LEGN=JSON\.parse\('(.*?)'\);", s)
        raw = re.sub(r"\\(.)", lambda x: x.group(1) if x.group(1) in "\\'\"" else '\\' + x.group(1), m.group(1))
        d = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        print('site roster not readable:', type(e).__name__)
        return out
    for k, v in d.items():
        if k[1:3] != '38' or not v or v == 'Vacant':
            continue
        for nm in v.split(';'):
            out.append(('State Senate' if k[0] == 'U' else 'State House', str(int(re.sub(r'\D', '', k[3:]) or 0)), toks(nm)))
    print('sitting legislators from site roster:', len(out))
    return out


def roster_seat(roster, cand):
    t = toks(cand)
    if not t:
        return None
    hits = {(off, dist) for off, dist, rt in roster if rt and rt[-1] in t and (set(rt[:-1]) & set(t[:-1]) or rt[0][:1] == t[0][:1])}
    return next(iter(hits)) if len(hits) == 1 else None


def committees():
    out, page = [], 1
    while True:
        j = call('/Committee/getPublicCandidatesCommitteeDataList', {'pageNumber': page, 'pageSize': 500})
        rd = j['responseData']
        out += rd['data']
        if not rd['data'] or len(out) >= rd['totalRecords'] or page > 10:
            break
        page += 1
    print('committee list rows:', len(out), Counter(r.get('orgType') for r in out))
    return out


def files():
    lst = call('/AccessReport/getDataDownloadDataList', {'pageNumber': 1, 'pageSize': 100})['responseData']['data']
    got = []
    for x in lst:
        if x.get('dataType') == 'Contributions' and str(x.get('year')) >= '2025':
            fu = call(f"/AccessReport/getDataDownloadfile/{x['id']}", {})['responseData']['fileUrl']
            b = call(None, raw_url=fu)
            got.append((str(x['year']), b))
            print(f"contributions {x['year']}: {len(b)} bytes", flush=True)
    if not got:
        raise SystemExit('no contribution files listed for 2025 or later')
    return got


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    roster = load_roster(root)
    orgs = committees()
    # names of every committee by candidate, to spot transfers between a candidate's own committees
    own = defaultdict(set)
    for r in orgs:
        if r.get('candidateName'):
            own[norm(cand_name(r['candidateName']))].add(norm(r.get('orgName')))
    info, kinds, nooffice = {}, {}, Counter()
    for r in orgs:
        for k in (r.get('orgID'), r.get('entityId')):
            if k not in (None, ''):
                kinds.setdefault(str(k), (r.get('orgType'), r.get('office') or 'no office'))
        if r.get('orgType') != 'Candidate/Candidate Committee':
            continue
        off = OFFICES.get(r.get('office') or '')
        dist = None
        if off in ('State Senate', 'State House'):
            m = re.search(r'(\d+)', r.get('district') or '')
            dist = m.group(1) if m else None
        if not off and not r.get('office'):
            seat = roster_seat(roster, cand_name(r.get('candidateName')))
            if seat:
                off, dist = seat
        if not off:
            nooffice[r.get('office') or 'no office, not a sitting legislator'] += 1
            continue
        rec = {'cand': cand_name(r.get('candidateName')) or None, 'office': off, 'district': dist,
               'committee': (r.get('orgName') or '').strip() or None, 'party': PARTY.get(r.get('party') or '', r.get('party') or None)}
        for k in (r.get('orgID'), r.get('entityId')):
            if k not in (None, ''):
                info.setdefault(str(k), rec)
    print('candidate committees for covered offices:', len({id(v) for v in info.values()}))

    tmp = tempfile.mkdtemp(prefix='nd_money_')
    agg, cats, ttypes, ptypes, unmatched = {}, Counter(), Counter(), Counter(), Counter()
    through = None
    today = dt.date.today()
    for year, b in files():
        open(os.path.join(tmp, f'contributions_{year}.csv'), 'wb').write(b)
        for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig', 'replace'))):
            cat, tt = (r.get('TransactionCategory') or '').strip(), (r.get('TransactionType') or '').strip()
            cats[cat] += 1
            ttypes[tt] += 1
            if cat not in CONTRIB_CATS or SKIP.search(tt) or SKIP.search(cat):
                continue
            d = ddate(r.get('TransactionDate'))
            if not d or d < CYCLE_FROM or d > today:
                continue
            rid = (r.get('RegistrantID') or '').strip()
            rec = info.get(rid)
            if rec is None:
                unmatched[rid] += 1
                continue
            amt = money(r.get('TransactionAmount'))
            ptype = (r.get('ContributorPayeeType') or '').strip()
            ptypes[ptype] += 1
            name = ' '.join((r.get('ContributorPayeeName') or '').split())
            cn = norm(rec['cand'])
            if ptype in ('Committee/PAC', 'Candidate') and norm(name) in own.get(cn, set()):
                continue  # transfer between the candidate's own committees
            kind = KIND.get(ptype)
            if ptype == 'Candidate':
                kind = 'self' if cn and norm(name) == cn else 'other'
            if kind is None:
                kind = 'other'
            a = agg.get(rid)
            if a is None:
                a = agg[rid] = {'rec': rec, 'total': 0.0, 'n': 0, 'by': Counter(), 'groups': Counter(), 'gname': {}}
            a['total'] += amt
            a['n'] += 1
            a['by'][kind] += amt
            if kind in ('pacs_orgs', 'party') or (kind == 'other' and ORGWORD.search(name)):
                if name and norm(name) != cn and norm(name) not in own.get(cn, set()):
                    g = norm(name)
                    a['groups'][g] += amt
                    a['gname'].setdefault(g, name)
            through = max(through or d, d)
    print('categories:', cats.most_common())
    print('transaction types:', ttypes.most_common(20))
    print('contributor types (kept rows):', ptypes.most_common())
    print('candidate committees left out (by office in the list):', nooffice.most_common())
    um = Counter()
    for k, v in unmatched.items():
        um[kinds.get(k, ('not in candidate/committee list', ''))] += v
    print('contribution rows not counted, by recipient type and office:', um.most_common())

    filers, dropped = [], 0
    for rid, a in agg.items():
        rec = a['rec']
        top = []
        for g, v in a['groups'].most_common():
            if looks_personal(a['gname'][g]):
                dropped += 1
                continue
            top.append({'n': a['gname'][g], 'amt': round(v, 2)})
            if len(top) == 5:
                break
        filers.append({'cand': rec['cand'], 'office': rec['office'], 'district': rec['district'], 'committee': rec['committee'],
                       'committee_id': rid, 'party': rec['party'], 'total': round(a['total'], 2), 'n_contrib': a['n'],
                       'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
                       'top_groups': top, 'src': None})
    filers.sort(key=lambda f: (ORDER.index(f['office']), int(f['district']) if (f['district'] or '').isdigit() else 0, -f['total']))
    out = {
        'st': 'ND', 'source': 'North Dakota Secretary of State, Campaign Finance Reporting System (CFRS)', 'src': PAGE,
        'through': through.isoformat() if through else None, 'cycle_from': CYCLE_FROM.isoformat(),
        'notes': ("Contributions reported in CFRS (2025 onward) from the public Data Download files, for candidate committees "
                  "for state legislative and statewide executive offices. Includes monetary, in-kind and the reported totals of "
                  "small contributions (\"$200 or less\" / \"$100 or less\"), which carry no contributor type and are counted as "
                  "other. Excludes reimbursements, loans, refunds and transfers between a candidate's own committees. Office, "
                  "district and party come from the CFRS public candidate-committee list; a committee without an office there "
                  "is matched by name to the current legislative roster. Governor and Lieutenant Governor file as one ticket. "
                  "Reports for 2024 and earlier are in the older archive and are not included."),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'ND.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': out['through'], 'requests': _n, 'group names held back': dropped,
                      'by_office': Counter(f['office'] for f in filers), 'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
