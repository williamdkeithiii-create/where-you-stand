#!/usr/bin/env python3
"""Vermont state campaign money, from the Vermont Secretary of State's Campaign Finance System.

Source: https://campaignfinance.vermont.gov/ (public site, no login). The Secretary of State's
public bulk "Data Download" contribution file only covers filing years up to 2025, so this script
uses the same public, no-login search calls the site's own Contributions search page makes
(PublicTransactionDetails/GetContributionsDetails, filtered to contributions dated on or after
2025-01-01, paged politely one request at a time) and the public Candidates list
(PublicFilerDetails/GetCandidateDetails) for each filer's office and party.

Writes data/state_money/VT.json: per candidate committee for state legislative and statewide
executive offices, the cycle total and the top organization / PAC / party donors.
Individual (person) donor names are never written or printed.

Standard library only. Run: python3 -I scripts/money/vt.py <repo root>
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict

PAGE = 'https://campaignfinance.vermont.gov/'
API = 'https://api.campaignfinance.vermont.gov/api'   # webApiUrl in the site's own web-app config
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 2.0
NREQ = 0

OFFICE_MAP = [
    (r'^LIEUTENANT GOVERNOR', 'Lieutenant Governor'),
    (r'^GOVERNOR', 'Governor'),
    (r'ATTORNEY GENERAL', 'Attorney General'),
    (r'SECRETARY OF STATE', 'Secretary of State'),
    (r'TREASURER', 'Treasurer'),
    (r'AUDITOR', 'Auditor'),
    (r'STATE SENAT|^SENATOR|^SENATE', 'State Senate'),
    (r'STATE REPRESENTATIVE|^REPRESENTATIVE|HOUSE', 'State House'),
]
# Contributor type codes as the site's own contribution data uses them (filled in from the first run).
SOURCE_TYPES = {}
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Auditor',
         'State Senate', 'State House']

# A contributor name is listed in top_groups only when it carries one of these organization words.
ORG_RE = re.compile(
    r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|LP|PLLC|PC|PA|UNION|ASSOCIATION|ASSN|ASSOC|"
    r"PARTY|CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|"
    r"PARTNERS|PARTNERSHIP|FOUNDATION|ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|"
    r"SERVICES|ORGANIZATION|CAUCUS|VICTORY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|PROGRESSIVE|"
    r"AFL-CIO|SEIU|IBEW|TEAMSTERS|NEA|AFT|ACTION|INDUSTRIES|SYSTEMS|HEALTH|HOSPITAL|ENERGY|POWER|"
    r"INSURANCE|REALTORS|BUILDERS|CONTRACTORS|NATIONAL|AMERICAN|AMERICA|VERMONT|VERMONTERS|COOPERATIVE|"
    r"CO-OP|NETWORK|PROJECT|CHAMBER|UTILITIES|CAPITAL|MANAGEMENT|CONSULTING|SOLUTIONS|FIRM|FARMS?)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|PROGRESSIVE|LIBERTARIAN)\b", re.I)
ENTITY_SUFFIX = re.compile(r"[,\s]+(L\.?L\.?C|P\.?L\.?L\.?C|P\.?C|P\.?A|L\.?L\.?P|INC|LTD|CO)\.?$", re.I)
TRUST_RE = re.compile(r"\b(TRUST|REVOCABLE|LIVING|FAMILY|ESTATE|IRREVOCABLE|TRUSTEE)\b", re.I)
STRONG_ORG = re.compile(
    r"\b(PAC|COMMITTEE|UNION|ASSOCIATION|ASSN|PARTY|FUND|COUNCIL|FEDERATION|LOCAL|CAUCUS|FOUNDATION|LEAGUE|"
    r"COALITION|ALLIANCE|CORPORATION|CORP|COMPANY|BANK|HOSPITAL|NETWORK|AFL-CIO|INSTITUTE|SOCIETY|CHAMBER|"
    r"COOPERATIVE|REALTORS|INDUSTRIES|ENTERPRISES|HOLDINGS|SERVICES|GROUP|PARTNERS|DEMOCRATS|REPUBLICANS|"
    r"DEMOCRATIC|REPUBLICAN|PROGRESSIVE|VERMONT|VERMONTERS|NATIONAL|AMERICAN|AMERICA|FARMS?|ENERGY|POWER|"
    r"INSURANCE|HEALTH|SYSTEMS|CONSULTING|MANAGEMENT|SOLUTIONS|UTILITIES|CAPITAL|PROJECT|ACTION|CLUB|VICTORY)\b",
    re.I)


def likely_person(name):
    """True when a name is probably a person, a personal trust or a one-person practice."""
    n = ' '.join((name or '').replace('&', ' AND ').split())
    if not n:
        return True
    if TRUST_RE.search(n) and not STRONG_ORG.search(TRUST_RE.sub(' ', n)):
        return True
    core = ENTITY_SUFFIX.sub('', n).strip(' ,.')
    if core != n and not STRONG_ORG.search(core):
        words = [w for w in re.split(r"[\s,]+", core) if w]
        if 1 <= len(words) <= 3 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", w) for w in words):
            return True
    if not ORG_RE.search(n):
        return True
    return False


def post(path, body, tries=4):
    global NREQ
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        NREQ += 1
        req = urllib.request.Request(f'{API}/{path}', data=json.dumps(body).encode(),
                                     headers={'User-Agent': UA, 'Content-Type': 'application/json',
                                              'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code}'
            if e.code in (400, 401, 403, 404):
                raise SystemExit(f'{path}: {last} (stopping; the site refused the request)')
        except Exception as e:  # noqa: BLE001
            last = f'{type(e).__name__}: {e}'
        print(f'  retry {i+1} for {path}: {last}', flush=True)
        time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {path}: {last}')


def paged(path, filt, page_size):
    out, page, total = [], 1, None
    while True:
        r = post(path, dict(filt, pageNumber=page, pageSize=page_size))
        d = r.get('data') or {}
        items = d.get('items') or []
        total = d.get('totalItems') if total is None else total
        out += items
        print(f'  {path.split("/")[-1]} page {page}: {len(items)} (of {total})', flush=True)
        if not items or len(out) >= (total or 0):
            return out, total
        page += 1
        if page > 200:
            raise SystemExit('too many pages; stopping to stay polite')


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', (s or '').strip())
    return m.group(0) if m else None


def office_of(o):
    u = (o or '').upper().strip()
    for pat, lab in OFFICE_MAP:
        if re.search(pat, u):
            return lab
    return None


def cand_name(c):
    f = ' '.join(x for x in [c.get('firstName'), c.get('middleName'), c.get('lastName')] if x)
    return ' '.join(f.split()).title() if f else (c.get('filerName') or '').strip()


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    base = {'sortBy': None, 'sortType': None}

    # 1) Candidate registrations (public Candidates list).
    cands, ctotal = paged('PublicFilerDetails/GetCandidateDetails', dict(base, filerTypeCode='CAND'), 1000)
    reg = {}
    offices = Counter()
    for c in cands:
        offices[(c.get('officeTypeDesc'), c.get('office'))] += 1
        reg[c.get('registrationGuid')] = c
    print('candidate registrations:', len(reg), 'of', ctotal)
    print('offices (type, office):', [k for k, _ in offices.most_common(80) if k[0] != 'Local'])
    leg_sample = [(c.get('office'), c.get('town'), c.get('electionYear'), c.get('officeType'), c.get('officeID'))
                  for c in cands if office_of(c.get('office')) in ('State Senate', 'State House')][:8]
    print('legislative registration fields sample (office, town, year, type, id):', leg_sample)

    # 2) Contributions dated on or after the cycle start (public Contributions search).
    items, total = paged('PublicTransactionDetails/GetContributionsDetails',
                         dict(base, transactionTypeCode='TCON', fromDate='01/01/2025'), 2500)
    latest = {}
    for it in items:
        tid, ver = it.get('transactionID'), it.get('transactionVersionID') or 0
        if tid not in latest or ver > (latest[tid].get('transactionVersionID') or 0):
            latest[tid] = it
    print('contribution rows:', len(items), 'unique transactions:', len(latest), 'search total:', total)
    print('filer types:', Counter(it.get('filerTypeCode') for it in latest.values()).most_common())
    print('subtype x source type:', Counter((it.get('transactionSubTypeDescription'), it.get('transactionSourceTypeCode'))
                                            for it in latest.values()).most_common(40))

    agg = {}
    stats = Counter()
    through = None
    for it in latest.values():
        g = it.get('filerRegistrationGuid')
        c = reg.get(g)
        off = office_of((c or {}).get('office'))
        if not off:
            stats['not a state legislative/statewide candidate committee'] += 1
            continue
        d = pdate(it.get('transactionDate'))
        if not d or d < CYCLE_FROM or d > today:
            stats['outside cycle'] += 1
            continue
        sub = it.get('transactionSubTypeDescription') or ''
        if re.search(r'loan|refund|interest', sub, re.I):
            stats['loan/refund excluded'] += 1
            continue
        amt = float(it.get('transactionAmount') or 0)
        if amt <= 0:
            continue
        src = SOURCE_TYPES.get((it.get('transactionSourceTypeCode') or '').strip(), (it.get('transactionSourceTypeCode') or '').strip())
        who = (it.get('sourceName') or '').strip()
        a = agg.get(g)
        if a is None:
            a = agg[g] = {'c': c, 'office': off, 'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float),
                          'gname': {}}
        ln = norm(c.get('lastName')).split()
        fn = norm(c.get('firstName')).split()
        wt = set(norm(who).split())
        is_cand = bool(ln and fn and ln[-1] in wt and fn[0] in wt)
        group = None
        s = src.upper()
        if 'SELF' in s or ('CANDIDATE' in s and is_cand):
            kind = 'self'
        elif 'INDIVIDUAL' in s:
            kind = 'individuals'
        elif 'PARTY' in s:
            kind = 'party'
            group = who
        elif re.search(r'BUSINESS|GROUP|ORGANIZATION|PAC|COMMITTEE|CANDIDATE', s):
            kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
            group = who
        else:
            kind = 'other'
            if who and not likely_person(who):
                group = who
                kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
        # Transfers from the candidate's own committees (a committee named for the candidate) are skipped.
        if group and is_cand and re.search(r'\b(FOR|ELECT|COMMITTEE|FRIENDS|CAMPAIGN)\b', who, re.I):
            stats['own-committee transfer skipped'] += 1
            continue
        if group and likely_person(group):
            stats['group name withheld (person-like)'] += 1
            group = None
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        if group:
            k = norm(group)
            a['groups'][k] += amt
            a['gname'].setdefault(k, ' '.join(group.split()))
        if through is None or d > through:
            through = d
    print('stats:', dict(stats))

    filers = []
    for g, a in agg.items():
        c = a['c']
        dist = None
        if a['office'] in ('State Senate', 'State House'):
            m = re.search(r'\(([^)]+)\)|[-:]\s*([A-Z][A-Za-z .-]*\d*(?:-\d+)?)\s*$', c.get('office') or '')
            dist = (m.group(1) or m.group(2)).strip() if m else None
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': cand_name(c), 'office': a['office'], 'district': dist,
            'committee': (c.get('filerName') or '').strip(), 'committee_id': str(c.get('entityID') or ''),
            'party': c.get('party') or None,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][k], 'amt': round(v, 2)} for k, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (ORDER.index(f['office']), f['district'] or '', -f['total']))
    out = {
        'st': 'VT', 'source': 'Vermont Secretary of State, Campaign Finance System', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions reported to candidate committees for state legislative and statewide offices, from '
                  'the Secretary of State campaign finance system public contribution search (as filed). Excludes '
                  'loans and refunds. Contributions of $100 or less need not be itemized and are counted as '
                  '"other" when no contributor type is given.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'VT.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': NREQ,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
