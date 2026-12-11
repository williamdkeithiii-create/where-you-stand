"""Probe: Austin Council Voting Record dataset metadata and sample rows (read-only)."""
import json, time, urllib.request, urllib.parse
H = 'https://data.austintexas.gov'
def get(p):
    time.sleep(2)
    return json.loads(urllib.request.urlopen(H + p, timeout=120).read().decode('utf-8'))
m = get('/api/views/3c89-i35a.json')
print('NAME', m.get('name')); print('DESC', m.get('description')); print('LICENSE', m.get('license'), m.get('licenseId'))
print('ATTR', m.get('attribution'), m.get('attributionLink')); print('rowsUpdatedAt', m.get('rowsUpdatedAt'))
print('META', json.dumps(m.get('metadata', {}))[:1500])
for c in m.get('columns', []):
    print('COL', c.get('fieldName'), '|', c.get('name'), '|', c.get('dataTypeName'), '|', (c.get('description') or '')[:150])
rows = get('/resource/3c89-i35a.json?' + urllib.parse.urlencode({'$limit': 8, '$order': ':id DESC'}))
print(json.dumps(rows, indent=1)[:6000])
for col in ['vote', 'vote_cast', 'council_member', 'member']:
    try:
        r = get('/resource/3c89-i35a.json?' + urllib.parse.urlencode({'$select': col + ',count(*)', '$group': col, '$limit': 100}))
        print('GROUP', col, r)
    except Exception as e:
        print('GROUP', col, 'ERR', e)
