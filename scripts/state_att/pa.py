"""Pennsylvania: every floor roll call for the 2025-26 session on the General
Assembly's site (palegis.us/{house,senate}/roll-calls/summary?...&rcNum=N).
Each page lists all members with district and vote: Yea / Nay / No Vote / Leave.
Members are matched to the site's roster by chamber and district number.
Usage (from repo root): python3 scripts/state_att/pa.py data/state_att/pa.json
"""
import collections, re, sys, time
sys.path.insert(0, 'scripts/state_att')
from common import get, roster, member, write, norm

SITE = 'https://www.palegis.us'
path = sys.argv[1]
ros = {m['seat']: m for m in roster('42')}
tally = collections.defaultdict(collections.Counter)
odd = collections.Counter()
calls = 0
for body, ch in (('house', 'L'), ('senate', 'U')):
    lst = get('%s/%s/roll-calls?sessYr=2025&sessInd=0' % (SITE, body))
    top = max(int(x) for x in re.findall(r'rcNum=(\d+)', lst))
    misses = 0
    for n in range(1, top + 1):
        url = '%s/%s/roll-calls/summary?sessYr=2025&sessInd=0&rcNum=%d' % (SITE, body, n)
        try:
            s = get(url, tries=3)
        except Exception:
            misses += 1
            continue
        blocks = s.split('class="rc-member ')[1:]
        if not blocks:
            misses += 1
            continue
        calls += 1
        for b in blocks:
            d = re.search(r'(?:House|Senate) District&nbsp;(\d+)', b)
            v = re.findall(r'title="([^"]+)" data-bs-toggle', b)
            if not d or len(v) != 1:
                odd['unparsed member block'] += 1
                continue
            nm = re.search(r"<a href='/(?:house|senate)/members/bio/[^']*'[^>]*>\s*(?:Rep\.|Sen\.)?\s*([^<]+?)\s*</a>", b)
            seat = '%s42%03d' % (ch, int(d.group(1)))
            tally[(seat, norm(nm.group(1))[-1] if nm else '?')][v[0]] += 1
        time.sleep(0.3)
    print(body, top, 'numbers,', misses, 'not found')

members, unmatched = [], []
for seat, m in sorted(ros.items()):
    c = tally.get((seat, norm(m['n'])[-1]))
    if not c:
        unmatched.append({'seat': seat, 'n': m['n'], 'why': 'no roll calls found for this district'})
        continue
    bad = {k: v for k, v in c.items() if k not in ('Yea', 'Nay', 'No Vote', 'Leave')}
    if bad:
        unmatched.append({'seat': seat, 'n': m['n'], 'why': 'unknown vote codes %s' % bad})
        continue
    members.append(member(seat, m, sum(c.values()), c['No Vote'], c['Leave'], 0,
                          SITE + '/%s/roll-calls?sessYr=2025&sessInd=0' % ('house' if seat[0] == 'L' else 'senate')))
write('PA', SITE, '2025-2026',
      'Every House and Senate floor roll call (including master roll calls) on palegis.us, matched by district; '
      'missed = No Vote + Leave. Votes are matched by district and last name, so a member '
      'seated mid-session is graded only on roll calls held while they served.', members, unmatched, path)
print(calls, 'roll calls;', len(members), 'graded,', len(unmatched), 'not graded;', dict(odd))
