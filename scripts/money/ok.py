#!/usr/bin/env python3
"""Oklahoma state campaign money, from the Oklahoma Ethics Commission's Guardian system.

Guardian's "Data Download" page (https://guardian.ok.gov/PublicSite/DataDownload.aspx) offers yearly zipped CSV
extracts of contributions, loans and transfers-in, no login. This script downloads the 2025 and 2026 extracts,
keeps receipts on or after 2025-01-01 to candidate committees, and places each candidate in an office with the
State Election Board's official 2026 Candidate List Book (PDF, read with pdftotext), with this site's roster of
sitting legislators and the committee name as fallbacks. Only state legislative and statewide executive
candidates are kept.

Writes data/state_money/OK.json. Individual (person) donor names are never written or printed.
Standard library only (pdftotext optional). Run: python3 -I scripts/money/ok.py <repo root>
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

ST, FIPS, STATE_NAME = 'OK', '40', 'Oklahoma'
SOURCE = 'Oklahoma Ethics Commission'
PAGE = 'https://guardian.ok.gov/PublicSite/DataDownload.aspx'
BULK = 'https://guardian.ok.gov/PublicSite/Docs/BulkDataDownloads/{y}_ContributionLoanExtract.csv.zip'
YEARS = (2025, 2026)
CAND_PDF = ('https://oklahoma.gov/content/dam/ok/en/elections/candidate-filing-archives/2026-candidate-filing-archives/'
            '2026-candidate-list-book.pdf')
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'

# Office headers in the Candidate List Book -> our label (None = not a state legislative/statewide executive office).
BOOK_OFFICES = {
    'GOVERNOR': 'Governor', 'LIEUTENANT GOVERNOR': 'Lieutenant Governor',
    'STATE AUDITOR AND INSPECTOR': 'Auditor', 'ATTORNEY GENERAL': 'Attorney General',
    'STATE TREASURER': 'Treasurer', 'SUPERINTENDENT OF PUBLIC INSTRUCTION': 'Superintendent of Public Instruction',
    'COMMISSIONER OF LABOR': 'Commissioner of Labor', 'INSURANCE COMMISSIONER': 'Insurance Commissioner',
    'CORPORATION COMMISSIONER': 'Corporation Commissioner', 'STATE SENATOR': 'State Senate',
    'STATE REPRESENTATIVE': 'State House', 'UNITED STATES SENATOR': None, 'UNITED STATES REPRESENTATIVE': None,
}
PARTY_HDR = {'REPUBLICAN': 'Republican', 'DEMOCRAT': 'Democratic', 'DEMOCRATIC': 'Democratic',
             'LIBERTARIAN': 'Libertarian', 'INDEPENDENT': 'Independent'}
# Committee-name fallbacks.
OFFICE_PAT = [
    (re.compile(r'\bLIEUTENANT GOVERNOR|\bLT\.? ?GOV', re.I), 'Lieutenant Governor'),
    (re.compile(r'\bGOVERNOR\b', re.I), 'Governor'),
    (re.compile(r'\bATTORNEY GENERAL\b|\bFOR AG\b', re.I), 'Attorney General'),
    (re.compile(r'\bTREASURER\b', re.I), 'Treasurer'),
    (re.compile(r'\bAUDITOR\b', re.I), 'Auditor'),
    (re.compile(r'\bSUPERINTENDENT\b', re.I), 'Superintendent of Public Instruction'),
    (re.compile(r'\bLABOR COMMISSIONER\b|\bCOMMISSIONER OF LABOR\b', re.I), 'Commissioner of Labor'),
    (re.compile(r'\bINSURANCE COMMISSIONER\b', re.I), 'Insurance Commissioner'),
    (re.compile(r'\bCORPORATION COMMISS', re.I), 'Corporation Commissioner'),
    (re.compile(r'\bSTATE SENATE\b|\bSENATE DISTRICT\b|\bSTATE SENATOR\b|\bFOR SENATE\b|\bSD ?\d', re.I), 'State Senate'),
    (re.compile(r'\bSTATE HOUSE\b|\bHOUSE DISTRICT\b|\bSTATE REP|\bFOR HOUSE\b|\bHD ?\d', re.I), 'State House'),
]
OFFICE_ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Treasurer', 'Auditor',
                'Superintendent of Public Instruction', 'Commissioner of Labor', 'Insurance Commissioner',
                'Corporation Commissioner', 'State Senate', 'State House']
LEG = ('State Senate', 'State House')

EXCLUDE_TYPE = re.compile(r'LOAN|REFUND|^PLEDGE$|PLEDGE MADE|FORGIVENESS|TRANSFER|INTEREST|REBATE|RETURN', re.I)
OTHER_FUNDS_KEEP = re.compile(r'ANONYMOUS|UNKNOWN|UNITEMIZED|UNIDENTIFIED', re.I)
PARTY_RE = re.compile(r'\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b', re.I)
ORG_KW = re.compile(r'\b(PAC|COMMITTEE|INC|LLC|UNION|ASSOCIATION|PARTY|CORP|CO|FUND|COUNCIL|FEDERATION|COMPANY|'
                    r'CORPORATION|ASSN|LLP|LP|TRIBE|NATION|CHAMBER|LOCAL)\b')
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')
NICK_GROUPS = ['MIKE MICHAEL MICK', 'BOB ROB ROBERT BOBBY ROBBIE', 'JIM JAMES JIMMY', 'JOE JOSEPH JOEY',
               'TOM THOMAS TOMMY', 'BILL WILLIAM WILL BILLY', 'DAN DANIEL DANNY', 'DAVE DAVID', 'STEVE STEVEN STEPHEN',
               'TONY ANTHONY', 'BEN BENJAMIN', 'RICK RICHARD RICH DICK RICKY', 'CHRIS CHRISTOPHER',
               'KATHY KATHLEEN KATHERINE KATE KATIE', 'BRAD BRADLEY', 'TIM TIMOTHY', 'GREG GREGORY', 'JEFF JEFFREY',
               'MATT MATTHEW', 'PAT PATRICK', 'SAM SAMUEL', 'NATE NATHAN NATHANIEL', 'ED EDWARD EDDIE',
               'JOHN JACK JOHNNY', 'FRED FREDERICK', 'RON RONALD RONNIE', 'DON DONALD DONNIE', 'KEN KENNETH KENNY',
               'LARRY LAWRENCE', 'JERRY GERALD', 'TED THEODORE', 'ANDY ANDREW DREW', 'ALEX ALEXANDER', 'NICK NICHOLAS',
               'JON JONATHAN', 'LIZ ELIZABETH BETH BETSY', 'SUE SUSAN SUZANNE', 'DEB DEBRA DEBORAH DEBBIE',
               'CINDY CYNTHIA', 'MEG MEGAN', 'JESS JESSICA', 'MANDY AMANDA', 'BECKY REBECCA', 'VICKI VICTORIA',
               'STAN STANLEY', 'CHUCK CHARLES CHARLIE', 'HANK HENRY', 'JAY JASON', 'TERRY TERRENCE TERRANCE',
               'GENE EUGENE', 'RANDY RANDALL', 'DOUG DOUGLAS', 'PHIL PHILLIP PHILIP', 'MARTY MARTIN', 'MEL MELVIN',
               'TREY THOMAS', 'CHIP CHARLES', 'TOBY TOBIAS', 'BUD', 'JOSH JOSHUA', 'ZACH ZACHARY', 'JAKE JACOB',
               'KEVIN KEV', 'CODY', 'TOMMY THOMAS', 'GABE GABRIEL', 'MARK MARCUS', 'DEWAYNE DWAYNE']
NICK = {}
for _g in NICK_GROUPS:
    for _n in _g.split():
        NICK.setdefault(_n, set()).update(_g.split())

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


COLS = {  # our key -> header substrings to look for (first match wins)
    'rid': ['receipt id', 'transaction id', 'contribution id'],
    'oid': ['org id', 'committee id', 'filer id'],
    'ftype': ['committee type', 'filer type'],
    'fname': ['committee name', 'filer name'],
    'cand': ['candidate name'],
    'rtype': ['receipt type', 'transaction/contribution type', 'contribution type', 'transaction type'],
    'otype': ['other funds'],
    'date': ['receipt date', 'contribution date', 'transaction date'],
    'amt': ['receipt amount', 'contribution amount', 'amount'],
    'stype': ['source type', 'contributor type', 'contributor or transaction source type'],
    'last': ['last name', 'source name', 'contributor name', 'contributor or source name'],
    'first': ['first name'],
    'office': ['office'],
    'district': ['district'],
    'party': ['party'],
}


def read_extract(path):
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.csv')] or z.namelist()
        with z.open(names[0]) as raw:
            rdr = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig', errors='replace', newline=''))
            hdr = [h.strip().lower() for h in next(rdr)]
            print('  columns:', hdr, flush=True)
            idx = {}
            for k, keys in COLS.items():
                for key in keys:
                    hit = [i for i, h in enumerate(hdr) if key in h and i not in idx.values()]
                    if hit:
                        idx[k] = hit[0]
                        break
            print('  column map:', {k: hdr[i] for k, i in idx.items()}, flush=True)
            for r in rdr:
                if len(r) < len(hdr) // 2:
                    continue
                yield {k: (r[i].strip() if i < len(r) else '') for k, i in idx.items()}


def load_book(tmp):
    """Candidates in the 2026 Candidate List Book: list of (name, office, district, party)."""
    if not shutil.which('pdftotext'):
        print('pdftotext not available; skipping the candidate list book')
        return []
    try:
        p = fetch(CAND_PDF, os.path.join(tmp, 'book.pdf'))
        txt = subprocess.run(['pdftotext', '-layout', p, '-'], capture_output=True, text=True, timeout=120).stdout
    except (SystemExit, Exception) as e:  # noqa: BLE001
        print('candidate list book not readable:', type(e).__name__, e)
        return []
    out, office, dist, party = [], None, None, None
    known = sorted(BOOK_OFFICES, key=len, reverse=True)
    other_hdrs = Counter()
    for line in txt.splitlines():
        s = line.strip()
        u = re.sub(r'\s+', ' ', s.upper())
        if not s:
            continue
        hit = next((k for k in known if u == k or u.startswith(k + ',') or u.startswith(k + ' DISTRICT')), None)
        if hit:
            office, dist, party = hit, None, None
            m = re.search(r'DISTRICT\s+(\d+)', u)
            if m:
                dist = str(int(m.group(1)))
            continue
        if (s == s.upper() and re.fullmatch(r"[A-Z][A-Z ,&.'/()-]{3,}", u) and u not in PARTY_HDR
                and re.search(r'JUDGE|JUSTICE|ATTORNEY|COUNTY|COMMISSIONER|SHERIFF|CLERK|ASSESSOR|COURT|BOARD|'
                              r'MEMBER|COUNCIL|MAYOR|REPRESENTATIVE|SENATOR|RETENTION|OFFICE|TREASURER|SUPERINTENDENT',
                              u)):
            other_hdrs[u] += 1
            office, dist, party = 'OTHER:' + u, None, None
            continue
        m = re.match(r'DISTRICT\s+(?:NO\.?\s*)?(\d+)\b', u)
        if m:
            dist, party = str(int(m.group(1))), None
            continue
        if u in PARTY_HDR:
            party = PARTY_HDR[u]
            continue
        m = re.match(r'^\d{5}\s+(.+?)\s{2,}', s) or re.match(r'^\d{5}\s+(.+?)\s+[A-Z][A-Za-z .\'-]+,\s*OK\b', s)
        if m and office:
            out.append((m.group(1).strip(), BOOK_OFFICES.get(office), dist, party))
    print('other office headers in the book (excluded):', other_hdrs.most_common(40))
    print('candidate list book entries:', len(out), Counter(o for _, o, _, _ in out).most_common(15))
    return out


def load_roster(root):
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
        if k[1:3] != FIPS or not v or v == 'Vacant':
            continue
        for nm in v.split(';'):
            out.append((nm.strip(), 'State Senate' if k[0] == 'U' else 'State House', str(int(k[3:]))))
    print('sitting legislators from site roster:', len(out))
    return out


def office_of(text):
    for pat, lab in OFFICE_PAT:
        if pat.search(text or ''):
            return lab
    return None


def place(cand, committee, book, roster, row_office='', row_dist=''):
    """(office, district, how, party) or (None,)*4. Exclusions (federal/local) return None too."""
    given, last = given_names(cand)
    if last:
        hits = {}
        for nm, off, dist, party in book:
            g2, l2 = given_names(nm)
            if l2 == last and g2 & given:
                hits[(off, dist)] = party
        if len(hits) == 1:
            (o, d), p = next(iter(hits.items()))
            if o is None:
                return None, None, 'federal', None
            return o, d, 'candidate book', p
        if len(hits) > 1:   # e.g. ran in a primary for one seat; prefer the committee-name office
            o = office_of(committee)
            c = [(k, p) for k, p in hits.items() if k[0] == o]
            if len(c) == 1:
                (o, d), p = c[0]
                return o, d, 'candidate book + committee name', p
        rs = {(o, d) for nm, o, d in roster if given_names(nm)[1] == last and given_names(nm)[0] & given}
        if len(rs) == 1:
            o, d = next(iter(rs))
            return o, d, 'roster', None
    o = office_of(row_office) or office_of(committee)
    if o:
        m = re.search(r'(?:DISTRICT|DIST|HD|SD)\s*#?\s*0*(\d{1,3})\b', (row_dist + ' ' + committee).upper())
        d = m.group(1) if m and o in LEG else None
        if o in LEG and not d and last:
            rs = {dd for nm, oo, dd in roster if oo == o and given_names(nm)[1] == last}
            if len(rs) == 1:
                d = next(iter(rs))
        return o, d, 'committee name', None
    return None, None, None, None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix=ST.lower() + '_money_')
    today = dt.date.today().isoformat()
    book = load_book(tmp)
    roster = load_roster(root)

    rows, ftypes = [], Counter()
    for y in YEARS:
        p = fetch(BULK.format(y=y), os.path.join(tmp, f'{y}.zip'))
        for r in read_extract(p):
            ftypes[r.get('ftype', '')] += 1
            rows.append(r)
        os.remove(p)
    print('filer/committee types:', ftypes.most_common(20))

    cmte_by_cand = defaultdict(set)
    for r in rows:
        if r.get('cand'):
            cmte_by_cand[first_last(r['cand'])].add(norm(r.get('fname')))

    agg, stats, through, seen = {}, Counter(), None, set()
    rtypes, stypes, ofund = Counter(), Counter(), Counter()
    for r in rows:
        if 'CANDIDATE' not in r.get('ftype', '').upper():
            continue
        rid = r.get('rid')
        if rid and rid in seen:
            stats['duplicate receipt ids'] += 1
            continue
        seen.add(rid)
        d = pdate(r.get('date'))
        if not d or d < CYCLE_FROM or d > today:
            continue
        rt, st = r.get('rtype', ''), r.get('stype', '')
        rtypes[rt] += 1
        stypes[st] += 1
        if EXCLUDE_TYPE.search(rt):
            stats['excluded (loan/refund/transfer/forgiveness/interest)'] += 1
            continue
        if re.search(r'OTHER', rt, re.I) and not re.search(r'CONTRIBUTION', rt, re.I):
            ofund[r.get('otype', '')] += 1
            if not OTHER_FUNDS_KEEP.search(r.get('otype', '') + ' ' + rt):
                stats['excluded other receipts'] += 1
                continue
        amt = money(r.get('amt'))
        if amt <= 0:
            continue
        oid = r.get('oid') or norm(r.get('fname'))
        a = agg.get(oid)
        if a is None:
            a = agg[oid] = {'cand': r.get('cand', ''), 'committee': r.get('fname', ''), 'total': 0.0, 'n': 0,
                            'by': Counter(), 'groups': defaultdict(float), 'gname': {},
                            'office': r.get('office', ''), 'district': r.get('district', ''), 'party': r.get('party', '')}
        cf, cl = first_last(a['cand'])
        own = cmte_by_cand.get((cf, cl), set()) | {norm(a['committee'])}
        is_ind = bool(re.search(r'INDIVIDUAL|PERSON', st, re.I)) or (not st and r.get('first'))
        group = None
        if is_ind:
            given, l = given_names(a['cand'])
            fn = norm(r.get('first')).split()[:1]
            ln = norm(r.get('last')).split()[-1:]
            kind = 'self' if (l and ln == [l] and fn and (fn[0] in given or fn[0] == cf)) else 'individuals'
        elif re.search(r'SELF|SPOUSE|^CANDIDATE$', st, re.I) and not re.search(r'COMMITTEE', st, re.I):
            kind = 'self'
        else:
            who = ' '.join(x for x in (r.get('last'), r.get('first')) if x)
            if norm(who) in own:
                stats['transfers from own committee skipped'] += 1
                continue
            if re.search(r'PARTY', st, re.I) or PARTY_RE.search(who) and re.search(r'PARTY|COMMITTEE', who, re.I):
                kind = 'party'
            elif re.search(r'COMMITTEE|PAC|POLITICAL|BUSINESS|CORPORATION|ORGANIZATION|UNION|ASSOCIATION|LLC|'
                           r'PARTNERSHIP|ENTITY|ORG|TRIBE|NATION', st, re.I):
                kind = 'pacs_orgs'
            else:
                kind = 'other'
            who = clean_org(who)
            if not person_like(who) and (kind != 'other' or ORG_KW.search(norm(who))):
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
        off, dist, h, party = place(a['cand'], a['committee'], book, roster, a['office'], a['district'])
        if not off:
            skipped[h or 'unplaced/local'] += 1
            if h != 'federal':
                unplaced.append((round(a['total']), a['cand'], a['committee'], a['office']))
            continue
        how[h] += 1
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] or None, 'office': off, 'district': dist,
            'committee': a['committee'] or None, 'committee_id': oid, 'party': party or (a['party'] or None),
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    print('placed by:', dict(how), 'skipped:', dict(skipped))
    print('largest unplaced candidate committees (local offices expected):')
    for u in sorted(unplaced, reverse=True)[:40]:
        print('  ', u)
    for f in filers:
        if f['office'] in LEG and not f['district']:
            print('  legislative filer without district:', f['office'], f['cand'], f['committee'], f['total'])
    filers.sort(key=lambda f: (OFFICE_ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': ST, 'source': SOURCE, 'src': PAGE, 'through': through, 'cycle_from': CYCLE_FROM,
        'notes': (f'Receipts reported to candidate committees for the {STATE_NAME} Legislature and statewide executive '
                  'offices, from the Guardian contributions and loans bulk extracts (as filed). Excludes loans, refunds, '
                  'transfers, interest and other non-contribution receipts, and transfers from the candidate\'s own '
                  'committees. Office, district and party from the State Election Board 2026 Candidate List Book where '
                  'the candidate filed in 2026.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', f'{ST}.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
