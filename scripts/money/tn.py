#!/usr/bin/env python3
"""Tennessee state campaign money, from the Registry of Election Finance's public Online Campaign Finance search.

The Registry offers no bulk file. Its public "Search Contributions & Expenditures" page
(https://apps.tn.gov/tncamp/public/cesearch.htm, no login) returns results in batches with a CSV export link
("Export options: CSV"). This script runs that search the way the page does, one request at a time a few seconds
apart: contributions to candidates, for the 2026 and 2028 election years and report years 2025 and 2026, once per
contributor kind (individual, business/organization, PAC, candidate), exporting each batch. Office, district and
party come from the same site's "Search Candidates & PACs" CSV export (https://apps.tn.gov/tncamp/public/cpsearch.htm).

Writes data/state_money/TN.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/tn.py <repo root>
"""
import csv
import html
import datetime as dt
import http.cookiejar
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_tn import likely_person  # noqa: E402

B = 'https://apps.tn.gov/tncamp/public/'
PAGE = B + 'cesearch.htm'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 2.5
MAX_REQ = 700
STAGE = os.environ.get('TN_STAGE', '')
ELECTION_YEARS = {'234': '2026', '239': '2028'}      # values as the page's Election Year list gives them
REPORT_YEARS = ['2025', '2026']
OFFICES = {'2': 'Governor', '3': 'State Senate', '4': 'State House'}
KINDS = {'fromIndividual': 'individuals', 'fromOrganization': 'pacs_orgs', 'fromPAC': 'pacs_orgs',
         'fromCandidate': 'candidate'}
EXPORT = 'd-1341904-e=1&6578706f7274=1'
ORG_RE = re.compile(
    r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|UNION|ASSOCIATION|ASSOC|ASSN|PARTY|CORP|"
    r"CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|PARTNERS|FOUNDATION|"
    r"ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|SERVICES|ORGANIZATION|CAUCUS|DEMOCRATIC|"
    r"REPUBLICAN|GOP|AFL-CIO|SEIU|IBEW|TEAMSTERS|CHAMBER|REALTORS|INDUSTRIES|FIRM)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')

cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
_n = 0


def req(u, data=None, tries=4):
    global _n
    if _n >= MAX_REQ:
        raise SystemExit(f'request cap {MAX_REQ} reached; stopping without writing')
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _n += 1
        try:
            r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA}), timeout=300)
            return r.read().decode('latin-1', 'replace')
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {u}: {last}')


def export_link(h, page):
    """CSV export link as the results page gives it (falls back to the known contributions table id)."""
    for m in re.findall(r'href=["\']([^"\']*6578706f7274=1[^"\']*)["\']', h):
        u = html.unescape(m)
        if 'e=1' in u or 'e=csv' in u.lower():
            return urllib.parse.urljoin(B, u)
    return B + page + '?' + EXPORT


def rows_of(text):
    rd = csv.reader(io.StringIO(text))
    hdr = [re.sub(r'[^a-z0-9]', '', h.lower()) for h in next(rd, [])]
    return [dict(zip(hdr, r)) for r in rd if r]


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ').replace("'", '')).split())


def key(n):
    """Comparable key for a 'LAST, FIRST' name: last name plus first given name, nicknames dropped."""
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        a, b = n.split(',', 1)
        n = b + ' ' + a
    t = [x for x in norm(n).split() if x not in SUFFIX]
    return (t[0], t[-1]) if len(t) >= 2 else ('', t[0] if t else '')


def display(n):
    """'LAST (NOTE), FIRST M.' as the Registry lists it -> 'First M. Last' (nicknames in quotes kept)."""
    n = re.sub(r'\((?:GOVERNOR|SENATE|HOUSE)[^)]*\)', ' ', n or '', flags=re.I)
    parts = [' '.join(x.split()) for x in n.split(',') if x.strip()]
    if not parts:
        return ''
    last, rest = parts[0], parts[1:]
    suf = [x for x in rest if x.upper().replace('.', '') in SUFFIX]
    first = [x for x in rest if x not in suf]
    out = ' '.join(first + [last] + suf)
    return ' '.join(w if w.replace('.', '') in ('II', 'III', 'IV') else w.title() for w in out.split())


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    try:
        return float(re.sub(r'[,$ ]', '', s or '') or 0)
    except ValueError:
        return 0.0


def candidates():
    """Recipient name (as the search shows it) -> (office, district, party)."""
    out = {}
    for ey, eyl in ELECTION_YEARS.items():
        for oc, ol in OFFICES.items():
            req(B + 'cpsearch.htm')
            h = req(B + 'cpsearch.htm', [('searchType', 'candidate'), ('officeSelection', oc), ('electionYearSelection', ey),
                                      ('nameField', 'true'), ('partyField', 'true'), ('officeField', 'true'),
                                      ('districtField', 'true'), ('electionYearField', 'true'), ('_continue', 'Search')])
            rs = rows_of(req(export_link(h, 'cpresults.htm')))
            if STAGE == 'cands':
                print('  header:', list(rs[0].keys()) if rs else None, 'sample:', [(r.get('lastname'), r.get('firstname')) for r in rs[:4]])
            for r in rs:
                nm = (r.get('name') or ', '.join(x for x in (' '.join((r.get('lastname') or '').split()),
                                                              ' '.join((r.get('firstname') or '').split())) if x)).strip()
                d = re.search(r'\d+', r.get('district') or '')
                out.setdefault(norm(nm), (ol, str(int(d.group(0))) if d and ol != 'Governor' else None,
                                          (r.get('partyaffliation') or r.get('partyaffiliation') or '').strip() or None, nm))
            print(f'candidates {ol} {eyl}: {len(rs)}', flush=True)
    return out


def contributions(frm, ey, ry):
    req(B + 'cesearch.htm')
    f = [('searchType', 'contributions'), ('toType', 'candidate'), (frm, 'true'), ('electionYearSelection', ey),
         ('yearSelection', ry), ('typeOf', 'all'), ('amountSelection', 'equal'), ('typeField', 'true'),
         ('amountField', 'true'), ('dateField', 'true'), ('electionYearField', 'true'), ('reportNameField', 'true'),
         ('recipientNameField', 'true'), ('contributorNameField', 'true'), ('candidatePACNameField', 'true'),
         ('_continue', 'Search')]
    h = req(B + 'cesearch.htm', f)
    out = []
    batches = 0
    while True:
        if re.search(r'([\d,]+) results? found|One item found', h):
            out += rows_of(req(export_link(h, 'ceresults.htm')))
        batches += 1
        if 'More records available' not in h:
            break
        h = req(B + 'ceresultsnext.htm')
    print(f'  {frm} election {ELECTION_YEARS[ey]} report year {ry}: {len(out)} rows in {batches} batches '
          f'(requests so far {_n})', flush=True)
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    cands = candidates()
    if STAGE == 'cands':
        ks = defaultdict(set)
        for k, v in cands.items():
            ks[key(v[3])].add(k)
        print('candidates', len(cands))
        for t in ('BLACKBURN, MARSHA', 'GREEN, JERRI', 'ROSE, JOHN', 'JOHNSON, JACK', 'PODY, MARK', 'LOWE, J. ADAM',
                  'FRITTS (GOVERNOR), MONTY', 'SEXTON, CAMERON', 'WATSON, BO'):
            print('  test', t, '->', [cands[k][:3] for k in ks.get(key(t), set())])
        raise SystemExit(3)
    by_key = defaultdict(set)
    for k, v in cands.items():
        by_key[key(v[3])].add(k)
    agg = {}
    stats, cat = Counter(), Counter()
    through = None
    seen = set()
    unplaced = Counter()
    for ey in ELECTION_YEARS:
        for ry in REPORT_YEARS:
            for frm, kind0 in KINDS.items():
                for r in contributions(frm, ey, ry):
                    cat[(frm, r.get('type', ''))] += 1
                    sig = (frm, tuple(sorted(r.items())))
                    if sig in seen:
                        stats['identical rows seen more than once (kept)'] += 1
                    seen.add(sig)
                    dd = pdate(r.get('date'))
                    if not dd or dd < CYCLE_FROM or dd > today:
                        continue
                    amt = money(r.get('amount'))
                    if amt <= 0:
                        continue
                    rec = (r.get('recipientname') or '').strip()
                    c = cands.get(norm(rec))
                    if c is None:
                        ks = by_key.get(key(rec), set())
                        c = cands[next(iter(ks))] if len(ks) == 1 else None
                    if c is None:
                        unplaced[rec] += amt
                        continue
                    who = ' '.join((r.get('contributorname') or r.get('candidatepacname') or '').split())
                    a = agg.get(c)
                    if a is None:
                        a = agg[c] = {'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
                    group = None
                    if key(who) == key(c[3]) and kind0 in ('individuals', 'candidate'):
                        kind = 'self'
                    elif kind0 == 'individuals':
                        kind = 'individuals'
                    elif kind0 == 'candidate':
                        kind = 'pacs_orgs'      # another candidate's committee; named for a person, so not listed
                    else:
                        kind = 'party' if PARTY_RE.search(who) else 'pacs_orgs'
                        group = who
                    if group and likely_person(group):
                        stats['names dropped from top_groups as possible persons'] += 1
                        group = None
                    a['total'] += amt
                    a['n'] += 1
                    a['by'][kind] += amt
                    if group:
                        g = norm(group)
                        a['groups'][g] += amt
                        a['gname'].setdefault(g, group)
                    if through is None or dd > through:
                        through = dd
    print('row kinds:', cat.most_common())
    print('stats:', dict(stats), 'requests:', _n)
    print('recipients not found in candidate lists:', len(unplaced), 'amount', round(sum(unplaced.values())))
    for nm, v in unplaced.most_common(15):
        print('  unplaced recipient:', nm, round(v))
    if not agg:
        raise SystemExit('no contributions matched to candidates; nothing written')
    order = ['Governor', 'State Senate', 'State House']
    out_f = []
    for c, a in agg.items():
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        out_f.append({
            'cand': display(c[3]), 'office': c[0], 'district': c[1], 'committee': c[3], 'committee_id': None, 'party': c[2],
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    out_f.sort(key=lambda x: (order.index(x['office']), int(x['district'] or 0), -x['total']))
    out = {
        'st': 'TN', 'source': 'Tennessee Registry of Election Finance', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions to candidates for Governor and the General Assembly (2026 and 2028 election years) '
                  'from the Registry\'s public contribution search CSV exports, report years 2025-2026, as filed '
                  '(itemized contributions; monetary and in-kind). Contributor kind from the search\'s "From" filter. '
                  'Office, district and party from the Registry\'s candidate search.'),
        'filers': out_f,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'TN.json'), 'w', encoding='utf-8') as fo:
        json.dump(out, fo, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(out_f), 'through': through, 'requests': _n,
                      'by_office': Counter(x['office'] for x in out_f),
                      'total_raised': round(sum(x['total'] for x in out_f), 2)}))


if __name__ == '__main__':
    main()
