"""Fill the ZIP lookup gaps: name the lawmakers for every Census district code the
site's ZIP table points to but its LEGN list doesn't cover (MA, VT, NH, DC wards, vacancies).

Usage: python3 -I scripts/fill_districts.py GAZ_SLDL GAZ_SLDU REPO_ROOT
GAZ_* are Census Gazetteer state legislative district files (tab separated, GEOID and NAME).
Writes data/officials/district_fill.json: {"L25001": "Name;Name", ...} plus what stayed unmatched.
"""
import base64, csv, gzip, json, os, re, sys
from collections import defaultdict

gaz_l, gaz_u, root = sys.argv[1:4]
html = open(os.path.join(root, 'index.html'), encoding='utf-8').read()

def jsparse(name):
    i = html.index(name + "=JSON.parse('") + len(name + "=JSON.parse('")
    out = []
    while html[i] != "'":
        if html[i] == '\\':
            out.append(html[i + 1]); i += 2
        else:
            out.append(html[i]); i += 1
    return json.loads(''.join(out))

LEGN = jsparse('LEGN')
txt = gzip.decompress(base64.b64decode(re.search(r'const ZIPB64="([^"]+)"', html).group(1))).decode()
wanted = set()
for line in txt.split('\n'):
    k = line[:2]
    if k in ('SU', 'SL'):
        for e in line[3:].split(','):
            for c in e.split('=', 1)[-1].split('/'):
                if c and k[1] + c not in LEGN:
                    wanted.add(k[1] + c)

FIPS = {}
for fn in os.listdir(os.path.join(root, 'data', 'officials')):
    pass
FIPS = dict(AL='01', AK='02', AZ='04', AR='05', CA='06', CO='08', CT='09', DE='10', DC='11', FL='12', GA='13', HI='15',
            ID='16', IL='17', IN='18', IA='19', KS='20', KY='21', LA='22', ME='23', MD='24', MA='25', MI='26', MN='27',
            MS='28', MO='29', MT='30', NE='31', NV='32', NH='33', NJ='34', NM='35', NY='36', NC='37', ND='38', OH='39',
            OK='40', OR='41', PA='42', RI='44', SC='45', SD='46', TN='47', TX='48', UT='49', VT='50', VA='51', WA='53',
            WV='54', WI='55', WY='56', PR='72')
ST = {v: k for k, v in FIPS.items()}

def norm(s):
    s = s.lower()
    s = re.sub(r'state (house|senate|assembly|legislative) district', '', s)
    s = re.sub(r'\b(district|dist\.?|ward|senatorial|and)\b', ' ', s)
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    s = re.sub(r'\b0+(\d)', r'\1', s)
    return s.replace(' ', '')

gaz = {}
for path, pre in ((gaz_l, 'L'), (gaz_u, 'U')):
    with open(path, encoding='latin-1') as f:
        rd = csv.reader(f, delimiter='\t')
        head = [h.strip() for h in next(rd)]
        gi, ni = head.index('GEOID'), head.index('NAME')
        for r in rd:
            gaz[pre + r[gi].strip()] = r[ni].strip()

roster = {}
for st, fips in FIPS.items():
    p = os.path.join(root, 'data', 'officials', st + '.json')
    if os.path.exists(p):
        by = defaultdict(list)
        for x in json.load(open(p))['legislators']:
            ch = {'upper': 'U', 'lower': 'L', 'legislature': 'U'}.get(x['ch'], 'L')
            by[(ch, norm(x['d']))].append(x['n'])
        roster[fips] = by

fill, unmatched = {}, []
for code in sorted(wanted):
    pre, fips, dist = code[0], code[1:3], code[3:]
    by = roster.get(fips, {})
    names = None
    for key in (gaz.get(code), dist):
        if key and (pre, norm(key)) in by:
            names = by[(pre, norm(key))]; break
    if not names and fips == '11':
        names = by.get(('U', norm('ward ' + dist.lstrip('0'))))
    if names:
        fill[code] = ';'.join(names)
    else:
        unmatched.append({'code': code, 'census_name': gaz.get(code), 'state': ST.get(fips)})

out = {'note': 'Lawmakers for Census district codes the ZIP lookup uses but LEGN lacks. Test branch.',
       'filled': len(fill), 'unmatched_count': len(unmatched), 'fill': fill, 'unmatched': unmatched}
json.dump(out, open(os.path.join(root, 'data', 'officials', 'district_fill.json'), 'w'), indent=1)
by_state = defaultdict(lambda: [0, 0])
for c in fill: by_state[ST.get(c[1:3])][0] += 1
for u in unmatched: by_state[u['state']][1] += 1
print('filled', len(fill), 'unmatched', len(unmatched))
for k, v in sorted(by_state.items(), key=lambda x: str(x[0])):
    print(k, 'filled', v[0], 'unmatched', v[1])
for u in unmatched[:40]:
    print('UNMATCHED', u)
for st in ('25', '33', '50'):
    sample = [k for k in roster.get(st, {})][:6]
    print('roster keys', ST[st], sample)
