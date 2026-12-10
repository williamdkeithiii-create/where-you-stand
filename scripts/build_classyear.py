"""Class-year labels (Freshman, Sophomore, Junior, Senior) for every member of Congress.

Rule (changed Dec 10, 2026, at Will's request): the class word reflects total time in Congress.
Count the member's terms in both chambers together (distinct term slots; appointment and special-election
pieces of one slot are one term, and a fill-in stub of under a year before a full term is not counted),
including the current one: 1 = Freshman, 2 = Sophomore, 3 = Junior, 4 or more = Senior.
So a senator who served 12 House terms first (Adam Schiff) is Senior, not Freshman.
The term number shown ('t') is still for the chamber they serve in now, and 'p' names earlier service
in the other chamber. House terms are 2 years, Senate terms 6. Senators also carry the official
"senior" or "junior" senator rank for their state.

Source: the public-domain congress-legislators dataset
(https://github.com/unitedstates/congress-legislators), built from the official
Biographical Directory of the U.S. Congress (bioguide.congress.gov).

Writes data/classyear.json and refreshes the copy inlined in index.html
between /*CLS-START*/ and /*CLS-END*/.
Usage: python3 -I scripts/build_classyear.py .
"""
import json, os, re, sys, urllib.request
from datetime import datetime, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
SRC = 'https://unitedstates.github.io/congress-legislators/legislators-current.json'
YEARS = ['Freshman', 'Sophomore', 'Junior', 'Senior']


def slot_end(end):
    """Terms end on Jan 3; an appointment or special-election piece ending earlier belongs to the slot ending the next Jan 3."""
    y, md = int(end[:4]), end[5:]
    return f'{y}-01-03' if md <= '01-03' else f'{y + 1}-01-03'


def count_terms(mine):
    """Distinct term slots in this chamber. A short fill-in piece (under a year served in that slot)
    is not counted, except the slot the member serves in now."""
    days = {}
    for t in mine:
        k = slot_end(t['end'])
        d = (datetime.fromisoformat(t['end']) - datetime.fromisoformat(t['start'])).days
        days[k] = days.get(k, 0) + d
    cur = slot_end(mine[-1]['end'])
    return max(1, sum(1 for k, d in days.items() if d >= 365 or k == cur))


def main():
    with urllib.request.urlopen(urllib.request.Request(SRC, headers={'User-Agent': 'where-you-stand data refresh'}), timeout=120) as r:
        people = json.loads(r.read().decode('utf-8'))
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    m = {}
    for p in people:
        b = p['id'].get('bioguide')
        terms = p.get('terms') or []
        if not b or not terms:
            continue
        cur = terms[-1]
        kind = cur['type']  # 'rep' or 'sen'
        mine = [t for t in terms if t['type'] == kind]
        other = [t for t in terms if t['type'] != kind and t['type'] in ('rep', 'sen')]
        n = count_terms(mine)
        total = n + (count_terms(other) if other else 0)
        row = {'t': n, 'tt': total, 'y': YEARS[min(total, 4) - 1], 'since': terms[0]['start'][:4], 'cs': mine[0]['start'][:4]}
        if other:
            row['p'] = ('House' if other[0]['type'] == 'rep' else 'Senate') + ' ' + other[0]['start'][:4] + ' to ' + other[-1]['end'][:4]
        if kind == 'sen' and cur.get('state_rank') in ('senior', 'junior'):
            row['rank'] = cur['state_rank']
        m[b] = row
    if len(m) < 500:
        raise SystemExit(f'Only {len(m)} members found; keeping the old file')
    out = {'checked': today, 'source': 'https://bioguide.congress.gov/ (via github.com/unitedstates/congress-legislators)',
           'rule': 'Terms in Congress, House and Senate together: 1st = Freshman, 2nd = Sophomore, 3rd = Junior, 4th or more = Senior. The term number shown is for the current chamber.', 'm': m}
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    with open(os.path.join(ROOT, 'data', 'classyear.json'), 'w') as fh:
        json.dump(out, fh, separators=(',', ':'))
    idx = os.path.join(ROOT, 'index.html')
    html = open(idx, encoding='utf-8').read()
    new = '/*CLS-START*/' + json.dumps(out, separators=(',', ':')) + '/*CLS-END*/'
    html2, k = re.subn(r'/\*CLS-START\*/.*?/\*CLS-END\*/', lambda _: new, html, count=1, flags=re.S)
    if k != 1:
        raise SystemExit('Marker /*CLS-START*/ not found in index.html')
    if html2 != html:
        open(idx, 'w', encoding='utf-8').write(html2)
    from collections import Counter
    print(f'{len(m)} members:', dict(Counter(v['y'] for v in m.values())))


if __name__ == '__main__':
    main()
