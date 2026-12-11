#!/usr/bin/env python3
"""Louisiana state campaign money, from the Louisiana Board of Ethics campaign finance data downloads.

Source page: https://www.ethics.la.gov/CampaignFinanceSearch/ShowPremadereports.aspx ("Campaign Finance
Downloadable Reports"), file "Contributions: 2024 - 2027" (CSV, no login). The file carries filer names but no
office, so filers are matched by name to the sitting legislators in this site's own roster (index.html) and to
the sitting statewide officials listed below (names as shown on each office's official site).

Writes data/state_money/LA.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/la.py <repo root>
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_la import likely_person  # noqa: E402

PAGE = 'https://www.ethics.la.gov/CampaignFinanceSearch/ShowPremadereports.aspx'
DATA = 'https://www.ethics.la.gov/Pub/CampFinan/DataDownload/ContributionReports/Contributions_2024_to_2027.csv'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
FIPS = '22'
# Sitting statewide executive officials (louisiana.gov "Executive Branch Elected Officials" lists the offices;
# names from each office's official site and this project's officials list).
STATEWIDE = [
    ('Jeff Landry', 'Governor'), ('Billy Nungesser', 'Lieutenant Governor'), ('Liz Murrill', 'Attorney General'),
    ('Nancy Landry', 'Secretary of State'), ('John Fleming', 'Treasurer'),
    ('Mike Strain', 'Commissioner of Agriculture and Forestry'), ('Tim Temple', 'Commissioner of Insurance'),
]
OFFICE_ORDER = [o for _, o in STATEWIDE] + ['State Senate', 'State House']

ORG_RE = re.compile(
    r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|APLC|UNION|ASSOCIATION|ASSOC|ASSN|PARTY|CORP|"
    r"CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|PARTNERS|FOUNDATION|"
    r"ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|SERVICES|ORGANIZATION|CAUCUS|DEMOCRATIC|"
    r"REPUBLICAN|GOP|AFL-CIO|SEIU|IBEW|TEAMSTERS|CHAMBER|REALTORS|INDUSTRIES|FIRM)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)
OWN_RE = re.compile(r"\b(FRIENDS OF|CAMPAIGN|COMMITTEE TO ELECT|ELECT|FOR SENATE|FOR HOUSE|FOR STATE)\b", re.I)
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')
NICK = {'BILL': 'WILLIAM', 'BILLY': 'WILLIAM', 'WILL': 'WILLIAM', 'BOB': 'ROBERT', 'ROB': 'ROBERT', 'BOBBY': 'ROBERT',
        'MIKE': 'MICHAEL', 'JIM': 'JAMES', 'JIMMY': 'JAMES', 'JAY': 'JAMES', 'ED': 'EDWARD', 'EDDIE': 'EDWARD',
        'TOM': 'THOMAS', 'TOMMY': 'THOMAS', 'DAN': 'DANIEL', 'DANNY': 'DANIEL', 'JOE': 'JOSEPH', 'JOEY': 'JOSEPH',
        'TONY': 'ANTHONY', 'RICK': 'RICHARD', 'DICK': 'RICHARD', 'RICH': 'RICHARD', 'STEVE': 'STEVEN',
        'CHRIS': 'CHRISTOPHER', 'MATT': 'MATTHEW', 'PAT': 'PATRICK', 'KIM': 'KIMBERLY', 'BETH': 'ELIZABETH',
        'LIZ': 'ELIZABETH', 'GREG': 'GREGORY', 'JEFF': 'JEFFREY', 'TIM': 'TIMOTHY', 'NICK': 'NICHOLAS',
        'SAM': 'SAMUEL', 'BEN': 'BENJAMIN', 'ALEX': 'ALEXANDER', 'KEN': 'KENNETH', 'LARRY': 'LAWRENCE',
        'TERRY': 'TERRENCE', 'DAVE': 'DAVID', 'CHUCK': 'CHARLES', 'CHARLIE': 'CHARLES', 'JOHNNY': 'JOHN',
        'JACK': 'JOHN', 'DON': 'DONALD', 'RON': 'RONALD', 'GERRY': 'GERALD', 'JERRY': 'GERALD', 'FRED': 'FREDERICK',
        'ANDY': 'ANDREW', 'DREW': 'ANDREW', 'TED': 'EDWARD', 'PHIL': 'PHILLIP', 'RAY': 'RAYMOND', 'VAL': 'VALARIE',
        'WES': 'WESLEY', 'DEE': 'DEANNA', 'JOHNNIE': 'JOHN', 'BRAD': 'BRADLEY', 'GLEN': 'GLENN', 'CAM': 'CAMERON'}

# Contributor type codes in the download. Person codes (individual, and officer roles such as treasurer, chairman,
# president, director) are counted as individuals and never listed; business, legal entity, financial institution,
# organization, PAC, political/party committee codes are organizations.
PERSON_CODES = {'IND', 'CHR', 'OFF', 'TRE', 'PRE', 'DTR', 'BEN'}
ORG_CODES = {'BUS', 'LEG', 'FIN', 'ORG', 'PAC', 'PCM', 'COM', 'R/E', 'SCM'}

csv.field_size_limit(1 << 30)


def fetch(url, dest, tries=4):
    last = None
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=600)
            n = 0
            with open(dest, 'wb') as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    n += len(b)
            print(f'GET {url} -> {n/1e6:.1f} MB', flush=True)
            return dest
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1}: {type(e).__name__}: {e}', flush=True)
            time.sleep(15 * (i + 1))
    raise SystemExit(f'could not fetch {url}: {last}')


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', s.upper().replace('&', ' AND ').replace("'", '')).split())


def toks(n):
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        a, b = n.split(',', 1)
        n = b + ' ' + a
    return [x for x in norm(n).replace('-', ' ').split() if x not in SUFFIX and len(x) > 0]


def firsts(t):
    out = set()
    for x in t:
        out.add(x)
        out.add(NICK.get(x, x))
    return out


def pdate(s):
    s = (s or '').strip()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    return m.group(0) if m else None


def money(s):
    try:
        return float(re.sub(r'[,$ ]', '', s or '') or 0)
    except ValueError:
        return 0.0


def load_roster(root):
    """Sitting legislators from this site's roster: list of (office, district, display name)."""
    s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    m = re.search(r"const LEGN=JSON\.parse\('(.*?)'\);", s)
    raw = re.sub(r"\\(.)", lambda x: x.group(1) if x.group(1) in "\\'\"" else '\\' + x.group(1), m.group(1))
    d = json.loads(raw)
    out = []
    for k, v in d.items():
        if k[1:3] != FIPS or not v or v == 'Vacant':
            continue
        for nm in v.split(';'):
            out.append(('State Senate' if k[0] == 'U' else 'State House', str(int(k[3:])), nm.strip()))
    print('sitting legislators in site roster:', len(out))
    return out


def col(hdr, *names):
    for n in names:
        if n in hdr:
            return n
    for n in names:
        for h in hdr:
            if n in h:
                return h
    return None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='la_money_')
    today = dt.date.today().isoformat()
    path = fetch(DATA, os.path.join(tmp, 'contrib.csv'))
    roster = load_roster(root)
    people = [(o, d, n) for n, o in STATEWIDE for d in [None]] + roster

    f = open(path, encoding='utf-8-sig', errors='replace', newline='')
    rdr = csv.reader(f)
    raw_hdr = next(rdr)
    hdr = [re.sub(r'[^a-z0-9]', '', h.lower()) for h in raw_hdr]
    print('columns:', raw_hdr)
    c_flast = col(hdr, 'filerlastname')
    c_ffirst = col(hdr, 'filerfirstname')
    c_fname = col(hdr, 'filername')
    c_rnum = col(hdr, 'reportnumber', 'reportid')
    c_ctype = col(hdr, 'contributortype')
    c_cname = col(hdr, 'contributorname')
    c_type = col(hdr, 'contributiontype')
    c_date = col(hdr, 'contributiondate', 'date')
    c_amt = col(hdr, 'contributionamt', 'contributionamount', 'amount')
    c_office = next((h for h in hdr if 'office' in h), None)
    print('using:', dict(flast=c_flast, ffirst=c_ffirst, fname=c_fname, ctype=c_ctype, cname=c_cname, type=c_type,
                         date=c_date, amt=c_amt, office=c_office))
    if not (c_cname and c_date and c_amt and (c_flast or c_fname)):
        raise SystemExit('expected columns not found')

    # Pass 1: filer names, categorical columns (no contributor names printed).
    filers = Counter()
    cat = defaultdict(Counter)
    shape = defaultdict(Counter)
    nrows = 0
    for r in rdr:
        if len(r) != len(hdr):
            cat['_badlen'][len(r)] += 1
            continue
        d = dict(zip(hdr, r))
        nrows += 1
        fname = (d.get(c_flast, '') + ', ' + d.get(c_ffirst, '')) if c_flast else d.get(c_fname, '')
        dd = pdate(d.get(c_date))
        if dd and dd >= CYCLE_FROM:
            filers[fname.strip(', ')] += 1
        for c in (c_ctype, c_type, c_office):
            if c:
                cat[c][d.get(c, '').strip()] += 1
        if dd and dd >= CYCLE_FROM and c_ctype:
            # Aggregate shape of each contributor type code (counts only, no names).
            k = d.get(c_ctype, '').strip()
            nm = d.get(c_cname, '')
            shape[k]['rows'] += 1
            shape[k]['org_word'] += bool(ORG_RE.search(nm))
            shape[k]['pac'] += bool(re.search(r'\bPAC\b|POLITICAL ACTION', nm, re.I))
            shape[k]['campaign'] += bool(OWN_RE.search(nm))
            shape[k]['party'] += bool(PARTY_RE.search(nm))
            shape[k]['person_like'] += likely_person(nm)
    f.close()
    print('rows:', nrows)
    for c, v in cat.items():
        print('values of', c, v.most_common(40))
    for k, v in sorted(shape.items(), key=lambda x: -x[1]['rows']):
        print('contributor type %-4s cycle rows %7d | org word %3d%% | PAC %3d%% | campaign %3d%% | party %3d%% | '
              'person-like %3d%%' % (k, v['rows'], *(100 * v[x] // max(v['rows'], 1)
                                     for x in ('org_word', 'pac', 'campaign', 'party', 'person_like'))))

    # Match filer records to sitting officials.
    match = {}
    for fn in filers:
        ft = toks(fn)
        nicks = set()
        for q, r2 in re.findall(r'"([^"]*)"|\(([^)]*)\)', fn):
            nicks |= set(norm(q or r2).split())
        if not ft or (len(ft) < 2 and not nicks) or ORG_RE.search(fn):
            continue
        given = firsts(ft[:-1]) | firsts(list(nicks))
        hits = []
        for off, dist, nm in people:
            pt = toks(nm)
            fl = ft[-1]
            last_ok = fl == pt[-1] or (len(pt) > 2 and fl == pt[-2]) or (len(ft) > 2 and ft[-2] == pt[-1]) \
                or (fl in pt[1:] and len(pt) > 2)
            if not last_ok:
                continue
            if given & firsts(pt[:-1]) or (len(ft) > 1 and ft[0][:3] == pt[0][:3]):
                hits.append((off, dist, nm))
        exact = [h for h in hits if toks(h[2])[-1] == ft[-1]]
        if len(exact) == 1:
            hits = exact
        if len(hits) == 1:
            match[fn] = hits[0]
        elif len(hits) > 1:
            print('ambiguous filer (skipped):', fn, '->', [h[:2] for h in hits])
    print('filer records matched to sitting officials:', len(match))
    got = set(match.values())
    for pp in people:
        if pp not in got:
            pl = toks(pp[2])[-1]
            near = [(fn, n) for fn, n in filers.items() if toks(fn) and toks(fn)[-1] == pl]
            print('no filer for', pp[:2], pp[2], '| same-last-name filer records:', near[:6])

    agg = {}
    stats = Counter()
    through = None
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        rdr = csv.reader(f)
        next(rdr)
        for r in rdr:
            if len(r) != len(hdr):
                continue
            d = dict(zip(hdr, r))
            fname = ((d.get(c_flast, '') + ', ' + d.get(c_ffirst, '')) if c_flast else d.get(c_fname, '')).strip(', ')
            if fname not in match:
                continue
            dd = pdate(d.get(c_date))
            if not dd or dd < CYCLE_FROM or dd > today:
                continue
            ttype = d.get(c_type, '') if c_type else ''
            if re.search(r'loan|refund|transfer', ttype, re.I):
                stats['excluded by contribution type'] += 1
                continue
            amt = money(d.get(c_amt))
            if amt <= 0:
                stats['zero or negative'] += 1
                continue
            off, dist, nm = match[fname]
            key = (off, dist, nm)
            a = agg.get(key)
            if a is None:
                a = agg[key] = {'cand': nm, 'office': off, 'district': dist, 'records': set(), 'total': 0.0, 'n': 0,
                                'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
            a['records'].add(fname)
            who = ' '.join((d.get(c_cname) or '').split())
            wn = norm(who)
            ctype = (d.get(c_ctype, '') if c_ctype else '').strip().upper()
            ct = toks(nm)
            wt = set(toks(who))
            is_self = ct and ct[-1] in wt and (firsts(ct[:-1]) & firsts(list(wt)))
            group = None
            if is_self and not ORG_RE.search(who):
                kind = 'self'
            elif is_self and OWN_RE.search(who):
                stats['transfers from own committee skipped'] += 1
                continue
            elif ctype in PERSON_CODES:
                kind = 'individuals'
            elif ctype == 'CAN':
                kind = 'other'           # another candidate giving as a person: not listed
            elif ctype in ORG_CODES:
                kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
                group = who
            else:
                kind = 'other'
                group = who if ORG_RE.search(who) else None
                if group:
                    kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
            if group and likely_person(group):
                stats['org-type names dropped from top_groups as possible persons'] += 1
                group = None
            a['total'] += amt
            a['n'] += 1
            a['by'][kind] += amt
            if group:
                a['groups'][wn] += amt
                a['gname'].setdefault(wn, who)
            if through is None or dd > through:
                through = dd
    print('stats:', dict(stats))

    out_f = []
    for a in agg.values():
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        out_f.append({
            'cand': a['cand'], 'office': a['office'], 'district': a['district'],
            'committee': '; '.join(sorted(a['records'])), 'committee_id': '; '.join(sorted(a['records'])),
            'party': None, 'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    out_f.sort(key=lambda x: (OFFICE_ORDER.index(x['office']), int(x['district'] or 0), -x['total']))
    out = {
        'st': 'LA', 'source': 'Louisiana Board of Ethics', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions reported to candidates in the Board of Ethics "Contributions: 2024 - 2027" download '
                  '(itemized contributions as filed; loans are a separate file and not included; refunds and '
                  'transfers from the candidate\'s own committee excluded). The file has no office field: filers are '
                  'matched by name to sitting legislators and statewide officials only, so challengers are not shown.'),
        'filers': out_f,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'LA.json'), 'w', encoding='utf-8') as fo:
        json.dump(out, fo, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(out_f), 'through': through,
                      'by_office': Counter(x['office'] for x in out_f),
                      'total_raised': round(sum(x['total'] for x in out_f), 2)}))


if __name__ == '__main__':
    main()
