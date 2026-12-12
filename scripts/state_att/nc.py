"""North Carolina: each member's vote history page on ncleg.gov lists every
roll call in their chamber for the session with how they voted
(Aye / No / Not Voting / Excused Absence / Excused Vote).
Usage (from repo root): python3 scripts/state_att/nc.py 2025 data/state_att/nc.json
"""
import re, sys, time
sys.path.insert(0, 'scripts/state_att')
from common import get, table_rows, roster, member, write

sess, path = sys.argv[1], sys.argv[2]
members, unmatched = [], []
for m in roster('37'):
    g = re.search(r'/Biography/([HS])/(\d+)', m.get('u', ''))
    if not g:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'no ncleg member id'})
        continue
    ch, mid = g.groups()
    url = 'https://www.ncleg.gov/Legislation/Votes/MemberVoteHistory/%s/%s/%s' % (sess, ch, mid)
    rows = [r for r in table_rows(get(url)) if len(r) >= 13 and r[0].isdigit()]
    v = [{'N/V': 'Not Voting', 'NV': 'Not Voting', 'EA': 'Excused Absence', 'EV': 'Excused Vote'}.get(r[6], r[6]) for r in rows]
    known = {'Aye', 'No', 'Not Voting', 'Excused Absence', 'Excused Vote'}
    odd = [x for x in v if x not in known]
    if not rows or odd:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'no votes found' if not rows else 'unknown vote codes %s' % sorted(set(odd))})
        continue
    members.append(member(m['seat'], m, len(v), v.count('Not Voting'), v.count('Excused Absence'), 0, url,
                          {'excused_vote': v.count('Excused Vote')}))
    time.sleep(1)
write('NC', 'https://www.ncleg.gov/Legislation/Votes', '%s-%s' % (sess, int(sess) + 1),
      'Roll calls on the member\'s ncleg.gov vote history page; missed = Not Voting + Excused Absence. '
      '"Excused Vote" (a member excused from voting on a conflict) is not counted as missed.',
      members, unmatched, path)
print(len(members), 'graded,', len(unmatched), 'not graded')
