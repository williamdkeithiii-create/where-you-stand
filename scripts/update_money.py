#!/usr/bin/env python3
"""Daily campaign money refresh from the FEC.

Reads the candidate committee ids in data/money.json (docs.fids), asks the FEC's public API for each
candidate's main campaign committee, then that committee's 2025-26 totals, and writes docs.latest.items[fid] = [receipts, individual, PAC, party,
self, transfers, cash on hand, coverage end MMDDYYYY]. The page overlays these 8 fields on the copy
built into index.html; donor detail stays as built. Uses FEC_API_KEY if set, else the FEC's DEMO_KEY
(about a dozen calls a day, inside its limits).

Safety: a row is only replaced when the FEC's coverage date is the same or newer than the one already
shown, and the run refuses to save if fewer than half the candidates come back (an outage, not news).
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
KEY = os.environ.get('FEC_API_KEY') or 'DEMO_KEY'
P = os.path.join(ROOT, 'data', 'money.json')
data = json.load(open(P))
fd = data['docs']['fids']
cycle, fids = fd.get('cycle', 2026), fd['fids']

# the copy built into the page, to compare dates and check the field mapping
html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
built = {}
m = re.search(r'"MON":\{', html)
if m:
    i = m.end() - 1; depth = 0; j = i
    while j < len(html):
        c = html[j]
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: break
        elif c == '"':
            j += 1
            while html[j] != '"':
                j += 2 if html[j] == '\\' else 1
        j += 1
    try: built = json.loads(html[i:j + 1].replace("\\'", "'"))
    except Exception as e: print('could not read built-in money table:', e)


def ymd(mmddyyyy):
    s = str(mmddyyyy or '')
    return s[4:] + s[:4] if len(s) == 8 else ''


def get(path, params):
    q = urllib.parse.urlencode(dict(params, api_key=KEY), doseq=True)
    url = 'https://api.open.fec.gov/v1/' + path + '?' + q
    last = None
    for i in range(5):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'where-you-stand-bot'}), timeout=60)
            return json.load(r)
        except urllib.error.HTTPError as e:
            last = 'HTTP %s' % e.code
            if e.code in (429, 500, 502, 503, 504): time.sleep(20 * (i + 1)); continue
            raise
        except Exception as e:
            last = repr(e); time.sleep(10 * (i + 1))
    if KEY == 'DEMO_KEY' and last and '429' in last:
        # Not an outage: the shared demo key is used up on GitHub's machines. Leave the figures built into the
        # page (each shows the date it covers) and say what is needed, without failing the run every day.
        print('::warning::FEC money refresh is waiting on a free api.data.gov key saved as the FEC_API_KEY secret; '
              'the page keeps showing the built-in figures with their dates.')
        sys.exit(0)
    raise SystemExit('FEC API did not answer (%s).' % last)


n = lambda v: int(round(float(v or 0)))
show = os.environ.get('FEC_SHOW_KEYS')


def pages(path, params):
    page = 1
    while True:
        d = get(path, dict(params, per_page=100, page=page))
        for r in d.get('results', []):
            yield r
        if page >= d.get('pagination', {}).get('pages', 1): break
        page += 1; time.sleep(1)


# 1. every authorized committee of each candidate (main P and others A), since the FEC's candidate page adds them up
cmtes = {}
for k in range(0, len(fids), 100):
    batch = fids[k:k + 100]
    for des in ('P', 'A'):
        for r in pages('committees/', {'candidate_id': batch, 'designation': des, 'cycle': cycle}):
            for c in r.get('candidate_ids') or []:
                if c in batch: cmtes.setdefault(c, set()).add(r.get('committee_id'))
        time.sleep(1)
owner = {}
for c, cs in cmtes.items():
    for cm in cs:
        owner.setdefault(cm, []).append(c)
print('committees found for %d of %d candidates (%d with more than one)'
      % (len(cmtes), len(fids), sum(1 for v in cmtes.values() if len(v) > 1)))

# 2. the FEC's own candidate totals, to check each sum against
cand = {}
for k in range(0, len(fids), 100):
    for r in pages('candidates/totals/', {'candidate_id': fids[k:k + 100], 'cycle': cycle, 'election_full': 'false'}):
        cand[r.get('candidate_id')] = r
    time.sleep(1)

# 3. each committee's two-year totals, which carry every field the page shows, added up per candidate
F = ['receipts', 'individual_contributions', 'other_political_committee_contributions',
     'political_party_committee_contributions', 'candidate_contribution', 'loans_made_by_candidate',
     'transfers_from_other_authorized_committee', 'last_cash_on_hand_end_period']
sums, ends = {}, {}
ids = sorted(owner)
for k in range(0, len(ids), 100):
    for r in pages('totals/house-senate/', {'committee_id': ids[k:k + 100], 'cycle': cycle}):
        if r.get('cycle') not in (cycle, None): continue
        for fid in owner.get(r.get('committee_id'), []):
            t = sums.setdefault(fid, [0.0] * len(F))
            for i, f in enumerate(F): t[i] += float(r.get(f) or 0)
            ends.setdefault(fid, []).append((r.get('coverage_end_date') or '')[:10])
    time.sleep(1)

items, seen, same, checked, off = {}, 0, 0, 0, 0
diffs = []
for fid, t in sums.items():
    seen += 1
    c = cand.get(fid) or {}
    ce = (c.get('coverage_end_date') or max(ends.get(fid) or ['']))[:10]
    dt = (ce[5:7] + ce[8:10] + ce[:4]) if len(ce) == 10 else ''
    row = [n(t[0]), n(t[1]), n(t[2]), n(t[3]), n(t[4]) + n(t[5]), n(t[6]), n(t[7]), dt]
    # the sum must agree with the FEC's own candidate total, or this candidate keeps the built figures
    if c and (abs(row[0] - n(c.get('receipts'))) > 2 or abs(row[6] - n(c.get('cash_on_hand_end_period'))) > 2):
        off += 1; continue
    old = built.get(fid)
    if old and dt and ymd(old[7]) == ymd(dt):
        checked += 1
        ok = abs(row[0] - old[0]) <= 2 and abs(row[1] - old[1]) <= 2 and abs(row[6] - old[6]) <= 2
        same += ok
        if not ok: diffs.append((fid, dt, old[:7], row[:7]))
    if old and ymd(dt) < ymd(old[7]):
        continue  # never replace newer figures with older ones
    if not dt: continue
    items[fid] = row
print('kept the built figures for %d candidates whose committee sum did not match the FEC candidate total' % off)

print('asked %d, FEC answered %d, rows to show %d; same-date rows matching the built copy: %d of %d'
      % (len(fids), seen, len(items), same, checked))
for fid, dt, o, r in diffs:
    print('  differs %s (through %s): built %s  FEC now %s' % (fid, dt, o, r))
if seen < len(fids) * 0.5:
    raise SystemExit('too few answers from the FEC; keeping yesterday\'s figures')
if checked >= 20 and same < checked * 0.9:
    raise SystemExit('FEC figures for the same dates do not match the built copy; field mapping needs a look')
for i, name in ((1, 'individual gifts'), (6, 'cash on hand')):
    if items and sum(1 for r in items.values() if r[i]) < len(items) * 0.5:
        raise SystemExit('FEC answer is missing %s for most candidates; field mapping needs a look' % name)
data['docs']['latest'] = {'items': items, 'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')}
data['exported'] = data['docs']['latest']['updated']
json.dump(data, open(P, 'w'), separators=(',', ':'))
