#!/usr/bin/env python3
"""Florida state campaign money, from the Florida Division of Elections campaign finance database.

Source page: https://dos.fl.gov/elections/candidates-committees/campaign-finance/campaign-finance-database/
Query form:  https://dos.elections.myflorida.com/campaign-finance/contributions/
  (public query form; "Return Results in a Tab Delimited Text File" option; no login, terms box or CAPTCHA)
Candidate list: https://dos.elections.myflorida.com/candidates/downloadcanlist.asp (tab-delimited download)

Florida publishes no free bulk contribution file (the full database is only by request), so this script
asks the public query form for one tab-delimited export per election and office (state legislative and
statewide executive candidates only), one request at a time, a few seconds apart, contributions on or
after 2025-01-01. Candidate districts and party come from the official candidate list download.

Writes data/state_money/FL.json: per candidate campaign account, the cycle total and the top organization /
PAC / party donors. Individual (person) donor names are never written or printed; candidate addresses,
phones, e-mails and treasurer names in the candidate list are read into memory only and never written.

Standard library only. Run: python3 -I scripts/money/fl.py <repo root>
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

PAGE = 'https://dos.fl.gov/elections/candidates-committees/campaign-finance/campaign-finance-database/'
BASE = 'https://dos.elections.myflorida.com'
FORM = BASE + '/campaign-finance/contributions/'
CANFORM = BASE + '/candidates/downloadcanlist.asp'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
CYCLE_FROM = '2025-01-01'

# Elections whose candidates can hold cycle money (2025 on). Specials: query all offices (small) and keep
# only state legislative / statewide accounts.
GENERAL = ['20261103-GEN', '20281107-GEN', '20301105-GEN']
OLDGEN = ['20241105-GEN']  # 2024 accounts: only money received on or after 2025-01-01
OFFICES = {'GOV': 'Governor', 'LTG': 'Lieutenant Governor', 'ATG': 'Attorney General', 'CFO': 'Chief Financial Officer',
           'AGR': 'Commissioner of Agriculture', 'SEC': 'Secretary of State', 'EDU': 'Commissioner of Education',
           'CMP': 'Comptroller', 'TRE': 'Treasurer', 'STS': 'State Senate', 'STR': 'State House'}
QUERY_OFFICES = ['GOV', 'ATG', 'CFO', 'AGR', 'STS', 'STR']

# Clear organization words, then weaker words that can also be surnames or a one-person business form.
STRONG_RE = re.compile(
    r"\b(PAC|COMMITTEE|COMMITTE|CMTE|COMM|INC|INCORPORATED|LLC|L\.L\.C|LLP|LTD|PLLC|PLC|LLLP|UNION|ASSOCIATION|ASSN|"
    r"PARTY|CORP|CORPORATION|COMPANY|COMPANIES|FUND|COUNCIL|FEDERATION|BROTHERHOOD|CLUB|CAUCUS|"
    r"PARTNERSHIP|FOUNDATION|COALITION|INSTITUTE|HOLDINGS|ENTERPRISES|SERVICES|ORGANIZATION|DEMOCRATIC|"
    r"DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|AFL-CIO|SEIU|IBEW|TEAMSTERS|FLORIDA|FLORIDIANS|INDUSTRIES|SYSTEMS|"
    r"SOLUTIONS|MANAGEMENT|PROPERTIES|DEVELOPMENT|INVESTMENTS|CONSULTING|HOSPITAL|INSURANCE|"
    r"INTERNATIONAL|NATIONAL|ASSOCIATES|RESTAURANTS?|REALTY|CONSTRUCTION|ENERGY|TECHNOLOGIES|PHARMACY|"
    r"PHARMACEUTICALS?|MEDICAL|UNIVERSITY|TRIBE|SEMINOLE|LAW FIRM|LAW GROUP|FIREFIGHTERS|"
    r"WORKERS|EMPLOYEES|CONSERVATIVES|PROGRESS|COMMUNITIES|BANK|LOCAL \#?\d+)\b", re.I)
WEAK_RE = re.compile(
    r"\b(CO|LP|GROUP|PARTNERS|TRUST|ALLIANCE|LEAGUE|SOCIETY|CENTER|HEALTH|AMERICA|AMERICAN|USA|POWER|"
    r"VICTORY|FRIENDS|CITIZENS|ACTION|CHURCH|LOCAL|ASSOC|PC|PA|P\.\s?A)\b\.?", re.I)
PERSONAL_RE = re.compile(r"\b(REVOC\w*|REVOK\w*|LIVING TRUST|FAMILY TRUST|TRUSTEE|ESTATE OF|JR|SR|II|III|IV|MD|CPA|DDS|DMD|"
                         r"ESQ|DO)\b", re.I)


def org_kind(name):
    """(is_org, may_list): is the contributor an organization, and may its name be listed as a top group.
    The export has no contributor-type field, so this goes by the name; anything that may name a person
    (a personal trust, a one-person professional association, a two-word name with only a weak org word)
    is never listed."""
    n = ' '.join((name or '').split())
    if not n:
        return False, False
    tk = norm(n).split()
    if STRONG_RE.search(n):
        personal = bool(re.search(r"\bTRUST\b|\bP\.?\s?A\b\.?$|\bPC\b", n, re.I)) and bool(PERSONAL_RE.search(n))
        return True, not personal
    if WEAK_RE.search(n):
        if re.search(r"\bTRUST\b", n, re.I):
            return False, False  # mostly personal or family trusts
        if re.search(r"\bP\.?\s?A\b", n, re.I):  # professional association: often one person's practice
            return True, bool(re.search(r"&|\bAND\b", n, re.I)) and not PERSONAL_RE.search(n)
        if PERSONAL_RE.search(n):
            return True, False
        if len(tk) <= 2:
            return True, False  # e.g. a surname that is also an org word
        return True, True
    return False, False


ORG_RE = STRONG_RE  # kept for the candidate self-check below


PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC EXECUTIVE|REPUBLICAN EXECUTIVE|DEC|REC)\b", re.I)
ORG_OCC_RE = re.compile(r"POLITICAL (COMMITTEE|ORGANI[SZ]ATION|PARTY)|\bPAC\b|^COMMITTEE|CORPORATION|BUSINESS ENTITY|"
                        r"NON-?PROFIT ORGANI[SZ]ATION|^ORGANI[SZ]ATION", re.I)
PUBLIC_RE = re.compile(r"^(THE )?STATE OF FLORIDA|DEPARTMENT OF (STATE|FINANCIAL SERVICES)|ELECTION CAMPAIGN FINANCING", re.I)
EXCL_TYP = {'LOA', 'REF', 'INT', 'X', 'DIS', 'RFD'}


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


SUFFIX = {'JR', 'SR', 'II', 'III', 'IV', 'V'}


def toks(s):
    return [t for t in norm(s).split() if t not in SUFFIX]


def money(s):
    try:
        return float((s or '').replace('$', '').replace(',', '').strip() or 0)
    except ValueError:
        return 0.0


def pdate(s):
    s = (s or '').strip()
    for fmt in ('%m/%d/%Y', '%Y-%m-%d'):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


_last = [0.0]


def post(url, data, referer):
    wait = 4.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    body = urllib.parse.urlencode(data).encode()
    for attempt in range(3):
        try:
            r = urllib.request.Request(url, data=body, headers={
                'User-Agent': UA, 'Content-Type': 'application/x-www-form-urlencoded', 'Referer': referer})
            with urllib.request.urlopen(r, timeout=900) as f:
                t = f.read().decode('latin-1')
            _last[0] = time.time()
            return t
        except Exception as e:  # noqa: BLE001
            print('  request failed (%s), attempt %d' % (e, attempt + 1))
            _last[0] = time.time()
            time.sleep(15 * (attempt + 1))
    raise SystemExit('giving up on %s' % url)


def contrib_query(election, office, datefrom):
    return {'election': election, 'search_on': '1', 'CanFName': '', 'CanLName': '', 'CanNameSrch': '2',
            'office': office, 'cdistrict': '', 'cgroup': '', 'party': 'All', 'ComName': '', 'ComNameSrch': '2',
            'committee': 'All', 'cfname': '', 'clname': '', 'namesearch': '2', 'ccity': '', 'cstate': '',
            'czipcode': '', 'coccupation': '', 'cdollar_minimum': '', 'cdollar_maximum': '', 'rowlimit': '',
            'csort1': 'DAT', 'csort2': 'CAN', 'cdatefrom': datefrom, 'cdateto': '', 'queryformat': '2',
            'Submit': 'Submit'}


def candidate_list(election):
    t = post(BASE + '/candidates/extractCanList.asp',
             {'elecID': election, 'office': 'All', 'status': 'All', 'cantype': 'STA',
              'FormSubmit': 'Download Candidate List'}, CANFORM)
    rows = list(csv.DictReader(io.StringIO(t), delimiter='\t'))
    keep = []
    for r in rows:  # keep only public, non-personal fields
        r = {k.strip(): (v or '').strip() for k, v in r.items() if k}
        keep.append({k: r.get(k, '') for k in ('AcctNum', 'ElectionID', 'OfficeCode', 'OfficeDesc', 'Juris1num',
                                               'Juris2num', 'StatusDesc', 'PartyCode', 'PartyDesc', 'NameLast',
                                               'NameFirst', 'NameMiddle')})
    return keep


CAN_RE = re.compile(r'^(.*?)\s*\(([A-Z0-9]{2,4})\)\s*\(([A-Z]{3})\)\s*$')


def elections_from_form():
    """Special elections listed on the official form, 2025 or later."""
    req = urllib.request.Request(FORM, headers={'User-Agent': UA})
    b = urllib.request.urlopen(req, timeout=120).read().decode('latin-1')
    sel = re.search(r'<select[^>]*name="?election"?[^>]*>(.*?)</select>', b, re.I | re.S)
    vals = re.findall(r'value="?([0-9]{8}-[A-Z0-9]{3})"?', sel.group(1) if sel else '')
    return [v for v in vals if v[:4] >= '2025' and v.endswith('GEN') is False]


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    specials = elections_from_form()
    print('special elections on form (2025+):', specials)
    plan = []
    for e in GENERAL:
        plan += [(e, o, '01/01/2025') for o in QUERY_OFFICES]
    for e in OLDGEN:
        plan += [(e, o, '01/01/2025') for o in ('STS', 'STR', 'GOV', 'ATG', 'CFO', 'AGR')]
    for e in specials:
        plan.append((e, 'All', '01/01/2025'))
    elections = sorted({p[0] for p in plan})

    cands = {}  # election -> list
    for e in elections:
        cands[e] = candidate_list(e)
        print('candidate list', e, len(cands[e]), Counter(c['OfficeCode'] for c in cands[e]
                                                          if c['OfficeCode'] in OFFICES).most_common())

    def find_cand(election, name, party, office):
        last, _, first = name.partition(',')
        lt, ft = toks(last), toks(first)
        pool = [c for c in cands.get(election, []) if c['OfficeCode'] == office]
        m = [c for c in pool if toks(c['NameLast']) == lt and (not ft or toks(c['NameFirst'])[:1] == ft[:1])]
        if len(m) > 1:
            m = [c for c in m if c['PartyCode'] == party] or m
        if not m:
            m = [c for c in pool if toks(c['NameLast']) == lt and c['PartyCode'] == party]
        if not m:
            m = [c for c in pool if lt and lt[-1:] == toks(c['NameLast'])[-1:] and
                 (not ft or toks(c['NameFirst'])[:1] == ft[:1])]
        return m[0] if len(m) == 1 else (m[0] if m else None), len(m)

    agg = {}
    through = None
    typs = Counter()
    kinds = Counter()
    unmatched = Counter()
    ambiguous = Counter()
    rows_total = 0
    for (e, o, dfrom) in plan:
        t = post(BASE + '/cgi-bin/contrib.exe', contrib_query(e, o, dfrom), FORM)
        lines = t.splitlines()
        if not lines or not lines[0].startswith('Candidate/Committee'):
            print('  %s %s: unexpected response (%d bytes): %r' % (e, o, len(t), t[:120]))
            continue
        rdr = csv.reader(lines[1:], delimiter='\t', quoting=csv.QUOTE_NONE)
        n = 0
        for c in rdr:
            if len(c) < 8:
                continue
            n += 1
            m = CAN_RE.match(c[0].strip())
            if not m:
                continue
            cname, party, off = m.group(1).strip(), m.group(2), m.group(3)
            if off not in OFFICES:
                continue
            d = pdate(c[1])
            typ = c[3].strip().upper()
            amt = money(c[2])
            if not d or d < CYCLE_FROM or d > today:
                continue
            typs[typ] += 1
            if typ in EXCL_TYP or amt <= 0:
                continue
            key = (e, cname, party, off)
            if key not in agg:
                cd, nm = find_cand(e, cname, party, off)
                if nm > 1:
                    ambiguous[key] += 1
                if not cd:
                    unmatched[key] += 1
                agg[key] = {'cd': cd, 'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
            a = agg[key]
            who = c[4].strip()
            occ = c[7].strip()
            wt = set(toks(who))
            last, _, first = cname.partition(',')
            lt, ft = toks(last), toks(first)
            group = None
            is_org, may_list = org_kind(who)
            if PUBLIC_RE.search(who):
                kind = 'other'  # state public campaign financing (matching funds), not a donor
                kinds['public_funds'] += 1
                a['total'] += amt
                a['n'] += 1
                a['by'][kind] += amt
                through = d if through is None or d > through else through
                continue
            if lt and ft and set(lt) <= wt and ft[0] in wt and not is_org:
                kind = 'self'
            elif is_org and PARTY_RE.search(who) and STRONG_RE.search(who):
                kind, group = 'party', who
            elif is_org or ORG_OCC_RE.search(occ):
                kind = 'pacs_orgs'
                group = who if (is_org and may_list) else None
            else:
                kind = 'other'  # the export has no contributor-type field; unclassified, mostly individuals
            if group and lt and set(lt) <= set(toks(group)) and re.search(
                    r'FRIENDS|COMMITTEE|CAMPAIGN|\bFOR\b|\bPC\b|PAC', group, re.I):
                continue  # transfer from the candidate's own political committee
            kinds[kind] += 1
            a['total'] += amt
            a['n'] += 1
            a['by'][kind] += amt
            if group:
                g = norm(group)
                a['groups'][g] += amt
                a['gname'].setdefault(g, ' '.join(group.split()))
            if through is None or d > through:
                through = d
        rows_total += n
        print('  %s %-3s rows %d' % (e, o, n))

    print('contribution Typ codes (cycle rows):', typs.most_common(30))
    print('contributor kinds (kept rows):', kinds.most_common())
    print('accounts not found in candidate list:', len(unmatched), 'ambiguous:', len(ambiguous))
    for k in list(unmatched)[:40]:
        print('  unmatched', k)
    for k in list(ambiguous)[:20]:
        print('  ambiguous', k)
    print('contribution rows read:', rows_total)

    filers = []
    for (e, cname, party, off), a in agg.items():
        if a['n'] == 0:
            continue
        cd = a['cd'] or {}
        last, _, first = cname.partition(',')
        full = ' '.join((first.strip() + ' ' + last.strip()).split())
        dist = None
        if off in ('STS', 'STR') and cd.get('Juris1num', '').strip().isdigit():
            dist = str(int(cd['Juris1num']))
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        elabel = ('%s Election' % e[:4]) if e.endswith('GEN') else ('%s special election' % e[:4])
        filers.append({
            'cand': full, 'office': OFFICES[off], 'district': dist,
            'committee': 'Campaign account of %s (%s)' % (full, elabel),
            'committee_id': cd.get('AcctNum') or None, 'party': cd.get('PartyDesc') or party,
            'election': e, 'status': cd.get('StatusDesc') or None,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (f['office'], int(f['district'] or 0), -f['total']))
    out = {
        'st': 'FL', 'source': 'Florida Division of Elections', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions to candidate campaign accounts for state legislative and statewide executive offices '
                  '(2024, 2026, 2028, 2030 elections and 2025-2027 specials), from the Division of Elections public '
                  'contribution query (tab-delimited export), received on or after 2025-01-01; excludes loans, '
                  'refunds and interest; state public matching funds are counted in "other". The export has no contributor-type field: organizations and parties are '
                  'identified by name, the candidate by name; "other" holds unclassified contributors (mostly '
                  'individuals). Candidates\' separate political committees are not included.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'FL.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
