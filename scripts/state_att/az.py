"""Arizona: floor roll calls from the Legislature's Bill Status Inquiry data
(apps.azleg.gov/api) for every bill in the 57th Legislature (2025 and 2026
regular sessions). Vote codes: Y, N, NV (not voting), EX or E (excused), AB (absent).
Usage (from repo root): python3 scripts/state_att/az.py data/state_att/az.json
"""
import collections, json, re, sys, time, urllib.parse
sys.path.insert(0, 'scripts/state_att')
from common import get, roster, member, write

API = 'https://apps.azleg.gov/api/'
SESSIONS = [129, 130]   # 57th Legislature, 1st and 2nd regular sessions
path = sys.argv[1]

tally = collections.defaultdict(collections.Counter)   # LegislatorId -> code counts
seen_calls = 0
for sid in SESSIONS:
    bills = json.loads(get(API + 'BillStatus/?sessionId=%d' % sid))
    for b in bills:
        num = b.get('Number') or b.get('BillNumber')
        info = json.loads(get(API + 'Bill/?' + urllib.parse.urlencode({'billNumber': num, 'sessionId': sid})))
        for h in info.get('FloorHeaders') or []:
            if not h.get('TotalVotes'):
                continue
            q = urllib.parse.urlencode({'billStatusId': info['BillId'], 'billStatusActionId': h['BillStatusActionId'], 'includeVotes': 'true'})
            fa = json.loads(get(API + 'BillStatusFloorAction/?' + q))
            for a in (fa if isinstance(fa, list) else [fa]):
                if not a.get('Votes'):
                    continue
                seen_calls += 1
                for v in a['Votes']:
                    tally[v['LegislatorId']][v['Vote'] or ''] += 1
        time.sleep(0.2)

members, unmatched = [], []
for m in roster('04'):
    g = re.search(r'legislator=(\d+)', m.get('u', ''))
    c = tally.get(int(g.group(1))) if g else None
    if not c:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'no azleg legislator id' if not g else 'no floor votes found'})
        continue
    odd = {k: n for k, n in c.items() if k not in ('Y', 'N', 'NV', 'EX', 'E', 'AB')}
    if odd:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'unknown vote codes %s' % odd})
        continue
    members.append(member(m['seat'], m, sum(c.values()), c['NV'], c['EX'] + c['E'], c['AB'],
                          'https://apps.azleg.gov/BillStatus/BillOverview?Sessionid=130'))
write('AZ', 'https://apps.azleg.gov/BillStatus', '57th Legislature (2025-2026)',
      'Every recorded floor roll call (third reading, final reading, concurrence) in the Legislature\'s '
      'Bill Status Inquiry system; missed = Not Voting + Excused + Absent.', members, unmatched, path)
print(seen_calls, 'roll calls;', len(members), 'graded,', len(unmatched), 'not graded')
