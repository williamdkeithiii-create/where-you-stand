#!/usr/bin/env python3
"""Rhode Island state campaign money, from the Rhode Island Board of Elections Campaign Finance
Electronic Reporting and Tracking System (ERTS) public site.

Source: https://www.ricampaignfinance.com/RIPublic/Contributions.aspx (public, no login; linked from
the Board of Elections' campaign finance public information page). The public Contributions search
needs an organization (or a donor or employer name), so this script does what a visitor does, one
committee at a time and politely: list the candidate organizations registered for each state office,
pick each sitting legislator's and statewide officer's organization (and every active organization
for a statewide office), search its receipts dated 2025-01-01 on, and read the report's rows.

Writes data/state_money/RI.json: per committee, the cycle total and the top PAC / party donors.
Individual (person) donor names are never written or printed.

Standard library only. Run: python3 -I scripts/money/ri.py <repo root>
"""
import datetime as dt
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

PAGE = 'https://www.ricampaignfinance.com/RIPublic/Contributions.aspx'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 2.0
MAX_REQ = 520
NREQ = 0
OFFICES = [('1', 'Governor'), ('2', 'Lieutenant Governor'), ('3', 'Secretary of State'), ('5', 'Attorney General'),
           ('4', 'Treasurer'), ('6', 'State Senate'), ('7', 'State House')]
PARTIES = [('2', 'Democratic'), ('5', 'Republican'), ('6', 'Unaffiliated')]
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer',
         'State Senate', 'State House']

# Same rule as the workflow's privacy gate (scripts/money/ri_privacy.py), applied here first so a
# questionable name is dropped rather than published.
PG_ORG = re.compile(r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|CORP|CORPORATION|COMPANY|CO|UNION|"
                    r"ASSOCIATION|ASSN|PARTY|FUND|COUNCIL|FEDERATION|LOCAL|FOUNDATION|LEAGUE|COALITION|ALLIANCE|CAUCUS|"
                    r"BANK|HOSPITAL|NETWORK|AFL-CIO|SEIU|IBEW|NEA|AFT|INSTITUTE|SOCIETY|CHAMBER|COOPERATIVE|CO-OP|"
                    r"REALTORS|INDUSTRIES|ENTERPRISES|HOLDINGS|SERVICES|GROUP|PARTNERS|PARTNERSHIP|DEMOCRATS|"
                    r"REPUBLICANS|DEMOCRATIC|REPUBLICAN|PROGRESSIVE|GOP|RHODE|NATIONAL|AMERICAN|AMERICA|"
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


OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def fetch(url, data=None, tries=2):
    global NREQ
    if NREQ >= MAX_REQ:
        raise RuntimeError('request budget used up')
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    err = None
    for i in range(tries):
        time.sleep(PAUSE)
        NREQ += 1
        try:
            r = OP.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA}), timeout=180)
            return r.geturl(), r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                print('stopping: HTTP', e.code)
                sys.exit(1)
            err = e
        except Exception as e:
            err = e
        time.sleep(30 * (i + 1))     # the site sometimes answers 522 (origin busy); give it time
    raise RuntimeError(str(err))


def fields(t):
    f = {}
    for m in re.finditer(r'<input([^>]*)>', t, re.I):
        a = m.group(1)
        n = re.search(r'name="([^"]+)"', a)
        v = re.search(r'value="([^"]*)"', a)
        ty = re.search(r'type="([^"]+)"', a)
        if not n:
            continue
        ty = ty.group(1).lower() if ty else 'text'
        if ty in ('submit', 'button', 'image'):
            continue
        if ty in ('radio', 'checkbox') and 'checked' not in a:
            continue
        f[n.group(1)] = html.unescape(v.group(1)) if v else ''
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', t, re.S | re.I):
        s = (re.search(r'<option[^>]*selected[^>]*value="([^"]*)"', m.group(2)) or
             re.search(r'<option[^>]*value="([^"]*)"', m.group(2)))
        f[m.group(1)] = s.group(1) if s else ''
    return f


def cells(row):
    return [' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', c)).split())
            for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row, re.S | re.I)]


def org_rows(t):
    out = []
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S | re.I):
        m = re.search(r"__doPostBack\('(dgdOrgSearchResults\$ctl\d+\$lnkOrgID)'", r)
        if m:
            c = cells(r)
            out.append({'ctl': m.group(1), 'name': c[0], 'status': c[-1]})
    return out


def norm(s):
    return re.sub(r'[^a-z ]', '', (s or '').lower().replace('-', ' ')).split()


def same_person(a, b):
    """a, b: names. Same last word and the first names agree on their first letter."""
    x, y = norm(a), norm(b)
    if not x or not y or x[-1] != y[-1]:
        return False
    return x[0][:1] == y[0][:1]


def money(s):
    s = (s or '').replace('$', '').replace(',', '').strip()
    neg = s.startswith('(') and s.endswith(')')
    try:
        v = float(s.strip('()'))
    except ValueError:
        return None
    return -v if neg else v


def iso(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    return f'{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}' if m else ''


def kind(t):
    t = (t or '').lower()
    if 'loan' in t or 'interest' in t or 'refund' in t:
        return None
    if 'party' in t:
        return 'party'
    if 'pac' in t:
        return 'pacs_orgs'
    if 'individual' in t:
        return 'individuals'
    return 'other'


def report_rows(t):
    grid = re.search(r'<table[^>]*id="dgrContribution"(.*?)</table>', t, re.S)
    if not grid:
        return None, []
    rows, head = [], None
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', grid.group(1), re.S | re.I):
        c = cells(tr)
        if head is None and 'Amount' in c and 'Type' in c:
            head = c
            continue
        if head and len(c) == len(head) and '_showdetails' in tr:
            rows.append(dict(zip(head, c)))
    return head, rows


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today()
    with open(os.path.join(root, 'scripts', 'money', 'ri_officials.json')) as fh:
        officials = json.load(fh)
    sitting = [(k, n.strip()) for k, v in officials['legislators'].items() for n in v.split(';')
               if n.strip() and n.strip().lower() != 'vacant']
    statewide = officials.get('statewide', [])

    u, t = fetch(PAGE)
    f = fields(t)
    f['lnkSearchOrg'] = 'Use All Organizations'
    u, t = fetch(PAGE, f)
    base = t
    pickers, party_of = {}, {}
    for code, office in OFFICES:
        f = fields(base)
        f.update({'lstOffice': code, 'lstDisplayResults': 'All', 'lnkSubSearchOrg': 'Search', 'lstParty': '0'})
        u, t = fetch(PAGE, f)
        pickers[code] = t
        for pc, pname in PARTIES:
            f = fields(base)
            f.update({'lstOffice': code, 'lstDisplayResults': 'All', 'lnkSubSearchOrg': 'Search', 'lstParty': pc})
            u, tp = fetch(PAGE, f)
            for r in org_rows(tp):
                party_of[(code, r['name'])] = pname
        print('office', office, 'organizations listed', len(org_rows(t)))

    chosen, unmatched, leg_names = [], [], set()
    for code, office in OFFICES[5:]:
        orgs = org_rows(pickers[code])
        pre = 'U44' if office == 'State Senate' else 'L44'
        for key, name in sitting:
            if not key.startswith(pre):
                continue
            hits = [o for o in orgs if same_person(o['name'], name)]
            act = [o for o in hits if o['status'].lower() == 'active'] or hits[:1]
            if not act:
                unmatched.append(key)
            for o in act[:1]:
                chosen.append((code, office, str(int(key[3:])), o))
                leg_names.add(o['name'])
    # Statewide: the sitting officer's organization, and every active organization listed for exactly one
    # statewide office (an organization listed under several statewide offices, with no sitting officer to
    # say which, is left out, since the list does not say which office it now seeks). Sitting legislators'
    # organizations are counted once, under their seat.
    where = defaultdict(list)
    for code, office in OFFICES[:5]:
        for o in org_rows(pickers[code]):
            where[o['name']].append((code, office, o))
    ambiguous = 0
    for name, places in where.items():
        if name in leg_names or re.search(r'\bTEST\b', name, re.I):
            continue
        sw = [(c, off, o) for c, off, o in places if any(x['role'] == off and same_person(name, x['n']) for x in statewide)]
        if sw:
            chosen.append((sw[0][0], sw[0][1], None, sw[0][2]))
            continue
        act = [(c, off, o) for c, off, o in places if o['status'].lower() == 'active']
        if len({off for _, off, _ in act}) == 1:
            chosen.append((act[0][0], act[0][1], None, act[0][2]))
        elif act:
            ambiguous += 1
    print('active statewide organizations left out as listed under several offices', ambiguous)
    print('organizations to read', len(chosen), Counter(c[1] for c in chosen), 'sitting legislators without an organization',
          len(unmatched))

    filers, latest, dropped, failed = [], '', 0, 0
    for code, office, district, o in chosen:
        try:
            f = fields(pickers[code])
            f['__EVENTTARGET'] = o['ctl']
            f['__EVENTARGUMENT'] = ''
            u, t = fetch(PAGE, f)
            f = fields(t)
            for k in list(f):
                if k.startswith('lnk'):
                    f.pop(k)
            f.update({'txtDateFrom': '01/01/2025', 'txtDateTo': today.strftime('%m/%d/%Y'), 'lstContributionType': '0',
                      'btnSearch': 'Search'})
            u, t = fetch(PAGE, f)
            if 'TransactionReport' not in u:
                failed += 1
                continue
            head, rows = report_rows(t)
            if re.search(r"__doPostBack\('dgrContribution\$ctl\d+\$ctl\d+'", t):     # more than one page
                f = fields(t)
                for k in list(f):
                    if k.startswith('btn'):
                        f.pop(k)
                f.update({'__EVENTTARGET': 'ddlRptChoices', '__EVENTARGUMENT': '', 'ddlRptChoices': '0'})
                u2, t2 = fetch(u, f)
                head, rows = report_rows(t2)
        except RuntimeError as e:
            print('could not read one organization (', office, '):', str(e)[:60])
            failed += 1
            continue
        bt, groups, n = defaultdict(float), defaultdict(float), 0
        for r in rows:
            amt = money(r.get('Amount'))
            d = iso(r.get('Receipt Date'))
            k = kind(r.get('Type'))
            if amt is None or k is None or (d and d < CYCLE_FROM):
                continue
            donor = ' '.join((r.get('Donor') or '').split())
            if k == 'individuals' and donor and same_person(donor if ',' not in donor else
                                                            ' '.join(donor.split(',', 1)[::-1]), o['name']):
                k = 'self'
            n += 1
            bt[k] += amt
            latest = max(latest, d)
            if k in ('pacs_orgs', 'party') and donor:
                groups[donor] += amt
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
            'cand': o['name'], 'office': office, 'district': district, 'committee': o['name'], 'committee_id': None,
            'party': party_of.get((code, o['name'])), 'total': round(sum(bt.values()), 2), 'n_contrib': n,
            'by_type': {k: round(bt.get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': top, 'src': None})
    filers.sort(key=lambda x: (ORDER.index(x['office']), -x['total']))
    out = {
        'st': 'RI', 'source': 'Rhode Island Board of Elections, Campaign Finance (ERTS public site)', 'src': PAGE,
        'through': latest or today.isoformat(), 'cycle_from': CYCLE_FROM,
        'notes': ('Receipts dated 2025-01-01 on, read from the Board of Elections public Contributions search one '
                  'committee at a time, for the committees of sitting state legislators and statewide officers and of '
                  'every active committee registered for a statewide office; legislative challengers are not included. '
                  'Loans, interest and refunds are left out. Aggregate (unitemized) and in-kind receipts are counted '
                  'by donor type. "self" is the candidate\'s own itemized contributions. Top groups are PAC and party '
                  'donors only; individual donors are never listed. Party is the party the site lists the '
                  'organization under. District numbers come from the official legislator list.'),
        'filers': filers}
    path = os.path.join(root, 'data', 'state_money', 'RI.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    print('organizations that could not be read', failed)
    print('names dropped by the privacy rule', dropped)
    print(json.dumps({'filers': len(filers), 'through': out['through'], 'requests': NREQ,
                      'by_office': dict(Counter(x['office'] for x in filers)),
                      'total_raised': round(sum(x['total'] for x in filers), 2)}))


if __name__ == '__main__':
    main()
