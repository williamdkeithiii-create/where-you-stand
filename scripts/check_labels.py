"""Stress check: every member of Congress carries the right class label.

Reads the official terms from the congress-legislators dataset (built from the Biographical Directory,
bioguide.congress.gov) and checks the labels inlined in index.html (/*CLS-START*/ ... /*CLS-END*/):
  1. every current member has a label;
  2. the class word follows the site's rule: terms in Congress, House and Senate together
     (1 Freshman, 2 Sophomore, 3 Junior, 4+ Senior), counted independently of the builder;
  3. nobody who served in the other chamber is called a Freshman, and earlier service is named;
  4. the term number matches the current chamber and the senior/junior senator rank matches.
Usage: python3 -I scripts/check_labels.py REPO_ROOT [legislators-current.json]
Exits 1 if any check fails.
"""
import json, re, sys, urllib.request
from datetime import date

ROOT = sys.argv[1]
SRC = 'https://unitedstates.github.io/congress-legislators/legislators-current.json'
YEARS = ['Freshman', 'Sophomore', 'Junior', 'Senior']

if len(sys.argv) > 2:
    people = json.load(open(sys.argv[2]))
else:
    with urllib.request.urlopen(urllib.request.Request(SRC, headers={'User-Agent': 'where-you-stand label check'}), timeout=120) as r:
        people = json.loads(r.read().decode('utf-8'))
html = open(ROOT + '/index.html', encoding='utf-8').read()
cls = json.loads(re.search(r'/\*CLS-START\*/(.*?)/\*CLS-END\*/', html, re.S).group(1))['m']


def slots(terms):
    """Independent count: one slot per Jan 3 term end; pieces under 300 days only count if they are the last (current) slot."""
    by = {}
    for t in terms:
        y = int(t['end'][:4]) + (0 if t['end'][5:] <= '01-03' else 1)
        d = (date.fromisoformat(t['end']) - date.fromisoformat(t['start'])).days
        by[(t['type'], y)] = by.get((t['type'], y), 0) + d
    t = terms[-1]
    last = (t['type'], int(t['end'][:4]) + (0 if t['end'][5:] <= '01-03' else 1))  # the slot of the member's current term
    return {k for k, d in by.items() if d >= 365 or k == last}


bad = {'missing': [], 'class': [], 'other_chamber': [], 'term': [], 'rank': []}
n = 0
for p in people:
    b = p['id'].get('bioguide'); T = p.get('terms') or []
    if not b or not T:
        continue
    n += 1
    name = p['name'].get('official_full') or (p['name']['first'] + ' ' + p['name']['last'])
    c = cls.get(b)
    if not c:
        bad['missing'].append(name); continue
    kind = T[-1]['type']
    s = slots(T)
    here = sum(1 for k in s if k[0] == kind)
    total = len(s)
    want = YEARS[min(total, 4) - 1]
    if c.get('y') != want:
        bad['class'].append(f"{name}: shows {c.get('y')}, should be {want} ({total} terms in Congress)")
    served_other = any(t['type'] != kind for t in T)
    if served_other and (c.get('y') == 'Freshman' or not c.get('p')):
        bad['other_chamber'].append(f"{name}: earlier service in the other chamber not reflected ({c.get('y')}, p={c.get('p')})")
    if c.get('t') != here:
        bad['term'].append(f"{name}: shows term {c.get('t')} in this chamber, records say {here}")
    if kind == 'sen' and T[-1].get('state_rank') and c.get('rank') != T[-1]['state_rank']:
        bad['rank'].append(f"{name}: shows {c.get('rank')} senator, records say {T[-1]['state_rank']}")

fails = 0
for k, v in bad.items():
    print(('PASS ' if not v else 'FAIL ') + k + f': {len(v)} of {n} members' + (' e.g. ' + '; '.join(v[:5]) if v else ''))
    fails += bool(v)
sys.exit(1 if fails else 0)
