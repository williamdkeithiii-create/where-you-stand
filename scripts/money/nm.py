#!/usr/bin/env python3
"""New Mexico state campaign money, from the Secretary of State's Campaign Finance Information System (CFIS).

CFIS has a public "Data Download" page (https://login.cfis.sos.state.nm.us/, Data Download; no login) with one CSV of
"Contributions and Loans" per filing year. This script downloads the 2025 and 2026 files, keeps receipts to candidate
committees on or after 2025-01-01, and gets each candidate's office, district and party from the CFIS public candidate
search (same site). Only state legislative and statewide executive candidates are kept.

Writes data/state_money/NM.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/nm.py <repo root>
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict

BASE = 'https://login.cfis.sos.state.nm.us/'
PAGE = 'https://www.sos.nm.gov/online-services/public-information-data/campaign-finance-disclosure-data/'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
CYCLE_FROM = '2025-01-01'
YEARS = (2025, 2026)
PAUSE = 2.0
OFFICES = {  # CFIS office name -> our office label
    'Governor': 'Governor', 'Lieutenant Governor': 'Lieutenant Governor', 'Secretary of State': 'Secretary of State',
    'State Auditor': 'Auditor', 'State Treasurer': 'Treasurer', 'Attorney General': 'Attorney General',
    'Commissioner of Public Lands': 'Commissioner of Public Lands',
    'State Representative': 'State House', 'State Senator': 'State Senate',
}
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Auditor',
         'Commissioner of Public Lands', 'State Senate', 'State House']
PARTY = {'DEMOCRATIC': 'Democratic', 'REPUBLICAN': 'Republican', 'LIBERTARIAN': 'Libertarian', 'GREEN': 'Green',
         'DECLINE TO STATE': 'Independent', 'INDEPENDENT': 'Independent'}
SKIP_TYPES = {'Return Contribution', 'Loans Received', 'Contributions - Intra-Candidate Transfer'}
PARTY_RE = re.compile(r'\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN|CENTRAL COMMITTEE)\b', re.I)
SUFFIX = {'JR', 'SR', 'II', 'III', 'IV', 'V'}
csv.field_size_limit(1 << 30)
_nreq = 0

STRONG = set('''PAC PACS POLITICAL COMMITTEE COMMITTEES CMTE COMM UNION UNIONS LOCAL ASSOCIATION ASSOCIATIONS ASSN ASSOC PARTY
COUNCIL FEDERATION FUND FUNDS CORPORATION CORP INC INCORPORATED COMPANY COMPANIES CO LTD GROUP GROUPS PARTNERS PARTNERSHIP
HOLDINGS ENTERPRISES SERVICES SERVICE BANK BANCORP FOUNDATION ALLIANCE COALITION LEAGUE INSTITUTE SOCIETY CLUB CAUCUS CHAMBER
REALTORS BROTHERHOOD TEAMSTERS AFL CIO SEIU IBEW AFSCME NEA AFT UFCW CWA DEMOCRATIC DEMOCRATS REPUBLICAN REPUBLICANS GOP
LIBERTARIAN FRIENDS CITIZENS ELECT REELECT VICTORY NATION NATIONS TRIBE TRIBES TRIBAL PUEBLO BAND INDIANS COUNTY CITY STATE
ENERGY OIL GAS ELECTRIC POWER PETROLEUM RESOURCES MINING HEALTH HEALTHCARE HOSPITAL HOSPITALS MEDICAL SYSTEMS SOLUTIONS
CONSULTING MANAGEMENT INDUSTRIES INDUSTRY INTERNATIONAL AMERICA AMERICAN AMERICANS NATIONAL CAPITAL INSURANCE PHARMA
PHARMACEUTICALS PHARMACEUTICAL TELECOM COMMUNICATIONS WIRELESS MOTORS RAILWAY RAILROAD AIRLINES CASINO CASINOS RESORT GAMING
TOBACCO BEVERAGE BEVERAGES DISTRIBUTORS DISTRIBUTING CONSTRUCTION CONTRACTORS ENGINEERING REALTY PROPERTIES PROPERTY
DEVELOPMENT INVESTMENTS INVESTMENT VENTURES PRODUCTION PRODUCTIONS MEDIA STRATEGIES ADVOCATES ADVOCACY CENTER UNIVERSITY
COLLEGE SCHOOL SCHOOLS CHURCH NETWORK PROJECT ACTION PEOPLE WOMEN WORKERS EMPLOYEES EMPLOYEE TEACHERS NURSES FIREFIGHTERS
POLICE SHERIFFS LABOR TRADES CARPENTERS PLUMBERS STEAMFITTERS PIPEFITTERS ELECTRICAL LABORERS OPERATING ENGINEERS BUILDERS
HOMEBUILDERS HOMES FARM FARMS FARMERS RANCH RANCHERS DAIRY CATTLE GROWERS CANNABIS DISPENSARY USA PUBLIC AFFAIRS TRUSTEES
COOPERATIVE COOP UTILITY UTILITIES WATER TECHNOLOGIES TECHNOLOGY TECH SOFTWARE DATA LABS LABORATORIES CLINIC DENTAL
ASSOCIATES ORGANIZATION ORGANIZATIONS AGENCY BOARD DEPARTMENT RETAIL RETAILERS STORES MARKET MARKETS FOODS FOOD RESTAURANT
RESTAURANTS HOTEL HOTELS LODGING TRANSPORT TRANSPORTATION TRUCKING LOGISTICS AUTO AUTOMOTIVE DEALERS DEALERSHIP MOTOR
ATTORNEYS LAWYERS TRIAL JUSTICE ACCOUNTABILITY FUTURE FORWARD PROGRESS CONSERVATIVE PROGRESSIVE LIBERTY FREEDOM VOTERS VOTE
LEADERSHIP MAJORITY LEGISLATIVE SENATE HOUSE ASSEMBLY CONGRESS FOR'''.split())
WEAK = set('LLC LLP PLLC PA PC MD DDS DMD DO CPA ESQ LAW OFFICE OFFICES FIRM'.split())
CONNECT = set('OF THE AND A AN AT IN ON'.split())
TRUSTY = set('FAMILY REVOCABLE IRREVOCABLE LIVING ESTATE GRANTOR'.split())


def toks(name):
    s = (name or '').upper().replace('&', ' AND ')
    s = re.sub(r'\b([A-Z])\.(?=[A-Z]\.)', r'\1', s)          # P.A. -> PA
    s = re.sub(r'\b([A-Z])\.([A-Z])\.?', r'\1\2', s)
    return [t for t in re.split(r'[^A-Z0-9]+', s) if t]


def looks_personal(name):
    parts = [x for x in re.split(r'/|\bC/O\b|\bATTN:?', name or '', flags=re.I) if x.strip()]
    if len(parts) > 1:
        return any(_looks_personal(x) for x in parts)
    return _looks_personal(name)


def _looks_personal(name):
    t = toks(name)
    if not t:
        return True
    ts = set(t)
    if 'TRUST' in ts or 'TRUSTS' in ts:
        if ts & TRUSTY or len(t) <= 4:
            return True
    if ts & STRONG:
        return False
    if ts & {'ACCOUNT', 'ACCT'}:  # e.g. a person's 'business account' or 'rental account'
        rest = [x for x in t if x not in WEAK and x not in CONNECT
                and x not in ('ACCOUNT', 'ACCT', 'BUSINESS', 'RENTAL', 'PERSONAL', 'CHECKING', 'SAVINGS') and len(x) > 1]
        if len(rest) <= 4:
            return True
    core = [x for x in t if x not in WEAK and x not in CONNECT and x not in ('TRUST', 'TRUSTS')]
    if not core:
        return True
    if ts & WEAK:
        return len(core) <= 3
    if any(x.isdigit() for x in core):
        return False
    return 2 <= len(core) <= 3



def req(url, data=None, dest=None, tries=4):
    global _nreq
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _nreq += 1
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*'}
            body = None
            if data is not None:
                h['Content-Type'] = 'application/json;charset=UTF-8'
                body = json.dumps(data).encode()
            r = urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=900)
            if dest:
                n = 0
                with open(dest, 'wb') as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        n += len(b)
                print(f'  GET {url.split("?")[0]} -> {n/1e6:.1f} MB', flush=True)
                return dest
            return r.read().decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url.split("?")[0]}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url}: {last}')


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    return ' '.join(re.sub(r'[^A-Z0-9 ]', ' ', s.upper().replace('&', ' AND ')).split())


def name_key(last, first):
    l = [x for x in norm(last).replace('-', ' ').split() if x not in SUFFIX]
    f = norm(first).split()
    return (l[-1] if l else '', f[0] if f else '')


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return 0.0


def candidate_offices():
    """(last, first) -> list of (year, office label, district, party, full name) from the CFIS public candidate search."""
    out = defaultdict(list)
    for year in (2022, 2024, 2025, 2026, 2028):
        page = 1
        while True:
            t = req(BASE + 'api/Organization/SearchCandidates',
                    {'ElectionYear': str(year), 'pageNumber': page, 'pageSize': 500, 'sortDir': 'asc', 'sortedBy': ''})
            rows = json.loads(t)
            for r in rows:
                off = OFFICES.get((r.get('OfficeName') or '').strip())
                if not off:
                    continue
                nm = r.get('CandidateName') or ''
                last, _, first = nm.partition(',')
                m = re.search(r'(\d+)', r.get('District') or '')
                dist = str(int(m.group(1))) if (m and off in ('State House', 'State Senate')) else None
                out[name_key(last, first)].append((year, off, dist, PARTY.get((r.get('Party') or '').upper().strip(),
                                                   (r.get('Party') or '').title() or None), (first.strip() + ' ' + last.strip()).strip()))
            total = rows[0].get('TotalRows', 0) if rows else 0
            if not rows or page * 500 >= total:
                break
            page += 1
        print(f'candidate search {year}: done', flush=True)
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='nm_money_')
    today = dt.date.today().isoformat()
    offices = candidate_offices()
    print('candidates with a state office registration:', len(offices))

    agg = {}
    stats, codes = Counter(), Counter()
    through = None
    for y in YEARS:
        p = req(BASE + f'api/DataDownload/GetCSVDownloadReport?year={y}&transactionType=CON&reportFormat=csv&fileName=CON_{y}.csv',
                dest=os.path.join(tmp, f'CON_{y}.csv'))
        with open(p, encoding='utf-8-sig', errors='replace', newline='') as f:
            for r in csv.DictReader(f):
                if (r.get('Report Entity Type') or '').strip() != 'Candidate':
                    continue
                cname = (r.get('Committee Name') or '').strip()
                if re.search(r'test_|donotdelete', cname, re.I):
                    continue
                d = pdate(r.get('Transaction Date'))
                if not d or d < CYCLE_FROM or d > today:
                    continue
                ctype = (r.get('Contribution Type') or '').strip()
                if ctype in SKIP_TYPES:
                    stats['excluded loans/returns/transfers'] += 1
                    continue
                amt = money(r.get('Transaction Amount'))
                if amt <= 0:
                    continue
                oid = (r.get('OrgID') or '').strip()
                key = (oid, r.get('Transaction ID'))
                a = agg.get(oid)
                if a is None:
                    cl, cf = (r.get('Candidate Last Name') or '').strip(), (r.get('Candidate First Name') or '').strip()
                    a = agg[oid] = {'cl': cl, 'cf': cf, 'cmid': (r.get('Candidate Middle Name') or '').strip(),
                                    'committee': cname, 'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float),
                                    'gname': {}, 'seen': set()}
                if key in a['seen']:
                    stats['duplicate transaction ids skipped'] += 1
                    continue
                a['seen'].add(key)
                code = (r.get('Contributor Code') or '').strip()
                codes[code] += 1
                last, first = (r.get('Last Name') or '').strip(), (r.get('First Name') or '').strip()
                ck = name_key(a['cl'], a['cf'])
                is_self = bool(first) and name_key(last, first) == ck
                group = None
                if code == 'Individual':
                    kind = 'self' if is_self else 'individuals'
                elif code == 'Candidate/Officeholder':
                    kind = 'self' if (is_self or norm(last).split()[-1:] == [ck[0]]) else 'other'
                elif code in ('Political Committee', 'Candidate', 'Other (e.g. business entity)',
                              'Lobbying Organization', 'Organization'):
                    # The org name is in Last Name; First Name, when present, is a contact
                    # person or a candidate's own name, so it is never used in a group name.
                    who = last
                    kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
                    # A first name next to a one-word last name is a person's name split
                    # across the two fields, so it is never used as a group name.
                    group = None if (first and (code == 'Candidate' or len(toks(last)) <= 1)) else who
                else:
                    kind = 'other'
                if group and norm(group) == norm(cname):
                    stats['transfers from own committee skipped'] += 1
                    continue
                a['total'] += amt
                a['n'] += 1
                a['by'][kind] += amt
                if group:
                    if looks_personal(group):
                        stats['group names dropped by privacy filter'] += 1
                    else:
                        g = norm(group)
                        a['groups'][g] += amt
                        a['gname'].setdefault(g, ' '.join(group.split()))
                if through is None or d > through:
                    through = d
        os.remove(p)
    print('contributor codes (cycle rows, candidate committees):', codes.most_common())
    print('stats:', dict(stats))

    filers, unplaced = [], Counter()
    for oid, a in agg.items():
        if a['n'] == 0:
            continue
        regs = offices.get(name_key(a['cl'], a['cf']), [])
        if not regs:
            unplaced['no state-office registration (local/judicial/other)'] += 1
            continue
        regs = sorted(regs, key=lambda x: (x[0] >= 2026, x[0]), reverse=True)  # current cycle first
        yr, off, dist, party, full = regs[0]
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        cand = ' '.join(x for x in (a['cf'], a['cmid'], a['cl']) if x)
        filers.append({
            'cand': cand or full, 'office': off, 'district': dist, 'committee': a['committee'], 'committee_id': oid,
            'party': party, 'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    print('candidate committees left out:', dict(unplaced))
    filers.sort(key=lambda f: (ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'NM', 'source': 'New Mexico Secretary of State (Campaign Finance Information System)', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions reported to candidate committees for state legislative and statewide executive offices, from '
                  'the CFIS public Data Download (Contributions and Loans, 2025 and 2026 files), as filed. Excludes loans, '
                  'returned contributions and intra-candidate transfers. Office, district and party from the CFIS public '
                  'candidate search; candidates matched by name.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'NM.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': _nreq,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
