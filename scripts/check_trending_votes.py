"""Stress test check: the vote behind every political trending story (TV1-TV10).

Reads the saved files only (data/trending.json, data/rolls.json, data/trending_candidates.json); changes nothing.
Run: python3 -I scripts/check_trending_votes.py REPO_DIR   (exit 1 if any check fails)
"""
import json, os, re, sys
from collections import Counter

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import trending_votes as TV

T = json.load(open(os.path.join(ROOT, 'data', 'trending.json')))
DOCS = json.load(open(os.path.join(ROOT, 'data', 'rolls.json')))['docs']
cp = os.path.join(ROOT, 'data', 'trending_candidates.json')
CAND = json.load(open(cp)).get('candidates', []) if os.path.exists(cp) else []
bad = n = 0


def ok(c, w):
    global bad, n
    n += 1; bad += 0 if c else 1
    print(('  ok   ' if c else '  FAIL ') + w)


pol = [s for s in T['stories'] if s.get('level') == 'Federal' or s.get('bill') or s.get('rolls')]
ok(all(s.get('rolls') or s.get('novote') for s in pol),
   'TV1 every political story (%d) shows its official roll calls or says plainly there is no recorded vote' % len(pol))
rolls = [(s, i, r) for s in T['stories'] for i, r in enumerate(s.get('rolls') or [])]
rec = []
for s, i, r in rolls:
    c = Counter(v[i] for v in s['cv'].values() if v[i])
    t = r['tot']
    if (c['Y'], c['N'], c['P'], c['NV']) != (t['Y'], t['N'], t['P'], t['V']):
        rec.append(r['id'])
ok(not rec, 'TV2 every roll call (%d) recounted member by member equals the official total %s' % (len(rolls), rec or ''))
ok(all(TV.OFFICIAL.match(r['u']) for _, _, r in rolls), 'TV3 every roll call links to clerk.house.gov or www.senate.gov')
mism = [r['id'] for s, i, r in rolls if r['id'] not in DOCS or DOCS[r['id']]['tot'] != r['tot'] or DOCS[r['id']]['date'] != r['date']
        or DOCS[r['id']]['url'] != r['u'] or any(DOCS[r['id']]['vm'].get(b, '') != v[i] for b, v in s['cv'].items())
        or set(DOCS[r['id']]['vm']) - set(s['cv'])]
ok(not mism, 'TV4 every roll call and every member vote equals the official roll file %s' % (mism or ''))
ok(all(sum(x[k] for x in r['by'].values()) == r['tot'][kk] for _, _, r in rolls for k, kk in ((0, 'Y'), (1, 'N'), (2, 'P'), (3, 'V'))),
   'TV5 party breakdowns add up to the official totals')
ok(not [s['id'] for s in T['stories'] if set(s) & {'grade', 'score', 'points', 'weight'}], 'TV6 no story carries a grade field')
ok(all(m[0] for s in T['stories'] for m in (s.get('mem') or {}).values()), 'TV7 every member in a vote list has a name')
H = {'d': '2026-12-09T19:00Z', 's': 'Test'}
m1 = TV.match_roll([dict(H, t='House passes stopgap funding bill 344-74, sending it to the Senate')], DOCS)
m2 = TV.match_roll([dict(H, t='Senate takes up H.R. 1520 ahead of the deadline')], DOCS)
m3 = TV.match_roll([dict(H, t='Lawmakers argue over spending as deadline nears')], DOCS)
m4 = TV.match_roll([dict(H, t='Team wins 3-2 in overtime')], DOCS)
ok(m1 == 'H-2026-343' and m2 == 'S-2026-305' and m3 is None and m4 is None,
   'TV8 matcher: exact tally -> %s, bill number -> %s, no tally or bill -> %s, a sports score -> %s' % (m1, m2, m3, m4))
ok(all(c.get('roll') or c.get('record') == 'no recorded roll call matched' for c in CAND),
   'TV9 every political news candidate (%d) names its official roll call or says no recorded roll call matched' % len(CAND))
miss = []
for s in T['stories']:
    if s.get('bill'):
        want = set(TV.rolls_for(s['bill'], DOCS))
        have = {r['id'] for r in s.get('rolls') or []}
        if want - have:
            miss.append((s['id'], sorted(want - have)))
ok(not miss, 'TV10 every story already has every newer official roll call on its bill (no reminder needed) %s' % (miss or ''))
print('\n%d of %d passed' % (n - bad, n))
sys.exit(1 if bad else 0)
