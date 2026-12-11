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
MAX_WINDOW = 9500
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
# Contributor type codes as the site's contribution search returns them ('' = no type given, e.g. small unitemized).
SOURCE_TYPES = {'TIND': 'INDIVIDUAL', 'TSELF': 'SELF', 'TCAN': 'CANDIDATE', 'TPP': 'PARTY', 'TPAC': 'PAC',
                'TLLPAC': 'PAC', 'TBSN': 'BUSINESS'}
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


# Same rule as the workflow's privacy gate (scripts/money/vt_privacy.py), applied here first so a
# questionable name is dropped rather than published.
PG_ORG = re.compile(r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|CORP|CORPORATION|COMPANY|CO|UNION|"
                 r"ASSOCIATION|ASSN|PARTY|FUND|COUNCIL|FEDERATION|LOCAL|FOUNDATION|LEAGUE|COALITION|ALLIANCE|CAUCUS|"
                 r"BANK|HOSPITAL|NETWORK|AFL-CIO|SEIU|IBEW|NEA|AFT|INSTITUTE|SOCIETY|CHAMBER|COOPERATIVE|CO-OP|"
                 r"REALTORS|INDUSTRIES|ENTERPRISES|HOLDINGS|SERVICES|GROUP|PARTNERS|PARTNERSHIP|DEMOCRATS|"
                 r"REPUBLICANS|DEMOCRATIC|REPUBLICAN|PROGRESSIVE|GOP|VERMONT|VERMONTERS|NATIONAL|AMERICAN|AMERICA|"
                 r"FARM|FARMS|ENERGY|POWER|INSURANCE|HEALTH|SYSTEMS|CONSULTING|MANAGEMENT|SOLUTIONS|UTILITIES|"
                 r"CAPITAL|PROJECT|ACTION|CLUB|VICTORY|ORGANIZATION|BROTHERHOOD|TEAMSTERS|CONTRACTORS|BUILDERS|FIRM)\b",
                 re.I)
PG_WEAK = re.compile(r"\b(LLC|PLLC|PC|PA|LLP|INC|LTD|CO|FIRM)\b\.?", re.I)
PG_TRUST = re.compile(r"\b(PG_TRUST|REVOCABLE|IRREVOCABLE|LIVING|FAMILY|ESTATE|PG_TRUSTEE)\b", re.I)
PG_HONOR = re.compile(r"\b(MR|MRS|MS|DR|JR|SR|II|III|IV|ESQ|MD|DDS|CPA)\b\.?", re.I)


def privacy_flag(name):
    n = ' '.join((name or '').replace('&', ' and ').split())
    if not n or not PG_ORG.search(n):
        return 'no organization word'
    strong = PG_ORG.search(PG_WEAK.sub(' ', PG_TRUST.sub(' ', n)))
    if PG_TRUST.search(n) and not strong:
        return 'personal trust'
    if not strong:
        core = [w for w in re.split(r"[\s,.]+", PG_WEAK.sub(' ', n)) if w]
        if len(core) <= 3:
            return 'one-person practice'
    if PG_HONOR.search(n) and not strong:
        return 'title or suffix'
    if re.fullmatch(r"[A-Za-z'-]+,\s*[A-Za-z'.-]+(\s+[A-Za-z]\.?)?", n):
        return 'Last, First pattern'
    return None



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
    return bool(privacy_flag(n))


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


def load_roster(root):
    """Sitting Vermont legislators from this site's own roster (index.html LEGN): list of (office, code, first, last)."""
    out = []
    try:
        s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
        m = re.search(r"const LEGN=JSON\.parse\('(.*?)'\);", s)
        raw = re.sub(r"\\(.)", lambda x: x.group(1) if x.group(1) in "\\'\"" else '\\' + x.group(1), m.group(1))
        d = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        print('site roster not readable:', type(e).__name__, e)
        return out
    for k, v in d.items():
        if k[1:3] != '50' or not v or v == 'Vacant':
            continue
        off = 'State Senate' if k[0] == 'U' else 'State House'
        for nm in v.split(';'):
            t = [x for x in norm(re.sub(r'"[^"]*"|\([^)]*\)', ' ', nm)).split() if x not in ('JR', 'SR', 'II', 'III', 'IV')]
            if len(t) >= 2:
                out.append((off, k[3:], t[0], t[-1], set(t)))
    print('sitting Vermont legislators in site roster:', len(out))
    return out


def roster_district(roster, office, c):
    """The roster district code (as the site keys it, e.g. 'CHC' or 'A-1') for a filer who is a sitting member."""
    last = [x for x in norm(c.get('lastName')).split() if x not in ('JR', 'SR', 'II', 'III', 'IV')]
    first = norm(c.get('firstName')).split()
    if not last or not first:
        return None
    for test in (lambda f, l, al: l == last[-1] and f == first[0],
                 lambda f, l, al: l == last[-1] and f[:1] == first[0][:1],
                 lambda f, l, al: last[-1] in al and first[0] in al):
        hits = {code for off, code, f, l, al in roster if off == office and test(f, l, al)}
        if len(hits) == 1:
            return hits.pop()
        if len(hits) > 1:
            return None
    return None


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
    party_by_entity = {}
    for c in sorted(cands, key=lambda c: c.get('electionYear') or 0):
        p = (c.get('party') or '').strip()
        if p and p.upper() not in ('NON-PARTISAN', 'NONPARTISAN'):
            party_by_entity[c.get('entityID')] = p
    print('candidate registrations:', len(reg), 'of', ctotal)
    print('offices (type, office):', [k for k, _ in offices.most_common(80) if k[0] != 'Local'])
    leg_sample = [(c.get('office'), c.get('town'), c.get('electionYear'), c.get('officeType'), c.get('officeID'))
                  for c in cands if office_of(c.get('office')) in ('State Senate', 'State House')][:8]
    print('legislative registration fields sample (office, town, year, type, id):', leg_sample)

    # 2) Contributions dated on or after the cycle start (public Contributions search).
    # The search returns at most 10,000 rows per query, so it is run one date window at a time
    # (a month, split further when a window holds more than MAX_WINDOW rows).
    items, total = [], 0
    windows = []
    d0 = dt.date(2025, 1, 1)
    end = dt.date.today()
    while d0 <= end:
        nxt = (d0.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        windows.append((d0, min(nxt - dt.timedelta(days=1), end)))
        d0 = nxt
    while windows:
        a0, a1 = windows.pop(0)
        filt = dict(base, transactionTypeCode='TCON', fromDate=a0.strftime('%m/%d/%Y'), toDate=a1.strftime('%m/%d/%Y'))
        probe = post('PublicTransactionDetails/GetContributionsDetails', dict(filt, pageNumber=1, pageSize=1))
        n = (probe.get('data') or {}).get('totalItems') or 0
        if n > MAX_WINDOW and a1 > a0:
            mid = a0 + (a1 - a0) // 2
            windows[:0] = [(a0, mid), (mid + dt.timedelta(days=1), a1)]
            continue
        if n > MAX_WINDOW:
            print(f'  WARNING: {a0} alone has {n} rows; only the first {MAX_WINDOW} are read')
        print(f'window {a0}..{a1}: {n} rows', flush=True)
        if n:
            got, _ = paged('PublicTransactionDetails/GetContributionsDetails', filt, 2500)
            items += got
        total += n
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

    roster = load_roster(root)
    filers, unplaced = [], 0
    for g, a in agg.items():
        c = a['c']
        dist = None
        if a['office'] in ('State Senate', 'State House'):
            dist = roster_district(roster, a['office'], c)
            if dist is None:
                unplaced += 1
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': cand_name(c), 'office': a['office'], 'district': dist,
            'committee': (c.get('filerName') or '').strip(), 'committee_id': str(c.get('entityID') or ''),
            'party': party_by_entity.get(c.get('entityID')) or (None if (c.get('party') or '').upper() in ('NON-PARTISAN', '') else c.get('party')),
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][k], 'amt': round(v, 2)} for k, v in top],
            'src': None,
        })
    print('legislative filers not matched to a sitting member (district left empty):', unplaced)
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
