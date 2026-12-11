#!/usr/bin/env python3
"""Idaho state campaign money, from the Secretary of State's Sunshine Portal (sunshine.voteidaho.gov).

The Sunshine Portal has a public Data Download (no login) with one CSV of "Contributions and Loans" per filing year,
served by its public API (ExportData/GetExportPublicDownloadData). This script downloads the 2025 and 2026 files, keeps
receipts to candidate filers on or after 2025-01-01, and gets each candidate's office, district and party from the
portal's public candidate search (PublicFilerDetails/GetCandidateDetails). Only state legislative and statewide
executive candidates are kept.

Writes data/state_money/ID.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/id.py <repo root>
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
import urllib.error
import urllib.request
from collections import Counter, defaultdict

SITE = 'https://sunshine.voteidaho.gov/'
API = 'https://api-sunshine.voteidaho.gov/api/'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
CYCLE_FROM = '2025-01-01'
YEARS = (2025, 2026)
PAUSE = 2.0
OFFICES = {  # portal office name -> our office label
    'Governor': 'Governor', 'Lieutenant Governor': 'Lieutenant Governor', 'Secretary of State': 'Secretary of State',
    'State Controller': 'Controller', 'Controller': 'Controller', 'State Treasurer': 'Treasurer', 'Treasurer': 'Treasurer',
    'Attorney General': 'Attorney General',
    'Superintendent of Public Instruction': 'Superintendent of Public Instruction',
    'State Superintendent of Public Instruction': 'Superintendent of Public Instruction',
    'State Representative': 'State House', 'State Senator': 'State Senate',
}
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Controller',
         'Superintendent of Public Instruction', 'State Senate', 'State House']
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


def req(path, body, dest=None, tries=4):
    global _nreq
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _nreq += 1
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Content-Type': 'application/json',
                 'Origin': SITE.rstrip('/'), 'Referer': SITE}
            r = urllib.request.urlopen(urllib.request.Request(API + path, data=json.dumps(body).encode(), headers=h,
                                                              method='POST'), timeout=1800)
            if dest:
                n = 0
                with open(dest, 'wb') as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        n += len(b)
                print(f'  POST {path} -> {n/1e6:.1f} MB', flush=True)
                return dest
            return json.loads(r.read().decode('utf-8', 'replace'))
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {path}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {path}: {last}')


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    return ' '.join(re.sub(r'[^A-Z0-9 ]', ' ', s.upper().replace('&', ' AND ')).split())


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})$', (s or '').strip())
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return None


def candidates():
    """filerEntityID -> list of registrations (year, office label, district, party, name, guid)."""
    out, seen, page, total, offnames = defaultdict(list), set(), 1, None, Counter()
    while True:
        d = req('PublicFilerDetails/GetCandidateDetails', {'pageNumber': page, 'pageSize': 500, 'sortBy': None, 'sortType': None})
        data = d.get('data') or {}
        items = data.get('items') or []
        total = data.get('totalItems', total)
        for r in items:
            key = (r.get('guid'), r.get('filerRegistrationId'))
            if key in seen:
                continue
            seen.add(key)
            on = (r.get('office') or '').strip()
            if r.get('isStateWide') or on in OFFICES:
                offnames[on] += 1
            off = OFFICES.get(on)
            if not off:
                continue
            m = re.search(r'(\d+)', r.get('cityDistrict') or '')
            dist = str(int(m.group(1))) if (m and off in ('State House', 'State Senate')) else None
            party = re.sub(r'\s*Party$', '', (r.get('politicalParty') or '').strip()) or None
            if party in ('Non-Partisan', 'None'):
                party = None
            name = ' '.join(x for x in ((r.get('firstName') or '').strip(), (r.get('lastName') or '').strip()) if x)
            try:
                yr = int(r.get('electionYear') or r.get('filingYear') or 0)
            except ValueError:
                yr = 0
            out[str(r.get('filerEntityID'))].append((yr, off, dist, party, name, r.get('filerName') or ''))
        print(f'candidate search page {page}: {len(items)} rows (total {total})', flush=True)
        if not items or page * 500 >= (total or 0):
            break
        page += 1
    print('state-level or statewide office names seen:', offnames.most_common())
    return out, len(seen)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='id_money_')
    regs, nseen = candidates()
    print('candidate registrations read:', nseen, '| filer entities with a state office:', len(regs))

    agg, stats, ctypes = {}, Counter(), Counter()
    through, seen_tx = None, set()
    for y in YEARS:
        p = req('ExportData/GetExportPublicDownloadData', {'transactionTypeCode': 'TCON', 'type': 'CSV', 'filingYear': y},
                dest=os.path.join(tmp, f'TCON_{y}.csv'))
        with open(p, encoding='utf-8-sig', errors='replace', newline='') as f:
            rd = csv.reader(f)
            hdr = next(rd)
            ix = {c: i for i, c in enumerate(hdr)}
            for row in rd:
                if len(row) != len(hdr):
                    stats['malformed rows skipped'] += 1
                    continue
                g = lambda c: (row[ix[c]] or '').strip()  # noqa: E731
                if g('Registration Type') != 'Candidate':
                    continue
                ttype, sub = g('Transaction Type'), g('Transaction Sub Type')
                if ttype != 'Contribution' or sub == 'Interest':
                    stats['excluded loans/returns/interest'] += 1
                    continue
                d, amt = pdate(g('Transaction Date')), money(g('Transaction Amount'))
                if not d or amt is None:
                    stats['bad date or amount'] += 1
                    continue
                if d < CYCLE_FROM:
                    continue
                eid = g('Filing Entity ID')
                tk = (eid, g('Transaction Id'))
                if tk in seen_tx:
                    stats['duplicate transaction ids skipped'] += 1
                    continue
                seen_tx.add(tk)
                a = agg.setdefault(eid, {'name': g('Filing Entity Name'), 'committee': g('Campaign Name'), 'total': 0.0,
                                         'n': 0, 'by': Counter(), 'groups': Counter(), 'gname': {}})
                if g('Campaign Name') and not a['committee']:
                    a['committee'] = g('Campaign Name')
                ct = g('Contributor Type')
                ctypes[ct or '(blank: ' + (sub or 'none') + ')'] += 1
                last, first, comp = g('Contributor Last Name'), g('Contributor First Name'), g('Contributor Company Name')
                group = None
                if ct == 'Person':
                    kind = 'individuals'
                elif ct == 'Self':
                    kind = 'self'
                elif ct == 'Company':
                    kind, group = 'pacs_orgs', comp or (last if not first else None)
                elif ct == 'Political Committee':
                    kind, group = 'pacs_orgs', comp or (last if not first else None)
                elif ct == 'Central Committee':
                    kind, group = 'party', comp or (last if not first else None)
                elif ct == '' and sub in ('Unitemized', 'Anonymous'):
                    kind = 'individuals'
                else:
                    kind = 'other'
                a['total'] += amt
                a['n'] += 1
                a['by'][kind] += amt
                if group:
                    if looks_personal(group):
                        stats['group names dropped by privacy filter'] += 1
                    else:
                        k = norm(group)
                        a['groups'][k] += amt
                        a['gname'].setdefault(k, ' '.join(group.split()))
                if through is None or d > through:
                    through = d
        os.remove(p)
    print('contributor types (cycle rows, candidate filers):', ctypes.most_common())
    print('stats:', dict(stats))

    filers, unplaced = [], Counter()
    for eid, a in agg.items():
        if a['n'] == 0:
            continue
        rr = regs.get(eid)
        if not rr:
            unplaced['no state-office registration (local/judicial/other)'] += 1
            continue
        rr = sorted(rr, key=lambda x: (x[0] >= 2026, x[0]), reverse=True)  # current cycle first
        yr, off, dist, party, name, _ = rr[0]
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': name or a['name'], 'office': off, 'district': dist, 'committee': a['committee'] or a['name'],
            'committee_id': eid, 'party': party, 'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][k], 'amt': round(v, 2)} for k, v in top],
            'src': None,
        })
    print('candidate filers left out:', dict(unplaced))
    filers.sort(key=lambda f: (ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'ID', 'source': 'Idaho Secretary of State (Sunshine Portal)', 'src': SITE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions reported by candidates for state legislative and statewide executive offices, from the '
                  'Sunshine Portal public Data Download (Contributions and Loans, 2025 and 2026 files), as filed. Excludes '
                  'loans, loan forgiveness, returned contributions and interest. Unitemized and anonymous contributions are '
                  'counted as individuals. Office, district and party from the portal\'s public candidate search, matched '
                  'by filer entity ID.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'ID.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': _nreq,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
