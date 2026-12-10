#!/usr/bin/env python3
"""Georgia state campaign money, from the Georgia Government Transparency and Campaign Finance
Commission's PeachFile public Data Download (bulk CSV of "Contributions, Loans and Interest Earned").

Source page: https://peachfile.ethics.ga.gov/ (public site, Campaign Finance > Download Data).
The page's own public, no-login requests are used: the file list (GetDataDownloadDetails), the
yearly contribution CSV (ExportPublicData/GetExportPublicDownloadData, type CSV) and the public
candidate search (PublicFilerDetails/GetCandidateDetails), which gives each filer's office sought
and district; the bulk CSV carries no office field.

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
    r"MANAGEMENT|SOLUTIONS|TECHNOLOGIES|CONSULTING|LAW|FIRM|ATTORNEYS|DEVELOPMENT|MEDICAL|DENTAL)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)
CAND_CMTE_RE = re.compile(r"\b(FOR|ELECT|RE-?ELECT|CAMPAIGN|COMMITTEE|CMTE|FRIENDS|PAC|TEAM)\b", re.I)
STRICT_ORG_RE = re.compile(r"\b(PAC|COMMITTEE|INC|LLC|LLP|PLLC|CORP|CORPORATION|COMPANY|ASSOCIATION|UNION|FUND|"
                           r"PARTY|FOUNDATION|COUNCIL|FEDERATION|CAUCUS|AFL-CIO)\b", re.I)


def org_name(full, first):
    """The contributor's name only when it is clearly an organization, never a person's name."""
    if not full:
        return None
    if first:
        return full if STRICT_ORG_RE.search(full) else None
    if ORG_RE.search(full) or CAND_CMTE_RE.search(full):
        return full
    toks = norm(full).split()
    if 2 <= len(toks) <= 3 and all(t.isalpha() for t in toks):
        return None  # could be a person's name typed into one field
    return full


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


def load_candidates():
    """{filing entity id: (office, district, party, filer name, committee name)} from the public
    PeachFile candidate search (paged JSON, the same request the public Candidates page makes)."""
    out, offices = {}, Counter()
    page, size, total, keys_shown = 1, 200, None, False
    code = None
    base = {'sortBy': None, 'sortType': None, 'filerName': None, 'politicalPartyCode': None,
            'OfficeSought': None, 'totalRaisedMax': None, 'totalRaisedMin': None, 'totalSpentMax': None,
            'totalSpentMin': None, 'balanceFundsMax': None, 'balanceFundsMin': None, 'accountStatus': None,
            'election': None, 'electionCycle': None, 'transactionSourceTypeCode': None, 'treasurerName': None,
            'jurisdictionId': None, 'campaignName': None, 'cityDistrictId': None, 'districtTypeId': None,
            'jurisdictionIsStateOrIsCounty': None, 'districtTypeDesc': None}
    while page <= 120:
        b = None
        for c in ([code] if code else ['CAN', 'RC']):
            body = dict(base, pageNumber=page, pageSize=size, filerTypeCode=c)
            b = http(f'{API}/PublicFilerDetails/GetCandidateDetails', body)
            if b:
                code = c
                break
        if not b:
            break
        try:
            d = json.loads(b)
            items = d['data']['items'] or []
            total = d['data'].get('totalItems', total)
        except Exception as e:  # noqa: BLE001
            print('candidate search: unexpected reply', type(e).__name__, b[:200])
            break
        if not keys_shown and items:
            print('candidate search fields:', sorted(items[0].keys()))
            keys_shown = True
        for it in items:
            o = it.get('office') or it.get('officeSought') or ''
            offices[o] += 1
            off = classify_office(o)
            fid = str(it.get('filingEntityId') or it.get('entityId') or '').strip()
            if not off or not fid:
                continue
            dist = None
            if off in ('State Senate', 'State House', 'Public Service Commission'):
                m = re.search(r'\d+', str(it.get('districtName') or '') + ' ' + o)
                dist = str(int(m.group())) if m else None
            rec = (off, dist, it.get('politicalPartyCode') or None, it.get('filerName') or '',
                   it.get('committeeName') or '', str(it.get('electionYear') or it.get('electionCycle') or ''))
            prev = out.get(fid)
            if prev is None or rec[5] > prev[5]:
                out[fid] = rec
        if not items or (total is not None and page * size >= total):
            break
        page += 1
    print(f'candidate search (filer type {code}): {total} candidates in {page} pages; state/statewide filers kept: {len(out)}')
    print('office sought labels:', offices.most_common(40))
    return out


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

    cands = load_candidates()
    roster = load_roster(root)
    roster_last = defaultdict(list)
    for (f, l), v in roster.items():
        roster_last[l].append((f, v))

    # Pass 1: dedupe by Transaction Id (keep the record from the latest-filed report).
    best = {}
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
        hit = office_cache.get(fid, 0)
        if hit == 0:
            c = cands.get(fid)
            if c:
                hit = (c[0], c[1], c[2], 'candidate search')
            else:
                g, l = name_parts(fname)
                pool = [v for f, v in roster_last.get(l, []) if g and (f == g[0] or (len(f) > 2 and g[0].startswith(f[:3])))]
                hit = (pool[0][0], pool[0][1], None, 'site roster') if len(pool) == 1 else None
            office_cache[fid] = hit
        if not hit:
            unmapped[(fid, fname)] += amt
            continue
        off, dist, party, how = hit
        sub = r.get('Transaction Sub Type', '')
        subtypes[sub] += 1
        ktype = (r.get('Contributor Type') or '').strip()
        ktypes[ktype] += 1
        kl = ktype.lower()
        last, first = (r.get('Contributor Last Name') or '').strip(), (r.get('Contributor First Name') or '').strip()
        full = ' '.join(x for x in (first, last) if x)
        cg, cl = name_parts(fname)
        is_self = bool(cl) and bool(first) and norm(last).split()[-1:] == [cl] and norm(first).split()[:1] == cg[:1]
        group = None
        if kl == 'self' or is_self:
            kind = 'self'
        elif kl in ('individual', 'lobbyist', 'spouse / dependent child'):
            kind = 'individuals'
        elif kl == 'candidate / candidate committee':
            if norm(full) in (norm(cname), norm(fname)) or (not first and norm(last) == norm(cname)):
                continue  # transfer from the candidate's own committee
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
        a = agg.setdefault(fid, {'cand': fname, 'office': off, 'dist': dist, 'party': party, 'committee': cname,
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
                  'contributions are counted under other. Office and district from the PeachFile public candidate '
                  'search.' % (', '.join(years), extracted or 'n/a')),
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
