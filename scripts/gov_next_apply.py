"""Where You Stand: put the incoming governors (data/gov_next.json) into the page's GOV_NEXT list.

  python3 -I scripts/gov_next_apply.py [ROOT]

Each entry: st, name, party, at (official start of the term, UTC, ISO), tz (IANA), certified (true only once the state has
certified the result), plus sources. The page switches each state at `at`, and only when certified is true.
Also adds each incoming governor to scripts/people.json (tier 1) in the 10 days before their term, so their headlines are ready on day one.
"""
import json, os, re, sys
from datetime import datetime

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
STN = {'AL':'Alabama','AK':'Alaska','AZ':'Arizona','AR':'Arkansas','CA':'California','CO':'Colorado','CT':'Connecticut','DE':'Delaware','FL':'Florida','GA':'Georgia','HI':'Hawaii','ID':'Idaho','IL':'Illinois','IN':'Indiana','IA':'Iowa','KS':'Kansas','KY':'Kentucky','LA':'Louisiana','ME':'Maine','MD':'Maryland','MA':'Massachusetts','MI':'Michigan','MN':'Minnesota','MS':'Mississippi','MO':'Missouri','MT':'Montana','NE':'Nebraska','NV':'Nevada','NH':'New Hampshire','NJ':'New Jersey','NM':'New Mexico','NY':'New York','NC':'North Carolina','ND':'North Dakota','OH':'Ohio','OK':'Oklahoma','OR':'Oregon','PA':'Pennsylvania','RI':'Rhode Island','SC':'South Carolina','SD':'South Dakota','TN':'Tennessee','TX':'Texas','UT':'Utah','VT':'Vermont','VA':'Virginia','WA':'Washington','WV':'West Virginia','WI':'Wisconsin','WY':'Wyoming'}

src = json.load(open(os.path.join(ROOT, 'data', 'gov_next.json'), encoding='utf-8'))
rows, probs = [], []
for x in src['governors']:
    st = x.get('st')
    if st not in STN: probs.append('unknown state %r' % st); continue
    if not x.get('name'): probs.append(st + ': no name'); continue
    try:
        at = datetime.fromisoformat(x['at'].replace('Z', '+00:00'))
        assert at.utcoffset().total_seconds() == 0
    except Exception:
        probs.append(st + ': start time must be UTC ISO, got %r' % x.get('at')); continue
    if not (datetime.fromisoformat('2026-11-04T00:00+00:00') <= at <= datetime.fromisoformat('2027-02-01T00:00+00:00')):
        probs.append(st + ': start time outside Nov 2026 - Jan 2027'); continue
    rows.append({'st': st, 'name': x['name'], 'party': x.get('party', ''), 'at': at.strftime('%Y-%m-%dT%H:%M:%SZ'),
                 'tz': x.get('tz', 'UTC'), 'certified': x.get('switch_ready', x.get('certified')) is True})
if len({r['st'] for r in rows}) != len(rows): probs.append('a state is listed twice')
if probs:
    print('\n'.join(probs)); sys.exit(1)

lit = json.dumps(rows, ensure_ascii=True, separators=(',', ':')).replace('</', '<\\/')
pf = os.path.join(ROOT, 'index.html')
page = open(pf, encoding='utf-8').read()
new, n = re.subn(r'const GOV_NEXT = .*?;/\*GOV-NEXT-END\*/', lambda m: 'const GOV_NEXT = ' + lit + ';/*GOV-NEXT-END*/', page, count=1, flags=re.S)
assert n == 1, 'GOV_NEXT slot not found'
open(pf, 'w', encoding='utf-8').write(new)

pp = os.path.join(ROOT, 'scripts', 'people.json')
P = json.load(open(pp, encoding='utf-8'))
have = {r[0] for r in P['rows']}
added = 0
now = datetime.now().astimezone()
for r in rows:
    # add the incoming governor's headlines search only in the last 10 days before the term, so nothing changes earlier
    if (datetime.fromisoformat(r['at'].replace('Z', '+00:00')) - now).days > 10: continue
    k = r['st'] + '|' + r['name']
    if k not in have:
        P['rows'].append([k, r['name'], r['st'], STN[r['st']], 1]); added += 1
if added:
    json.dump(P, open(pp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(json.dumps({'governors': len(rows), 'certified': sum(r['certified'] for r in rows), 'people_added': added}))
