#!/usr/bin/env python3
"""Stress-test check: every dollar figure shown for a member of Congress matches official FEC records.

Usage: check_funding.py REPO_ROOT LEGISLATORS_JSON [--report OUT.json]
Needs FEC_API_KEY (api.data.gov). Reads what the page shows (index.html built-in money, data/money.json
daily overlay, lobby.json), asks the FEC itself, and checks:
  money_id     each member's FEC candidate id is one of that member's own ids, for the office they hold now
  money_total  money raised shown = FEC 2025-26 receipts for the same coverage date (within 1%), and not behind
  pac_name     each tracked group's PAC id is a committee whose FEC name matches the group
  link_direct  each member a group is linked to got that group's PAC gifts or outside spending in FEC records
  link_amount  amounts shown are close to the FEC's own totals for that group and member
Exits 1 only when a shown figure isn't backed by FEC records (pac_name, link_direct, link_over); the rest are warnings. Prints examples; --report writes every finding."""
import json, os, re, sys, time, urllib.parse, urllib.request, collections

ROOT, LEG = sys.argv[1], sys.argv[2]
OUT = sys.argv[sys.argv.index('--report') + 1] if '--report' in sys.argv else None
KEY = os.environ.get('FEC_API_KEY') or 'DEMO_KEY'
CALLS = [0]
REFUSED = []
UNCHECKED = []


def get(path, params):
    q = urllib.parse.urlencode(dict(params, api_key=KEY), doseq=True)
    url = 'https://api.open.fec.gov/v1/' + path + '?' + q
    for i in range(6):
        try:
            CALLS[0] += 1
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'where-you-stand-check'}), timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504): time.sleep(15 * (i + 1)); continue
            if e.code in (400, 422):
                REFUSED.append(path + ' ' + json.dumps({k: v for k, v in params.items() if k != 'candidate_id'})[:160] + ' -> ' + e.read().decode('utf-8', 'replace')[:200])
                return {'results': []}
            raise
        except Exception as e:
            print('FEC call failed, retrying:', path, repr(e)[:160]); time.sleep(10 * (i + 1))
    raise SystemExit('FEC API did not answer: ' + path)


def pages(path, params):
    out, page = [], 1
    while True:
        d = get(path, dict(params, per_page=100, page=page))
        out += d.get('results', [])
        if page >= (d.get('pagination') or {}).get('pages', 1): return out
        page += 1


def chunks(a, n=100):
    for i in range(0, len(a), n): yield a[i:i + n]


html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
m = re.search(r"const CONG = JSON\.parse\('(.*?)'\);", html, re.S)
CONG = json.loads(m.group(1).encode().decode('unicode_escape').encode('latin1').decode('utf-8'))
def mon_table():
    m = re.search(r'"MON":\{', html)
    if not m: return {}
    i = j = m.end() - 1; depth = 0
    while j < len(html):
        ch = html[j]
        if ch == '{': depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0: break
        elif ch == '"':
            j += 1
            while html[j] != '"': j += 2 if html[j] == '\\' else 1
        j += 1
    return json.loads(html[i:j + 1].replace("\\'", "'"))
MON = mon_table()
latest = json.load(open(os.path.join(ROOT, 'data', 'money.json')))['docs'].get('latest', {}).get('items', {})
LOB = json.load(open(os.path.join(ROOT, 'lobby.json')))
leg = {p['id']['bioguide']: p for p in json.load(open(LEG))}
bad = collections.defaultdict(list); count = collections.Counter()
ymd = lambda s: (s[4:] + s[:4]) if len(str(s)) == 8 and not str(s).startswith('20') else str(s)

# ---------- campaign money per member ----------
rows = []
for c in CONG:
    f = c.get('f') or []
    fid = f[2] if len(f) > 2 else None
    count['members'] += 1
    if not fid: bad['money_id'].append(f"{c['n']}: no FEC id, no money shown"); continue
    shown = latest.get(fid) or MON.get(fid)
    rec, end = (shown[0], ymd(shown[7])) if shown else (f[0], f[1])
    rows.append((c, fid, rec, end))
cand = {}
for ids in chunks([r[1] for r in rows]):
    for x in pages('candidates/totals/', {'candidate_id': ids, 'cycle': 2026, 'election_full': 'false'}):
        cand[x['candidate_id']] = x
for c, fid, rec, end in rows:
    count['money_checked'] += 1
    p = leg.get(c['b']); mine = (p or {}).get('id', {}).get('fec') or []
    if fid not in mine: bad['money_id'].append(f"{c['n']}: shows FEC id {fid}, which is not one of theirs ({', '.join(mine) or 'none listed'})"); continue
    if fid[0] != c['c']: count['other_chamber_runs'] += 1; print('RUN', c['n'], 'money is for a', 'House' if fid[0] == 'H' else 'Senate', 'run', fid)
    x = cand.get(fid)
    if not x: bad['money_total'].append(f"{c['n']}: FEC has no 2025-26 totals for {fid}, page shows ${rec:,}"); continue
    fe = (x.get('coverage_end_date') or '')[:10].replace('-', '')
    fr = round(float(x.get('receipts') or 0))
    if fe and end and fe > end: bad['money_total'].append(f"{c['n']}: page shows ${rec:,} through {end}, FEC now has ${fr:,} through {fe}")
    elif abs(fr - rec) > max(1000, 0.01 * fr): bad['money_total'].append(f"{c['n']}: page shows ${rec:,} through {end}, FEC says ${fr:,} through {fe}")

# ---------- lobby groups ----------
G = {g['id']: g for g in LOB['g']}
pac_ids = sorted({p for g in LOB['g'] for p in g.get('pac', [])})
names = {}
for ids in chunks(pac_ids):
    for x in pages('committees/', {'committee_id': ids}): names[x['committee_id']] = x.get('name') or ''
STOP = {'the', 'of', 'for', 'and', 'inc', 'pac', 'political', 'action', 'committee', 'america', 'american', 'us', 'u', 's', 'corp', 'corporation', 'company', 'national', 'association'}
words = lambda s: {w for w in re.findall(r'[a-z0-9]+', s.lower()) if w not in STOP and len(w) > 1}

def old_void(amt, text, cycle):
    """A negative gift line that voids or refunds a gift from an earlier cycle (e.g. "VOID - 10/30/2024 GENERAL
    CONTRIBUTION") doesn't take money off this cycle's gifts."""
    if amt >= 0 or not re.search(r'VOID|REFUND|REISSU|RETURN', (text or '').upper()): return False
    ys = [int(m.group(3)) for m in re.finditer(r'(\d{1,2})/(\d{1,2})/(\d{2,4})', text)] + [int(y) for y in re.findall(r'\b(20\d\d)\b', text)]
    ys = [y + 2000 if y < 100 else y for y in ys]
    return bool(ys) and max(ys) < cycle - 1

for g in LOB['g']:
    for p in g.get('pac', []):
        count['pacs'] += 1
        n = names.get(p)
        if n is None: bad['pac_name'].append(f"{g['n']}: PAC id {p} not found at the FEC")
        print('PAC', g['n'], p, '=', n)
        acro = ''.join(w[0] for w in re.findall(r'[A-Za-z]+', g['n']) if w.lower() not in ('of', 'for', 'the', 'and')).lower()
        if n is None: pass
        elif not (words(g['n'].split(' (')[0]) & words(n)) and acro not in n.lower().replace(' ', '') and ''.join(w[0] for w in re.findall(r'[A-Za-z]+', g['n'].split(' (')[0])).lower() not in n.lower().replace(' ', '') and not any(w in n.lower() for w in re.findall(r'[a-z]{4,}', g.get('w', '').lower().replace('https', '').replace('www', ''))):
            bad['pac_name'].append(f"{g['n']}: PAC id {p} is registered as \"{n}\"")
# The FEC's own itemized records for each group: every PAC gift (schedule B) and every outside-spending line
# (schedule E, latest version of each report), mapped to members through the FEC's committee records.
f2b = {f: b for b, p in leg.items() for f in (p['id'].get('fec') or [])}
for c in CONG:
    f = c.get('f') or []
    if len(f) > 2 and f[2]: f2b[f[2]] = c['b']


def keyset(path, params):
    out, extra = [], {}
    while True:
        try: d = get(path, dict(params, per_page=100, **extra))
        except SystemExit as e:
            UNCHECKED.append(f"{params.get('committee_id')} {path}"); return out
        res = d.get('results', []); out += res
        li = (d.get('pagination') or {}).get('last_indexes')
        if not res or not li or len(res) < 100: return out
        extra = {k: v for k, v in li.items() if v is not None}


off = collections.defaultdict(lambda: [0.0, 0.0, 0.0])  # (gid, bioguide) -> gifts, for, against
SPEND = collections.defaultdict(list)
for gid, ids in re.findall(r"\('([a-z0-9]+)',[^\n]*?,\[([^\]]*)\],(?:r'[^']*'|None)\),?\s*$", open(os.path.join(ROOT, 'scripts', 'build_lobby.py')).read(), re.M):
    SPEND[gid] = re.findall(r"C9\d+", ids)
print('own-name spenders:', {k: v for k, v in SPEND.items() if v})
gifts = []
for g in LOB['g']:
    for p in g.get('pac', []) + SPEND.get(g['id'], []):
        if not p.startswith('C9'):   # C9 ids spend in the group's own name and give no gifts
            for x in keyset('schedules/schedule_b/', {'committee_id': p, 'two_year_transaction_period': 2026, 'disbursement_purpose_category': 'CONTRIBUTIONS'}):
                # memo lines count too: they show the group's money passed to a member through a joint fundraising committee
                if old_void(float(x.get('disbursement_amount') or 0), ' '.join(filter(None, [x.get('disbursement_description'), x.get('memo_text')])), 2026): continue
                gifts.append((g['id'], x.get('recipient_committee_id'), float(x.get('disbursement_amount') or 0)))
        seen, base = set(), set()
        proc = keyset('schedules/schedule_e/', {'committee_id': p, 'cycle': 2026, 'most_recent': 'true'})
        raw = keyset('schedules/schedule_e/efile/', {'committee_id': p, 'min_date': '2025-01-01'})
        for src, rows_ in (('p', proc), ('e', raw)):
            for x in rows_:
                if (x.get('memo_code') or '') == 'X': continue
                amt = round(float(x.get('expenditure_amount') or 0), 2)
                k0 = (x.get('candidate_id'), amt, x.get('support_oppose_indicator'))
                if src == 'e' and k0 in base: continue
                k = k0 + (str(x.get('dissemination_date') or x.get('expenditure_date') or '')[:10],)
                if k in seen: continue
                seen.add(k)
                if src == 'p': base.add(k0)
                bb = f2b.get(x.get('candidate_id'))
                if bb: off[(g['id'], bb)][1 if x.get('support_oppose_indicator') == 'S' else 2] += amt
rc = sorted({r for _, r, _ in gifts if r})
cm_cand = {}
for ids in chunks(rc):
    for x in pages('committees/', {'committee_id': ids}):
        cm_cand[x['committee_id']] = [c for c in (x.get('candidate_ids') or [])] if x.get('designation') in ('P', 'A') else []
for gid, r, amt in gifts:
    for c in cm_cand.get(r, []):
        bb = f2b.get(c)
        if bb: off[(gid, bb)][0] += amt; break
print('itemized gifts read:', len(gifts), '; recipient committees:', len(rc))
EARMARK = {g['id'] for g in LOB['g'] if (g.get('eD') or 0) + (g.get('eR') or 0) > 0}  # groups that also pass on members' gifts (FEC 24T)
for b, R in LOB['m'].items():
    nm = (leg.get(b) or {}).get('name', {}).get('official_full') or b
    for gid, ce, fr, ag in R:
        count['links'] += 1
        o = [max(0.0, v) for v in off.get((gid, b), [0, 0, 0])]; g = G.get(gid, {'n': gid})
        if not any(o) and not (gid in EARMARK and ce > 0):
            bad['link_direct'].append(f"{nm} ← {g['n']}: page shows ${ce+fr:,} for / ${ag:,} against, FEC records show nothing from this group's PACs")
            continue
        for lbl, have, want, earm in (('gifts', ce, o[0], gid in EARMARK), ('spent for', fr, o[1], False), ('spent against', ag, o[2], False)):
            if earm and have >= want * 0.95: continue          # bundled donor money adds to direct gifts for these groups
            if have - want > max(1000, 0.10 * max(have, want)):
                bad['link_over'].append(f"{nm} ← {g['n']}: {lbl} shown ${have:,}, FEC ${round(want):,}")
            elif want - have > max(1000, 0.10 * max(have, want)):
                bad['link_behind'].append(f"{nm} ← {g['n']}: {lbl} shown ${have:,}, FEC ${round(want):,}")
    for (gid, bb), o in off.items():
        pass
# money in FEC records that the page leaves out (sitting members only)
shown = {(gid, b) for b, R in LOB['m'].items() for gid, *_ in R}
miss = [(gid, b, [max(0.0, v) for v in o]) for (gid, b), o in off.items() if (gid, b) not in shown and sum(o) >= 5000 and b in {c['b'] for c in CONG}]
for gid, b, o in sorted(miss, key=lambda t: -sum(t[2])):
    bad['link_missing'].append(f"{(leg.get(b) or {}).get('name', {}).get('official_full', b)} ← {G[gid]['n']}: FEC shows ${round(o[0]):,} gifts, ${round(o[1]):,} for, ${round(o[2]):,} against; page shows none")

print(f"checked {count['money_checked']} of {count['members']} members' money, {count['pacs']} group PACs, {count['links']} member–group links; {CALLS[0]} FEC calls")
for r in REFUSED[:8]: print('FEC refused:', r)
for r in UNCHECKED: print('FEC did not answer, part not checked:', r)
# Hard failures: a figure the page shows that the FEC's records don't back. The rest are warnings: a member
# with no campaign this cycle, a total a few days behind, or a link short of the FEC's newest filings.
HARD = ('pac_name', 'link_direct', 'link_over')
fails = 0
for k in ('money_id', 'money_total', 'pac_name', 'link_direct', 'link_over', 'link_behind', 'link_missing'):
    L = bad[k]; fails += bool(L) and k in HARD
    print(('PASS ' if not L else 'FAIL ' if k in HARD else 'WARN ') + f"{k}: {len(L)}" + ((' e.g. ' + '; '.join(L[:6])) if L else ''))
if OUT: json.dump(bad, open(OUT, 'w'), indent=1)
sys.exit(1 if fails else 0)
# run 2026-12-19T06:21:35Z
