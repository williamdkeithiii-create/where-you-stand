#!/usr/bin/env python3
"""Nebraska state campaign money, from the Nebraska Accountability and Disclosure Commission (NADC).

NADC's "Download Data" page (https://nadc-e.nebraska.gov/PublicSite/DataDownload.aspx) offers yearly zipped CSV
extracts of all contributions and loans (layout: NEContributionsFileLayout.pdf on the same site), no login.
This script downloads the 2025 and 2026 contribution extracts, keeps receipts on or after 2025-01-01 to
candidate committees, and places each candidate in an office using the Secretary of State's official 2026
primary candidate filing list (PDF, read with pdftotext when available), with this site's roster of sitting
senators and the committee name as fallbacks. Only state legislative and statewide executive candidates are kept.

Writes data/state_money/NE.json. Individual (person) donor names are never written or printed.
Standard library only (pdftotext optional). Run: python3 -I scripts/money/ne.py <repo root>
"""
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy import clean_org, person_like  # noqa: E402

PAGE = 'https://nadc-e.nebraska.gov/PublicSite/DataDownload.aspx'
BULK = 'https://nadc-e.nebraska.gov/PublicSite/Docs/BulkDataDownloads/{y}_ContributionLoanExtract.csv.zip'
YEARS = (2025, 2026)
CAND_PDF = 'https://sos.nebraska.gov/sites/default/files/doc/elections/2026/Final_Statewide_Primary_Candidate_Filing_List_3.23.26.pdf'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'

# Office words as the SoS filing list and committee names write them -> our office label.
OFFICE_PAT = [
    (re.compile(r'\bLIEUTENANT GOVERNOR|\bLT\.? GOV', re.I), 'Lieutenant Governor'),
    (re.compile(r'\bGOVERNOR\b', re.I), 'Governor'),
    (re.compile(r'\bATTORNEY GENERAL\b', re.I), 'Attorney General'),
    (re.compile(r'\bSECRETARY OF STATE\b', re.I), 'Secretary of State'),
    (re.compile(r'\bSTATE TREASURER\b|\bTREASURER\b', re.I), 'Treasurer'),
    (re.compile(r'\bAUDITOR\b', re.I), 'Auditor'),
    (re.compile(r'\bMEMBER OF THE LEGISLATURE\b|\bLEGISLATURE\b|\bLEGISLATIVE DISTRICT\b', re.I), 'State Senate'),
]
OTHER_OFFICE = re.compile(r'UNITED STATES|CONGRESS|PUBLIC SERVICE|BOARD OF EDUCATION|REGENT|COMMUNITY COLLEGE|'
                          r'NATURAL RESOURCES|PUBLIC POWER|UTILITIES|COUNTY|CITY|SCHOOL|MAYOR|COUNCIL|SHERIFF|'
                          r'JUDGE|JUDICIAL|CLERK|COMMISSIONER|VILLAGE|DISTRICT COURT|AIRPORT|LEARNING COMMUNITY', re.I)
OFFICE_ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Auditor',
                'State Senate']

# Receipt types (layout field F) that are not contributions received.
EXCLUDE_TYPE = re.compile(r'LOAN|REFUND|PLEDGE MADE|^PLEDGE$|DEBT FORGIVENESS|FORGIVENESS', re.I)
OTHER_FUNDS_KEEP = re.compile(r'ANONYMOUS|UNKNOWN', re.I)
PARTY_RE = re.compile(r'\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN|LEGAL MARIJUANA NOW)\b', re.I)
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')
NICK_GROUPS = ['MIKE MICHAEL MICK', 'BOB ROB ROBERT BOBBY ROBBIE', 'JIM JAMES JIMMY', 'JOE JOSEPH JOEY',
               'TOM THOMAS TOMMY', 'BILL WILLIAM WILL BILLY', 'DAN DANIEL DANNY', 'DAVE DAVID', 'STEVE STEVEN STEPHEN',
               'TONY ANTHONY', 'BEN BENJAMIN', 'RICK RICHARD RICH DICK', 'CHRIS CHRISTOPHER CHRISTINE CHRISTINA',
               'KATHY KATHLEEN KATHERINE KATE KATIE', 'BRAD BRADLEY', 'TIM TIMOTHY', 'GREG GREGORY', 'JEFF JEFFREY',
               'MATT MATTHEW', 'PAT PATRICK PATRICIA', 'SAM SAMUEL SAMANTHA', 'NATE NATHAN NATHANIEL', 'ED EDWARD',
               'JOHN JACK JOHNNY', 'TERRY TERRELL TERRENCE', 'MERV MERVIN', 'ROB ROBERT', 'WOODY WOODROW',
               'BEAU BEAUREGARD', 'FRED FREDERICK', 'RON RONALD', 'DON DONALD', 'KEN KENNETH', 'LARRY LAWRENCE',
               'JERRY GERALD', 'TED THEODORE', 'ANDY ANDREW', 'ALEX ALEXANDER ALEXANDRA', 'NICK NICHOLAS',
               'JON JONATHAN', 'LIZ ELIZABETH BETH', 'SUE SUSAN SUZANNE', 'DEB DEBRA DEBORAH DEBBIE', 'STAN STANLEY', 'DAVE DAVID WOODY', 'CINDY CYNTHIA',
               'MEG MEGAN', 'JESS JESSICA', 'MANDY AMANDA', 'BECKY REBECCA', 'VICKI VICTORIA', 'DANI DANIELLE']
NICK = {}
for _g in NICK_GROUPS:
    for _n in _g.split():
        NICK.setdefault(_n, set()).update(_g.split())
PARTY_WORDS = {'REPUBLICAN': 'Republican', 'DEMOCRATIC': 'Democratic', 'LIBERTARIAN': 'Libertarian',
               'NONPARTISAN': 'Nonpartisan'}

csv.field_size_limit(1 << 30)


def fetch(url, dest, tries=4):
    last = None
    for i in range(tries):
        time.sleep(2)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=600) as r, \
                    open(dest, 'wb') as f:
                shutil.copyfileobj(r, f, 1 << 20)
            print(f'  GET {url} -> {os.path.getsize(dest)/1e6:.1f} MB', flush=True)
            return dest
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url}: {last}')


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def name_toks(n):
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        a, b = n.split(',', 1)
        if norm(b) and norm(b).split()[0] not in SUFFIX:
            n = b + ' ' + a
    return [x for x in norm(n).split() if x not in SUFFIX and not x.isdigit()]


def first_last(n):
    t = name_toks(n)
    return (t[0], t[-1]) if len(t) >= 2 else (t[0] if t else '', t[0] if t else '')


def given_names(n):
    t = name_toks(n)
    nick = set()
    for q, p in re.findall(r'"([^"]*)"|\(([^)]*)\)', n or ''):
        nick |= set(norm(q or p).split())
    g = {x for x in t[:-1] if len(x) > 1} | nick
    for x in list(g):
        g |= NICK.get(x, set())
    return g, (t[-1] if t else '')


def pdate(s):
    s = (s or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return m.group(0)
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return 0.0


def read_extract(path):
    """Yield rows (dict keyed by layout letter A..X) from the zipped CSV."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.csv')] or z.namelist()
        with z.open(names[0]) as raw:
            rdr = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig', errors='replace', newline=''))
            hdr = next(rdr)
            print('  columns:', hdr, flush=True)
            for r in rdr:
                if len(r) < 12:
                    continue
                yield {chr(65 + i): (v or '').strip() for i, v in enumerate(r[:24])}


def office_of(text):
    if OTHER_OFFICE.search(text or '') and not re.search(r'LEGISLATURE|GOVERNOR|ATTORNEY GENERAL|SECRETARY OF STATE|'
                                                          r'STATE TREASURER|AUDITOR OF PUBLIC', text or '', re.I):
        return None
    for pat, lab in OFFICE_PAT:
        if pat.search(text or ''):
            return lab
    return None


def load_filing_list(tmp):
    """Lines of the SoS 2026 primary filing list, each with its (office, district) context."""
    if not shutil.which('pdftotext'):
        print('pdftotext not available; skipping the official filing list')
        return []
    try:
        p = fetch(CAND_PDF, os.path.join(tmp, 'filing.pdf'))
        txt = subprocess.run(['pdftotext', '-layout', p, '-'], capture_output=True, text=True, timeout=120).stdout
    except (SystemExit, Exception) as e:  # noqa: BLE001
        print('filing list not readable:', type(e).__name__, e)
        return []
    out, office, dist = [], None, None
    for line in txt.splitlines():
        line = re.sub(r'\S+@\S+', ' ', line)
        u = line.upper()
        if re.search(r'UNITED STATES|CONGRESS|GOVERNOR|SECRETARY OF STATE|TREASURER|ATTORNEY GENERAL|AUDITOR|'
                     r'LEGISLATURE|PUBLIC SERVICE|BOARD OF EDUCATION|REGENT|COLLEGE|NATURAL RESOURCES|'
                     r'PUBLIC POWER|UTILIT|DISTRICT', u):
            o = office_of(u)
            if o or OTHER_OFFICE.search(u) or 'UNITED STATES' in u:
                if o != office:
                    dist = None
                office = o
            m = re.search(r'DISTRICT\s*0*(\d+)', u)
            if m:
                dist = str(int(m.group(1)))
        out.append((norm(line).split(), office, dist if office == 'State Senate' else None))
    print('filing list lines:', len(out), 'with legislative context:', sum(1 for x in out if x[1] == 'State Senate'))
    return out


def load_roster(root):
    """Sitting Nebraska senators from this site's roster (index.html): list of (name, district)."""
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
        if k[1:3] != '31' or not v or v == 'Vacant':
            continue
        for nm in v.split(';'):
            out.append((nm.strip(), str(int(k[3:]))))
    print('sitting senators from site roster:', len(out))
    return out


def place(cand, committee, filing, roster):
    """(office, district, how, party) for a candidate, or (None, None, None, None)."""
    given, last = given_names(cand)
    if last:
        hits, party = set(), set()
        for toks, off, dist in filing:
            if off and last in toks and given & set(toks):
                hits.add((off, dist))
                party |= {PARTY_WORDS[t] for t in toks if t in PARTY_WORDS}
        if len(hits) == 1:
            o, d = next(iter(hits))
            if o != 'State Senate' or d:
                p = next(iter(party)) if len(party) == 1 else None
                return o, d, 'filing list', (None if o == 'State Senate' else p)
        rs = set()
        for nm, d in roster:
            g2, l2 = given_names(nm)
            if l2 == last and g2 & given:
                rs.add(d)
        if len(rs) == 1:
            return 'State Senate', next(iter(rs)), 'roster', None
    o = office_of(committee)
    if o == 'State Senate' and last:
        rs = {d for nm, d in roster if given_names(nm)[1] == last}
        if len(rs) == 1:
            return o, next(iter(rs)), 'committee name + roster surname', None
    if o:
        m = re.search(r'(?:DISTRICT|LD|DIST)\s*#?\s*0*(\d{1,2})\b', (committee or '').upper())
        return o, (m.group(1) if m and o == 'State Senate' else None), 'committee name', None
    return None, None, None, None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='ne_money_')
    today = dt.date.today().isoformat()

    filing = load_filing_list(tmp)
    roster = load_roster(root)

    rows = []
    ftypes, rtypes, stypes, ofund = Counter(), Counter(), Counter(), Counter()
    for y in YEARS:
        p = fetch(BULK.format(y=y), os.path.join(tmp, f'{y}.zip'))
        for r in read_extract(p):
            ftypes[r.get('C', '')] += 1
            rows.append(r)
        os.remove(p)
    print('filer types:', ftypes.most_common(20))

    # Committees per candidate (to spot transfers from the candidate's own committees).
    cmte_by_cand = defaultdict(set)
    for r in rows:
        if r.get('E'):
            cmte_by_cand[first_last(r['E'])].add(norm(r.get('D')))

    agg, stats, through = {}, Counter(), None
    seen = set()
    for r in rows:
        if 'CANDIDATE' not in r.get('C', '').upper():
            continue
        rid = r.get('A')
        if rid in seen:
            stats['duplicate receipt ids'] += 1
            continue
        seen.add(rid)
        d = pdate(r.get('H'))
        if not d or d < CYCLE_FROM or d > today:
            continue
        rt, st = r.get('F', ''), r.get('K', '')
        rtypes[rt] += 1
        stypes[st] += 1
        if EXCLUDE_TYPE.search(rt):
            stats['excluded (loan/refund/pledge/forgiveness)'] += 1
            continue
        if re.search(r'OTHER FUNDS', rt, re.I):
            ofund[r.get('G', '')] += 1
            if not OTHER_FUNDS_KEEP.search(r.get('G', '')):
                stats['excluded other receipts (interest, asset sale, adjustments)'] += 1
                continue
        amt = money(r.get('I'))
        if amt <= 0:
            continue
        oid = r.get('B')
        a = agg.get(oid)
        if a is None:
            a = agg[oid] = {'cand': r.get('E', ''), 'committee': r.get('D', ''), 'total': 0.0, 'n': 0,
                            'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
        cf, cl = first_last(a['cand'])
        own = cmte_by_cand.get((cf, cl), set()) | {norm(a['committee'])}
        last_or_org = r.get('L', '')
        is_ind = bool(re.search(r'INDIVIDUAL|PERSON', st, re.I)) or (not st and r.get('M'))
        group = None
        if is_ind:
            given, l = given_names(a['cand'])
            fn = norm(r.get('M')).split()[:1]
            kind = 'self' if (l and norm(last_or_org).split()[-1:] == [l] and fn and
                              (fn[0] in given or fn[0] == cf)) else 'individuals'
        elif re.search(r'CANDIDATE|SELF', st, re.I) and not re.search(r'COMMITTEE', st, re.I):
            kind = 'self'
        else:
            who = ' '.join(x for x in (last_or_org, r.get('M')) if x)
            if norm(who) in own:
                stats['transfers from own committee skipped'] += 1
                continue
            if PARTY_RE.search(st) or PARTY_RE.search(who) and re.search(r'PARTY|COMMITTEE', st + ' ' + who, re.I):
                kind = 'party'
            elif re.search(r'COMMITTEE|PAC|POLITICAL|BUSINESS|CORPORATION|ORGANIZATION|UNION|ASSOCIATION|'
                           r'LLC|PARTNERSHIP|ENTITY|ORG', st, re.I):
                kind = 'pacs_orgs'
            else:
                kind = 'other'
            who = clean_org(who)
            if not person_like(who) and (kind != 'other' or re.search(
                    r'\b(PAC|COMMITTEE|INC|LLC|UNION|ASSOCIATION|PARTY|CORP|CO|FUND|COUNCIL|FEDERATION|'
                    r'COMPANY|CORPORATION|ASSN|LLP|LP)\b', norm(who))):
                group = who
            elif kind != 'other':
                stats['org-type contributors held out of top_groups as possible person names'] += 1
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        if group:
            g = norm(group)
            a['groups'][g] += amt
            a['gname'].setdefault(g, ' '.join(group.split()))
        if through is None or d > through:
            through = d
    print('receipt types (cycle rows):', rtypes.most_common(20))
    print('contributor/source types (cycle rows):', stypes.most_common(30))
    print('other funds types:', ofund.most_common(10))
    print('stats:', dict(stats))

    filers, how, skipped, unplaced = [], Counter(), Counter(), []
    for oid, a in agg.items():
        if a['n'] == 0:
            continue
        off, dist, h, party = place(a['cand'], a['committee'], filing, roster)
        if not off:
            skipped['candidate committees not for state legislative/statewide office (or unplaced)'] += 1
            skipped['  their total'] += round(a['total'])
            unplaced.append((round(a['total']), a['cand'], a['committee']))
            continue
        how[h] += 1
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] or None, 'office': off, 'district': dist,
            'committee': a['committee'], 'committee_id': oid, 'party': party,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    print('placed by:', dict(how), 'skipped:', dict(skipped))
    print('largest unplaced candidate committees (local offices are expected here):')
    for u in sorted(unplaced, reverse=True)[:40]:
        print('  ', u)
    for f in filers:
        if f['office'] == 'State Senate' and not f['district']:
            print('  senate filer without district:', f['cand'], f['committee'], f['total'])
    filers.sort(key=lambda f: (OFFICE_ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'NE', 'source': 'Nebraska Accountability and Disclosure Commission', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Receipts reported to candidate committees for the Legislature and statewide executive offices, '
                  'from the NADC contributions and loans bulk extracts (as filed). Excludes loans, refunds, pledges not yet paid, interest and other non-contribution '
                  'receipts, and transfers from the candidate\'s own committees. Office and district from the '
                  'Secretary of State 2026 primary candidate filing list; the Legislature is nonpartisan.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'NE.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
