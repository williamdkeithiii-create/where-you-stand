"""Checks data/rep_media.json (scripts/rep_media.py): official accounts only, Said and never graded, bill keys,
votes match the House/Senate roll call, live-event tags. Usage: python3 -I scripts/test_rep_media.py [ROOT]"""
import json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import rep_media as R
bad = n = 0
def ok(c, w):
    global bad, n
    n += 1; bad += 0 if c else 1; print(('  ok   ' if c else '  FAIL ') + w)
ok(R.bills_in('Vote Note: H.R. 11270 passed', '2026-12-11') == ['hr11270-119'], 'finds H.R. 11270 as hr11270-119')
ok(R.bills_in('H.J.Res. 12 and S. 56 and HR 7', '2025-03-01') == ['hjres12-119', 's56-119', 'hr7-119'], 'finds H.J.Res., S. and HR bills')
ok(R.bills_in('Section 5 of the US 1 highway, S 12', '2026-01-01') == [], 'ignores words that only look like bills')
ok(R.congress_of('2027-01-02') == 119 and R.congress_of('2027-01-04') == 120, 'Congress number turns over on Jan 3')
M = json.load(open(os.path.join(ROOT, 'data', 'rep_media.json')))
rolls = json.load(open(os.path.join(ROOT, 'data', 'rolls.json')))['docs']
app = json.load(open(os.path.join(ROOT, 'data', 'app.json')))['members']
items = [(k, x) for k, L in M['m'].items() for x in L]
ok(len(items) > 0, 'rep media has %d items for %d members' % (len(items), len(M['m'])))
ok(all(k in app for k, _ in items), 'every item belongs to a current member')
ok(all(x['side'] == 'said' and x['v'] == 'no' and not any(g in x for g in ('g', 'rating', 'grade')) for _, x in items), 'every item is Said, Not checked yet, and carries no grade')
ok(all(re.match(r'^https://(x\.com|twitter\.com|bsky\.app/profile|www\.youtube\.com/watch\?v=)', x['u']) for _, x in items), 'every link is the member\'s own official account (X, Bluesky, YouTube)')
ok(all(re.match(r'^[\w-]{11}$', x['yt']) for _, x in items if 'yt' in x), 'every video has an official YouTube id for the embed')
ok(all(re.match(r'^[a-z]+\d+-\d{3}$', b) for _, x in items for b in x.get('bills', [])), 'bill keys use the hr1234-119 format')
vm = {(r.get('bill'), r.get('date'), r.get('q')): r.get('vm', {}) for r in rolls.values()}
vv = [(k, v) for k, x in items for v in x.get('votes', [])]
ok(all(vm.get((v['bill'], v['date'], v['q']), {}).get(k) == v['vote'] for k, v in vv), 'every paired vote matches the roll call record (%d)' % len(vv))
ok(all(v['url'].startswith('https://') for _, v in vv), 'every paired vote links the official record')
ev = [x for _, x in items if x.get('ev')]
ok(all(any(m.lower() in x['t'].lower() for e in M['events'] if e['id'] in x['ev'] for m in json.load(open(os.path.join(ROOT, 'data', 'admin.json')))['events'][0]['match']) for x in ev), 'live-event tags match the event words (%d)' % len(ev))
ok(M['rule']['paid'] is True, 'marked as the paid side')
print('REP MEDIA CHECKS: %d of %d passed' % (n - bad, n))
sys.exit(1 if bad else 0)
