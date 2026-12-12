"""Nevada: every recorded floor vote in the 83rd (2025) Session on NELIS
(leg.state.nv.us). For each bill, the Votes tab lists vote types; each vote
lists members as "Last, First (Yea|Nay|Excused|Not Voting|Absent)".
The Legislature meets in odd years, so this covers the 2025 regular session.
Usage (from repo root): python3 scripts/state_att/nv.py data/state_att/nv.json
"""
import collections, html, re, sys, time
sys.path.insert(0, 'scripts/state_att')
from common import get, try_get, roster, member, write, Matcher

S = 'https://www.leg.state.nv.us/App/NELIS/REL/83rd2025/'
KEYS = range(11650, 13100)   # bill keys used by the 83rd Session (checked Dec 2026)
path = sys.argv[1]
ros = roster('32')
match = Matcher(ros)
tally = collections.defaultdict(collections.Counter)
unknown = collections.Counter()
calls, seen, failed = 0, set(), 0
for k in KEYS:
    tab = try_get(S + 'Bill/FillSelectedBillTab?selectedTab=Votes&billKey=%d' % k, tries=3)
    if tab is None:
        continue
    for vt in sorted(set(re.findall(r'voteTypeId=(\d+)', tab))):
        votes = try_get(S + 'Bill/GetBillVotes?billKey=%d&voteTypeId=%s' % (k, vt)) or ''
        for vk in sorted(set(re.findall(r'voteKey=(\d+)', votes))):
            if vk in seen:
                continue
            seen.add(vk)
            page = try_get(S + 'Bill/GetBillVoteMembers?voteKey=%s&voteResultPanel=All' % vk)
            if page is None:
                failed += 1
                continue
            items = re.findall(r'([^<>|]+?)\s*\((Yea|Nay|Excused|Not Voting|Absent)\s*\)', html.unescape(re.sub(r'<[^>]+>', '|', page)))
            if not items:
                continue
            calls += 1
            for name, v in items:
                name = name.strip(' |')
                last, _, first = name.partition(',')
                first = re.sub(r'"[^"]*"', '', first).strip()
                m = match.find((first + ' ' + last).strip())
                if m is None:
                    unknown[name] += 1
                else:
                    tally[m['seat'] + '|' + m['n']][v] += 1
            time.sleep(0.3)
    time.sleep(0.2)

members, unmatched = [], []
for m in ros:
    c = tally.get(m['seat'] + '|' + m['n'])
    if not c:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'no 2025 floor votes (new member or not seated in 2025)'})
        continue
    members.append(member(m['seat'], m, sum(c.values()), c['Not Voting'], c['Excused'], c['Absent'],
                          S + 'Bills/List'))
import json
out = write('NV', 'https://www.leg.state.nv.us/App/NELIS/REL/83rd2025/', '83rd Session (2025)',
            'Every recorded floor vote on NELIS for the 2025 regular session; missed = Excused + Not Voting + Absent. '
            'Members first elected in 2026 have no votes yet.', members, unmatched, path)
out['other_names_on_rollcalls'] = len(unknown)
out['rollcalls_not_loaded'] = failed
json.dump(out, open(path, 'w'), indent=0, ensure_ascii=False)
print(calls, 'roll calls;', len(members), 'graded,', len(unmatched), 'not graded')
