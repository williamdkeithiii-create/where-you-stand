#!/usr/bin/env python3
"""North Carolina state campaign money, from the NC State Board of Elections campaign finance site.

The State Board offers no full bulk file. Its public "Transaction Search" (https://cf.ncsbe.gov/CFTxnLkup/)
has an Advanced Search whose results page exports the matching receipts as CSV ("Export to" button,
no login). This script runs that search the same way the page does (one request at a time, a few
seconds apart): receipts on or after 2025-01-01 to candidate committees, one export per office type
(office), plus one export per party (committee party). Candidate names come from the State Board's
committee lookup (https://cf.ncsbe.gov/CFOrgLkup/), districts from its official 2026 candidate list
(https://www.ncsbe.gov/results-data/candidate-lists), with this site's roster as a fallback for sitting
members not on a 2026 ballot.

Writes data/state_money/NC.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/nc.py <repo root>
"""
import csv
import datetime as dt
import html
import http.cookiejar
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

BASE = 'https://cf.ncsbe.gov'
PAGE = 'https://cf.ncsbe.gov/CFTxnLkup/'
CAND_LIST = 'https://s3.amazonaws.com/dl.ncsbe.gov/Elections/2026/Candidate%20Filing/Candidate_Listing_2026.csv'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 3.0

# Office type codes exactly as the Advanced Search form lists them (some carry a trailing space).
OFFICES = {
    'GOV ': 'Governor', 'LTGV': 'Lieutenant Governor', 'ATGN': 'Attorney General',
    'SECS': 'Secretary of State', 'STRS': 'Treasurer', 'SAUD': 'Auditor',
    'COA ': 'Commissioner of Agriculture', 'COI ': 'Commissioner of Insurance',
    'COL ': 'Commissioner of Labor', 'SUPI': 'Superintendent of Public Instruction',
    'NCSN': 'State Senate', 'NSHS': 'State House',
}
PARTIES = {'DEM': 'Democratic', 'REP': 'Republican', 'LIB': 'Libertarian', 'GRN': 'Green',
           'UNA': 'Unaffiliated', 'CST': 'Constitution'}
CAND_PARTY = {'DEM': 'Democratic', 'REP': 'Republican', 'LIB': 'Libertarian', 'GRE': 'Green',
              'UNA': 'Unaffiliated', 'CST': 'Constitution', 'JFA': 'Justice for All'}

EXCLUDE_TYPE = re.compile(r'loan|refund|interest|debt|bank', re.I)
ORG_RE = re.compile(
    r"\b(PAC|PACS|COMMITTEE|CMTE|COMM|INC|INCORPORATED|LLC|LLP|LTD|LP|PLLC|PA|PC|UNION|ASSOCIATION|ASSOC|ASSN|"
    r"PARTY|CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|"
    r"PARTNERS|TRUST|FOUNDATION|ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|SERVICES|"
    r"ORGANIZATION|CAUCUS|VICTORY|FRIENDS|CITIZENS|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|"
    r"AFL-CIO|SEIU|IBEW|TEAMSTERS|ACTION|ELECT|FOR|NC|NCAE|CAROLINA|CAROLINIANS|AMERICA|AMERICANS|"
    r"NATIONAL|ASSEMBLY|SENATE|HOUSE|PEOPLE|WOMEN|CHAMBER|REALTORS|INDUSTRY|PROJECT|NETWORK|FIRM)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')

csv.field_size_limit(1 << 30)
_cj = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cj))
_nreq = 0


def req(url, data=None, dest=None, tries=4):
    """One polite request (GET, or POST of form fields). Returns text, or the path when dest is given."""
    global _nreq
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _nreq += 1
        try:
            r = _op.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA}), timeout=300)
            if dest:
                n = 0
                with open(dest, 'wb') as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        n += len(b)
                print(f'  {"POST" if body else "GET"} {url.split("?")[0]} -> {n/1e6:.1f} MB', flush=True)
                return dest
            return r.read().decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url.split("?")[0]}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url}: {last}')


def token(h):
    return re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', h).group(1)


def export(offices, parties, dest):
    """Run the Advanced Search (receipts to candidate committees since CYCLE_FROM) and export it as CSV."""
    h = req(BASE + '/CFTxnLkup/AdvancedSearch')
    form = [('Filter.ReceiptAll', 'true'), ('Filter.ReceiptAll', 'false'), ('Filter.ExpenditureAll', 'false'),
            ('Filter.CommitteeAll', 'false'), ('Filter.SelectedCommitteeTypes', 'CNC')]
    if parties:
        form += [('Filter.PartyAll', 'false')] + [('Filter.SelectedPartyTypes', p) for p in parties]
    else:
        form += [('Filter.PartyAll', 'true'), ('Filter.PartyAll', 'false')]
    form += [('Filter.OfficeAll', 'false')] + [('Filter.SelectedOfficeTypes', o) for o in offices]
    form += [('Filter.CommitteeIDs', ''), ('Filter.CommitteeNames', ''), ('Filter.StartDate', '01/01/2025'),
             ('Filter.EndDate', ''), ('Filter.AmountFrom', ''), ('Filter.AmountTo', ''), ('Filter.FirstName', ''),
             ('Filter.OrgName', ''), ('Filter.LastName', ''), ('Filter.NameSoundsLike', 'false'),
             ('Filter.SelectedState', ''), ('Filter.Purpose', ''), ('Filter.Profession', ''),
             ('Filter.ProfessionSoundsLike', 'false'), ('Filter.PaymentMethodSelected', ''),
             ('Filter.EmployerName', ''), ('Filter.EmployerSoundsLike', 'false'),
             ('__RequestVerificationToken', token(h))]
    h = req(BASE + '/CFTxnLkup/AdvancedSearch', form)
    m = re.search(r"data-search-params='([^']*)'", h) or re.search(r'data-search-params="([^"]*)"', h)
    if not m:
        raise SystemExit('search returned no results page')
    params = html.unescape(m.group(1))
    tok = re.search(r'id="frmExport".*?name="__RequestVerificationToken"[^>]*value="([^"]+)"', h, re.S).group(1)
    req(BASE + '/CFTxnLkup/Export', [('searchParamsJson', params), ('__RequestVerificationToken', tok)], dest=dest)
    with open(dest, 'rb') as f:
        if not f.read(4).lstrip(b'\xef\xbb\xbf').startswith(b'Nam'):
            raise SystemExit('export did not return the expected CSV')
    return dest


def rows(path):
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        rdr = csv.reader(f)
        hdr = [re.sub(r'[^a-z0-9]', '', h.lower()) for h in next(rdr)]
        for r in rdr:
            yield dict(zip(hdr, r))


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def name_toks(n):
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        a, b = n.split(',', 1)
        n = b + ' ' + a
    return [x for x in norm(n).split() if x not in SUFFIX and not x.isdigit()]


def given_names(n):
    """Given-name tokens of a filed candidate name (nicknames in quotes or parentheses included), and the last name."""
    t = name_toks(n)
    nick = set()
    for q, p in re.findall(r'"([^"]*)"|\(([^)]*)\)', n or ''):
        nick |= set(norm(q or p).split())
    return set(t[:-1]) | nick, (t[-1] if t else '')


def first_last(n):
    t = name_toks(n)
    return (t[0], t[-1]) if len(t) >= 2 else (t[0] if t else '', t[0] if t else '')


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return 0.0


def committee_dir(queries):
    """SBoE ID -> (committee name, candidate name) from the committee lookup's results."""
    out = {}
    for q in queries:
        h = req(BASE + '/CFOrgLkup/CommitteeGeneralResult?' + urllib.parse.urlencode(
            {'name': q, 'useOrgName': 'True', 'useCandName': 'True', 'useInHouseName': 'False', 'useAcronym': 'False'}))
        i = h.find('"data":{"Data":')
        if i < 0:
            continue
        data, _ = json.JSONDecoder().raw_decode(h, i + len('"data":{"Data":'))
        for x in data:
            sid = (x.get('SBoEID') or '').strip()
            if sid:
                out.setdefault(sid, ((x.get('OrgName') or '').strip(), (x.get('CandName') or '').strip()))
    return out


def load_cand_list(tmp):
    """(first, last) -> list of (office, district, party, ballot name) for NC legislative contests in 2026."""
    p = req(CAND_LIST, dest=os.path.join(tmp, 'cands.csv'))
    out = defaultdict(set)
    with open(p, encoding='utf-8-sig', errors='replace', newline='') as f:
        for r in csv.DictReader(f):
            c = r.get('contest_name', '')
            m = re.match(r'NC (STATE SENATE|HOUSE OF REPRESENTATIVES) DISTRICT (\d+)', c)
            if not m:
                continue
            off = 'State Senate' if 'SENATE' in m.group(1) else 'State House'
            v = (off, str(int(m.group(2))), CAND_PARTY.get(r.get('party_candidate', '').strip()), r.get('name_on_ballot'))
            last = [x for x in norm(r.get('last_name')).split() if x not in SUFFIX]
            if not last:
                continue
            for fn in {norm(r.get('first_name')).split()[:1][0] if norm(r.get('first_name')) else '',
                       norm(r.get('nick_name')).split()[:1][0] if norm(r.get('nick_name')) else ''}:
                if fn:
                    out[(fn, last[-1])].add(v)
    print('2026 legislative candidates on the official list:', len(out))
    return out


def load_roster(root):
    """Sitting NC legislators from this site's own roster (index.html): (first, last) -> {(office, district)}."""
    out = defaultdict(set)
    try:
        s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
        m = re.search(r"const LEGN=JSON\.parse\('(.*?)'\);", s)
        raw = re.sub(r"\\(.)", lambda x: x.group(1) if x.group(1) in "\\'\"" else '\\' + x.group(1), m.group(1))
        d = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        print('site roster not readable:', type(e).__name__, e)
        return out
    for k, v in d.items():
        if k[1:3] != '37' or not v or v == 'Vacant':
            continue
        off = 'State Senate' if k[0] == 'U' else 'State House'
        for nm in v.split(';'):
            f, l = first_last(nm)
            if f and l:
                out[(f, l)].add((off, str(int(k[3:]))))
    print('sitting legislators from site roster:', sum(len(v) for v in out.values()))
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='nc_money_')
    today = dt.date.today().isoformat()

    cands = load_cand_list(tmp)
    roster = load_roster(root)

    # Office per committee: one export per office type.
    office_of, files = {}, []
    for code, label in OFFICES.items():
        print('export office', code.strip(), flush=True)
        p = export([code], None, os.path.join(tmp, f'off_{code.strip()}.csv'))
        files.append((label, p))
    # Party per committee: one export per party, all offices above.
    party_of = {}
    for code, label in PARTIES.items():
        print('export party', code, flush=True)
        p = export(list(OFFICES), [code], os.path.join(tmp, f'party_{code}.csv'))
        for r in rows(p):
            party_of.setdefault(r.get('committeesboeid', ''), label)
        os.remove(p)

    cmte_ids = set()
    for label, p in files:
        for r in rows(p):
            cmte_ids.add(r.get('committeesboeid', ''))
    directory = committee_dir(['e', 'a', 'o', 'i', 'u'])
    missing = [c for c in cmte_ids if c not in directory]
    print('committees in exports:', len(cmte_ids), 'found in committee lookup:', len(cmte_ids) - len(missing))
    # Committees by name -> candidate, to spot transfers from the candidate's own other committees.
    cand_cmtes = defaultdict(set)
    for sid, (on, cn) in directory.items():
        if cn:
            cand_cmtes[first_last(cn)].add(norm(on))

    agg = {}
    ttypes, stats = Counter(), Counter()
    through = None
    for label, p in files:
        for r in rows(p):
            sid = r.get('committeesboeid', '')
            d = pdate(r.get('dateoccured'))
            if not d or d < CYCLE_FROM or d > today:
                continue
            tt = r.get('transctiontype', '') or r.get('transactiontype', '')
            ttypes[tt] += 1
            if EXCLUDE_TYPE.search(tt):
                stats['excluded rows'] += 1
                continue
            amt = money(r.get('amount'))
            if amt <= 0:
                continue
            cname = r.get('committeename', '').strip()
            a = agg.get(sid)
            if a is None:
                cand = directory.get(sid, ('', ''))[1] or (r.get('candidatereferendumname') or '').strip()
                if cand.upper() in ('UNKNOWN', 'N/A', 'NONE'):
                    cand = ''
                a = agg[sid] = {'cand': cand, 'office': label, 'committee': cname, 'total': 0.0, 'n': 0,
                                'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
            cf, cl = first_last(a['cand'])
            who = r.get('name', '').strip()
            wt = name_toks(who)
            own = cand_cmtes.get((cf, cl), set()) | {norm(cname)}
            group = None
            if tt == 'Individual':
                cg, _ = given_names(a['cand'])
                if cl and cl in wt and (set(wt) - {cl}) & {g for g in cg | {cf} if len(g) > 1}:
                    kind = 'self'
                else:
                    kind = 'individuals'
            elif tt == 'Party Comm':
                kind = 'party'
                group = who if ORG_RE.search(who) else None
            elif tt in ('Non-Party Comm', 'Outside Source', 'Nonprofit'):
                kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
                group = who if ORG_RE.search(who) else None
            else:
                kind = 'other'
                group = who if ORG_RE.search(who) else None
                if group:
                    kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
            if group and norm(group) in own:
                stats['transfers from own committee skipped'] += 1
                continue
            a['total'] += amt
            a['n'] += 1
            a['by'][kind] += amt
            if group:
                g = norm(group)
                a['groups'][g] += amt
                a['gname'].setdefault(g, ' '.join(group.split()))
            if through is None or d > through:
                through = d
    print('transaction types (cycle rows):', ttypes.most_common(30))
    print('stats:', dict(stats))

    filers, unplaced = [], []
    for sid, a in agg.items():
        if a['n'] == 0:
            continue
        dist, party = None, party_of.get(sid)
        if a['office'] in ('State Senate', 'State House'):
            given, l = given_names(a['cand'])
            f = first_last(a['cand'])[0]
            ct = set(norm(a['committee']).split())
            tries = [
                lambda ff, ll: ll == l and ff in given,                      # last name + a given name or nickname
                lambda ff, ll: ll == l and ff[:1] == f[:1],                  # last name + first initial
                lambda ff, ll: ll in ct and ff in ct,                        # both names in the committee name
            ]
            for test in tries:
                hits = {v for (ff, ll), vs in cands.items() if test(ff, ll) for v in vs if v[0] == a['office']}
                seats = {(v[0], v[1]) for v in hits}
                if len(seats) == 1:
                    dist = next(iter(seats))[1]
                    party = party or next(iter(hits))[2]
                    break
                rs = {v for (ff, ll), vs in roster.items() if test(ff, ll) for v in vs if v[0] == a['office']}
                if len(rs) == 1:
                    dist = next(iter(rs))[1]
                    break
            if dist is None:
                unplaced.append((sid, a['committee'], a['cand'], round(a['total'])))
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] or None, 'office': a['office'], 'district': dist,
            'committee': a['committee'], 'committee_id': sid, 'party': party,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    print('legislative committees with no district match:', len(unplaced))
    for u in sorted(unplaced, key=lambda x: -x[3])[:60]:
        print('  no district:', u)
    filers.sort(key=lambda f: (list(OFFICES.values()).index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'NC', 'source': 'North Carolina State Board of Elections', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Receipts reported to candidate committees for state legislative and Council of State offices, from '
                  'the State Board of Elections transaction search export (data as entered from filed reports; '
                  'contributions of $50 or less may be reported as aggregated). Excludes loans, refunds, interest and '
                  'transfers from the candidate\'s own committees. Office and party from the search filters; '
                  'districts from the 2026 official candidate list.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'NC.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': _nreq,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
