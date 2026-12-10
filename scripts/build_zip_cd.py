"""Where You Stand: build the ZIP-to-congressional-district table for a new Congress's district lines.

  python3 -I scripts/build_zip_cd.py [ROOT] [--cong 120] [--states AL,CA,...] [--cache DIR] [--src DIR] [--check CO,WA]

The page's ZIP lookup (ZIPB64 in index.html) maps every 2020 Census ZIP Code Tabulation Area (ZCTA) to its 119th Congress
district(s). Nine states use new district lines for the 120th Congress (Jan 3, 2027): AL, CA, FL, LA, NC, OH, TN, TX, UT
(Census Bureau, 120th Congressional District Block Equivalency Files, revised Oct 14, 2026; Missouri's 2025 map was blocked and
its 2022 lines stay). For those states this script rebuilds the ZIP rows from official Census block-level files and keeps
every other state's rows exactly as they are. The result goes to data/districts/cd<N>_zip.b64, which scripts/build_roster.py
swaps into the page when it switches to that Congress (Jan 3), so ZIP lookup and the roster change together.

Method (the same as the Census ZCTA-to-district relationship files): a 2020 ZCTA and a district overlap where they share a 2020
census block. Districts are listed largest shared land area first; any shared land counts (water-only overlaps count only
when a ZCTA has no land overlap at all).

Official sources (downloaded unless --src DIR holds the same file names):
  block -> 120th district   https://www2.census.gov/programs-surveys/decennial/rdo/mapping-files/2027/120-congressional-district-befs/cd120.zip
  block -> ZCTA             TIGER/Line topological faces, one file per county (field ZCTA5CE20)
                            https://www2.census.gov/geo/tiger/TIGER2023/FACES/tl_2023_<state><county>_faces.zip
  block land/water area     TIGER/Line 2020 tabulation blocks, one file per state (ALAND20, AWATER20)
                            https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_<state>_tabblock20.zip
--check CO,WA rebuilds unchanged states the same way and compares them with the page's current rows (a test of the method).
Standard library only. Writes nothing unless every changed state's district count matches the apportionment.
"""
import base64, collections, gzip, hashlib, io, json, os, re, struct, sys, tempfile, time, urllib.request, zipfile

ARGV = sys.argv[1:]


def opt(name, default=None):
    if name in ARGV:
        i = ARGV.index(name)
        if i + 1 < len(ARGV): return ARGV[i + 1]
    return default


_vals = {opt(k) for k in ('--cong', '--states', '--cache', '--src', '--check', '--faces-year', '--out')}
ROOT = next((a for a in ARGV if not a.startswith('--') and a not in _vals), '.')
CONG = int(opt('--cong', '120'))
STATES = opt('--states', 'AL,CA,FL,LA,NC,OH,TN,TX,UT').split(',')
CHECK = [s for s in (opt('--check', '') or '').split(',') if s]
FACES_YEAR = opt('--faces-year', '2023')
CACHE = opt('--cache', os.path.join(tempfile.gettempdir(), 'wys-census-cache'))   # outside the repo, so downloads are never committed
SRC = opt('--src')
PACE = float(opt('--pace', '1.5'))   # seconds between Census downloads
OUT = opt('--out', os.path.join(ROOT, 'data', 'districts'))
BEF_URL = 'https://www2.census.gov/programs-surveys/decennial/rdo/mapping-files/2027/120-congressional-district-befs/cd120.zip'
FACES_URL = 'https://www2.census.gov/geo/tiger/TIGER{y}/FACES/tl_{y}_{c}_faces.zip'
BLOCK_URL = 'https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_{s}_tabblock20.zip'
UA = {'User-Agent': 'WhereYouStand/1.0 (nonpartisan voter guide)'}
FIPS = {'AL': '01', 'AK': '02', 'AZ': '04', 'AR': '05', 'CA': '06', 'CO': '08', 'CT': '09', 'DE': '10', 'DC': '11', 'FL': '12', 'GA': '13', 'HI': '15',
        'ID': '16', 'IL': '17', 'IN': '18', 'IA': '19', 'KS': '20', 'KY': '21', 'LA': '22', 'ME': '23', 'MD': '24', 'MA': '25', 'MI': '26', 'MN': '27',
        'MS': '28', 'MO': '29', 'MT': '30', 'NE': '31', 'NV': '32', 'NH': '33', 'NJ': '34', 'NM': '35', 'NY': '36', 'NC': '37', 'ND': '38', 'OH': '39',
        'OK': '40', 'OR': '41', 'PA': '42', 'RI': '44', 'SC': '45', 'SD': '46', 'TN': '47', 'TX': '48', 'UT': '49', 'VT': '50', 'VA': '51', 'WA': '53',
        'WV': '54', 'WI': '55', 'WY': '56', 'PR': '72'}
SEATS = {'AL': 7, 'CA': 52, 'FL': 28, 'LA': 6, 'NC': 14, 'OH': 15, 'TN': 9, 'TX': 38, 'UT': 4, 'CO': 8, 'WA': 10, 'MO': 8, 'VA': 11, 'GA': 14,
         'NY': 26, 'IL': 17, 'PA': 17, 'MI': 13, 'AZ': 9, 'NJ': 12, 'IN': 9, 'MA': 9, 'MD': 8, 'MN': 8, 'WI': 8, 'SC': 7, 'KY': 6, 'OR': 6, 'OK': 5,
         'CT': 5, 'AR': 4, 'IA': 4, 'KS': 4, 'MS': 4, 'NV': 4, 'NE': 3, 'NM': 3}
SOURCES = []


# ------------------------------------------------------------------ downloads
def good(name, b):
    """A .zip must open and pass its own checksum test; anything else just needs bytes."""
    if not b: return False
    if not name.lower().endswith('.zip'): return True
    try:
        with zipfile.ZipFile(io.BytesIO(b)) as z: return z.testzip() is None
    except Exception:
        return False


def fetch(url, tries=8):
    """Bytes of url, from --src DIR (same file name), the cache, or the network."""
    name = url.rsplit('/', 1)[-1]
    if SRC and os.path.exists(os.path.join(SRC, name)):
        b = open(os.path.join(SRC, name), 'rb').read()
    else:
        cp = os.path.join(CACHE, name)
        b = open(cp, 'rb').read() if os.path.exists(cp) else None
        if b is not None and not good(name, b):
            print('  cached %s is damaged; downloading again' % name, flush=True)
            os.remove(cp); b = None
        if b is None:
            last = None
            for i in range(tries):
                try:
                    b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()
                    if not good(name, b):
                        head = re.sub(r'[^ -~]+', ' ', b[:300].decode('latin-1'))[:120] if len(b) < 4096 else ''
                        raise ValueError('not a complete file (%d bytes)%s' % (len(b), ': ' + head if head else ''))
                    break
                except Exception as e:
                    last = e
                    # The Census site rate-limits (HTTP 429): wait as asked, or back off 20s, 40s, 80s ... up to 10 minutes.
                    wait = min(600, 20 * 2 ** i)
                    ra = getattr(e, 'headers', None) and e.headers.get('Retry-After')
                    if ra and str(ra).isdigit():
                        wait = min(900, max(int(ra), 5))
                    print('  retry %d for %s in %ds (%s)' % (i + 1, name, wait, e), flush=True)
                    time.sleep(wait)
            else:
                raise SystemExit('could not download %s (%s)' % (url, last))
            os.makedirs(CACHE, exist_ok=True)
            open(cp, 'wb').write(b)
            time.sleep(PACE)  # be gentle with the Census site between downloads
    SOURCES.append({'url': url, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()})
    return b


def dbf_rows(data, want):
    """Rows of a dBase III table (bytes), only the fields in `want`, as dicts of stripped strings."""
    n, hlen, rlen = struct.unpack('<IHH', data[4:12])
    fields, off, pos = [], 1, 32
    while data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b'\0')[0].decode('ascii')
        ln = data[pos + 16]
        fields.append((name, off, ln)); off += ln; pos += 32
    have = {f[0] for f in fields}
    miss = [w for w in want if w not in have]
    if miss:
        raise SystemExit('table is missing fields %s (has %s)' % (miss, sorted(have)))
    sel = [f for f in fields if f[0] in want]
    for k in range(n):
        r = hlen + k * rlen
        if data[r] == 0x2A: continue   # deleted
        yield {name: data[r + o:r + o + ln].decode('latin-1').strip() for name, o, ln in sel}


def dbf_in_zip(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    name = next(n for n in z.namelist() if n.lower().endswith('.dbf'))
    return z.read(name)


# ------------------------------------------------------------------ inputs
def read_bef(states):
    """block GEOID -> district code ('4807'), for the requested states, from the national BEF zip."""
    z = zipfile.ZipFile(io.BytesIO(fetch(BEF_URL)))
    want = {FIPS[s] for s in states}
    out = {}
    for name in z.namelist():
        if not re.search(r'\.(txt|csv)$', name, re.I): continue
        col = None   # the district column, from the header line when the file has one
        for line in io.TextIOWrapper(z.open(name), encoding='utf-8-sig', errors='replace'):
            parts = [p.strip().strip('"') for p in re.split(r'[,|\t]', line.strip())]
            blk = next((p for p in parts if re.fullmatch(r'\d{15}', p)), None)
            if not blk:
                if col is None:   # header: e.g. GEOID,CDFP or BLOCKID,STATEFP,CD120; never the state column
                    col = next((i for i, h in enumerate(parts) if re.search(r'CD|DIST', h, re.I)
                                and not re.search(r'GEOID|BLOCK|STATE', h, re.I)), None)
                continue
            if blk[:2] not in want: continue
            if col is not None and col < len(parts) and re.fullmatch(r'\d{1,2}|ZZ', parts[col]):
                cd = parts[col].zfill(2)
            else:          # no header: the last two-digit field (a state FIPS column would come before it)
                cd = next((p for p in reversed(parts) if re.fullmatch(r'\d{2}|ZZ', p)), None)
            if cd is None or cd == 'ZZ': continue
            out[blk] = blk[:2] + ('00' if cd == '98' and blk[:2] not in ('11', '72') else cd)
        if out and any(k[:2] in want for k in out) and len({k[:2] for k in out}) == len(want): break   # national file read
    return out


def read_blocks(state):
    """block GEOID -> (land m2, water m2)."""
    d = dbf_in_zip(fetch(BLOCK_URL.format(s=FIPS[state])))
    return {r['GEOID20']: (int(r['ALAND20'] or 0), int(r['AWATER20'] or 0)) for r in dbf_rows(d, ['GEOID20', 'ALAND20', 'AWATER20'])}


def read_faces(county5):
    """block GEOID -> ZCTA, from one county's topological faces."""
    # A county's file for the chosen year can be broken on the Census site (Rapides Parish, 22079, came back as a
    # 607-byte page for 30 minutes in Dec 2026). The 2020-2024 faces files all carry the same 2020 blocks and ZCTA5CE20,
    # so fall back to a neighbouring year for that county.
    years = [FACES_YEAR] + [y for y in ('2024', '2022', '2020') if y != FACES_YEAR]
    for k, y in enumerate(years):
        try:
            d = dbf_in_zip(fetch(FACES_URL.format(y=y, c=county5), tries=8 if k == len(years) - 1 else 3))
            break
        except SystemExit as e:
            if k == len(years) - 1: raise
            print('  %s; trying the %s file for county %s' % (e, years[k + 1], county5), flush=True)
    out = {}
    for r in dbf_rows(d, ['STATEFP20', 'COUNTYFP20', 'TRACTCE20', 'BLOCKCE20', 'ZCTA5CE20']):
        if r['ZCTA5CE20'] and r['BLOCKCE20']:
            out[r['STATEFP20'] + r['COUNTYFP20'] + r['TRACTCE20'] + r['BLOCKCE20']] = r['ZCTA5CE20']
    return out


def zcta_districts(states, bef):
    """ZCTA -> list of districts, largest shared land first (for the given states only)."""
    land, water = collections.defaultdict(float), collections.defaultdict(float)
    stats = {}
    for st in states:
        area = read_blocks(st)
        counties = sorted({b[:5] for b in bef if b[:2] == FIPS[st]})
        z_of = {}
        for c in counties:
            z_of.update(read_faces(c))
        nb = sum(1 for b in bef if b[:2] == FIPS[st])
        noz = 0
        for b, cd in bef.items():
            if b[:2] != FIPS[st]: continue
            z = z_of.get(b)
            if not z: noz += 1; continue
            a = area.get(b, (0, 0))
            land[(z, cd)] += a[0]; water[(z, cd)] += a[1]
        stats[st] = {'blocks': nb, 'blocks_without_zcta': noz, 'counties': len(counties),
                     'districts': len({cd for b, cd in bef.items() if b[:2] == FIPS[st]})}
    by = collections.defaultdict(list)
    for (z, cd) in set(land) | set(water):
        by[z].append(cd)
    res = {}
    for z, cds in by.items():
        withland = [cd for cd in cds if land[(z, cd)] > 0]
        use = withland or cds
        key = (lambda cd: (-land[(z, cd)], cd)) if withland else (lambda cd: (-water[(z, cd)], cd))
        res[z] = sorted(use, key=key)
    return res, stats


# ------------------------------------------------------------------ the page's ZIP table
def decode_table(b64):
    t = gzip.decompress(base64.b64decode(b64)).decode()
    lines = {}
    for line in t.split('\n'):
        k, rest = line[:2], line[3:]
        pts, z = [], 0
        for e in rest.split(','):
            i = e.index('='); z += int(e[:i]); pts.append((z, e[i + 1:]))
        lines[k] = (line[2], pts)
    return t, lines


def encode_line(k, sep, pts):
    out, prev, last = [], 0, None
    for z, v in sorted(pts):
        if v == last: continue
        out.append('%d=%s' % (z - prev, v)); prev, last = z, v
    return k + sep + ','.join(out)


def lookup(pts, n):
    lo, hi, f = 0, len(pts) - 1, -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if pts[mid][0] <= n: f = mid; lo = mid + 1
        else: hi = mid - 1
    return pts[f][1] if f >= 0 else None


def merge(pts, new, states):
    """Replace the districts of `states` in the CD run table. pts: [(zip number, 'g1/g2')]; new: ZCTA -> [g...]"""
    sf = {FIPS[s] for s in states}
    touched = lambda v: any(g[:2] in sf for g in v.split('/'))
    keep = [(z, v) for z, v in pts if not touched(v)]
    dropped = {z: v for z, v in pts if touched(v)}
    add = {}
    for zc, cds in new.items():
        n = int(zc)
        old = lookup(pts, n) or ''
        others = [g for g in old.split('/') if g and g[:2] not in sf] if old else []
        # a ZCTA that crosses into an unchanged state keeps that state's districts; order: the old first state stays first
        val = cds + others if not others or (old.split('/')[0][:2] in sf) else others + cds
        add[n] = '/'.join(dict.fromkeys(val))
    stale = {z: v for z, v in dropped.items() if z not in add}
    pts2 = sorted(keep + list(add.items()) + list(stale.items()))
    return pts2, stale


def main():
    page = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    m = re.search(r'const ZIPB64="([^"]*)"', page)
    note = re.search(r'nationwide ZIP lookup \(Census 2020 ZCTA crosswalks, (\d+)th Congress', page)
    if note and int(note.group(1)) != CONG - 1 and '--base-ok' not in ARGV:
        raise SystemExit('the page ZIP table says it is for the %sth Congress; expected %d (pass --base-ok to use it anyway)' % (note.group(1), CONG - 1))
    text, lines = decode_table(m.group(1))
    sep, pts = lines['CD']
    report = {'congress': CONG, 'states': STATES, 'method': 'shared 2020 census blocks; districts ordered by shared land area', 'states_detail': {}}

    if CHECK:   # test the method on states whose lines did not change
        bef = read_bef(CHECK)
        new, stats = zcta_districts(CHECK, bef)
        res = {}
        for st in CHECK:
            sf = FIPS[st]
            zs = [z for z in new if any(g[:2] == sf for g in new[z])]
            same_set = sum(1 for z in zs if set(new[z]) == set((lookup(pts, int(z)) or '').split('/')))
            same_first = sum(1 for z in zs if new[z][0] == (lookup(pts, int(z)) or '').split('/')[0])
            res[st] = {'zctas': len(zs), 'same_district_set': same_set, 'same_first_district': same_first, **stats[st]}
        report['method_check'] = res
        print(json.dumps({'method_check': res}, indent=1))
        off = ['%s: %d districts in the block file, expected %d' % (st, res[st]['districts'], SEATS[st])
               for st in CHECK if SEATS.get(st) and res[st]['districts'] != SEATS[st]]
        if off:   # the block file was misread; stop before downloading the other states
            raise SystemExit('stopped, nothing written: ' + '; '.join(off))

    bef = read_bef(STATES)
    new, stats = zcta_districts(STATES, bef)
    probs = []
    for st in STATES:
        n = stats[st]['districts']; want = SEATS.get(st)
        if want and n != want: probs.append('%s: %d districts in the block file, expected %d' % (st, n, want))
        if stats[st]['blocks'] < 1000: probs.append('%s: only %d blocks' % (st, stats[st]['blocks']))
    if probs:
        raise SystemExit('stopped, nothing written: ' + '; '.join(probs))
    pts2, stale = merge(pts, new, STATES)
    for st in STATES:
        sf = FIPS[st]
        zs = [z for z in new if any(g[:2] == sf for g in new[z])]
        changed = sum(1 for z in zs if set(g for g in new[z] if g[:2] == sf) != set(g for g in (lookup(pts, int(z)) or '').split('/') if g[:2] == sf))
        report['states_detail'][st] = {**stats[st], 'zctas': len(zs), 'zctas_with_new_districts': changed,
                                       'zctas_in_2_or_more_districts': sum(1 for z in zs if len(new[z]) > 1)}
    if stale:
        report['kept_old_rows'] = sorted('%05d=%s' % kv for kv in stale.items())
    out_lines = [encode_line('CD', sep, pts2) if k == 'CD' else encode_line(k, lines[k][0], lines[k][1]) for k in lines]
    out_text = '\n'.join(out_lines)
    # untouched lines must come back byte for byte
    for k, line in zip(lines, out_lines):
        if k != 'CD' and line != text.split('\n')[list(lines).index(k)]:
            raise SystemExit('internal check failed: %s line changed' % k)
    b64 = base64.b64encode(gzip.compress(out_text.encode(), 9, mtime=0)).decode()
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, 'cd%d_zip.b64' % CONG), 'w').write(b64)
    report['sources'] = SOURCES[:3] + ([{'note': '%d more source files' % (len(SOURCES) - 3)}] if len(SOURCES) > 3 else [])
    report['runs_before'] = len(pts); report['runs_after'] = len(encode_line('CD', sep, pts2).split(','))
    json.dump(report, open(os.path.join(OUT, 'cd%d_zip.json' % CONG), 'w'), indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != 'sources'}, indent=1))


if __name__ == '__main__':
    main()
