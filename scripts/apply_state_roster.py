"""Put the state roster fill on the site: lawmakers for ZIP-lookup districts the page had no names for.

Usage: python3 -I scripts/apply_state_roster.py FILL_JSON OFFICIALS_DIR SITE_ROOT
  FILL_JSON      data/officials/district_fill.json (Census district code -> lawmakers, from fill_districts.py)
  OFFICIALS_DIR  data/officials (Open States roster: party and official page)
  SITE_ROOT      checkout of the live site (index.html, scripts/people.json)
Adds to index.html: LEGN (district -> names) and LEGP (district -> party and official page), only for
districts LEGN lacks; never changes an existing entry. Adds the new names to scripts/people.json (tier 2)
so the headline search covers them. DC wards are skipped (the ZIP lookup leaves DC's council out on purpose).
Shows "Grade coming" on state lawmaker cards. Prints what it changed; exits 1 if a check fails.
"""
import json, os, re, sys

fill_p, off_dir, root = sys.argv[1:4]
fill = json.load(open(fill_p))['fill']
html_p = os.path.join(root, 'index.html')
s = open(html_p, encoding='utf-8').read()
ST = {'01': 'AL', '02': 'AK', '04': 'AZ', '05': 'AR', '06': 'CA', '08': 'CO', '09': 'CT', '10': 'DE', '11': 'DC', '12': 'FL',
      '13': 'GA', '15': 'HI', '16': 'ID', '17': 'IL', '18': 'IN', '19': 'IA', '20': 'KS', '21': 'KY', '22': 'LA', '23': 'ME',
      '24': 'MD', '25': 'MA', '26': 'MI', '27': 'MN', '28': 'MS', '29': 'MO', '30': 'MT', '31': 'NE', '32': 'NV', '33': 'NH',
      '34': 'NJ', '35': 'NM', '36': 'NY', '37': 'NC', '38': 'ND', '39': 'OH', '40': 'OK', '41': 'OR', '42': 'PA', '44': 'RI',
      '45': 'SC', '46': 'SD', '47': 'TN', '48': 'TX', '49': 'UT', '50': 'VT', '51': 'VA', '53': 'WA', '54': 'WV', '55': 'WI',
      '56': 'WY', '72': 'PR'}


def literal(name):
    """Return (start, end, object) of name=JSON.parse('...') in the page."""
    a = s.index(name + "=JSON.parse('") + len(name + "=JSON.parse('")
    out, i = [], a
    while s[i] != "'":
        if s[i] == '\\':
            out.append(s[i + 1]); i += 2
        else:
            out.append(s[i]); i += 1
    return a, i, json.loads(''.join(out))


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('\\', '\\\\').replace("'", "\\'")


a1, b1, LEGN = literal('LEGN')
a2, b2, LEGP = literal('LEGP')
n_legn0, n_legp0 = len(LEGN), len(LEGP)

roster = {}
for fn in os.listdir(off_dir):
    if re.fullmatch(r'[A-Z]{2}\.json', fn):
        for x in json.load(open(os.path.join(off_dir, fn)))['legislators']:
            roster[(fn[:2], x['n'])] = x

added, people_new = {}, []
for code, names in sorted(fill.items()):
    fips = code[1:3]
    if fips == '11' or code in LEGN:
        continue
    st = ST[fips]
    LEGN[code] = names
    added[code] = names
    ps = []
    for n in names.split(';'):
        x = roster.get((st, n))
        if x:
            ps.append({'n': n, 'p': x.get('p') or '', 'u': x.get('u') if (x.get('u') or '').startswith('https://') else ''})
        people_new.append([st + '|' + n, n, st, None, 2])
    if ps and code not in LEGP:
        LEGP[code] = ps[0] if len(ps) == 1 else ps

# rebuild the page: replace the later literal first so offsets stay valid
assert a1 > b2 or a2 > b1
for (a, b, obj) in sorted([(a1, b1, LEGN), (a2, b2, LEGP)], reverse=True):
    s = s[:a] + encode(obj) + s[b:]

old = "(ok?'Votes and funding: coming later':'Bills, votes and funding will be scored next')"
new = "(ok?'Grade coming · votes and funding later':'Grade coming')"
if old in s:
    s = s.replace(old, new, 1)

# checks: both literals parse back, nothing existing changed
_, _, L2 = literal('LEGN'); _, _, P2 = literal('LEGP')
ok = len(L2) == n_legn0 + len(added) and all(L2[k] == v for k, v in added.items())
ok = ok and len(P2) >= n_legp0
open(html_p, 'w', encoding='utf-8').write(s)

pp = os.path.join(root, 'scripts', 'people.json')
P = json.load(open(pp, encoding='utf-8'))
have = {r[0] for r in P['rows']}
STATE = {r[2]: r[3] for r in P['rows']}
n_people = 0
for r in people_new:
    if r[0] not in have:
        r[3] = STATE.get(r[2], r[2]); P['rows'].append(r); have.add(r[0]); n_people += 1
json.dump(P, open(pp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

by = {}
for c in added:
    by[ST[c[1:3]]] = by.get(ST[c[1:3]], 0) + 1
print('districts added', len(added), by)
print('lawmakers added to headline search', n_people)
print('LEGN', n_legn0, '->', len(L2), 'LEGP', n_legp0, '->', len(P2), 'names', sum(len(v.split(';')) for v in L2.values()))
print('checks', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
