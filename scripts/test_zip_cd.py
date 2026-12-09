"""Test of scripts/build_zip_cd.py with small made-up Census files (no network).

  python3 -I scripts/test_zip_cd.py [ROOT]

Makes stand-in copies of the three Census inputs in their real formats (block equivalency file zip, TIGER/Line tabulation
block .dbf, TIGER/Line faces .dbf per county) for Utah with new made-up lines, runs the builder, and checks that:
  * every Utah ZIP area now gets the made-up district(s), largest shared land first, with water-only overlaps left out
  * a ZIP area crossing into another state keeps the other state's district
  * every ZIP number outside Utah answers exactly as before (all 100,000 checked)
  * the state legislative lines of the table are unchanged byte for byte
  * build_roster.py --dry-run swaps the staged table in on the switch and the page passes its checks
Exit code 1 if any check fails.
"""
import base64, gzip, io, json, os, re, shutil, struct, subprocess, sys, tempfile, zipfile

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
FAILS = []


def ok(c, what):
    print(('  ok   ' if c else '  FAIL ') + what)
    if not c: FAILS.append(what)


def dbf(fields, rows):
    """A dBase III table: fields [(name, width)], rows of strings."""
    hlen = 32 + 32 * len(fields) + 1
    rlen = 1 + sum(w for _, w in fields)
    out = io.BytesIO()
    out.write(struct.pack('<BBBBIHH20x', 3, 126, 1, 1, len(rows), hlen, rlen))
    for name, w in fields:
        out.write(struct.pack('<11sc4xBB14x', name.encode(), b'C', w, 0))
    out.write(b'\x0d')
    for r in rows:
        out.write(b' ' + b''.join(str(v).ljust(w)[:w].encode() for v, (_, w) in zip(r, fields)))
    out.write(b'\x1a')
    return out.getvalue()


def zipped(name, data):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z: z.writestr(name, data)
    return b.getvalue()


def main():
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import importlib.util
    s = importlib.util.spec_from_file_location('bz', os.path.join(ROOT, 'scripts', 'build_zip_cd.py'))
    old_argv = sys.argv; sys.argv = ['x', ROOT]
    bz = importlib.util.module_from_spec(s); s.loader.exec_module(bz); sys.argv = old_argv
    page = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    text, lines = bz.decode_table(re.search(r'const ZIPB64="([^"]*)"', page).group(1))
    pts = lines['CD'][1]
    ut = sorted({z for z, v in pts if any(g[:2] == '49' for g in v.split('/'))})
    print('Utah ZIP areas in the table (run starts):', len(ut))
    # made-up new lines: district by ZIP, every 7th ZIP area split between two districts, every 11th gets a water-only sliver
    expect, bef, blk, faces = {}, [], [], {}
    for i, z in enumerate(ut):
        a = '49%02d' % (1 + z % 4); b = '49%02d' % (1 + (z + 1) % 4)
        county = '49%03d' % (1 + 2 * (i % 5))
        parts = [(a, 900 if i % 7 == 0 else 1000, 0)]
        if i % 7 == 0: parts.append((b, 2000, 0))
        if i % 11 == 0: parts.append((b if i % 7 else '49%02d' % (1 + (z + 2) % 4), 0, 500))
        for k, (cd, land, water) in enumerate(parts * 2):
            g = county + '%06d' % (i // 5) + '%04d' % (1000 + k)
            bef.append('%s,%s' % (g, cd[2:])); blk.append((g, land, water))
            faces.setdefault(county, []).append(('49', county[2:], '%06d' % (i // 5), '%04d' % (1000 + k), '%05d' % z))
        wl = [p for p in parts if p[1] > 0]
        expect[z] = [cd for cd, l, w in sorted(wl, key=lambda p: -p[1])]
    while len(bef) < 1200:   # padding blocks without a ZIP area (e.g. water), as in the real files
        g = '49001' + '%06d' % 999999 + '%04d' % len(bef); bef.append('%s,01' % g); blk.append((g, 0, 10))
    src = tempfile.mkdtemp(prefix='wys-zipcd-src-')
    open(os.path.join(src, 'cd120.zip'), 'wb').write(zipped('National_CD120.txt', 'BLOCKID,CD120\n' + '\n'.join(bef) + '\n'))
    open(os.path.join(src, 'tl_2020_49_tabblock20.zip'), 'wb').write(zipped('tl_2020_49_tabblock20.dbf', dbf(
        [('STATEFP20', 2), ('GEOID20', 15), ('ALAND20', 14), ('AWATER20', 14), ('POP20', 9)], [(g[:2], g, l, w, 0) for g, l, w in blk])))
    for c in {g[:5] for g in (x.split(',')[0] for x in bef)}:
        rows = faces.get(c, [])
        open(os.path.join(src, 'tl_2023_%s_faces.zip' % c), 'wb').write(zipped('tl_2023_%s_faces.dbf' % c, dbf(
            [('TFID', 10), ('STATEFP20', 2), ('COUNTYFP20', 3), ('TRACTCE20', 6), ('BLOCKCE20', 4), ('SUFFIX1CE', 1), ('ZCTA5CE20', 5), ('LWFLAG', 1)],
            [('1', *r[:4], '', r[4], 'L') for r in rows])))
    out = tempfile.mkdtemp(prefix='wys-zipcd-out-')
    p = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'scripts', 'build_zip_cd.py'), ROOT, '--states', 'UT', '--src', src,
                        '--cache', os.path.join(out, 'cache'), '--out', out], capture_output=True, text=True)
    ok(p.returncode == 0, 'builder ran (%s)' % (p.stderr.strip()[-300:] or 'ok'))
    if p.returncode: sys.exit(1)
    rep = json.load(open(os.path.join(out, 'cd120_zip.json')))
    print('  report:', json.dumps(rep['states_detail']))
    b64 = open(os.path.join(out, 'cd120_zip.b64')).read()
    t2, l2 = bz.decode_table(b64)
    p2 = l2['CD'][1]
    bad = []
    for z in ut:
        oldv = bz.lookup(pts, z).split('/'); newv = bz.lookup(p2, z).split('/')
        others = [g for g in oldv if g[:2] != '49']
        want = expect[z] + others if oldv[0][:2] == '49' else others + expect[z]
        if newv != want: bad.append((z, oldv, newv, want))
    ok(not bad, 'every Utah ZIP area has the new district(s), biggest overlap first, water-only slivers left out %s' % (bad[:3] or ''))
    cross = [z for z in ut if len({g[:2] for g in bz.lookup(pts, z).split('/')}) > 1]
    ok(all(any(g[:2] != '49' for g in bz.lookup(p2, z).split('/')) for z in cross), '%d ZIP areas crossing into another state keep that state\'s district' % len(cross))
    diff = [n for n in range(0, 100000) if (bz.lookup(pts, n) or '').find('49') != 0 and '/49' not in (bz.lookup(pts, n) or '') and bz.lookup(pts, n) != bz.lookup(p2, n)]
    ok(not diff, 'all ZIP numbers outside Utah answer exactly as before (%d differ)' % len(diff))
    ok(t2.split('\n')[1:] == text.split('\n')[1:], 'state legislative lines unchanged byte for byte')
    # staged table goes in with the roster switch
    stage = tempfile.mkdtemp(prefix='wys-zipcd-root-')
    for f in ('index.html', 'data/congress.json', 'scripts/people.json'):
        os.makedirs(os.path.dirname(os.path.join(stage, f)), exist_ok=True); shutil.copy2(os.path.join(ROOT, f), os.path.join(stage, f))
    os.makedirs(os.path.join(stage, 'data', 'districts')); shutil.copy2(os.path.join(out, 'cd120_zip.b64'), os.path.join(stage, 'data', 'districts'))
    sys.argv = ['x', ROOT]
    s2 = importlib.util.spec_from_file_location('tr', os.path.join(ROOT, 'scripts', 'test_roster_switch.py'))
    fx = tempfile.mkdtemp(prefix='wys-zipcd-fx-')
    import runpy
    tr = runpy.run_path(os.path.join(ROOT, 'scripts', 'test_roster_switch.py'), run_name='lib')
    h, v, se = tr['lists_today'](ROOT)
    open(os.path.join(fx, 'h.xml'), 'w').write(tr['house_xml'](120, h, v)); open(os.path.join(fx, 's.xml'), 'w').write(tr['senate_xml'](se))
    import urllib.request
    p = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'scripts', 'build_roster.py'), stage, '--dry-run', '--house', os.path.join(fx, 'h.xml'),
                        '--senate', os.path.join(fx, 's.xml'), '--out', os.path.join(stage, 'dry')], capture_output=True, text=True)
    res = json.loads(p.stdout) if p.stdout.strip().startswith('{') else {'raw': p.stdout + p.stderr}
    ok(p.returncode == 0 and 'switched to the 120th' in res.get('zip', '') and res.get('ok'), 'roster switch swaps the staged ZIP table in and the page passes its checks (%s)' % (res.get('zip') or res))
    swapped = open(os.path.join(stage, 'dry', 'index.html'), encoding='utf-8').read()
    ok(b64 in swapped and '120th Congress + 2024 state legislative' in swapped, 'page now carries the 120th table and says so')
    print('\n%s' % ('all passed' if not FAILS else '%d failed' % len(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
