#!/usr/bin/env python3
"""Where You Stand: the funding part of each member's record grade.

Four measures, each ranked against the member's own chamber (House vs House, Senate vs Senate), 0-100:
  pac      share of money raised that came from PACs (FEC, 2025-26)            lower share  = higher score
  small    share of money raised from small donors (unitemized, under $200)    higher share = higher score
  instate  share of itemized individual gifts from the member's home state      higher share = higher score
  overlap  share of tracked lobby-group money (lobby.json) from groups whose
           main industry is overseen by one of the member's committees         lower share  = higher score
The funding score is the average of the measures a member has. It shows whether the money lines up
with the member's work; it does not show that money changed any vote.

Sources: FEC API (api.open.fec.gov, needs FEC_API_KEY; with the demo key the FEC parts are kept from the
last run), committee assignments from the public unitedstates/congress-legislators data on GitHub, lobby.json.
Writes data/funding.json: {"exported", "docs": {"funding": {"m": {bioguide: [score, pac, small, instate,
overlap, s_pac, s_small, s_instate, s_overlap]}, "asof": {...}}}}. Shares are percents; missing = null.
Usage: python3 -I scripts/build_funding.py [ROOT]
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
KEY = os.environ.get('FEC_API_KEY') or 'DEMO_KEY'
OUT = os.path.join(ROOT, 'data', 'funding.json')
CYCLE = 2026
UA = {'User-Agent': 'where-you-stand-bot'}

# Each tracked group's main industry (broad groups that lobby on nearly everything are left out).
GROUP_AREA = {**{g: 'FOR' for g in ('aipac', 'jstreet', 'dmfi', 'rjc', 'norpac', 'pia', 'usipac', 'cufi', 'zoa', 'adl',
                                     'anca', 'aaa', 'emgage', 'iapac', 'hapac', 'ukraine', 'palestine')},
              **{g: 'DEF' for g in ('lmt', 'rtx', 'gd')},
              **{g: 'HCR' for g in ('phrma', 'aha', 'ama', 'ahip', 'pcma', 'amgen', 'pfizer', 'unh')},
              **{g: 'TEC' for g in ('meta', 'google', 'amazon', 'ctia', 'ncta', 'comcast', 'verizon')},
              'nar': 'HOU', 'gm': 'AUT', 'acc': 'CHM', 'fedex': 'TRA', 'altria': 'TOB'}
# What each full committee oversees, in the same industry terms. Appropriations, Budget, Rules,
# House Administration, Oversight and Indian Affairs oversee everything or nothing industry-specific: left out.
COMMITTEE_AREAS = {
    'HSAG': 'AGR', 'HSAS': 'DEF', 'HSBA': 'FIN HOU', 'HSED': 'EDU LBR', 'HSIF': 'HCR TEC AUT CHM TOB ENG',
    'HSFA': 'FOR', 'HSHM': 'HOM', 'HSJU': 'LAW IMM TEC', 'HSII': 'ENG', 'HSSY': 'SCI', 'HSSM': 'SMB',
    'HSPW': 'TRA', 'HSVR': 'VET', 'HSWM': 'HCR TRD', 'HLIG': 'DEF',
    'SSAF': 'AGR', 'SSAS': 'DEF', 'SSBK': 'FIN HOU', 'SSCM': 'TEC TRA AUT', 'SSEG': 'ENG', 'SSEV': 'CHM TRA',
    'SSFI': 'HCR TRD TOB', 'SSFR': 'FOR', 'SSHR': 'HCR EDU LBR TOB', 'SSGA': 'HOM', 'SSJU': 'LAW IMM TEC',
    'SSVA': 'VET', 'SLIN': 'DEF', 'SSSB': 'SMB'}


def http(url, timeout=60):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout))


def fec(path, params):
    url = 'https://api.open.fec.gov/v1/' + path + '?' + urllib.parse.urlencode(dict(params, api_key=KEY), doseq=True)
    for i in range(5):
        try: return http(url)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504): time.sleep(20 * (i + 1)); continue
            raise RuntimeError('%s HTTP %s: %s' % (path, e.code, e.read().decode('utf8', 'ignore')[:200]))
        except Exception: time.sleep(10 * (i + 1))
    raise RuntimeError('FEC did not answer: ' + path)


def pages(path, params):
    p = 1
    while True:
        d = fec(path, dict(params, per_page=100, page=p))
        yield from d.get('results', [])
        if p >= d.get('pagination', {}).get('pages', 1): return
        p += 1; time.sleep(0.5)


# ---- members (from the table built into the page) ----
html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
m = re.search(r"const CONG = JSON\.parse\('(.*?)'\);", html, re.S)
CONG = json.loads(m.group(1).replace("\\'", "'").replace('\\\\', '\\'))
mem = {r['b']: {'c': r['c'], 'st': r['st'], 'fid': (r.get('f') or [None, None, None])[2]} for r in CONG}
by_fid = {v['fid']: b for b, v in mem.items() if v['fid']}
old = {}
try: old = json.load(open(OUT))['docs']['funding']['m']
except Exception: pass
raw = {b: {} for b in mem}   # b -> {pac, small, instate, overlap} as percents
note = {}

# ---- FEC: PAC share, small-donor share, home-state share ----
fec_ok = False
try:
    if KEY == 'DEMO_KEY': raise RuntimeError('no FEC_API_KEY secret yet')
    fids = sorted(by_fid)
    owner = {}
    for k in range(0, len(fids), 100):
        for des in ('P', 'A'):
            for r in pages('committees/', {'candidate_id': fids[k:k + 100], 'designation': des, 'cycle': CYCLE}):
                for c in r.get('candidate_ids') or []:
                    if c in by_fid: owner.setdefault(r['committee_id'], set()).add(c)
    F = ('receipts', 'other_political_committee_contributions', 'individual_unitemized_contributions')
    tot = {}
    ids = sorted(owner)
    for k in range(0, len(ids), 100):
        for r in pages('totals/house-senate/', {'committee_id': ids[k:k + 100], 'cycle': CYCLE}):
            for c in owner.get(r.get('committee_id'), ()):
                t = tot.setdefault(c, [0.0, 0.0, 0.0])
                for i, f in enumerate(F): t[i] += float(r.get(f) or 0)
    home = {}
    try:   # home-state share; its own try so PAC and small-donor shares still count if it fails
        for k in range(0, len(fids), 10):
            for r in pages('schedules/schedule_a/by_state/by_candidate/', {'candidate_id': fids[k:k + 10], 'cycle': CYCLE, 'election_full': 'false'}):
                c = r.get('candidate_id'); b = by_fid.get(c)
                if not b: continue
                h = home.setdefault(c, [0.0, 0.0]); amt = float(r.get('total') or 0)
                h[1] += amt
                if (r.get('state') or '') == mem[b]['st']: h[0] += amt
    except Exception as e:
        note['instate'] = str(e)[:300]; home = {}
    for c, (rec, pac, small) in tot.items():
        if rec < 25000: continue   # too little raised to compare
        b = by_fid[c]
        raw[b]['pac'] = round(100 * pac / rec, 1)
        raw[b]['small'] = round(100 * small / rec, 1)
    for c, (h, all_) in home.items():
        if all_ >= 25000: raw[by_fid[c]]['instate'] = round(100 * h / all_, 1)
    fec_ok = sum(1 for v in raw.values() if 'pac' in v) > len(mem) * 0.5
    if not fec_ok: raise RuntimeError('FEC answered for too few members')
except Exception as e:
    note['fec'] = 'kept last run (%s)' % str(e)[:300]
    for b in mem:   # keep last run's FEC shares
        o = old.get(b)
        if o:
            for i, k in ((1, 'pac'), (2, 'small'), (3, 'instate')):
                if o[i] is not None: raw[b][k] = o[i]

# ---- committee overlap ----
try:
    cm = http('https://raw.githubusercontent.com/unitedstates/congress-legislators/gh-pages/committee-membership-current.json')
    areas = {}
    for cid, people in cm.items():
        if cid not in COMMITTEE_AREAS: continue   # full committees only
        for p in people:
            areas.setdefault(p.get('bioguide'), set()).update(COMMITTEE_AREAS[cid].split())
    lob = json.load(open(os.path.join(ROOT, 'lobby.json')))['m']
    for b in mem:
        rows = [r for r in lob.get(b, []) if r[0] in GROUP_AREA and (r[1] or 0) > 0]
        total = sum(r[1] for r in rows)
        if b not in areas: continue
        if total == 0: raw[b]['overlap'] = 0.0; continue
        hit = sum(r[1] for r in rows if GROUP_AREA[r[0]] in areas[b])
        raw[b]['overlap'] = round(100 * hit / total, 1)
except Exception as e:
    note['overlap'] = 'kept last run (%s)' % str(e)[:120]
    for b in mem:
        o = old.get(b)
        if o and o[4] is not None: raw[b]['overlap'] = o[4]

# ---- rank within chamber ----
HIGH_GOOD = {'pac': False, 'small': True, 'instate': True, 'overlap': False}
score = {b: {} for b in mem}
for ch in ('H', 'S'):
    for k, high in HIGH_GOOD.items():
        vals = [(raw[b][k], b) for b in mem if mem[b]['c'] == ch and k in raw[b]]
        n = len(vals)
        if n < 10: continue
        for v, b in vals:
            better = sum(1 for x, _ in vals if (x < v if high else x > v))
            same = sum(1 for x, _ in vals if x == v) - 1
            score[b][k] = round(100 * (better + same / 2) / (n - 1))

out = {}
for b in mem:
    s = score[b]
    if len(s) < 2: continue   # not enough to grade
    total = round(sum(s.values()) / len(s))
    out[b] = [total] + [raw[b].get(k) for k in HIGH_GOOD] + [s.get(k) for k in HIGH_GOOD]

now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
doc = {'m': out, 'updated': now, 'asof': {'fec_cycle': '2025-26', 'fec': now[:10] if fec_ok else (json.load(open(OUT))['docs']['funding']['asof'].get('fec') if old else None), **note}}
json.dump({'exported': now, 'docs': {'funding': doc}}, open(OUT, 'w'), separators=(',', ':'))
print(json.dumps({'members_graded': len(out), 'with': {k: sum(1 for v in raw.values() if k in v) for k in HIGH_GOOD}, **note}))
