"""Turn Open States roll calls into per-lawmaker attendance for state legislators.

Usage: python3 -I scripts/build_state_votes.py VOTES_CSV EVENTS_CSV REPO_ROOT SINCE [HELD_CSV]
HELD_CSV   columns: st, voter_id, chamber, first, last, recorded, held
           (roll calls with named voters held in the lawmaker's chamber between their first and last recorded vote)
VOTES_CSV  columns: st, voter_id, option, n          (person votes since SINCE, by option)
EVENTS_CSV columns: st, chamber, session, events, with_voters, first, last
Writes data/state_votes/<ST>.json and data/state_votes/index.json.
A vote is missed when the lawmaker is recorded absent, not voting or excused, or, in states that
don't list absent members, when their chamber held a named roll call they have no vote on.
missed_pct uses whichever count is larger, so states that record absences and states that leave
absent members off the roll both count the same way.
"""
import csv, json, os, sys
from collections import defaultdict
from datetime import date

votes_csv, events_csv, root, since = sys.argv[1:5]
held = {}
if len(sys.argv) > 5:
    for r in csv.DictReader(open(sys.argv[5])):
        pid = r['voter_id'].replace('ocd-person/', '')
        h = held.setdefault((r['st'], pid), [0, '9999', '0000'])
        h[0] += int(r['held']); h[1] = min(h[1], r['first']); h[2] = max(h[2], r['last'])
out = os.path.join(root, 'data', 'state_votes')
os.makedirs(out, exist_ok=True)
MISSED = {'absent', 'not voting', 'excused'}
PRESENT = {'yes', 'no', 'abstain', 'present'}

per = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
for r in csv.DictReader(open(votes_csv)):
    pid = (r['voter_id'] or '').replace('ocd-person/', '')
    if pid:
        per[r['st']][pid][r['option']] += int(r['n'])

events = defaultdict(list)
for r in csv.DictReader(open(events_csv)):
    events[r['st']].append({'chamber': r['chamber'], 'session': r['session'], 'roll_calls': int(r['events']),
                            'with_names': int(r['with_voters']), 'first': r['first'], 'last': r['last']})

offdir = os.path.join(root, 'data', 'officials')
index = {'checked': date.today().isoformat(), 'since': since,
         'source': 'Open States monthly database (public domain dedication)',
         'source_url': 'https://open.pluralpolicy.com/data/', 'missed_means': sorted(MISSED), 'states': {}}
for fn in sorted(os.listdir(offdir)):
    if fn == 'index.json' or not fn.endswith('.json'):
        continue
    st = fn[:-5]
    roster = json.load(open(os.path.join(offdir, fn)))['legislators']
    rows, with_votes = {}, 0
    for lw in roster:
        c = per[st].get(lw['id'])
        if not c:
            continue
        total = sum(c.values())
        missed = sum(v for k, v in c.items() if k in MISSED)
        present = sum(v for k, v in c.items() if k in PRESENT)
        other = total - missed - present
        h = held.get((st, lw['id']))
        held_n = h[0] if h else total
        gap = max(0, held_n - present - other)      # roll calls held with no entry at all for this lawmaker
        missed_any = max(missed, gap + missed)
        base = max(total, held_n)
        if total:
            with_votes += 1
            rows[lw['id']] = {'n': lw['n'], 'ch': lw['ch'], 'd': lw['d'], 'votes': total, 'held': held_n,
                              'missed': missed_any, 'recorded_absent': missed, 'other': other,
                              'first': h[1] if h else None, 'last': h[2] if h else None,
                              'missed_pct': round(100 * missed_any / base, 1) if base else 0.0}
    json.dump({'st': st, 'since': since, 'lawmakers': rows, 'roll_calls': events.get(st, [])},
              open(os.path.join(out, st + '.json'), 'w'), separators=(',', ':'))
    index['states'][st] = {'lawmakers': len(roster), 'with_votes': with_votes,
                           'coverage_pct': round(100 * with_votes / len(roster), 1) if roster else 0,
                           'roll_calls': sum(e['roll_calls'] for e in events.get(st, [])),
                           'roll_calls_with_names': sum(e['with_names'] for e in events.get(st, []))}
s = index['states']
index['totals'] = {'lawmakers': sum(v['lawmakers'] for v in s.values()), 'with_votes': sum(v['with_votes'] for v in s.values()),
                   'states_under_80pct': sorted(k for k, v in s.items() if v['coverage_pct'] < 80)}
json.dump(index, open(os.path.join(out, 'index.json'), 'w'), indent=1)
print(json.dumps(index['totals']))
for k, v in sorted(s.items()):
    print(k, v)
