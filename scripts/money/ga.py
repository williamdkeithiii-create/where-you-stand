#!/usr/bin/env python3
"""Georgia state campaign money, from the Georgia Government Transparency and Campaign Finance
Commission's PeachFile public Data Download (bulk CSV of "Contributions, Loans and Interest Earned").

Source page: https://peachfile.ethics.ga.gov/ (public site, Campaign Finance > Download Data).
The page's own public, no-login requests are used: the file list (GetDataDownloadDetails) and the
yearly contribution CSV (ExportPublicData/GetExportPublicDownloadData, type CSV). The bulk CSV has no
office field, so each filing entity is matched by its registered names to this site's roster of
sitting legislators and to Georgia's sitting statewide officers, else to the office its committee
name states (e.g. 'Smith for State Senate').

Writes data/state_money/GA.json: per candidate committee for state legislative and statewide
executive offices, the cycle total and the top organization / PAC / party donors.
Individual (person) donor names are never written or printed.

Standard library only. Run: python3 -I scripts/money/ga.py <repo root>
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter, defaultdict

PAGE = 'https://peachfile.ethics.ga.gov/'
API = 'https://api-peachfile.ethics.ga.gov/api'   # webApiUrl in the PeachFile web app's own config
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
csv.field_size_limit(1 << 30)
NREQ = 0

ORG_RE = re.compile(
    r"\b(PAC|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|LP|PLLC|PC|PA|UNION|ASSOCIATION|ASSN|ASSOC|PARTY|"
    r"CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|"
    r"PARTNERS|PARTNERSHIP|TRUST|FOUNDATION|ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|"
    r"SERVICES|ORGANIZATION|CAUCUS|VICTORY|FRIENDS|CITIZENS|DEMOCRATIC|DEMOCRATS|REPUBLICAN|"
    r"REPUBLICANS|GOP|AFL-CIO|SEIU|IBEW|TEAMSTERS|GEORGIANS|GEORGIA|ACTION|INDUSTRIES|SYSTEMS|"
    r"HEALTH|HEALTHCARE|HOSPITAL|PHARMA|ENERGY|POWER|INSURANCE|REALTORS|BUILDERS|CONTRACTORS|"
    r"AMERICA|AMERICAN|NATIONAL|INTERNATIONAL|USA|GOOD GOVERNMENT|PROPERTIES|INVESTMENTS|CAPITAL|"
    r"MANAGEMENT|SOLUTIONS|TECHNOLOGIES|CONSULTING|LAW|FIRM|ATTORNEYS|DEVELOPMENT|MEDICAL|DENTAL|"
    r"NETWORK|LIST|DEPOT|MAINTENANCE|SUPPLY|FARMS|MARKET|PHARMACY|BANCORP|MOTORS|AIRLINES)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)
CAND_CMTE_RE = re.compile(r"\b(FOR|ELECT|RE-?ELECT|CAMPAIGN|COMMITTEE|CMTE|FRIENDS|PAC|TEAM)\b", re.I)
STRICT_ORG_RE = re.compile(r"\b(PAC|COMMITTEE|INC|LLC|LLP|PLLC|LTD|CORP|CORPORATION|COMPANY|ASSOCIATION|UNION|FUND|"
                           r"PARTY|FOUNDATION|COUNCIL|FEDERATION|CAUCUS|AFL-CIO|\w*PAC)\b|\bP\.?\s?C\.?$|,\s*CO\.?$|\bP\.C\.", re.I)


PERSON_MARK_RE = re.compile(r"\b(DR|MR|MRS|MS|JR|SR|ATTY|ESQ|AT LAW|MD|DDS|DMD)\b")


def org_name(full, first):
    """The contributor's name only when it is clearly an organization, never a person's name."""
    if not full:
        return None
    m = re.search(r"\s(?:D/B/A|DBA)\s+(.+)$", full, re.I)
    if m and not STRICT_ORG_RE.search(full[:m.start()]):   # 'Person Name DBA Business' -> the business only
        full = m.group(1).strip()
        first = ''
    u = norm(full)
    if PERSON_MARK_RE.search(u) and not STRICT_ORG_RE.search(full):
        return None
    if first:
        return full if STRICT_ORG_RE.search(full) else None
    if STRICT_ORG_RE.search(full):
        return full
    if re.search(r"[,/;]", full):
        return None     # e.g. two people listed together
    toks = u.split()
    if 2 <= len(toks) <= 3 and all(t.isalpha() for t in toks):
        # 'Georgia Brown' could be a person: the keyword must not be the first word
        rest = ' '.join(toks[1:])
        return full if (ORG_RE.search(rest) or CAND_CMTE_RE.search(rest)) else None
    if ORG_RE.search(full) or CAND_CMTE_RE.search(full):
        return full
    if len(toks) == 1:
        # one word: only acronyms (AFLAC, GTLA) or mixed-case brand names (DaVita), not a lone surname
        w = full.strip()
        return full if (w.isupper() and len(w) <= 5) or re.search(r"[a-z][A-Z]", w) else None
    if 2 <= len(toks) <= 3 and all(t.isalpha() for t in toks):
        return None  # could be a person's name typed into one field
    return full


CMTE_STOP = set('FOR TO THE OF ELECT REELECT RE COMMITTEE CMTE CAMPAIGN FRIENDS INC LLC GEORGIA GEORGIANS GA ALL '
                'GOVERNOR LT LIEUTENANT ATTORNEY GENERAL SECRETARY STATE SENATE HOUSE PSC PUBLIC SERVICE COMMISSION '
                'SUPERINTENDENT INSURANCE AGRICULTURE LABOR COMMISSIONER DISTRICT HD SD KEEP TEAM AND A'.split())
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V', 'MR', 'MRS', 'MS', 'DR', 'HON', 'REP', 'SEN')


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def name_parts(n):
    """(given-name tokens, last name) from 'LAST, FIRST MIDDLE' or 'FIRST MIDDLE LAST [SUFFIX]'."""
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        last, first = n.split(',', 1)
        g = [x for x in norm(first).split() if x not in SUFFIX]
        l = [x for x in norm(last).split() if x not in SUFFIX]
    else:
        t = [x for x in norm(n).split() if x not in SUFFIX]
        g, l = t[:-1], t[-1:]
    return g, (l[-1] if l else '')


def http(url, body=None, dest=None, tries=4):
    """POST JSON (or GET) one request at a time, politely; returns bytes or writes dest."""
    global NREQ
    last = None
    for i in range(tries):
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json, text/csv, */*'}
            data = None
            if body is not None:
                data = json.dumps(body).encode()
                h['Content-Type'] = 'application/json'
            NREQ += 1
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=600) as r:
                if dest:
                    n = 0
                    with open(dest, 'wb') as f:
                        while True:
                            b = r.read(1 << 20)
                            if not b:
                                break
                            f.write(b)
                            n += len(b)
                    print(f'downloaded {url.rsplit("/", 1)[-1]} {body}: {n/1e6:.1f} MB', flush=True)
                    time.sleep(2)
                    return dest
                b = r.read()
                time.sleep(1)
                return b
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code}'
            if e.code == 400:
                print('  400 reply:', e.read()[:600], flush=True)
            if e.code in (400, 401, 403, 404, 405, 406, 429):
                print(f'  {url}: {last} (not retried)', flush=True)
                if e.code == 429:
                    time.sleep(30)
                    continue
                return None
        except Exception as e:  # noqa: BLE001
            last = f'{type(e).__name__}: {e}'
        print(f'  retry {i+1} for {url}: {last}', flush=True)
        time.sleep(10 * (i + 1))
    print(f'  giving up on {url}: {last}', flush=True)
    return None


def classify_office(o):
    o = (o or '').strip().lower()
    if not o or re.search(r"congress|united states|u\.\s?s\.|federal|county|city|municipal|school|board of ed|"
                          r"district attorney|solicitor|judge|court|clerk|sheriff|coroner|magistrate|"
                          r"assessor|surveyor|tax commissioner|commissioner of roads|mayor|council|alderman|"
                          r"public service", o):
        if 'public service' in o:
            return 'Public Service Commission'
        return None
    if 'senat' in o:
        return 'State Senate'
    if 'representative' in o or re.search(r'\bhouse\b', o):
        return 'State House'
    if 'lieutenant governor' in o or re.search(r'\blt\.? governor', o):
        return 'Lieutenant Governor'
    if 'governor' in o:
        return 'Governor'
    if 'attorney general' in o:
        return 'Attorney General'
    if 'secretary of state' in o:
        return 'Secretary of State'
    if 'school superintendent' in o or 'superintendent of schools' in o:
        return 'State School Superintendent'
    if 'insurance' in o:
        return 'Insurance Commissioner'
    if 'agriculture' in o:
        return 'Agriculture Commissioner'
    if 'labor' in o:
        return 'Labor Commissioner'
    return None


# Sitting Georgia statewide constitutional officers (December 2026), used only to recognise their
# campaign committees by name; the bulk file names the filing committee, not the office.
STATEWIDE = [('Brian Kemp', 'Governor'), ('Burt Jones', 'Lieutenant Governor'), ('Chris Carr', 'Attorney General'),
             ('Brad Raffensperger', 'Secretary of State'), ('Richard Woods', 'State School Superintendent'),
             ('John King', 'Insurance Commissioner'), ('Tyler Harper', 'Agriculture Commissioner'),
             ('Barbara Rivera Holmes', 'Labor Commissioner')]
STATEWIDE_OFFICES = {'Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State',
                     'State School Superintendent', 'Insurance Commissioner', 'Agriculture Commissioner',
                     'Labor Commissioner', 'Public Service Commission'}
LOCAL_RE = re.compile(r"\b(COUNTY|CITY|MAYOR|COUNCIL|ALDERMAN|SHERIFF|CLERK|CORONER|JUDGE|JUSTICE|COURT|"
                      r"MAGISTRATE|PROBATE|SOLICITOR|DISTRICT ATTORNEY|DA|BOARD|BOE|SCHOOL BOARD|"
                      r"TAX COMMISSIONER|COMMISSIONER OF|COMMISSION CHAIR|CONGRESS|CONGRESSIONAL|US SENATE|"
                      r"U S SENATE|US HOUSE|SENATOR OSSOFF)\b")
OFFICE_WORDS = [
    (r"\bLT GOV|\bLT GOVERNOR|LIEUTENANT GOVERNOR|\bLG\b", 'Lieutenant Governor'),
    (r"\bGOVERNOR\b|\bGOV\b", 'Governor'),
    (r"ATTORNEY GENERAL|\bAG\b", 'Attorney General'),
    (r"SECRETARY OF STATE|\bSOS\b", 'Secretary of State'),
    (r"SUPERINTENDENT", 'State School Superintendent'),
    (r"INSURANCE", 'Insurance Commissioner'),
    (r"AGRICULTURE", 'Agriculture Commissioner'),
    (r"LABOR COMMISSIONER", 'Labor Commissioner'),
    (r"\bPSC\b|PUBLIC SERVICE", 'Public Service Commission'),
    (r"\bSTATE SENATE\b|\bSENATE\b|\bSD ?\d", 'State Senate'),
    (r"\bSTATE HOUSE\b|\bHOUSE\b|\bHD ?\d|STATE REP|REPRESENTATIVE", 'State House'),
]


def office_words(text):
    """Offices named in a committee's registered name, e.g. 'Smith for State Senate' -> {'State Senate'}."""
    u = norm(text)
    found = []
    for pat, off in OFFICE_WORDS:
        if re.search(pat, u):
            if off == 'Governor' and 'Lieutenant Governor' in found:
                continue
            found.append(off)
    m = re.search(r"\b(?:HD|SD|DISTRICT|DIST)\s*(\d{1,3})\b", u)
    return found, (str(int(m.group(1))) if m else None)


NICK = {}
for grp in ('MIKE MICHAEL', 'BILL WILLIAM WILL BILLY', 'BOB ROBERT ROB BOBBY', 'JIM JAMES JIMMY', 'TOM THOMAS TOMMY',
            'DICK RICHARD RICK RICKY RICH', 'CHUCK CHARLES CHARLIE', 'BEN BENJAMIN', 'TIM TIMOTHY', 'ED EDWARD EDDIE',
            'DAN DANIEL DANNY', 'DAVE DAVID', 'STEVE STEVEN STEPHEN', 'LARRY LAWRENCE', 'TONY ANTHONY', 'JOE JOSEPH',
            'KATIE KATHERINE KATHRYN KATE', 'LIZ ELIZABETH BETH', 'PATTY PATRICIA PAT', 'SAM SAMUEL', 'ALEX ALEXANDER',
            'ANDY ANDREW DREW', 'CHRIS CHRISTOPHER', 'MATT MATTHEW', 'NICK NICHOLAS', 'RON RONALD', 'DON DONALD',
            'JERRY GERALD', 'JEFF JEFFREY', 'GREG GREGORY', 'DOUG DOUGLAS', 'JON JONATHAN', 'JOHN JOHNNY JACK',
            'KIM KIMBERLY', 'DEBBIE DEBORAH DEB', 'SUSAN SUE', 'TERRY TERRENCE', 'VICKI VICTORIA', 'GAIL ABIGAIL',
            'LEE LEROY', 'ROGER ROG', 'FRANK FRANKLIN FRANCIS', 'HAROLD HAL', 'DARLENE DAR', 'CAROLYN CAROL'):
    for n in grp.split():
        NICK.setdefault(n, set()).update(grp.split())


def lev1(a, b):
    """True when a and b differ by at most one edit."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


class Matcher:
    """Which sitting official (or which office) a filing entity is, from its registered names."""

    def __init__(self, roster):
        self.people = []   # (first, last, office, district, display name, statewide?)
        for (f, l), v in roster.items():
            self.people.append((f, l, v[0], v[1], v[3], v[0] in STATEWIDE_OFFICES))
        have = {(p[0], p[1]) for p in self.people}
        for nm, off in STATEWIDE:
            g, l = name_parts(nm)
            if (g[0], l) not in have:
                self.people.append((g[0], l, off, None, nm, True))
        self.by_last = defaultdict(list)
        self.firsts = Counter(p[0] for p in self.people if not p[5])
        self.lasts = Counter(p[1] for p in self.people if not p[5])
        for p in self.people:
            self.by_last[p[1]].append(p)

    @staticmethod
    def first_ok(f, given):
        if not given:
            return False
        g = given[0]
        return g == f or g in NICK.get(f, ()) or (len(f) >= 3 and len(g) >= 3 and (g.startswith(f) or f.startswith(g)))

    def match(self, fname, cname):
        text = f'{fname} {cname}'
        offs, dist = office_words(text)
        toks = set(norm(text).split())
        compat = (lambda p: not offs or p[2] in offs or (p[5] and any(o in STATEWIDE_OFFICES for o in offs)))
        # A. filed as a person: "Last, First M."
        if ',' in fname and not ORG_RE.search(fname) and not CAND_CMTE_RE.search(fname):
            g, l = name_parts(fname)
            hits = [p for p in self.by_last.get(l, []) if self.first_ok(p[0], g)]
            if not hits:   # initials only ('Stephens, James R.' for Ron Stephens), surname unique
                same = [p for p in self.by_last.get(l, []) if not p[5]]
                if len(same) == 1 and any(len(x) == 1 and x == same[0][0][0] for x in g[1:]):
                    hits = same
            if len(hits) == 1:
                return hits[0], 'person name'
            if not norm(cname) or norm(cname) == norm(fname):
                return None, None
            fname = ''   # try the committee name instead
        # B. full name inside the committee name ("Burt Jones for Georgia").
        hits = [p for p in self.people if p[1] in toks and (p[0] in toks or any(self.first_ok(p[0], [t]) for t in toks if len(t) >= 3 and t != p[1]))]
        if not hits:   # a misspelled surname next to the right first name
            hits = [p for p in self.people if p[0] in toks and len(p[1]) >= 7 and any(len(t) >= 6 and lev1(t, p[1]) for t in toks)]
        hits = [p for p in hits if p[0] in toks] or hits
        if len(hits) > 1:
            hits = [p for p in hits if compat(p)] or hits
        if len(hits) == 1:
            return hits[0], 'committee name'
        if hits:
            return None, None
        if LOCAL_RE.search(norm(text)):
            return None, None
        names = toks - CMTE_STOP - {'INC', 'LLC', 'OF', 'IN', 'NEIGHBORS', 'PEOPLE', 'CITIZENS', 'CAMPAIGN', 'FUND',
                                    'FUNDS', 'VOTE', 'RETAIN', 'BETTER', 'NEW', 'EDUCATION', 'GOOD', 'GOVERNMENT'}
        names = {t for t in names if not t.isdigit() and len(t) > 1}
        # C. a statewide officer by one name, statewide office words or a name no legislator shares.
        sw = [p for p in self.people if p[5] and (p[0] in toks or p[1] in toks)]
        if len(sw) == 1 and len(names) == 1:
            p = sw[0]
            key = p[0] if p[0] in toks else p[1]
            if (offs and all(o in STATEWIDE_OFFICES for o in offs)) or \
                    (not offs and key == p[1] and not self.firsts.get(key) and not self.lasts.get(key)):
                return p, 'statewide name'
        # D. a legislator by last name alone (unique), or by first name with the chamber named.
        if len(names) != 1:
            hits = []   # another given name is present ('Heather White'): a single-name match would be a guess
        else:
            hits = [p for p in self.people if not p[5] and p[1] in toks and compat(p)
                    and not any(q[5] and (q[1] in toks) for q in self.people)]
            hits = [p for p in hits if sum(1 for q in self.people if q[1] == p[1] and compat(q)) == 1]
        if len(hits) == 1:
            return hits[0], 'last name'
        if offs and len(offs) == 1 and offs[0] in ('State Senate', 'State House') and len(names) == 1:
            hits = [p for p in self.people if not p[5] and p[2] == offs[0] and p[0] in toks]
            if len(hits) == 1 and sum(1 for p in self.people if p[2] == offs[0] and p[0] == hits[0][0]) == 1:
                return hits[0], 'first name + chamber'
        if not offs and len(names) == 1:   # 'Tangie for Georgia': a first name no other official has
            key = next(iter(names))
            hits = [p for p in self.people if p[0] == key]
            hits = [p for p in hits if not p[5]] if len(hits) == 1 else hits
            if len(hits) == 1 and not self.lasts.get(key) and len(key) >= 4:
                return hits[0], 'first name only'
        # E. office named in the committee name, candidate not a sitting official.
        if len(offs) == 1:
            return (None, None, offs[0], dist, None, False), 'office in name'
        return None, None


def load_roster(root):
    """Sitting Georgia legislators (+ governor) from this site's own roster in index.html."""
    out = {}
    try:
        s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
        m = re.search(r"const LEGN=JSON\.parse\('(.*?)'\);", s)
        raw = re.sub(r"\\(.)", lambda x: x.group(1) if x.group(1) in "\\'\"" else '\\' + x.group(1), m.group(1))
        d = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        print('site roster not readable:', type(e).__name__, e)
        return out
    for k, v in d.items():
        if k[1:3] != '13' or not v or v == 'Vacant':
            continue
        off = 'State Senate' if k[0] == 'U' else 'State House'
        for nm in v.split(';'):
            g, l = name_parts(nm)
            if g and l:
                out.setdefault((g[0], l), (off, str(int(k[3:])), None, nm.strip()))
    try:
        g = re.search(r"const GOVS = (\[.*?\]);\n", s)
        for x in json.loads(g.group(1)):
            if x.get('st') == 'GA' and x.get('governor'):
                gg, l = name_parts(x['governor'])
                out.setdefault((gg[0], l), ('Governor', None, None, x['governor']))
    except Exception as e:  # noqa: BLE001
        print('site governor list not readable:', type(e).__name__)
    print('sitting legislators (+ governor) from site roster:', len(out))
    return out


def pdate(s):
    s = (s or '').strip()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    return '%s-%s-%s' % m.groups() if m else None


def money(s):
    try:
        return float(re.sub(r'[,$\s]', '', s or '') or 0)
    except ValueError:
        return 0.0


def rows(path):
    with open(path, 'rb') as fb:
        head = fb.read(4)
    if head[:2] == b'PK':
        z = zipfile.ZipFile(path)
        raw = io.TextIOWrapper(z.open(z.namelist()[0]), encoding='utf-8-sig', errors='replace', newline='')
    else:
        raw = open(path, encoding='utf-8-sig', errors='replace', newline='')
    with raw:
        rdr = csv.reader(raw)
        hdr = [h.strip() for h in next(rdr)]
        for r in rdr:
            yield dict(zip(hdr, r))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='ga_money_')
    today = dt.date.today().isoformat()
    this_year = dt.date.today().year

    # File list on the public Data Download page.
    years, extracted = ['2025', '2026'], None
    b = http(f'{API}/PublicFiledReportAndDownload/GetDataDownloadDetails',
             {'DataType': None, 'pageNumber': 1, 'pageSize': 50, 'sortBy': None, 'sortType': None})
    try:
        for it in json.loads(b)['data']['items']:
            print('data download item:', it.get('transactionTypeCode'), it.get('dataType'), it.get('year'),
                  it.get('dataExtractedDate'), it.get('totalRows'))
            if it.get('transactionTypeCode') == 'TCON':
                ys = [y.strip() for y in str(it.get('year') or '').split(',') if y.strip().isdigit()]
                years = [y for y in ys if 2025 <= int(y) <= this_year] or years
                extracted = str(it.get('dataExtractedDate') or '')[:10] or None
    except Exception as e:  # noqa: BLE001
        print('data download list not readable:', type(e).__name__)
    print('contribution filing years used:', years, 'extracted', extracted)

    paths = []
    for y in years:
        p = http(f'{API}/ExportPublicData/GetExportPublicDownloadData',
                 {'transactionTypeCode': 'TCON', 'type': 'CSV', 'filingYear': y}, dest=os.path.join(tmp, f'TCON_{y}.csv'))
        if p:
            paths.append(p)
    if not paths:
        raise SystemExit('no contribution file could be downloaded')

    roster = load_roster(root)
    matcher = Matcher(roster)

    # Pass 1: dedupe by Transaction Id (keep the record from the latest-filed report).
    best = {}
    variants = defaultdict(set)
    regtypes, ttypes, subtypes, ktypes = Counter(), Counter(), Counter(), Counter()
    nrows = 0
    for p in paths:
        for r in rows(p):
            nrows += 1
            regtypes[r.get('Registration Type', '')] += 1
            if r.get('Registration Type', '') != 'Candidate/Candidate Campaign Committee':
                continue
            tid = (r.get('Transaction Id') or '').strip()
            filed = pdate(r.get('Report Filed Date')) or ''
            k = tid or f'{p}:{nrows}'
            variants[(r.get('Filing Entity ID') or '').strip()].add(
                (r.get('Filing Entity Name', ''), r.get('Campaign Committee Name', '') or r.get('Filing Entity Name', '')))
            cur = best.get(k)
            if cur is None or (filed, r.get('Amended') == 'Y') >= cur[0]:
                best[k] = ((filed, r.get('Amended') == 'Y'), r)
    print('contribution rows read:', nrows, '| candidate-committee transactions (deduped):', len(best))
    print('registration types:', regtypes.most_common(10))

    agg = {}
    unmapped = Counter()
    office_src = Counter()
    office_cache = {}
    through = None
    months = Counter()
    for _, r in best.values():
        ttype = r.get('Transaction Type', '')
        ttypes[ttype] += 1
        if ttype != 'Contribution':
            continue  # loans, loan payments/forgiveness, interest, returned contributions
        d = pdate(r.get('Transaction Date'))
        if not d or d < CYCLE_FROM or d > today:
            continue
        amt = money(r.get('Transaction Amount'))
        if amt <= 0:
            continue
        fid = (r.get('Filing Entity ID') or '').strip()
        fname = r.get('Filing Entity Name', '')
        cname = r.get('Campaign Committee Name', '') or fname
        if fid not in office_cache:
            hit = None
            for vf, vc in sorted(variants.get(fid, {(fname, cname)})):
                p, how = matcher.match(vf, vc)
                if p and (hit is None or (hit[3] == 'office in name' and how != 'office in name')):
                    hit = (p[2], p[3], None, how, p[4])
            office_cache[fid] = hit
        hit = office_cache[fid]
        if not hit:
            unmapped[(fid, fname)] += amt
            continue
        off, dist, party, how, who = hit
        sub = r.get('Transaction Sub Type', '')
        subtypes[sub] += 1
        ktype = (r.get('Contributor Type') or '').strip()
        ktypes[ktype] += 1
        kl = ktype.lower()
        last, first = (r.get('Contributor Last Name') or '').strip(), (r.get('Contributor First Name') or '').strip()
        full = ' '.join(x for x in (first, last) if x)
        cg, cl = name_parts(who or fname)
        if who or (',' in fname and not ORG_RE.search(fname)):
            is_self = bool(cl) and bool(first) and norm(last).split()[-1:] == [cl] and \
                Matcher.first_ok(cg[0] if cg else '', norm(first).split()[:1])
        else:   # committee name only, e.g. 'Smith for Governor': a contributor named Smith is the candidate or family
            ct = set(norm(cname + ' ' + fname).split()) - CMTE_STOP
            ln = norm(last).split()[-1:]
            is_self = bool(first) and bool(ln) and ln[0] in ct and (len(ct) == 1 or norm(first).split()[:1][0] in ct)
        group = None
        if kl == 'self' or is_self:
            kind = 'self'
        elif kl in ('individual', 'lobbyist', 'spouse / dependent child'):
            kind = 'individuals'
        elif kl == 'candidate / candidate committee' or (not first and CAND_CMTE_RE.search(full)):
            if norm(full) in (norm(cname), norm(fname)) or (not first and norm(last) == norm(cname)):
                continue  # transfer from the candidate's own committee
            ctoks = set(norm(full).split()) - CMTE_STOP - {'OF', 'INC', 'LLC', 'CONGRESS', 'ACCT', 'ACCOUNT'}
            mine = {cl} | set(cg) | set().union(*(NICK.get(g, set()) for g in cg)) if cl else set()
            if cl and cl in ctoks and ctoks <= mine | {x for x in ctoks if len(x) == 1 or x.isdigit()}:
                continue  # the candidate's own other committee (e.g. 'Friends of Jane Doe-Senate')
            kind = 'pacs_orgs'
            group = org_name(full, first) if not first else None
        elif kl in ('non-candidate committee', 'corporation / business / unregistered committee', 'financial institution'):
            kind = 'party' if PARTY_RE.search(full) and re.search(r'PARTY|COMMITTEE|GOP|CAUCUS', full, re.I) else 'pacs_orgs'
            group = org_name(full, first)
        else:
            kind = 'other'  # includes unitemized contributions (contributor not disclosed)
            if full and not first and ORG_RE.search(full) and org_name(full, first):
                kind, group = 'pacs_orgs', full
        office_src[how] += 1
        a = agg.setdefault(fid, {'cand': who or fname, 'office': off, 'dist': dist, 'party': party, 'committee': cname,
                                 'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}})
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        if group:
            gk = norm(group)
            a['groups'][gk] += amt
            a['gname'].setdefault(gk, group)
        months[d[:7]] += 1
        if through is None or d > through:
            through = d
    print('transaction types:', ttypes.most_common(10))
    print('sub types (kept):', subtypes.most_common(10))
    print('contributor types (kept):', ktypes.most_common(15))
    print('office source (rows):', office_src.most_common())
    print('office source (filers):', Counter(v[3] for v in office_cache.values() if v).most_common())
    print('kept rows by month:', sorted(months.items()))
    print('candidate filers with cycle money but no state office match:', len(unmapped),
          'amount', round(sum(unmapped.values())))
    for (fid, fname), v in unmapped.most_common(80):
        print(f'  unmatched candidate filer {fid} | {fname} | {v:.0f}')

    filers = []
    for fid, a in agg.items():
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] or None, 'office': a['office'], 'district': a['dist'],
            'committee': a['committee'], 'committee_id': fid, 'party': a['party'],
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (f['office'], int(f['district'] or 0), -f['total']))
    out = {
        'st': 'GA', 'source': 'Georgia Government Transparency and Campaign Finance Commission (PeachFile)',
        'src': PAGE, 'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('PeachFile public bulk contribution files (filing years %s, extracted %s), candidate committees '
                  'only; itemized (over $100), unitemized, in-kind and anonymous contributions; excludes loans, '
                  'interest, returned contributions and transfers from the candidate\'s own committee. Reports filed '
                  'in the Commission\'s earlier e-filing system (most of 2025) are not in these files. Unitemized '
                  'contributions are counted under other. The bulk file has no office field: office and district are this site\'s roster of '
                  'sitting officials matched to the filer\'s registered names, else the office named in the committee name '
                  '(sitting officials are listed under their current office).' % (', '.join(years), extracted or 'n/a')),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'GA.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': NREQ,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
