#!/usr/bin/env python3
"""Probe: OCPF API response shapes. Prints keys, record types and counts only; no contributor names."""
import json, urllib.request, urllib.parse, time, collections
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
API = 'https://api.ocpf.us'
def get(path, **q):
    u = API + path + ('?' + urllib.parse.urlencode(q) if q else '')
    time.sleep(2)
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=90)
    return json.loads(r.read().decode('utf-8', 'replace'))
def shape(x, d=0):
    if isinstance(x, dict): return {k: shape(v, d+1) if d < 1 else type(v).__name__ for k, v in x.items()}
    if isinstance(x, list): return ['list', len(x), shape(x[0], d+1) if x else None]
    return type(x).__name__
rt = get('/search/recordTypes/A')
print('RECORDTYPES A', json.dumps(rt)[:3000])
for cat in ['C', 'L', 'S', 'D', 'N']:
    try:
        L = get('/filers/listings/' + cat, Category=cat, OnlyIncumbents='true', ExcludeClosed='true')
    except Exception as e:
        print('listing', cat, 'err', e); continue
    items = L if isinstance(L, list) else (L.get('items') or L.get('data') or L.get('filers') or [])
    print('LISTING', cat, 'shape', json.dumps(shape(L))[:800], 'n', len(items))
    if items:
        it = items[0]
        print('  keys', list(it.keys()))
        for k in it:
            if any(s in k.lower() for s in ('office', 'district', 'party', 'type', 'category', 'incumb')):
                print('  field', k, collections.Counter(str(i.get(k)) for i in items).most_common(25))
