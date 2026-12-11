#!/usr/bin/env python3
"""Connecticut state campaign money, from the State Elections Enforcement Commission (SEEC) eCRIS data downloads.

Source page: https://seec.ct.gov/Portal/eCRIS/CurPreYears ("Data Downloads for Current and Previous Years").
Files used (CSV, no login): Election 2026 and Election 2025 "Receipt Data for Candidate and Exploratory
Committees". Only candidate committees for General Assembly and statewide executive offices are kept.

Writes data/state_money/CT.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/ct.py <repo root>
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
import urllib.request
from collections import Counter, defaultdict

PAGE = 'https://seec.ct.gov/Portal/eCRIS/CurPreYears'
BASE = 'https://seec.ct.gov/ecrisreporting/Data/eCrisDownloads/exportdatafiles/'
FILES = ['Receipts2026ElectionYearCandidateExploratoryCommittees.csv',
         'Receipts2025ElectionYearCandidateExploratoryCommittees.csv']
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'

OFFICE = {'State Representative': 'State House', 'State Senator': 'State Senate', 'Governor': 'Governor',
          'Lieutenant Governor': 'Lieutenant Governor', 'Attorney General': 'Attorney General',
          'Secretary of the State': 'Secretary of State', 'State Treasurer': 'Treasurer',
          'State Comptroller': 'Comptroller'}
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Comptroller',
         'State Senate', 'State House']
# Receipt types: how each counts. None = not a contribution (excluded from total).
RTYPE = {
    'Itemized Contributions from Individuals': 'ind',
    'Total Contributions From Small Contributors': 'ind',
    'Personal Funds of Candidate': 'self',
    'Expenses Paid by Candidate': 'self',
    'Contributions from Other Committees': 'cmte',
    'In Kind Contribution': 'byname',
    'Tag Sale Proceeds': 'byname',
    'Advertising Book Proceeds': 'byname',
    'Public Grants': 'grant',
    'Loans Received': None, 'Interest from Authorized Accounts': None,
    'Reimbursements and Distribution of Surplus': None, 'Misc. Monetary NCC': None,
    'In Kind NCC': None, 'In Kind NCC Associated with a House Party': None,
}
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|DTC|RTC|TOWN COMMITTEE|LIBERTARIAN|WORKING FAMILIES)\b")

# ---- privacy gate (same rules as scripts/money/privacy_check.py) ----
STRONG = re.compile(
    r"\b(PAC|PACS|POLITICAL|COMMITTEE|COMMITTEES|CMTE|COMM|CAUCUS|PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|"
    r"GOP|UNION|UNIONS|LOCAL|ASSOCIATION|ASSN|ASSOC|FEDERATION|COUNCIL|FUND|FOUNDATION|CORP|CORPORATION|"
    r"INCORPORATED|COMPANY|COMPANIES|GROUP|BROTHERHOOD|SOCIETY|CLUB|LEAGUE|ALLIANCE|COALITION|INSTITUTE|BANK|"
    r"HOLDINGS|ENTERPRISES|SERVICES|PARTNERS|PARTNERSHIP|ORGANIZATION|CHAMBER|REALTORS|AFL|CIO|SEIU|IBEW|UAW|"
    r"AFSCME|TEAMSTERS|LABORERS|CARPENTERS|PLUMBERS|ELECTRICAL|WORKERS|EMPLOYEES|NURSES|TEACHERS|EDUCATION|"
    r"FRIENDS|CITIZENS|VICTORY|ACTION|NETWORK|PROJECT|INDUSTRY|INDUSTRIES|SYSTEMS|SOLUTIONS|TECHNOLOGIES|"
    r"HEALTH|HOSPITAL|MEDICAL|PHARMACEUTICAL|INSURANCE|ENERGY|POWER|ELECTRIC|GAS|OIL|COAL|UTILITY|UTILITIES|"
    r"BUILDERS|CONTRACTORS|CONSTRUCTION|DEVELOPMENT|PROPERTIES|REALTY|MANAGEMENT|CONSULTING|INVESTMENTS|"
    r"CAPITAL|FINANCIAL|SECURITIES|COMMUNICATIONS|TELECOM|WIRELESS|MEDIA|RESTAURANT|RESTAURANTS|HOTEL|"
    r"CASINO|GAMING|TRIBE|TRIBAL|NATION|CENTER|UNIVERSITY|COLLEGE|SCHOOL|CHURCH|MINISTRIES|AUTHORITY|"
    r"FOR|ELECT|PEOPLE|AMERICA|AMERICAN|AMERICANS|NATIONAL|STATE|COUNTY|CITY|TOWN|SENATE|HOUSE|ASSEMBLY)\b")
WEAK = re.compile(r"\b(LLC|L L C|LLP|PLLC|PC|P C|PA|P A|LTD|INC|CO|LP|ESQ|MD|DDS|CPA|DMD|DO|JD|PHD)\b")
PERSONAL = re.compile(r"\b(TRUST|TRUSTEE|TRUSTEES|REVOCABLE|IRREVOCABLE|LIVING TRUST|ESTATE OF|ESTATE|FAMILY)\b")
TRUST_OK = re.compile(r"\b(BANK|COMPANY|FUND|PAC|UNION|LOCAL|CORP|CORPORATION|INC|NATIONAL|ASSOCIATION|COUNCIL|PENSION)\b")
NOT_ORG = re.compile(r"\b(UNITEMIZED|ANONYMOUS|AGGREGATE|AGGREGATED|NON ITEMIZED|NONITEMIZED|VARIOUS|MISC)\b")


def pnorm(s):
    s = (s or '').upper().replace('&', ' & ')
    s = re.sub(r"(?<=\b[A-Z])\.(?=[A-Z]\b)", '', s)
    return ' '.join(re.sub(r"[^A-Z0-9& ]", ' ', s).split())


def looks_like_person(name):
    n = pnorm(name)
    if not n or NOT_ORG.search(n):
        return True
    if PERSONAL.search(n) and not TRUST_OK.search(n.replace('TRUST', '')):
        return True
    if PERSONAL.search(n) and re.search(r"\b(REVOCABLE|IRREVOCABLE|LIVING|ESTATE)\b", n):
        return True
    if STRONG.search(n):
        return False
    if '&' in n or re.search(r"\d", n):
        return False if WEAK.search(n) or len(n.split()) >= 3 else True
    if WEAK.search(n):
        return 2 <= len(WEAK.sub(' ', n).split()) <= 3
    return True
# ---------------------------------------------------------------------

csv.field_size_limit(1 << 30)


def fetch(url, dest):
    last = None
    for i in range(4):
        time.sleep(3)
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=600)
            with open(dest, 'wb') as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            print(f'  GET {url.rsplit("/", 1)[1]} -> {os.path.getsize(dest)/1e6:.1f} MB', flush=True)
            return dest
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url}: {last}')


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return 0.0


def rid(s):
    m = re.search(r'(\d+)', s or '')
    return int(m.group(1)) if m else 0


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='ct_money_')
    today = dt.date.today().isoformat()
    rows = []
    for fn in FILES:
        p = fetch(BASE + fn, os.path.join(tmp, fn))
        with open(p, encoding='utf-8-sig', errors='replace', newline='') as f:
            for r in csv.DictReader(f):
                rows.append(r)
    print('rows read:', len(rows))

    # Amended reports: keep only the latest report (highest report id) for a committee's report name and period.
    latest = {}
    for r in rows:
        k = (r.get('Committee ID'), r.get('Report Name'), r.get('Period Start'), r.get('Period End'))
        latest[k] = max(latest.get(k, 0), rid(r.get('Report ID')))
    # Diagnostics on amendments (aggregate numbers only)
    gsum = defaultdict(lambda: defaultdict(float))
    for r in rows:
        k = (r.get('Committee ID'), r.get('Report Name'), r.get('Period Start'), r.get('Period End'))
        gsum[k][rid(r.get('Report ID'))] += money(r.get('Amount'))
    multi = {k: v for k, v in gsum.items() if len(v) > 1}
    full = sum(1 for k, v in multi.items() if v[max(v)] >= 0.9 * max(x for i, x in v.items() if i != max(v)))
    print('report names:', Counter(r.get('Report Name') for r in rows).most_common(40))
    print(f'report groups: {len(gsum)}, with more than one report id: {len(multi)}, '
          f'latest >= 90% of an earlier version: {full}')
    print('sections:', Counter((r.get('Section Letter'), r.get('Section Name')) for r in rows).most_common(25))
    stats, rtypes, offices = Counter(), Counter(), Counter()
    # Committee names per candidate (to skip transfers between the same candidate's committees)
    cand_cmtes = defaultdict(set)
    for r in rows:
        cand_cmtes[(norm(r.get('Candidate First Name')), norm(r.get('Candidate Last Name')))].add(norm(r.get('Committee')))

    agg, through = {}, None
    for r in rows:
        k = (r.get('Committee ID'), r.get('Report Name'), r.get('Period Start'), r.get('Period End'))
        if rid(r.get('Report ID')) != latest[k]:
            stats['rows in superseded (amended) reports skipped'] += 1
            continue
        offices[r.get('Office Sought', '')] += 1
        office = OFFICE.get((r.get('Office Sought') or '').strip())
        if not office or (r.get('Committee Type') or '').strip() != 'Candidate Committee':
            stats['rows for other offices / exploratory committees skipped'] += 1
            continue
        d = pdate(r.get('Transaction Date'))
        if not d or d < CYCLE_FROM or d > today:
            stats['rows outside cycle skipped'] += 1
            continue
        rt = (r.get('Receipt Type') or '').strip()
        rtypes[rt] += 1
        kind = RTYPE.get(rt, 'other')
        amt = money(r.get('Amount'))
        cid = (r.get('Committee ID') or '').strip()
        a = agg.get(cid)
        if a is None:
            cand = ' '.join(x for x in [(r.get('Candidate First Name') or '').strip(),
                                        (r.get('Candidate Middle Intial') or '').strip(),
                                        (r.get('Candidate Last Name') or '').strip()] if x)
            dist = (r.get('District') or '').strip()
            dist = str(int(dist)) if dist.isdigit() and office in ('State House', 'State Senate') else None
            a = agg[cid] = {'cand': cand, 'office': office, 'district': dist, 'committee': (r.get('Committee') or '').strip(),
                            'cf': norm(r.get('Candidate First Name')), 'cl': norm(r.get('Candidate Last Name')),
                            'total': 0.0, 'n': 0, 'grant': 0.0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
        if kind is None:
            stats['non-contribution receipts excluded (loans, interest, refunds, NCC)'] += 1
            continue
        if kind == 'grant':
            a['grant'] += amt
            continue
        if amt == 0:
            continue
        who = (r.get('Contributor Name') or '').strip()
        group = None
        if kind == 'ind':
            fn, ln = norm(r.get('Contributor First Name')), norm(r.get('Contributor Last Name'))
            bt = 'self' if (ln and ln == a['cl'] and fn and fn.split()[0] == (a['cf'].split() or [''])[0]) else 'individuals'
        elif kind == 'self':
            bt = 'self'
        elif kind == 'cmte':
            if norm(who) in cand_cmtes.get((a['cf'], a['cl']), set()):
                stats['transfers from own committees skipped'] += 1
                continue
            bt = 'party' if PARTY_RE.search(pnorm(who)) else 'pacs_orgs'
            group = who
        else:  # in-kind, tag sale, ad book: by the contributor's name
            if (r.get('Contributor First Name') or '').strip() or (r.get('Contributor Last Name') or '').strip():
                bt = 'individuals'
            elif who and not looks_like_person(who):
                bt = 'party' if PARTY_RE.search(pnorm(who)) else 'pacs_orgs'
                group = who
            else:
                bt = 'other'
        if group is not None and looks_like_person(group):
            stats['org rows kept out of top groups by privacy rule'] += 1
            group = None
        a['total'] += amt
        a['n'] += 1
        a['by'][bt] += amt
        if group:
            g = norm(group)
            a['groups'][g] += amt
            a['gname'].setdefault(g, ' '.join(group.split()))
        if through is None or d > through:
            through = d
    print('office sought (all rows):', offices.most_common())
    print('receipt types (kept offices, in cycle):', rtypes.most_common())
    print('stats:', dict(stats))

    filers = []
    for cid, a in agg.items():
        if a['n'] == 0 and a['grant'] == 0:
            continue
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] or None, 'office': a['office'], 'district': a['district'],
            'committee': a['committee'], 'committee_id': cid, 'party': None,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'public_grant': round(a['grant'], 2),
            'src': None,
        })
    filers.sort(key=lambda f: (ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'CT', 'source': 'Connecticut State Elections Enforcement Commission (eCRIS)', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Receipts filed by candidate committees for the 2025 and 2026 elections (General Assembly and statewide '
                  'offices), from the SEEC eCRIS receipt data downloads (e-filed reports). Totals are contributions '
                  'received on or after 2025-01-01; Citizens\' Election Program public grants are shown separately as '
                  'public_grant and are not in the total. Excludes loans, interest, refunds and non-contribution receipts. '
                  'Exploratory committees are not included. Party is not in the source file.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'CT.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2),
                      'public_grants': round(sum(f['public_grant'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
