#!/usr/bin/env python3
"""Iowa state campaign money, from the Iowa Ethics & Campaign Disclosure Board's open data on data.iowa.gov.

Datasets (published by the Board on the state open data portal, CC BY-NC 4.0; Iowa Code 68B.32A(7) bars
commercial use of the data, while use to inform the public is permitted):
  - Iowa Campaign Contributions Received, https://data.iowa.gov/catalog/dataset/917 (CSV rows endpoint)
  - Registered Political Candidates, Committees and Entities in Iowa, https://data.iowa.gov/catalog/dataset/704
This script streams the contributions CSV, keeps receipts on or after 2025-01-01 to candidate committees for the
Iowa Legislature and statewide executive offices, and takes candidate, district and party from the register.

Writes data/state_money/IA.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/ia.py <repo root>
"""
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy import clean_org, person_like  # noqa: E402

ST, FIPS = 'IA', '19'
PAGE = 'https://data.iowa.gov/catalog/dataset/917'
CONTRIB = 'https://idh-be.iowa.gov/api/v1/datasets/917/rows.csv'
REGISTER = 'https://idh-be.iowa.gov/api/v1/datasets/704/rows.csv'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
DRY = os.environ.get('MONEY_DRY') == '1'

OFFICE_PAT = [
    (re.compile(r'LIEUTENANT GOVERNOR|LT\.? ?GOV', re.I), 'Lieutenant Governor'),
    (re.compile(r'GOVERNOR', re.I), 'Governor'),
    (re.compile(r'ATTORNEY GENERAL', re.I), 'Attorney General'),
    (re.compile(r'SECRETARY OF STATE', re.I), 'Secretary of State'),
    (re.compile(r'TREASURER', re.I), 'Treasurer'),
    (re.compile(r'AUDITOR', re.I), 'Auditor'),
    (re.compile(r'AGRICULTURE', re.I), 'Secretary of Agriculture'),
    (re.compile(r'SENATE', re.I), 'State Senate'),
    (re.compile(r'HOUSE|REPRESENTATIVE', re.I), 'State House'),
]
NOT_STATE = re.compile(r'\b(COUNTY|CITY|SCHOOL|MUNICIPAL|LOCAL|BALLOT|PAC|PARTY|CENTRAL|FEDERAL|CONGRESS|'
                       r'U\.?S\.?|JUDICIAL|SUPERVISOR|SHERIFF|MAYOR|COUNCIL|SUBDIVISION)\b', re.I)
OFFICE_ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Secretary of State', 'Treasurer', 'Auditor',
                'Secretary of Agriculture', 'State Senate', 'State House']
LEG = ('State Senate', 'State House')
EXCLUDE_TX = re.compile(r'LOAN|REFUND|REBATE|INTEREST|TRANSFER|RETURN|FORGIV', re.I)
PARTY_RE = re.compile(r'\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b', re.I)
ORG_KW = re.compile(r'\b(PAC|COMMITTEE|INC|LLC|UNION|ASSOCIATION|PARTY|CORP|CO|FUND|COUNCIL|FEDERATION|COMPANY|'
                    r'CORPORATION|ASSN|LLP|LP|TRIBE|NATION|CHAMBER|LOCAL)\b')
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')

csv.field_size_limit(1 << 30)


TMP = tempfile.mkdtemp(prefix='ia_money_')


def fetch(url, tries=4):
    dest = os.path.join(TMP, re.sub(r'[^a-z0-9]+', '_', url.lower())[-60:])
    last = None
    for i in range(tries):
        time.sleep(2)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=1800) as r, \
                    open(dest, 'wb') as f:
                shutil.copyfileobj(r, f, 1 << 20)
            print(f'  GET {url} -> {os.path.getsize(dest)/1e6:.1f} MB', flush=True)
            return dest
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url}: {type(e).__name__}: {e}', flush=True)
            time.sleep(15 * (i + 1))
    raise SystemExit(f'could not fetch {url}: {last}')


def open_csv(url):
    """(header, row iterator) over the CSV at url; a zip download is read part by part (one header kept)."""
    path = fetch(url)

    def gen():
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                parts = sorted(n for n in z.namelist() if n.lower().endswith('.csv'))
                print('  zip parts:', parts, flush=True)
                for j, n in enumerate(parts):
                    with z.open(n) as raw:
                        rdr = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig', errors='replace', newline=''))
                        h = next(rdr, None)
                        if j == 0:
                            yield h
                        yield from rdr
        else:
            with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
                yield from csv.reader(f)
    return gen()


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def name_toks(n):
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', n or '')
    if ',' in n:
        a, b = n.split(',', 1)
        if norm(b) and norm(b).split()[0] not in SUFFIX:
            n = b + ' ' + a
    return [x for x in norm(n).split() if x not in SUFFIX and not x.isdigit()]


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


def colmap(hdr, spec):
    h = [re.sub(r'[^a-z0-9]', '', x.lower()) for x in hdr]
    idx = {}
    for k, keys in spec.items():
        for key in keys:
            hit = [i for i, x in enumerate(h) if key in x and i not in idx.values()]
            if hit:
                idx[k] = hit[0]
                break
    print('  columns:', hdr, flush=True)
    print('  column map:', {k: hdr[i] for k, i in idx.items()}, flush=True)
    return idx


REG_COLS = {
    'code': ['committeenumber', 'committeecd', 'committeecode', 'committeeid'],
    'ctype': ['committeetype', 'commtype'],
    'cname': ['committeename', 'committeenm'],
    'cand': ['candidatename'],
    'cfirst': ['candidatefirst', 'candfirst'],
    'clast': ['candidatelast', 'candlast'],
    'office': ['office'],
    'district': ['district'],
    'party': ['party'],
    'status': ['status', 'dissolved'],
}
CON_COLS = {
    'date': ['contributionreceiveddate', 'date'],
    'code': ['committeecd', 'committeecode', 'committeenumber'],
    'ctype': ['committeetype'],
    'cname': ['committeenm', 'committeename'],
    'tx': ['transactiontype'],
    'ccode': ['contrcommitteecd', 'contributingcommittee'],
    'org': ['organizationnm', 'organization'],
    'first': ['firstnm', 'firstname'],
    'last': ['lastnm', 'lastname'],
    'amt': ['contributionamount', 'amount'],
}


def load_register():
    rdr = open_csv(REGISTER)
    hdr = next(rdr)
    hdr = [re.sub(r'^.*?(\w+)$', r'\1', h) if i == 0 else h for i, h in enumerate(hdr)]
    ix = colmap(hdr, REG_COLS)
    reg, ctypes = {}, Counter()
    for r in rdr:
        g = {k: (r[i].strip() if i < len(r) else '') for k, i in ix.items()}
        ctypes[g.get('ctype', '')] += 1
        cand = g.get('cand') or ' '.join(x for x in (g.get('cfirst'), g.get('clast')) if x)
        if g.get('code'):
            reg[g['code']] = dict(g, cand=cand)
    print('register committees:', len(reg), 'types:', ctypes.most_common(40))
    return reg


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


def roster_seat(roster, office, cand, committee):
    """(name, district) of the one sitting member of this chamber matching the candidate or committee name."""
    ct = set(name_toks(cand)) if cand else set(norm(committee).split())
    hits = set()
    for nm, o, d in roster:
        t = name_toks(nm)
        if o == office and t and t[-1] in ct and (not cand or t[0][:3] in {x[:3] for x in ct}):
            hits.add((nm, d))
    return next(iter(hits)) if len(hits) == 1 else (None, None)


def office_of(*texts):
    t = ' '.join(x for x in texts if x)
    for pat, lab in OFFICE_PAT:
        if pat.search(t):
            return lab
    return None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    reg = load_register()
    roster = load_roster(root)
    rdr = open_csv(CONTRIB)
    hdr = next(rdr)
    ix = colmap(hdr, CON_COLS)
    agg, stats, through = {}, Counter(), None
    ctypes, txs, nrows = Counter(), Counter(), 0
    for r in rdr:
        nrows += 1
        g = {k: (r[i].strip() if i < len(r) else '') for k, i in ix.items()}
        d = pdate(g.get('date'))
        if not d or d < CYCLE_FROM or d > today:
            continue
        ct = g.get('ctype', '')
        ctypes[ct] += 1
        tx = g.get('tx', '')
        txs[tx] += 1
        code = g.get('code', '')
        rg = reg.get(code, {})
        off = None
        if not NOT_STATE.search(ct):
            off = office_of(ct) or office_of(rg.get('ctype'), rg.get('office'))
        if not off:
            continue
        stats['state-office rows: committee in register' if rg else 'state-office rows: committee not in register'] += 1
        if EXCLUDE_TX.search(tx):
            stats['excluded (loan/refund/transfer/interest)'] += 1
            continue
        amt = money(g.get('amt'))
        if amt <= 0:
            continue
        a = agg.get(code)
        if a is None:
            a = agg[code] = {'office': off, 'committee': g.get('cname') or rg.get('cname', ''), 'reg': rg,
                             'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
        cand = rg.get('cand', '')
        ct_ = name_toks(cand)
        org = g.get('org', '')
        group = None
        if org or g.get('ccode'):
            who = org or ''
            if g.get('ccode') and g.get('ccode') in reg:
                who = who or reg[g['ccode']].get('cname', '')
                if g['ccode'] == code or (reg[g['ccode']].get('cand') and name_toks(reg[g['ccode']]['cand']) == ct_):
                    stats['transfers from own committee skipped'] += 1
                    continue
            if PARTY_RE.search(who) and re.search(r'PARTY|COMMITTEE|CENTRAL', who, re.I):
                kind = 'party'
            else:
                kind = 'pacs_orgs'
            who = clean_org(who)
            if who and not person_like(who):
                group = who
            elif who:
                stats['org contributors held out of top_groups as possible person names'] += 1
        elif g.get('first') or g.get('last'):
            fn = norm(g.get('first')).split()[:1]
            ln = norm(g.get('last')).split()[-1:]
            kind = 'self' if (ct_ and ln == ct_[-1:] and fn and fn[0][:3] == ct_[0][:3]) else 'individuals'
        else:
            kind = 'other'
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        if group:
            k = norm(group)
            a['groups'][k] += amt
            a['gname'].setdefault(k, ' '.join(group.split()))
        if through is None or d > through:
            through = d
    print('rows read:', nrows)
    print('committee types (cycle rows):', ctypes.most_common(40))
    print('transaction types (cycle rows):', txs.most_common(30))
    print('stats:', dict(stats))

    filers = []
    for code, a in agg.items():
        rg = a['reg']
        dist = None
        if a['office'] in LEG:
            m = re.search(r'(\d{1,3})', rg.get('district', '') or '') or \
                re.search(r'(?:DISTRICT|HD|SD|DIST)\s*#?\s*0*(\d{1,3})\b', a['committee'].upper())
            dist = str(int(m.group(1))) if m else None
            # A sitting member's current seat wins: the register's district can predate redistricting.
            nm, d2 = roster_seat(roster, a['office'], rg.get('cand'), a['committee'])
            if d2 and (rg.get('cand') or not dist or dist == d2):
                dist = d2
                rg = dict(rg, cand=rg.get('cand') or nm)
        party = rg.get('party') or None
        if party in ('Not Available', 'Other', 'None'):
            party = None
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': rg.get('cand') or None, 'office': a['office'], 'district': dist,
            'committee': a['committee'], 'committee_id': code, 'party': party,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][k], 'amt': round(v, 2)} for k, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (OFFICE_ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    print('filers without candidate name:', sum(1 for f in filers if not f['cand']),
          'legislative without district:', sum(1 for f in filers if f['office'] in LEG and not f['district']))
    out = {
        'st': ST, 'source': 'Iowa Ethics & Campaign Disclosure Board (data.iowa.gov)', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Contributions and in-kind donations reported to candidate committees for the Iowa Legislature and '
                  'statewide executive offices, from the Board\'s open data (electronically filed reports). Excludes '
                  'loans, refunds and transfers from the candidate\'s own committees. Iowa Code 68B.32A(7): not for '
                  'commercial use; license CC BY-NC 4.0.'),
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
