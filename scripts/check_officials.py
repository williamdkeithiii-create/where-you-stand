"""Stress-test checks for the state and local officials roster (data/officials).

Usage: python3 -I scripts/check_officials.py REPO_ROOT
Prints one line per check and exits 1 if any check fails.
"""
import json, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
D = os.path.join(ROOT, 'data', 'officials')
PLACES = ('AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ '
          'NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC PR').split()
ONE_CHAMBER = {'NE', 'DC'}
results = []

def check(name, ok, detail=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (': ' + detail if detail else ''))

idx = json.load(open(os.path.join(D, 'index.json')))
missing = [s for s in PLACES if not os.path.exists(os.path.join(D, s + '.json'))]
check('Every state, DC and Puerto Rico has a roster file', not missing, ', '.join(missing))

bad_ch, empty, bad_rows, no_gov = [], [], [], []
for s in PLACES:
    if s in missing:
        continue
    f = json.load(open(os.path.join(D, s + '.json')))
    leg = f.get('legislators', [])
    if not leg:
        empty.append(s)
        continue
    chambers = {x.get('ch') for x in leg}
    if s not in ONE_CHAMBER and not {'upper', 'lower'} <= chambers:
        bad_ch.append(s)
    for x in leg:
        if not x.get('n') or not x.get('d') or not x.get('p'):
            bad_rows.append(s + ':' + (x.get('n') or '?'))
        for k in ('u', 'img'):
            v = x.get(k)
            if v and not re.match(r'^https?://', v):
                bad_rows.append(s + ':' + x.get('n', '?') + ' bad ' + k)
    if s not in ('DC', 'PR') and not any(e.get('role') == 'Governor' for e in f.get('executive', [])):
        no_gov.append(s)

check('Every place has sitting lawmakers', not empty, ', '.join(empty))
check('Both chambers present (except Nebraska and DC)', not bad_ch, ', '.join(bad_ch))
check('Every lawmaker has a name, party and district', not bad_rows, '; '.join(bad_rows[:10]))
check('Every state lists its governor', not no_gov, ', '.join(no_gov))
check('No state held back by the 10% drop guard', not idx.get('held'), ', '.join(idx.get('held') or []))
t = idx.get('totals', {})
check('At least 7,000 state lawmakers in total', t.get('legislators', 0) >= 7000, str(t.get('legislators')))

print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
