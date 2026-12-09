"""Build data/sdoh.json: community health numbers for every ZIP (ZCTA), state and the U.S.

Source: U.S. Census Bureau, American Community Survey (ACS) 5-year estimates.
Each measure is found by its official label in the Census API, so a renumbered
variable is never read by mistake. Newest ACS year that answers is used.

Usage: python3 -I scripts/build_sdoh.py .   (optional env CENSUS_KEY)
"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

OUT = os.path.join(sys.argv[1] if len(sys.argv) > 1 else '.', 'data', 'sdoh.json')
KEY = os.environ.get('CENSUS_KEY', '').strip()
API = 'https://api.census.gov/data'

# (field, dataset, group, label as the Census API words it, without colons, lowercase)
MEASURES = [
    ('poverty', 'subject', 'S1701', 'estimate!!percent below poverty level!!population for whom poverty status is determined'),
    ('uninsured', 'subject', 'S2701', 'estimate!!percent uninsured!!civilian noninstitutionalized population'),
    ('snap', 'subject', 'S2201', 'estimate!!percent households receiving food stamps/snap!!households'),
    ('income', 'subject', 'S1901', 'estimate!!households!!median income (dollars)'),
    ('rent35', 'profile', 'DP04', 'percent!!gross rent as a percentage of household income (grapi)!!occupied units paying rent (excluding units where grapi cannot be computed)!!35.0 percent or more'),
    ('novehicle', 'profile', 'DP04', 'percent!!vehicles available!!occupied housing units!!no vehicles available'),
    ('broadband', 'profile', 'DP02', 'percent!!computers and internet use!!total households!!with a broadband internet subscription'),
]


def get(url, tries=4):
    if KEY:
        url += ('&' if '?' in url else '?') + 'key=' + urllib.parse.quote(KEY)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'where-you-stand (github.io) data refresh'})
            with urllib.request.urlopen(req, timeout=120) as r:
                if 'invalid_key' in r.geturl():
                    print('The Census key is not working yet. Open the email from the Census Bureau and tap its activation link, then run this again.')
                    sys.exit(1)
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:  # network or not-yet-released year
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'{url.split("?")[0]}: {last}')


def norm(label):
    return label.replace(':', '').strip().lower()


def find_vars(year):
    """Map field -> (dataset, variable code) by matching official labels."""
    found, groups = {}, {}
    for field, ds, grp, label in MEASURES:
        if (ds, grp) not in groups:
            groups[(ds, grp)] = get(f'{API}/{year}/acs/acs5/{ds}/groups/{grp}.json')['variables']
        for code, meta in groups[(ds, grp)].items():
            if code.endswith(('E',)) and norm(meta.get('label', '')) == label:
                found[field] = (ds, code)
                break
    return found


def num(v):
    try:
        x = float(str(v).replace(',', '').rstrip('+-'))  # "250,000+" -> 250000
    except (TypeError, ValueError):
        return None
    if x < 0:  # Census uses large negative numbers for "no estimate"
        return None
    return round(x) if x >= 1000 else round(x, 1)


def pull(year, found, geo):
    """Return {geo_id: [values in MEASURES order]} for one geography."""
    rows = {}
    for ds in ('subject', 'profile'):
        codes = [(f, c) for f, (d, c) in found.items() if d == ds]
        if not codes:
            continue
        q = 'get=' + ','.join(c for _, c in codes) + '&for=' + urllib.parse.quote(geo, safe=':*')
        data = get(f'{API}/{year}/acs/acs5/{ds}?{q}')
        head = data[0]
        for r in data[1:]:
            gid = r[-1]
            d = rows.setdefault(gid, {})
            for f, c in codes:
                d[f] = num(r[head.index(c)])
    fields = [m[0] for m in MEASURES]
    return {g: [d.get(f) for f in fields] for g, d in rows.items()}


def main():
    if not KEY:
        print('No CENSUS_KEY secret set yet: the Census API now requires a free key (https://api.census.gov/data/key_signup.html). Keeping the old file.')
        return
    this_year = datetime.now(timezone.utc).year
    for year in range(this_year - 1, this_year - 5, -1):
        try:
            found = find_vars(year)
        except Exception as e:
            print(f'ACS {year}: not available ({e})')
            continue
        if len(found) < 4:
            print(f'ACS {year}: only {len(found)} measures matched, trying an earlier year')
            continue
        print(f'ACS 5-year {year}: matched', {f: c for f, (d, c) in found.items()})
        us = pull(year, found, 'us:1').get('1')
        st = pull(year, found, 'state:*')
        z = pull(year, found, 'zip code tabulation area:*')
        if len(z) < 30000 or not us:
            raise SystemExit(f'Too few ZIPs ({len(z)}); keeping the old file')
        out = {
            'year': year,
            'span': f'{year - 4}–{year}',
            'checked': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            'source': f'https://data.census.gov/ (ACS 5-year estimates, {year})',
            'fields': [m[0] for m in MEASURES],
            'vars': {f: c for f, (d, c) in found.items()},
            'us': us, 'st': st, 'z': z,
        }
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, 'w') as fh:
            json.dump(out, fh, separators=(',', ':'), ensure_ascii=False)
        print(f'Wrote {OUT}: {len(z)} ZIPs, {len(st)} states')
        return
    raise SystemExit('No ACS year answered; keeping the old file')


if __name__ == '__main__':
    main()
