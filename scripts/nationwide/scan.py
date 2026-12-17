"""Nationwide scan (test branch helper, run log only).
1) Census Vintage 2024: every city/town (place) and county with its population.
2) Open States people data (leads only, every name is confirmed on an official page before use):
   statewide executive officers and city officials it lists.
Usage: python3 -I scan.py sub-est2024.csv gaz_place.txt openstates_people_dir"""
import csv, json, os, sys, glob
import yaml
est, gaz, osdir = sys.argv[1:4]
places, counties = [], []
with open(est, encoding='latin-1') as f:
    for r in csv.DictReader(f):
        p = int(r['POPESTIMATE2024'])
        if r['SUMLEV'] == '162': places.append([r['NAME'], r['STNAME'], p])
        elif r['SUMLEV'] == '050': counties.append([r['NAME'], r['STNAME'], p])
geo = {}
with open(gaz, encoding='latin-1') as f:
    rows = csv.reader(f, delimiter='\t'); h = [x.strip() for x in next(rows)]
    for r in rows:
        d = dict(zip(h, [x.strip() for x in r])); geo[(d['NAME'], d['USPS'])] = (round(float(d['INTPTLAT']), 3), round(float(d['INTPTLONG']), 3))
def tiers(rows):
    return {t: sum(1 for x in rows if x[2] >= t) for t in (1000000, 250000, 100000, 50000, 25000, 10000, 0)}
print('SCAN_PLACES_TIERS', json.dumps(tiers(places)))
print('SCAN_COUNTIES_TIERS', json.dumps(tiers(counties)))
print('SCAN_PLACES_50K', json.dumps(sorted([x for x in places if x[2] >= 50000], key=lambda x: -x[2]), ensure_ascii=False))
print('SCAN_COUNTIES_250K', json.dumps(sorted([x for x in counties if x[2] >= 250000], key=lambda x: -x[2]), ensure_ascii=False))
def slim(fn):
    d = yaml.safe_load(open(fn, encoding='utf-8'))
    roles = [{k: r.get(k) for k in ('type', 'jurisdiction', 'district', 'start_date', 'end_date') if r.get(k)} for r in d.get('roles', [])]
    links = [l.get('url') for l in (d.get('links') or [])][:3]
    srcs = [l.get('url') for l in (d.get('sources') or [])][:3]
    party = [p.get('name') for p in (d.get('party') or []) if not p.get('end_date')]
    return {'f': os.path.relpath(fn, osdir), 'name': d.get('name'), 'party': party, 'roles': roles, 'links': links, 'sources': srcs}
ex = [slim(f) for f in sorted(glob.glob(os.path.join(osdir, 'data', '*', 'executive', '*.yml')))]
mu = [slim(f) for f in sorted(glob.glob(os.path.join(osdir, 'data', '*', 'municipalities', '*.yml')))]
print('SCAN_OS_EXEC_COUNT', len(ex)); print('SCAN_OS_MUNI_COUNT', len(mu))
print('SCAN_OS_EXEC', json.dumps(ex, ensure_ascii=False, default=str))
print('SCAN_OS_MUNI', json.dumps(mu, ensure_ascii=False, default=str))
