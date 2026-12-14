"""Add a city batch (mayor, council, county name from official city pages) to CITIES and data/local/roster.json.
Usage: python3 -I scripts/local/add_batch.py <batch dir with part*.json and census.json> <repo> HOLD1,HOLD2,..."""
import json, glob, sys, math
B, repo = sys.argv[1], sys.argv[2]
hold = set(sys.argv[3].split(',')) if len(sys.argv) > 3 and sys.argv[3] else set()
# d3 geoAlbersUsa with scale 1300, translate [487.5, 305] (fits the existing CITIES x,y to 0.1 px)
def conic(p0, p1, rot, cen):
    p0, p1 = math.radians(p0), math.radians(p1); s0 = math.sin(p0); n = (s0 + math.sin(p1)) / 2; c = 1 + s0 * (2 * n - s0); r0 = math.sqrt(c) / n
    def f(l, p):
        r = math.sqrt(max(0, c - 2 * n * math.sin(p))) / n; return r * math.sin(l * n), r0 - r * math.cos(l * n)
    cx, cy = f(math.radians(cen[0]), math.radians(cen[1]))
    return lambda lon, lat: (lambda x, y: (x - cx, y - cy))(*f(math.radians(lon + rot), math.radians(lat)))
L48, AK, HI = conic(29.5, 45.5, 96, (-0.6, 38.7)), conic(55, 65, 154, (-2, 58.5)), conic(8, 18, 157, (-3, 19.9))
K, TX, TY = 1300, 487.5, 305
def xy(lon, lat, st):
    if st == 'AK': x, y = AK(lon, lat); return TX - .307 * K + .35 * K * x, TY + .201 * K - .35 * K * y
    if st == 'HI': x, y = HI(lon, lat); return TX - .205 * K + K * x, TY + .212 * K - K * y
    x, y = L48(lon, lat); return TX + K * x, TY - K * y
KEEP = ('n', 's', 'r', 'u')
def clean(m): return {k: m.get(k, '') for k in KEEP}
def is_mayor(m): return m.get('s', '').lower().startswith('mayor') and 'pro' not in (m.get('s', '') + m.get('r', '')).lower()
cities = {}
for f in sorted(glob.glob(B + '/part*.json')): cities.update(json.load(open(f))['cities'])
cen = json.load(open(B + '/census.json'))
h = open(repo + '/index.html').read(); i = h.index('CITIES=[') + 7
C, end = json.JSONDecoder().raw_decode(h[i:])
have = {c['city'] + '|' + c['st'] for c in C}
R = json.load(open(repo + '/data/local/roster.json'))
added = []
for k, v in sorted(cities.items()):
    if k in hold or k in have: continue
    f = cen.get(k, {})
    if not v.get('mayor') or not f.get('pop') or not v.get('council'): print('skip:', k); continue
    city, st = k.split('|')
    seats = [x for x in v['council'] if x.get('n') and not is_mayor(x)]
    council = [clean(x) for x in seats if 'vacan' not in x['n'].lower()]
    x, y = xy(f['lon'], f['lat'], st)
    C.append({'city': city, 'st': st, 'pop': f['pop'], 'lat': f['lat'], 'lon': f['lon'], 'county': v.get('county', ''), 'mayor': v['mayor'], 'mayorVerified': True,
              'council': len(seats), 'councilUrl': v.get('src', ''), 'x': round(x, 1), 'y': round(y, 1)})
    R[k] = {'checked': v.get('checked', ''), 'src': v.get('src', ''), 'council': council}
    added.append(k)
h = h[:i] + json.dumps(C, separators=(',', ':'), ensure_ascii=False) + h[i + end:]
open(repo + '/index.html', 'w').write(h)
json.dump(R, open(repo + '/data/local/roster.json', 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(added), 'cities added;', sum(len(R[k]['council']) for k in added), 'council members; CITIES now', len(C))
