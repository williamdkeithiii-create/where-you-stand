#!/usr/bin/env python3
"""Hawaii state campaign money, from the Hawaii Campaign Spending Commission's open data (hicscdata.hawaii.gov).

The Commission publishes the contributions candidate committees report (Schedule A) as a public-domain open
dataset, "Campaign Contributions Received By Hawaii State and County Candidates" (listed on
https://ags.hawaii.gov/campaign/?p=1761). This script reads that dataset through its public query API (no key, no
login), keeps contributions dated on or after 2025-01-01 to candidates for Governor, Lieutenant Governor, State Senate
and State House, and sums them per candidate committee (registration number). Committee names come from the
Commission's "Organizational Reports" dataset when it can be found on the same portal. The dataset leaves district
blank on most recent rows, so sitting legislators' districts come from this site's own roster (index.html) by name.

Writes data/state_money/HI.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/hi.py <repo root>
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_check import looks_personal  # noqa: E402

H = 'https://hicscdata.hawaii.gov'
PAGE = 'https://ags.hawaii.gov/campaign/?p=1761'
DS = 'jexd-xbcg'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
OFFICES = {'Governor': 'Governor', 'Lt. Governor': 'Lieutenant Governor', 'Senate': 'State Senate', 'House': 'State House'}
KIND = {'Individual': 'individuals', 'Other Entity': 'pacs_orgs', 'Noncandidate Committee': 'pacs_orgs',
        'Political Party': 'party', 'Candidate': 'self', 'Immediate Family': 'self'}
PARTY = {'Democrat': 'Democratic', 'Republican': 'Republican', 'Libertarian': 'Libertarian', 'Green': 'Green',
         'Aloha Aina': 'Aloha Aina', 'Non-Partisan': 'Nonpartisan'}
_n = 0


def get(path, q=None):
    global _n
    url = H + path + ('?' + urllib.parse.urlencode(q) if q else '')
    for i in range(4):
        time.sleep(2)
        _n += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=300) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:  # noqa: BLE001
            print(f'  retry {i+1} {path}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {path}')


def rows(where, select, order):
    out, off = [], 0
    while True:
        page = get(f'/resource/{DS}.json', {'$select': select, '$where': where, '$order': order,
                                            '$limit': 50000, '$offset': off})
        out += page
        if len(page) < 50000:
            return out
        off += 50000


def committee_names():
    """reg_no -> committee name from the Commission's organizational reports dataset, if it can be found."""
    try:
        cat = get('/api/views.json', {'limit': 200})
    except SystemExit:
        return {}
    for v in cat:
        nm = v.get('name') or ''
        if nm.startswith('Organizational Reports For Hawaii State and County Candidates'):
            cols = [c.get('fieldName') for c in v.get('columns', [])]
            print('organizational reports dataset', v.get('id'), cols)
            reg = next((c for c in cols if c == 'reg_no'), None)
            cn = next((c for c in cols if 'committee' in c and 'name' in c), None)
            if not reg or not cn:
                return {}
            out = {}
            for r in get(f'/resource/{v["id"]}.json', {'$select': f'{reg},{cn}', '$limit': 50000}):
                if r.get(reg) and r.get(cn):
                    out[r[reg].strip()] = ' '.join(r[cn].split())
            return out
    print('organizational reports dataset not found')
    return {}


SUFFIX = ('JR', 'SR', 'II', 'III', 'IV')


def toks(n):
    n = re.sub(r'"[^"]*"|\([^)]*\)', ' ', (n or '').replace('*', ' '))
    if ',' in n:
        a, b = n.split(',', 1)
        n = b + ' ' + a
    return [x for x in re.sub(r"[^A-Z ]", ' ', n.upper().replace("'", '')).split() if x not in SUFFIX and len(x) > 1]


def load_roster(root, fips='15'):
    """Sitting legislators from this site's own roster (index.html): list of (office, district, name tokens)."""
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
        if k[1:3] != fips or not v or v == 'Vacant':
            continue
        for nm in v.split(';'):
            out.append(('State Senate' if k[0] == 'U' else 'State House', str(int(k[3:])), toks(nm)))
    print('sitting legislators from site roster:', len(out))
    return out


def roster_district(roster, office, cand):
    t = toks(cand)
    if not t:
        return None
    hits = {dist for off, dist, rt in roster if off == office and rt and rt[-1] in t and (set(rt[:-1]) & set(t[:-1]) or rt[0][:1] == t[0][:1])}
    return next(iter(hits)) if len(hits) == 1 else None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    offices = ','.join("'%s'" % o for o in OFFICES)
    rs = rows(f"date >= '{CYCLE_FROM}T00:00:00' AND office in({offices})",
              'candidate_name,contributor_type,contributor_name,date,amount,non_monetary_yes_or_no,office,district,party,reg_no,election_period',
              'date,reg_no')
    print('district values', Counter(bool(r.get('district')) for r in rs), 'party values', Counter(r.get('party') for r in rs).most_common(8))
    print('rows', len(rs), 'types', Counter(r.get('contributor_type') for r in rs).most_common())
    cnames = committee_names()
    roster = load_roster(root)
    agg = {}
    through = None
    stats = Counter()
    for r in rs:
        d = (r.get('date') or '')[:10]
        if not d or d < CYCLE_FROM or d > today:
            continue
        try:
            amt = float(r.get('amount') or 0)
        except ValueError:
            continue
        if amt <= 0:
            stats['non-positive amounts skipped'] += 1
            continue
        reg = (r.get('reg_no') or '').strip()
        if not reg:
            continue
        ct = r.get('contributor_type') or ''
        kind = KIND.get(ct, 'other')
        who = ' '.join((r.get('contributor_name') or '').split())
        if kind == 'other' and who and not looks_personal(who):
            kind = 'pacs_orgs'
        a = agg.get(reg)
        if a is None:
            a = agg[reg] = {'cand': '', 'offc': Counter(), 'distc': Counter(), 'partyc': Counter(), 'period': '',
                            'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
        # office/district/party: the latest non-blank value (a candidate may change office within the cycle)
        a['cand'] = r.get('candidate_name') or a['cand']
        if r.get('office') in OFFICES:
            a['offc'][OFFICES[r['office']]] = d
        dm = re.search(r'(\d+)', r.get('district') or '')
        if dm:
            a['distc'][str(int(dm.group(1)))] = d
        p = PARTY.get((r.get('party') or '').strip())
        if p:
            a['partyc'][p] = d
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        if kind in ('pacs_orgs', 'party') and who:
            if looks_personal(who):
                stats['org-type names held back as possibly personal'] += 1
            else:
                g = re.sub(r'[^A-Z0-9 ]', ' ', who.upper())
                g = ' '.join(g.split())
                a['groups'][g] += amt
                a['gname'].setdefault(g, who)
        if through is None or d > through:
            through = d
    print('stats', dict(stats))

    def cand_name(n):
        n = ' '.join((n or '').replace('*', ' ').split())
        if ',' in n:
            last, first = n.split(',', 1)
            n = f'{first.strip()} {last.strip()}'
        return n or None

    def latest(c):
        return max(c.items(), key=lambda x: x[1])[0] if c else None

    order = list(OFFICES.values())
    filers = []
    for reg, a in agg.items():
        a['office'], a['district'], a['party'] = latest(a['offc']), latest(a['distc']), latest(a['partyc'])
        if a['office'] in ('State Senate', 'State House') and not a['district']:
            a['district'] = roster_district(roster, a['office'], a['cand'])
        if a['office'] in ('Governor', 'Lieutenant Governor'):
            a['district'] = None
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': cand_name(a['cand']), 'office': a['office'], 'district': a['district'],
            'committee': cnames.get(reg), 'committee_id': reg, 'party': a['party'],
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (order.index(f['office']), int(f['district']) if (f['district'] or '').isdigit() else 0, -f['total']))
    out = {
        'st': 'HI', 'source': 'Hawaii Campaign Spending Commission', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Itemized contributions (Schedule A, contributions over $100 in aggregate per election period) to '
                  'candidate committees for Governor, Lieutenant Governor, State Senate and State House, from the '
                  'Commission\'s public-domain open dataset. Includes non-monetary contributions; excludes loans and '
                  'other receipts (separate datasets). Contributions from the candidate and immediate family are '
                  'counted as self. District is from the data where filled in, otherwise from the current roster for sitting legislators; the data carries no party for this period.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'HI.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': _n,
                      'by_office': Counter(f['office'] for f in filers), 'committee names': sum(1 for f in filers if f['committee']),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
