#!/usr/bin/env python3
"""Massachusetts state campaign money, from the Office of Campaign and Political Finance (OCPF).

Source: OCPF's public data API, https://api.ocpf.us (no login, no key; its developer guide says
"Authentication: None required" and asks callers to "Add reasonable delays between bulk requests").
Uses the same public calls the www.ocpf.us site makes:
  /filers/listings/C            candidate committees, with office held / sought and incumbency
  /search/items                 a committee's receipts (search category A), dated 2025-01-01 on
  /filer/{cpfId}                a committee's party affiliation
Scope: committees of sitting state legislators and statewide officers, plus every active
committee seeking a statewide office (OCPF records party as filed by the committee).

Writes data/state_money/MA.json: per committee, the cycle total and the top committee / union /
association donors. Individual (person) donor names are never written or printed.

Standard library only. Run: python3 -I scripts/money/ma.py <repo root>
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

PAGE = 'https://www.ocpf.us/'
API = 'https://api.ocpf.us'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 2.0
PAGE_SIZE = 5000
MAX_REQ = 450
NREQ = 0

OFFICES = {'Governor': 'Governor', 'Lieutenant Governor': 'Lieutenant Governor',
           'Attorney General': 'Attorney General', 'Secretary of State': 'Secretary of State',
           'Treasurer of the Commonwealth': 'Treasurer', 'Treasurer': 'Treasurer', 'Auditor': 'Auditor'}
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Auditor',
         'State Senate', 'State House']
# OCPF receipt record types (search category A). Loans, interest, savings transfers and other
# non-contribution receipts are left out of totals.
INDIV = {201, 220, 401, 420}
COMMITTEE = {202, 402}
UNION = {203, 403}
OTHER = {210}
SKIP = {204, 205, 206, 207, 299, 404}

PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN|GREEN-RAINBOW)\b", re.I)
PARTY_CMTE = re.compile(r"\b(STATE|TOWN|CITY|WARD|COUNTY)\s+(DEMOCRATIC\s+|REPUBLICAN\s+)?COMMITTEE\b", re.I)

# Same rule as the workflow's privacy gate (scripts/money/ma_privacy.py), applied here first so a
# questionable name is dropped rather than published.
PG_ORG = re.compile(r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|CORP|CORPORATION|COMPANY|CO|UNION|"
                    r"ASSOCIATION|ASSN|PARTY|FUND|COUNCIL|FEDERATION|LOCAL|FOUNDATION|LEAGUE|COALITION|ALLIANCE|CAUCUS|"
                    r"BANK|HOSPITAL|NETWORK|AFL-CIO|SEIU|IBEW|NEA|AFT|INSTITUTE|SOCIETY|CHAMBER|COOPERATIVE|CO-OP|"
                    r"REALTORS|INDUSTRIES|ENTERPRISES|HOLDINGS|SERVICES|GROUP|PARTNERS|PARTNERSHIP|DEMOCRATS|"
                    r"REPUBLICANS|DEMOCRATIC|REPUBLICAN|PROGRESSIVE|GOP|MASSACHUSETTS|COMMONWEALTH|NATIONAL|AMERICAN|AMERICA|"
                    r"FARM|FARMS|ENERGY|POWER|INSURANCE|HEALTH|SYSTEMS|CONSULTING|MANAGEMENT|SOLUTIONS|UTILITIES|"
                    r"CAPITAL|PROJECT|ACTION|CLUB|VICTORY|ORGANIZATION|BROTHERHOOD|TEAMSTERS|CONTRACTORS|BUILDERS|FIRM)\b",
                    re.I)
PG_WEAK = re.compile(r"\b(LLC|PLLC|PC|PA|LLP|INC|LTD|CO|FIRM)\b\.?", re.I)
PG_TRUST = re.compile(r"\b(TRUST|REVOCABLE|IRREVOCABLE|LIVING|FAMILY|ESTATE|TRUSTEE)\b", re.I)
PG_HONOR = re.compile(r"\b(MR|MRS|MS|DR|JR|SR|II|III|IV|ESQ|MD|DDS|CPA)\b\.?", re.I)


def privacy_flag(name):
    n = ' '.join((name or '').replace('&', ' and ').split())
    if not n or not PG_ORG.search(n):
        return True
    strong = PG_ORG.search(PG_WEAK.sub(' ', PG_TRUST.sub(' ', n)))
    if PG_TRUST.search(n) and not strong:
        return True
    if not strong:
        core = [w for w in re.split(r"[\s,.]+", PG_WEAK.sub(' ', n)) if w]
        if len(core) <= 3:
            return True
    if PG_HONOR.search(n) and not strong:
        return True
    if re.fullmatch(r"[A-Za-z'-]+,\s*[A-Za-z'.-]+(\s+[A-Za-z]\.?)?", n):
        return True
    return False


def get(path, tries=4, **q):
    global NREQ
    if NREQ >= MAX_REQ:
        raise RuntimeError('request budget used up')
    u = API + path + ('?' + urllib.parse.urlencode(q) if q else '')
    for i in range(tries):
        time.sleep(PAUSE)
        NREQ += 1
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'application/json'}),
                                       timeout=180)
            return json.loads(r.read().decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                print('stopping: HTTP', e.code, 'for', path)
                sys.exit(1)
            err = e
        except Exception as e:      # timeouts, resets
            err = e
        time.sleep(10 * (i + 1))
    raise RuntimeError(f'{path}: {err}')


def receipts(cpf, end):
    """All category-A receipts of one committee in the cycle. Kept in memory only."""
    q = dict(SearchTypeCategory='A', StartDate='01/01/2025', EndDate=end, FilerCpfId=cpf, withSummary='true',
             PageSize=PAGE_SIZE)
    first = get('/search/items', StartIndex=0, **q)
    items = list(first.get('items') or [])
    count = int((first.get('summary') or {}).get('count') or 0)
    seen = {i.get('id') for i in items}
    # StartIndex may be a row offset or a page number; find out from the second page.
    mode, k = None, 1
    while len(seen) < count and k < 60:
        start = k * PAGE_SIZE if mode != 'page' else k
        page = get('/search/items', StartIndex=start, **q).get('items') or []
        new = [i for i in page if i.get('id') not in seen]
        if not new:
            if mode is None:
                mode = 'page'
                continue
            break
        if mode is None:
            mode = 'offset'
        items += new
        seen.update(i.get('id') for i in new)
        k += 1
    return items, count, float((first.get('summary') or {}).get('total') or 0)


def iso(s):
    s = (s or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return m.group(0)
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    return f'{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}' if m else ''


def norm(s):
    return re.sub(r'[^a-z]', '', (s or '').lower())


def office_of(desc):
    kind, _, rest = (desc or '').partition(',')
    rest = rest.strip()
    if kind == 'House':
        return 'State House', rest
    if kind == 'Senate':
        return 'State Senate', rest
    if kind == 'Statewide':
        return OFFICES.get(rest), None
    return None, None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today()
    end = today.strftime('%m/%d/%Y')
    listing = get('/filers/listings/C', Category='C', ExcludeClosed='true')
    picked = []
    for f in listing:
        held, hd = office_of(f.get('officeHeld'))
        sought, sd = office_of(f.get('officeSought'))
        if held and f.get('isIncumbent'):
            picked.append((f, held, hd))
        elif sought in OFFICES.values() and f.get('isActive'):
            picked.append((f, sought, sd))
    print('committees in scope', len(picked), Counter(o for _, o, _ in picked))

    filers, latest, dropped, skipped_rows = [], '', 0, Counter()
    why = Counter()
    limit = int(os.environ.get('MA_LIMIT') or 0)
    if limit:
        picked = picked[:limit]
    for f, office, district in picked:
        cpf = f['cpfId']
        items, count, _ = receipts(cpf, end)
        why['items'] += len(items)
        if items and why['shown'] < 2:
            why['shown'] += 1
            it0 = items[0]
            print('sample row format: recordTypeId', repr(it0.get('recordTypeId')), 'amount', repr(it0.get('amount')),
                  'date', repr(it0.get('date')), 'summary count', count)
        fn, ln = norm(f.get('firstName')), norm(f.get('lastName'))
        bt = defaultdict(float)
        n = 0
        groups = defaultdict(float)
        for it in items:
            rt = it.get('recordTypeId')
            try:
                a = str(it.get('amount') or '0').replace('$', '').replace(',', '').strip()
                amt = -float(a.strip('()')) if a.startswith('(') else float(a)
            except (ValueError, TypeError):
                why['bad amount'] += 1
                continue
            d = iso(it.get('date'))
            if d and d < CYCLE_FROM:
                why['before cycle'] += 1
                continue
            if rt in SKIP or rt is None:
                skipped_rows[rt] += 1
                continue
            if it.get('contributorCpfId') == cpf:
                why['same committee'] += 1
                continue                         # money moved within the same committee
            latest = max(latest, d)
            n += 1
            if rt in INDIV:
                if ln and norm(it.get('lastName')) == ln and fn and norm(it.get('firstName'))[:3] == fn[:3]:
                    bt['self'] += amt
                else:
                    bt['individuals'] += amt
                continue
            if rt in OTHER:
                bt['other'] += amt
                continue
            name = ' '.join((it.get('fullNameReverse') or '').split())
            if rt in COMMITTEE and (PARTY_RE.search(name) or PARTY_CMTE.search(name)):
                bt['party'] += amt
            elif rt in COMMITTEE or rt in UNION:
                bt['pacs_orgs'] += amt
            else:
                bt['other'] += amt
                continue
            if name:
                groups[name] += amt
        total = round(sum(bt.values()), 2)
        if not n:
            continue
        top = []
        for name, amt in sorted(groups.items(), key=lambda x: -x[1]):
            if privacy_flag(name):
                dropped += 1
                continue
            top.append({'n': name, 'amt': round(amt, 2)})
            if len(top) == 5:
                break
        filers.append({
            'cand': ' '.join(x for x in (f.get('firstName'), f.get('lastName')) if x) or f.get('filerName'),
            'office': office, 'district': district or None,
            'committee': f.get('committeeName') or f.get('filerName'), 'committee_id': str(cpf),
            'party': None, 'total': total, 'n_contrib': n,
            'by_type': {k: round(bt.get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': top, 'src': None})
    # Party as filed, for as many committees as the request budget allows (largest first).
    for x in sorted(filers, key=lambda x: -x['total']):
        if NREQ >= MAX_REQ - 2:
            break
        info = get('/filer/%s' % x['committee_id'])
        party = ' '.join((info.get('partyAffiliation') or '').split()) or None
        x['party'] = None if party and party.lower() in ('n/a', 'none') else party
    filers.sort(key=lambda x: (ORDER.index(x['office']), -x['total']))
    out = {
        'st': 'MA', 'source': 'Massachusetts Office of Campaign and Political Finance (OCPF)', 'src': PAGE,
        'through': latest or today.isoformat(), 'cycle_from': CYCLE_FROM,
        'notes': ('Receipts dated 2025-01-01 on, from OCPF public data (api.ocpf.us, no login), for the committees '
                  'of sitting state legislators and statewide officers and of every active committee seeking a '
                  'statewide office; legislative challengers are not included. Totals count contributions '
                  '(individual, committee, union/association, unitemized, in-kind); loans, bank interest, savings '
                  'transfers and other non-contribution receipts are left out. "self" is the candidate\'s own '
                  'contributions to their committee as itemized; candidate loans are not counted. "party" is money '
                  'from party committees. Top groups are committee, union and association donors only; individual '
                  'donors are never listed. Party is as filed with OCPF.'),
        'filers': filers}
    path = os.path.join(root, 'data', 'state_money', 'MA.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    print('skipped receipt rows by record type', dict(skipped_rows))
    print('row checks', dict(why))
    print('names dropped by the privacy rule', dropped)
    print(json.dumps({'filers': len(filers), 'through': out['through'], 'requests': NREQ,
                      'by_office': dict(Counter(x['office'] for x in filers)),
                      'total_raised': round(sum(x['total'] for x in filers), 2)}))


if __name__ == '__main__':
    main()
