#!/usr/bin/env python3
"""Probe: OCPF search result shape and size. Prints keys, counts and summaries only; no contributor names."""
import json, urllib.request, urllib.parse, time, collections
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
API = 'https://api.ocpf.us'
def get(path, **q):
    u = API + path + ('?' + urllib.parse.urlencode(q) if q else '')
    time.sleep(2)
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=120)
    return json.loads(r.read().decode('utf-8', 'replace'))
L = get('/filers/listings/C', Category='C', ExcludeClosed='true')
st = [f for f in L if f['officeSought'].split(',')[0] in ('House', 'Senate', 'Statewide') or f['officeHeld'].split(',')[0] in ('House', 'Senate', 'Statewide')]
print('state-level candidate filers', len(st), 'incumbents', sum(f['isIncumbent'] for f in st))
print('offices held', collections.Counter(f['officeHeld'].split(',')[0] for f in st))
print('statewide sought', collections.Counter(f['officeSought'] for f in st if f['officeSought'].startswith('Statewide')))
gov = [f for f in st if f['officeHeld'] == 'Statewide, Governor'] or [f for f in st if f['isIncumbent']]
cpf = gov[0]['cpfId']
fi = get('/filer/%d' % cpf)
print('FILER keys', json.dumps({k: (type(v).__name__ if not isinstance(v, (bool, int)) else v) for k, v in fi.items()})[:1500] if isinstance(fi, dict) else type(fi))
for k, v in (fi.items() if isinstance(fi, dict) else []):
    if any(s in k.lower() for s in ('party', 'office', 'district', 'status')):
        print('  filer field', k, str(v)[:80])
q = dict(SearchTypeCategory='A', StartDate='01/01/2025', EndDate='12/11/2026', withSummary='true')
for ps in (50, 1000, 5000):
    try:
        r = get('/search/items', FilerCpfId=cpf, PageSize=ps, StartIndex=0, **q)
    except Exception as e:
        print('pagesize', ps, 'err', e); continue
    items = r.get('items') if isinstance(r, dict) else r
    print('PAGESIZE', ps, 'top keys', list(r.keys()) if isinstance(r, dict) else 'list', 'returned', len(items or []), 'summary', r.get('summary') if isinstance(r, dict) else None)
    if items:
        print('  item keys', list(items[0].keys()))
        print('  recordTypes', collections.Counter((i.get('recordTypeId'), i.get('recordTypeDescription')) for i in items).most_common(20))
try:
    r = get('/search/items', PageSize=1, StartIndex=0, **q)
    print('ALL FILERS summary', r.get('summary') if isinstance(r, dict) else None)
    r = get('/search/items', PageSize=1, StartIndex=0, RecordTypeId=202, **q)
    print('ALL committee contribs summary', r.get('summary') if isinstance(r, dict) else None)
except Exception as e:
    print('all err', e)
