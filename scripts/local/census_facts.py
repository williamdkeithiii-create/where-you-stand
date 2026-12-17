"""Population (Census Vintage 2024 city estimates) and location (2024 Gazetteer) for a list of "City|ST" keys.
Usage: python3 -I scripts/local/census_facts.py sub-est2024.csv 2024_Gaz_place_national.txt cities.json > out.json"""
import csv, json, sys
ST = {'AL':'Alabama','AK':'Alaska','AZ':'Arizona','AR':'Arkansas','CA':'California','CO':'Colorado','CT':'Connecticut','DE':'Delaware','DC':'District of Columbia','FL':'Florida','GA':'Georgia','HI':'Hawaii','ID':'Idaho','IL':'Illinois','IN':'Indiana','IA':'Iowa','KS':'Kansas','KY':'Kentucky','LA':'Louisiana','ME':'Maine','MD':'Maryland','MA':'Massachusetts','MI':'Michigan','MN':'Minnesota','MS':'Mississippi','MO':'Missouri','MT':'Montana','NE':'Nebraska','NV':'Nevada','NH':'New Hampshire','NJ':'New Jersey','NM':'New Mexico','NY':'New York','NC':'North Carolina','ND':'North Dakota','OH':'Ohio','OK':'Oklahoma','OR':'Oregon','PA':'Pennsylvania','RI':'Rhode Island','SC':'South Carolina','SD':'South Dakota','TN':'Tennessee','TX':'Texas','UT':'Utah','VT':'Vermont','VA':'Virginia','WA':'Washington','WV':'West Virginia','WI':'Wisconsin','WY':'Wyoming'}
ALIAS = {'Honolulu|HI': 'Urban Honolulu', 'Lexington|KY': 'Lexington-Fayette', 'Anchorage|AK': 'Anchorage', 'Saint Paul|MN': 'St. Paul', 'Boise|ID': 'Boise City', 'Athens-Clarke County|GA': 'Athens-Clarke County unified government (balance)', 'Augusta-Richmond County|GA': 'Augusta-Richmond County consolidated government (balance)', 'Macon-Bibb County|GA': 'Macon-Bibb County'}
SUF = (' city', ' town', ' village', ' municipality', ' urban county', ' CDP', ' city and borough', ' metropolitan government (balance)')
def base(n):
    for s in SUF:
        if n.endswith(s): return n[:-len(s)]
    return n
pop = {}
with open(sys.argv[1], encoding='latin-1') as f:
    for r in csv.DictReader(f):
        if r['SUMLEV'] in ('162', '170', '172'):
            pop.setdefault((base(r['NAME']), r['STNAME']), (int(r['POPESTIMATE2024']), r['NAME']))
geo = {}
with open(sys.argv[2], encoding='latin-1') as f:
    rows = csv.reader(f, delimiter='\t'); h = [x.strip() for x in next(rows)]
    for r in rows:
        d = dict(zip(h, [x.strip() for x in r]))
        geo.setdefault((base(d['NAME']), d['USPS']), (float(d['INTPTLAT']), float(d['INTPTLONG']), d['NAME']))
out = {}
for k in json.load(open(sys.argv[3])):
    c, s = k.split('|'); n = ALIAS.get(k, c)
    p = pop.get((n, ST[s])); g = geo.get((n, s))
    out[k] = {'pop': p and p[0], 'pop_name': p and p[1], 'lat': g and round(g[0], 3), 'lon': g and round(g[1], 3), 'geo_name': g and g[2]}
print(json.dumps(out, indent=1))
