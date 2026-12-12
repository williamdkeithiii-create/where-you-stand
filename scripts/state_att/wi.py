"""Wisconsin: every numbered floor roll call the Legislature publishes for the
2025-26 session at docs.legis.wisconsin.gov/2025/related/votes/{assembly,senate}.
Assembly sheets mark each member Aye / No / NV; Senate sheets list members under
AYES / NAYS / ABSENT OR NOT VOTING / PAIRED. Names are last names, matched to
the site's roster; anything that can't be matched to exactly one member is listed.
Usage (from repo root): python3 scripts/state_att/wi.py data/state_att/wi.json
"""
import collections, re, sys, time
sys.path.insert(0, 'scripts/state_att')
from common import get, try_get, text, roster, member, write, Matcher

BASE = 'https://docs.legis.wisconsin.gov'
path = sys.argv[1]
ros = roster('55')
tally = collections.defaultdict(collections.Counter)
unknown = collections.Counter()
calls = 0
failed = []
for body, ch in (('assembly', 'lower'), ('senate', 'upper')):
    match = Matcher([m for m in ros if m['chamber'] == ch])
    links = sorted(set(re.findall(r'href="(/2025/related/votes/%s/[as]v\d+)"' % body, get(BASE + '/2025/related/votes/' + body))))
    for ln in links:
        s = try_get(BASE + ln)
        if s is None:
            failed.append(ln)
            continue
        doc = s[s.find('id="document"'):]
        votes = []
        if body == 'assembly':
            for row in re.findall(r'<tr>\s*(<td.*?)</tr>', doc, re.S):
                c = [text(x) for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
                if len(c) >= 4 and re.search(r'class="name"', row):
                    # columns repeat in groups of A, N, NV, NAME, PARTY
                    for i in range(0, len(c) - 3, 5):
                        a, n, nv, name = c[i:i + 4]
                        code = 'Y' if a else 'N' if n else 'NV' if nv else '?'
                        votes.append((name, code))
        else:
            for label, inner in re.findall(r'class="vote-count">\s*([A-Z ,]+?)\s*-\s*\d+\s*</td>\s*<td>(.*?)</table>', doc, re.S):
                code = 'Y' if label.startswith('AYE') else 'N' if label.startswith('NAY') else 'P' if 'PAIR' in label else 'NV'
                votes += [(text(x), code) for x in re.findall(r'<td[^>]*>(.*?)</td>', inner, re.S) if text(x)]
        if not votes:
            continue
        spk = re.search(r'<strong>\s*Speaker\s+([^<]+?)\s*</strong>', doc)
        votes = [(spk.group(1) if (n == 'SPEAKER' and spk) else n, c) for n, c in votes]
        calls += 1
        for name, code in votes:
            m = match.find(name)
            if m is None:
                unknown[(ch, name)] += 1
            else:
                tally[m['seat'] + '|' + m['n']][code] += 1
        time.sleep(0.5)

members, unmatched = [], []
for m in ros:
    c = tally.get(m['seat'] + '|' + m['n'])
    if not c:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'name not found on any roll call'})
        continue
    if c['?']:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': '%d roll calls with no mark' % c['?']})
        continue
    members.append(member(m['seat'], m, sum(c.values()), c['NV'], 0, 0, BASE + '/2025/related/votes',
                          {'paired': c['P']}))
out = write('WI', BASE + '/2025/related/votes', '2025-2026',
            'Every numbered Assembly and Senate floor roll call; missed = Not Voting / Absent. '
            'Paired votes are not counted as missed.', members, unmatched, path)
out['rollcalls_not_loaded'] = failed
out['unmatched_names'] = [{'chamber': k[0], 'name': k[1], 'calls': n} for k, n in unknown.most_common()]
import json; json.dump(out, open(path, 'w'), indent=0, ensure_ascii=False)
print(calls, 'roll calls;', len(members), 'graded,', len(unmatched), 'not graded;', len(unknown), 'unmatched names')
