"""Build data/sdoh.json: community health numbers for every ZIP (ZCTA), state and the U.S.

Source: U.S. Census Bureau, American Community Survey (ACS) 5-year estimates,
read from the Bureau's public table-based summary files (no API key needed):
https://www2.census.gov/programs-surveys/acs/summary_file/<year>/table-based-SF/
The newest year whose files are published is used.

Usage: python3 -I scripts/build_sdoh.py .
"""
import io, json, os, sys, time, urllib.request
from datetime import datetime, timezone

OUT = os.path.join(sys.argv[1] if len(sys.argv) > 1 else '.', 'data', 'sdoh.json')
BASE = 'https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF/data/5YRData/acsdt5y{y}-{t}.dat'
KEEP = ('860Z200US', '0400000US', '0100000US')  # ZCTA, state, nation

# Detailed tables used, and how each measure is computed from their cells.
TABLES = ['b17001', 'b27010', 'b22003', 'b19013', 'b25070', 'b25044', 'b28002']
FIELDS = ['poverty', 'uninsured', 'snap', 'income', 'rent35', 'novehicle', 'broadband']


def pct(num, den):
    return None if not den or num is None else round(100.0 * num / den, 1)


def measures(c):
    g = lambda k: c.get(k)
    def s(*ks):
        v = [g(k) for k in ks]
        return None if any(x is None for x in v) else sum(v)
    rent_den = None if g('B25070_E001') is None or g('B25070_E011') is None else g('B25070_E001') - g('B25070_E011')
    inc = g('B19013_E001')
    return [
        pct(g('B17001_E002'), g('B17001_E001')),                                   # below poverty
        pct(s('B27010_E017', 'B27010_E033', 'B27010_E050', 'B27010_E066'), g('B27010_E001')),  # no health insurance
        pct(g('B22003_E002'), g('B22003_E001')),                                   # households on SNAP
        round(inc) if inc else None,                                               # median household income
        pct(s('B25070_E008', 'B25070_E009', 'B25070_E010'), rent_den),             # rent 35%+ of income
        pct(s('B25044_E003', 'B25044_E010'), g('B25044_E001')),                    # no vehicle
        pct(g('B28002_E004'), g('B28002_E001')),                                   # broadband
    ]


def fetch_lines(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'where-you-stand (github.io) data refresh'})
            r = urllib.request.urlopen(req, timeout=300)
            return io.TextIOWrapper(r, encoding='utf-8', errors='replace')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise FileNotFoundError(url)
            last = e
        except Exception as e:
            last = e
        time.sleep(5 * (i + 1))
    raise RuntimeError(f'{url}: {last}')


def read_table(year, t, cells):
    fh = fetch_lines(BASE.format(y=year, t=t))
    first = fh.readline().lstrip('\ufeff').rstrip('\r\n')
    head = [h.strip().upper() for h in first.split('|')]
    if 'GEO_ID' not in head:
        raise SystemExit(f'{t}: unexpected header {first[:200]!r}')
    gi = head.index('GEO_ID')
    cols = [(i, h) for i, h in enumerate(head) if '_E' in h]
    n = 0
    for line in fh:
        if not line.upper().startswith(KEEP):
            continue
        r = line.rstrip('\r\n').split('|')
        d = cells.setdefault(r[gi], {})
        for i, h in cols:
            try:
                v = float(r[i])
                d[h] = v if v >= 0 else None  # negative = no estimate
            except (ValueError, IndexError):
                d[h] = None
        n += 1
    print(f'  {t}: {n} rows, {len(cols)} estimate columns')


def main():
    this_year = datetime.now(timezone.utc).year
    for year in range(this_year - 1, this_year - 4, -1):
        cells = {}
        try:
            for t in TABLES:
                read_table(year, t, cells)
        except FileNotFoundError as e:
            print(f'ACS {year}: not published yet ({e})')
            continue
        z, st, us = {}, {}, None
        for gid, c in cells.items():
            m = measures(c)
            if all(v is None for v in m):
                continue
            if gid.startswith('860Z200US'):
                z[gid[9:]] = m
            elif gid.startswith('0400000US'):
                st[gid[9:]] = m
            elif gid.startswith('0100000US'):
                us = m
        if len(z) < 30000 or not us:
            raise SystemExit(f'Too few ZIPs ({len(z)}); keeping the old file')
        out = {
            'year': year, 'span': f'{year - 4}–{year}',
            'checked': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            'source': 'https://www2.census.gov/programs-surveys/acs/summary_file/%d/table-based-SF/' % year,
            'tables': TABLES, 'fields': FIELDS, 'us': us, 'st': st, 'z': z,
        }
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, 'w') as fh:
            json.dump(out, fh, separators=(',', ':'), ensure_ascii=False)
        print(f'Wrote {OUT}: ACS {year}, {len(z)} ZIPs, {len(st)} states. U.S.: {dict(zip(FIELDS, us))}')
        return
    raise SystemExit('No ACS year published; keeping the old file')


if __name__ == '__main__':
    main()
