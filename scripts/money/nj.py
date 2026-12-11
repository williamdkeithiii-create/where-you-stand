#!/usr/bin/env python3
"""New Jersey state campaign money, from the Election Law Enforcement Commission (ELEC) Reports and Data Search.

ELEC posts no bulk contribution file for current elections. Its public "Contributions to Candidate and Committees"
search (https://www.njelecefilesearch.com/SearchContributionToEntity) has a "Download Data" button (65,000 rows
max, no login) that exports the matching contributions as CSV. This script makes the same call the page makes,
one request at a time a few seconds apart: contributions dated on or after 2025-01-01 to Governor, Lieutenant
Governor, State Senate, State Assembly and joint candidates committees, all contributor types; once with all
parties (for totals) and once each for Democratic and Republican filers (to label party). The office comes from
the search filter; the legislative district from the export's Location column.

Writes data/state_money/NJ.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/nj.py <repo root>
"""
import csv
import datetime as dt
import http.cookiejar
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

BASE = 'https://www.njelecefilesearch.com'
PAGE = BASE + '/SearchContributionToEntity'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 3.0
CAP = 65000
ALL_TYPES = 'F,B,D,Q,O,T,U,J,A,K,R,S,L,Y,Z,E,C,P,V,G,M,N,X,W,H,I'
OFFICES = [('0', 'Governor'), ('_', 'Lieutenant Governor'), ('1', 'State Senate'), ('2', 'State House'),
           ('E', 'Joint Candidates Committee')]
ORDER = [o for _, o in OFFICES]
PARTIES = [('1', 'Democratic'), ('2', 'Republican')]
EXCLUDE_CTYPE = {'ADJUSTMENTS', 'LOAN', 'INTEREST'}          # contribution types that are not contributions
GRANT = {'PUBLIC MATCHING FUNDS', 'CLEAN ELECTIONS GRANT MONEY', 'CLEAN ELECTIONS RESCUE MONEY',
         'MISC TRANSACTION (PUB FIN)'}
NOT_CONTRIB = {'INTEREST', 'PRIOR ELECTION TRANSFER'}           # contributor types: not new contributions
PARTY_T = {'POLITICAL PARTY CMTE', 'LEGISLATIVE LEADERSHIP CMTE'}
PAC_T = {'BUSINESS/ CORP ASSOC/ PAC', 'BUSINESS/CORP', 'CAMPAIGN FUND', 'CANDIDATE COMMITTEE', 'CANDIDATE CPC',
         'IDEOLOGICAL ASSOC/ PAC', 'POLITICAL CLUB', 'POLITICAL CMTE', 'PROFESSIONAL PAC',
         'PROFESSIONAL/ TRADE ASSOC/ PAC', 'REGULATED INDUSTRIES PAC', 'TRADE ASSOCIATION PAC', 'UNION', 'UNION PAC'}
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP)\b")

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
# --------------------------------------------------------------------

csv.field_size_limit(1 << 30)
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_nreq = 0


def req(url, data=None, tries=4):
    global _nreq
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _nreq += 1
        try:
            r = _op.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA,
                                                                         'X-Requested-With': 'XMLHttpRequest'}), timeout=600)
            return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url.split("?")[0]}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url.split("?")[0]}: {last}')


def export(office, party='', location=''):
    """Run the page's Download Data call; returns the CSV rows (dicts)."""
    arr = {"ENTITY_S": "", "NONPACOnly": "true", "FirstName": "", "LastName": "", "NonIndName": "",
           "OfficeCodes": office, "PartyCodes": party, "LocationCodes": location, "ElectionTypeCodes": "",
           "ElectionYears": "", "ContributorFirstName": "", "ContributorLastName": "", "ContributorMI": "",
           "ContributorSuffix": "", "ContributorNonIndName": "", "ContributorTypeCodes": ALL_TYPES, "EMP_NAME": "",
           "OccupationCodes": "", "DateFrom": "01/01/2025", "DateTo": "", "AmountFrom": "", "AmountTo": ""}
    b = req(BASE + '/api/VWContributionDetail/DownlodDataCSV', arr)
    u = json.loads(b)
    if not isinstance(u, str):
        raise SystemExit('download call did not return a file link')
    if u.startswith('/'):
        u = BASE + u
    host = urllib.parse.urlparse(u).netloc
    if not (host == 'www.njelecefilesearch.com' or host.endswith('.blob.core.windows.net')):
        raise SystemExit('unexpected download host ' + host)
    t = req(u).decode('utf-8-sig', 'replace')
    rd = csv.reader(io.StringIO(t))
    hdr = next(rd)
    rows = [dict(zip(hdr, r)) for r in rd]
    print(f'  export office={office} party={party or "all"} loc={location or "all"}: {len(rows)} rows', flush=True)
    if 'ContributionAmount' not in hdr or 'EntityName' not in hdr:
        raise SystemExit('export header changed: ' + ','.join(hdr))
    return rows


def rows_for(office, party=''):
    rows = export(office, party)
    if len(rows) >= CAP - 5:
        print('  hit the 65,000 row cap; splitting by location', flush=True)
        rows = []
        for loc in [str(i) for i in range(0, 41)]:
            part = export(office, party, loc)
            if len(part) >= CAP - 5:
                raise SystemExit(f'office {office} location {loc} still over the cap')
            rows += part
    return rows


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', (s or '').strip())
    return m.group(0) if m else None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return None


def cand_name(entity):
    """'LAST, FIRST M' -> 'First M Last' (title case)."""
    e = ' '.join((entity or '').split())
    if ',' in e:
        a, b = e.split(',', 1)
        e = (b.strip() + ' ' + a.strip()).strip()
    return e.title()


def district(loc):
    m = re.match(r'\s*(\d+)(ST|ND|RD|TH) LEGISLATIVE DISTRICT', (loc or '').upper())
    return str(int(m.group(1))) if m else None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    req(PAGE)
    party_of = {}
    for code, label in OFFICES:
        for pc, pl in PARTIES:
            for r in rows_for(code, pc):
                party_of.setdefault((label, norm(r.get('EntityName')), (r.get('Location') or '').strip()), pl)
    agg, stats, ctypes, cttypes = {}, Counter(), Counter(), Counter()
    through = None
    for code, label in OFFICES:
        for r in rows_for(code):
            if not re.fullmatch(r'\d{4}', (r.get('ElectionYear') or '').strip()):
                stats['malformed rows skipped'] += 1
                continue
            loc = (r.get('Location') or '').strip()
            dist = district(loc)
            if label in ('State Senate', 'State House', 'Joint Candidates Committee') and not dist:
                stats['rows for non-legislative locations skipped'] += 1
                continue
            d = pdate(r.get('ContributionDate'))
            amt = money(r.get('ContributionAmount'))
            if not d or d < CYCLE_FROM or d > today or amt is None:
                stats['rows outside cycle or unreadable skipped'] += 1
                continue
            ctype = (r.get('ContributorType') or '').strip().upper()
            cont = (r.get('ContributionType') or '').strip().upper()
            ctypes[ctype] += 1
            cttypes[cont] += 1
            ent = norm(r.get('EntityName'))
            key = (label, ent, loc)
            a = agg.get(key)
            if a is None:
                a = agg[key] = {'cand': cand_name(r.get('EntityName')), 'office': label, 'district': dist,
                                'committee': ' '.join((r.get('EntityName') or '').split()), 'loc': loc,
                                'total': 0.0, 'n': 0, 'grant': 0.0, 'by': Counter(), 'groups': defaultdict(float),
                                'gname': {}}
            if ctype in GRANT or cont == 'PUB FUNDS':
                a['grant'] += amt
                continue
            if cont in EXCLUDE_CTYPE or ctype in NOT_CONTRIB:
                stats['loans, adjustments, interest, prior-election transfers excluded'] += 1
                continue
            if amt <= 0:
                continue
            group = None
            if (r.get('IsIndividual') or '').strip().upper() in ('TRUE', '1', 'Y', 'YES') or ctype == 'INDIVIDUAL':
                ln, fn = norm(r.get('LastName')), norm(r.get('FirstName'))
                et = ent.split()
                bt = 'self' if (ln and fn and et and et[0] == ln and fn.split()[0] in et[1:]) else 'individuals'
            else:
                who = ' '.join((r.get('NonIndName') or '').split())
                if norm(who) == ent:
                    stats['transfers from own committee skipped'] += 1
                    continue
                if ctype in PARTY_T or PARTY_RE.search(pnorm(who)):
                    bt = 'party'
                elif ctype in PAC_T:
                    bt = 'pacs_orgs'
                else:
                    bt = 'other'
                if who and (bt in ('party', 'pacs_orgs') or not looks_like_person(who)):
                    group = who
            if group is not None and looks_like_person(group):
                stats['org rows kept out of top groups by privacy rule'] += 1
                group = None
            a['total'] += amt
            a['n'] += 1
            a['by'][bt] += amt
            if group:
                g = norm(group)
                a['groups'][g] += amt
                a['gname'].setdefault(g, group)
            if through is None or d > through:
                through = d
    print('contributor types:', ctypes.most_common())
    print('contribution types:', cttypes.most_common())
    print('stats:', dict(stats))
    filers = []
    for key, a in agg.items():
        if a['n'] == 0 and a['grant'] == 0:
            continue
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] if a['office'] != 'Joint Candidates Committee' else None,
            'office': a['office'], 'district': a['district'], 'committee': a['committee'], 'committee_id': None,
            'party': party_of.get(key), 'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'public_grant': round(a['grant'], 2), 'src': None,
        })
    filers.sort(key=lambda f: (ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'NJ', 'source': 'New Jersey Election Law Enforcement Commission (ELEC)', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions dated on or after 2025-01-01 to candidates for Governor, Lieutenant Governor, State Senate '
                  'and General Assembly, and to legislative joint candidates committees (listed separately, without a '
                  'single candidate), from the ELEC contribution search export. Public matching funds are shown as '
                  'public_grant and are not in the total; loans, adjustments, interest and prior-election transfers are '
                  'excluded. Party from the search filter (Democratic or Republican), else null. New Jersey elects no '
                  'other statewide officials.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'NJ.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': _nreq,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2),
                      'public_grants': round(sum(f['public_grant'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
