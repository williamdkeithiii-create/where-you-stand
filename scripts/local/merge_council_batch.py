"""Merge a checked council batch (council fill thread format) into data/local/roster.json.
Usage: python3 -I scripts/local/merge_council_batch.py <batch.json> [repo]"""
import json, re, sys
batch = json.load(open(sys.argv[1])); repo = sys.argv[2] if len(sys.argv) > 2 else '.'
path = f'{repo}/data/local/roster.json'; r = json.load(open(path))
KEEP = ('n', 's', 'r', 'u')
def clean(m): return {k: m.get(k, '') for k in KEEP}
def seatkey(s):
    m = re.search(r'(\d+)', s or ''); return (0 if m else 1, int(m.group(1)) if m else 0, s or '')
log = []
for city, v in batch.items():
    if '|' not in city or city not in r: continue
    c = r[city]; council = c.setdefault('council', [])
    seats = {m['s'].split(' (')[0] for m in council}
    for m in v.get('add', []):
        names = {x['n'] for x in council}
        if m['n'] in names or (m['s'] in seats and 'large' not in m['s'].lower()): log.append(f'{city}: skip {m["s"]} (already filled)'); continue
        council.append(clean(m)); log.append(f'{city}: add {m["n"]} {m["s"]}')
    for f in v.get('fix', []):
        ch = f.get('change', '')
        if 'VACANT' in ch:
            before = len(council); council[:] = [m for m in council if m['s'] != f['s']]
            log.append(f'{city}: {f["s"]} vacant, removed {before-len(council)}'); continue
        for m in council:
            if m['n'] == f.get('n'):
                if f.get('u'): m['u'] = f['u']
                if 'District' in (f.get('s') or '') and m['s'] != f['s']: m['s'] = f['s']
                if 'Vice Mayor' in ch: m['r'] = 'Vice Mayor'
                log.append(f'{city}: fix {m["n"]}')
    council.sort(key=lambda m: seatkey(m['s']))
    if not c.get('src') and v.get('src'): c['src'] = v['src']
    cv = v.get('county')
    if isinstance(cv, dict) and cv.get('add') and not c.get('county'):
        c['county'] = {'name': cv['name'], 'board': [clean(m) for m in cv['add']], 'src': cv.get('src', '')}
        log.append(f'{city}: county {cv["name"]} board {len(cv["add"])}')
    c['checked'] = '2026-12-13'
json.dump(r, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
print('\n'.join(log))
