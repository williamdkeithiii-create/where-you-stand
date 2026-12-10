#!/usr/bin/env python3
"""Colorado state campaign money, from the Secretary of State's TRACER bulk data download.

Source page: https://tracer.sos.colorado.gov/PublicSite/DataDownload.aspx
(yearly zipped CSVs of contributions and expenditures; field key DownloadDataFileKey.pdf).

Writes data/state_money/CO.json: per candidate committee for state legislative and
statewide executive offices, the cycle total and the top organization / PAC / party donors.
Individual (person) donor names are never written or printed.

Standard library only. Run: python3 -I scripts/money/co.py <repo root>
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
import urllib.request
import zipfile
from collections import Counter, defaultdict

PAGE = 'https://tracer.sos.colorado.gov/PublicSite/DataDownload.aspx'
FILES = {
    2025: ('https://Tracer.sos.colorado.gov/PublicSite/Docs/BulkDataDownloads/2025_ContributionData.csv.zip',
           'https://Tracer.sos.colorado.gov/PublicSite/Docs/BulkDataDownloads/2025_ExpenditureData.csv.zip'),
    2026: ('https://Tracer.sos.colorado.gov/PublicSite/Docs/BulkDataDownloads/2026_ContributionData.csv.zip',
           'https://Tracer.sos.colorado.gov/PublicSite/Docs/BulkDataDownloads/2026_ExpenditureData.csv.zip'),
}
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'

csv.field_size_limit(1 << 30)

ORG_RE = re.compile(
    r"\b(PAC|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|LP|PLLC|PC|UNION|ASSOCIATION|ASSN|PARTY|"
    r"CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|"
    r"PARTNERS|TRUST|FOUNDATION|ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|"
    r"SERVICES|ORGANIZATION|CAUCUS|VICTORY|FRIENDS|CITIZENS|DEMOCRATIC|DEMOCRATS|REPUBLICAN|"
    r"REPUBLICANS|GOP|AFL-CIO|SEIU|IBEW|TEAMSTERS|COLORADANS|COLORADO|ACTION)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)


def key(s):
    return re.sub(r'[^A-Z0-9]', '', (s or '').upper())


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def classify_office(o):
    o = (o or '').strip().lower()
    if not o or re.search(r"congress|united states|u\.\s?s\.|federal|county|city|municipal|school|"
                          r"district attorney|regent|board|judge|court|clerk|sheriff|coroner|"
                          r"assessor|surveyor|commissioner|mayor|council", o):
        return None
    if 'senat' in o:
        return 'State Senate'
    if 'representative' in o or re.search(r'\bhouse\b', o):
        return 'State House'
    if 'lieutenant governor' in o or 'lt. governor' in o or 'lt governor' in o:
        return 'Lieutenant Governor'
    if 'governor' in o:
        return 'Governor'
    if 'attorney general' in o:
        return 'Attorney General'
    if 'secretary of state' in o:
        return 'Secretary of State'
    if 'treasurer' in o:
        return 'Treasurer'
    return None


NAME_LEG = re.compile(r"\b(?:(HD|SD)\s*-?\s*#?\s*(\d{1,3})|(HOUSE|SENATE)\s+(?:DISTRICT|DIST\.?)\s*#?\s*(\d{1,3})|"
                      r"STATE\s+(HOUSE|SENATE|REPRESENTATIVE|SENATOR)\D{0,20}?(\d{1,3}))", re.I)


def office_from_name(cname):
    """Office/district when a committee's own registered name states it (e.g. 'Smith for HD 12')."""
    m = NAME_LEG.search(cname or '')
    if m:
        g = [x for x in m.groups() if x]
        kind, num = g[0].upper(), g[1]
        off = 'State Senate' if kind.startswith('S') else 'State House'
        return off, str(int(num))
    u = (cname or '').upper()
    if re.search(r"COUNTY|CITY|SCHOOL|DISTRICT ATTORNEY|\bDA\b|REGENT|BOARD|MAYOR|COUNCIL|CORONER|"
                 r"SHERIFF|CLERK|ASSESSOR|COMMISSIONER", u):
        return None, None
    for pat, off in ((r"LIEUTENANT GOVERNOR|LT\.? GOVERNOR", 'Lieutenant Governor'),
                     (r"GOVERNOR", 'Governor'), (r"ATTORNEY GENERAL|\bAG\b", 'Attorney General'),
                     (r"SECRETARY OF STATE|\bSOS\b", 'Secretary of State'), (r"TREASURER", 'Treasurer'),
                     (r"STATE SENATE|SENATE", 'State Senate'), (r"STATE HOUSE|STATE REP", 'State House')):
        if re.search(pat, u):
            return off, None
    return None, None


def fetch(url, dest, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=180) as r, open(dest, 'wb') as f:
                n = 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    n += len(b)
            print(f'downloaded {url.rsplit("/", 1)[-1]}: {n/1e6:.1f} MB', flush=True)
            return dest
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not download {url}: {last}')


def zrows(path, label):
    """Yield (normalized-header dict) rows from the single CSV inside a TRACER zip."""
    with zipfile.ZipFile(path) as z:
        name = [n for n in z.namelist() if n.lower().endswith('.csv')][0]
        with z.open(name) as raw:
            head = raw.peek(3)[:3] if hasattr(raw, 'peek') else b''
            enc = 'utf-8-sig' if head == b'\xef\xbb\xbf' else 'cp1252'
            f = io.TextIOWrapper(raw, encoding=enc, errors='replace', newline='')
            rdr = csv.reader(f)
            hdr = next(rdr)
            cols = [key(h) for h in hdr]
            print(f'{label} columns: {cols}', flush=True)
            for r in rdr:
                yield dict(zip(cols, r))


def pdate(s):
    s = (s or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return '%s-%s-%s' % m.groups()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    return None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return 0.0


def pick(r, *names):
    for n in names:
        if n in r and r[n] is not None:
            return r[n].strip()
    return ''


def split_name(n):
    n = (n or '').strip()
    if ',' in n:
        last, first = n.split(',', 1)
    else:
        parts = n.split()
        first, last = (' '.join(parts[:-1]), parts[-1]) if len(parts) > 1 else ('', n)
    f = norm(first).split()
    return (f[0] if f else '', norm(last).split()[-1] if norm(last) else '')


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='co_money_')
    today = dt.date.today().isoformat()

    paths = {}
    for yr, (cu, eu) in FILES.items():
        paths[yr] = (fetch(cu, os.path.join(tmp, f'{yr}_c.zip')), fetch(eu, os.path.join(tmp, f'{yr}_e.zip')))

    # Office sought per committee, from the expenditure files (the contribution file has no office field).
    office_votes = defaultdict(Counter)
    office_col = None
    for yr in FILES:
        for r in zrows(paths[yr][1], f'{yr} expenditures'):
            if office_col is None:
                office_col = next((k for k in r if 'OFFICE' in k), '')
                print('expenditure office column:', office_col or '(none)')
            if not office_col:
                break
            o = pick(r, office_col)
            cid = pick(r, 'COID', 'COMMITTEEID', 'FILENUMBER')
            if o and cid:
                office_votes[cid][o] += 1
    raw_offices = Counter()
    for cid, c in office_votes.items():
        raw_offices[c.most_common(1)[0][0]] += 1
    print('office sought values (committees):', raw_offices.most_common(60))

    agg = {}
    ctypes, ktypes, contypes, unmapped, juris = Counter(), Counter(), Counter(), Counter(), Counter()
    cand_cmte_names = defaultdict(set)
    rows_total = 0
    through = None
    for yr in FILES:
        for r in zrows(paths[yr][0], f'{yr} contributions'):
            rows_total += 1
            ctype = pick(r, 'COMMITTEETYPE')
            ctypes[ctype] += 1
            if 'candidate' not in ctype.lower():
                continue
            cid = pick(r, 'COID')
            cname = pick(r, 'COMMITTEENAME')
            cand = pick(r, 'CANDIDATENAME')
            if cand:
                cand_cmte_names[split_name(cand)].add(norm(cname))
            juris[pick(r, 'JURISDICTION')] += 1
            votes = office_votes.get(cid)
            off_raw = votes.most_common(1)[0][0] if votes else ''
            off = classify_office(off_raw)
            dist = None
            if off in ('State Senate', 'State House'):
                m = re.search(r'(\d+)', off_raw)
                dist = str(int(m.group(1))) if m else None
            if not off:
                off, dist = office_from_name(cname)
            if not off:
                d0 = pdate(pick(r, 'CONTRIBUTIONDATE'))
                if d0 and d0 >= CYCLE_FROM and not pick(r, 'AMENDED').upper().startswith('Y'):
                    unmapped[(cid, cname, pick(r, 'JURISDICTION'))] += money(pick(r, 'CONTRIBUTIONAMOUNT'))
                continue
            d = pdate(pick(r, 'CONTRIBUTIONDATE'))
            if not d or d < CYCLE_FROM or d > today:
                continue
            if pick(r, 'AMENDED').upper().startswith('Y'):
                continue  # superseded by a later amendment record
            contype = pick(r, 'CONTRIBUTIONTYPE')
            contypes[contype] += 1
            if re.search(r'loan|refund|return', contype, re.I):
                continue
            amt = money(pick(r, 'CONTRIBUTIONAMOUNT'))
            if amt <= 0:
                continue
            a = agg.setdefault(cid, {'cand': cand, 'dist': dist, 'office': off, 'committee': cname,
                                     'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float),
                                     'gname': {}})
            ktype = pick(r, 'CONTRIBUTORTYPE')
            ktypes[ktype] += 1
            kl = ktype.lower()
            last, first = pick(r, 'LASTNAME'), pick(r, 'FIRSTNAME')
            full = (first + ' ' + last).strip()
            cf, cl = split_name(cand)
            nf = norm(first).split()
            is_self = bool(first) and cl and nf[:1] == [cf] and norm(last).split()[-1:] == [cl]
            group = None
            if is_self:
                kind = 'self'
            elif 'individual' in kl:
                kind = 'individuals'
            elif 'party' in kl:
                kind, group = 'party', full
            elif kl and kl not in ('other', 'unknown') and not first:
                kind, group = ('party' if PARTY_RE.search(full) else 'pacs_orgs'), full
            elif kl and kl not in ('other', 'unknown'):
                kind = 'pacs_orgs'
                group = full if ORG_RE.search(full) else None
            elif not first and full and ORG_RE.search(full):
                kind, group = ('party' if PARTY_RE.search(full) else 'pacs_orgs'), full
            else:
                kind = 'other'
            if group and norm(group) in cand_cmte_names.get((cf, cl), set()) | {norm(cname)}:
                continue  # transfer from the candidate's own committee
            a['total'] += amt
            a['n'] += 1
            a['by'][kind] += amt
            if group:
                g = norm(group)
                a['groups'][g] += amt
                a['gname'].setdefault(g, group)
            if through is None or d > through:
                through = d
    print('committee types:', ctypes.most_common(20))
    print('contributor types (kept rows):', ktypes.most_common(30))
    print('contribution types (cycle rows):', contypes.most_common(30))
    print('candidate-committee jurisdictions:', juris.most_common(15))
    print('candidate committees with cycle money but no state office match:', len(unmapped))
    for (cid, cname, j), v in unmapped.most_common(150):
        print(f'  unmatched {cid} | {cname} | {j} | {v:.0f}')
    print('contribution rows read:', rows_total)

    filers = []
    for cid, a in agg.items():
        if a['n'] == 0:
            continue
        dist = a['dist']
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': a['cand'] or None, 'office': a['office'], 'district': dist,
            'committee': a['committee'], 'committee_id': cid, 'party': None,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (f['office'], int(f['district'] or 0), -f['total']))
    out = {
        'st': 'CO', 'source': 'Colorado Secretary of State (TRACER)', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions from TRACER yearly bulk files (2025, 2026), candidate committees only, office '
                  'from the expenditure files; excludes loans, returned/refunded contributions, records '
                  'superseded by amendments and transfers from the candidate\'s own committees.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'CO.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
