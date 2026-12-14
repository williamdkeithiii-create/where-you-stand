"""Add checked cities (council thread batches + mayors + Census facts) to CITIES in index.html and to data/local/roster.json.
Usage: python3 -I scripts/local/add_cities.py <wys-parallel dir> <repo> HOLD1,HOLD2,...  (HOLD = "City|ST" keys left out)"""
import json, glob, sys, math
P, repo, hold = sys.argv[1], sys.argv[2], set(sys.argv[3].split(',')) if len(sys.argv) > 3 else set()
sys.path.insert(0, repo + '/scripts/local')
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
for f in sorted(glob.glob(P + '/councils/batch2/*.json')) + [P + '/councils/batch3/groupA.json', P + '/councils/batch3/groupB.json']:
    cities.update(json.load(open(f))['cities'])
gA = json.load(open(P + '/councils/batch3/groupA.json')).get('counties_for_existing', {})
gC = json.load(open(P + '/councils/batch3/groupC.json'))['seats']
gD = json.load(open(P + '/councils/batch3/groupD.json'))['counties']
may = json.load(open(P + '/cities/new50_mayors.json'))
cen = json.load(open(P + '/cities/new50_census.json'))
for s in gC:  # confirmed seat fills; a mayor fill names the mayor
    if s.get('status') != 'confirmed' or not s.get('n') or str(s.get('took_office', '')).startswith('Not confirmed'): continue
    if s['body'] == 'council' and s['s'] == 'Mayor':
        if s['city'] in may and not may[s['city']]['mayor']: may[s['city']]['mayor'] = s['n']
        continue
    if s['body'] == 'council' and s['city'] in cities:
        c = cities[s['city']]; c['council'] = [m for m in c['council'] if m.get('s', '').lower() != s['s'].lower()] + [s]
        c['held'] = [h for h in c.get('held', []) if h.get('s', '').lower() != s['s'].lower()]
    if s['body'] == 'county':
        for c in cities.values():
            if c.get('county') and c['county'].get('name', '').startswith(s['city'].split('|')[0].replace(' County', '')):
                c['county']['board'] = [m for m in c['county']['board'] if m.get('s') != s['s']] + [s]
h = open(repo + '/index.html').read(); i = h.index('CITIES=[') + 7
C, end = json.JSONDecoder().raw_decode(h[i:]); old = h[i:i + end]
have = {c['city'] + '|' + c['st'] for c in C}
R = json.load(open(repo + '/data/local/roster.json'))
added = []
for k, v in sorted(cities.items()):
    if k in hold or k in have: continue
    m = may.get(k, {}); f = cen.get(k, {})
    if not m.get('mayor') or not f.get('pop'): print('skip (no mayor or Census row):', k); continue
    city, st = k.split('|')
    council = [clean(x) for x in v['council'] if x.get('n') and not is_mayor(x)]
    seats = len(council) + len([x for x in v.get('held', []) if not is_mayor(x)])
    x, y = xy(f['lon'], f['lat'], st)
    C.append({'city': city, 'st': st, 'pop': f['pop'], 'lat': f['lat'], 'lon': f['lon'], 'county': m.get('county', ''), 'mayor': m['mayor'], 'mayorVerified': True,
              'council': seats, 'councilUrl': v.get('src', ''), 'x': round(x, 1), 'y': round(y, 1)})
    e = {'checked': v.get('checked', '2026-12-13'), 'src': v.get('src', ''), 'council': council}
    cty = v.get('county') or gA.get(k) or gD.get(k)
    if isinstance(cty, dict) and cty.get('board'):
        e['county'] = {'name': cty['name'], 'board': [clean(b) for b in cty['board'] if b.get('n')], 'src': cty.get('src', '')}
    R[k] = e; added.append(k)
h = h[:i] + json.dumps(C, separators=(',', ':'), ensure_ascii=False) + h[i + end:]
open(repo + '/index.html', 'w').write(h)
json.dump(R, open(repo + '/data/local/roster.json', 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(added), 'cities added;', sum(len(R[k]['council']) for k in added), 'council seats;', sum(len(R[k].get('county', {}).get('board', [])) for k in added), 'county board members')
