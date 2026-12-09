"""Where You Stand: build the district map shapes (CDS in index.html) for a new Congress's district lines.

  python3 -I scripts/build_cd120_shapes.py [ROOT] [--states AL,CA,...] [--check CO] [--cache DIR] [--src DIR] [--tol 0.35]

The national district map draws one SVG path per House district (const CDS in index.html, keyed FIPS + district, e.g. "4809",
with a label point "c"). Nine states use new lines for the 120th Congress (Jan 3, 2027): AL, CA, FL, LA, NC, OH, TN, TX, UT.
This script builds those states' shapes from the same official Census files the ZIP table uses and writes
data/districts/cds120.json; scripts/build_roster.py swaps them into the page when it switches to the 120th Congress, so the
map, the ZIP lookup and the roster change together. Every other state keeps its current shapes.

How the page's shapes are drawn (worked out from the existing paths; Wyoming's four corners match to 0.1 px):
  projection   d3.geoAlbersUsa() with its defaults: conic equal-area, parallels 29.5 and 45.5, rotate [96, 0],
               center [-0.6, 38.7], scale 1300, translate [487.5, 305], inside a 975 x 610 viewBox
               (only the lower-48 part is needed here; none of the nine states is Alaska or Hawaii)
  coordinates  rounded to 0.1 px, one "M x,y L x,y ... Z" subpath per ring
  label point  the shape's centroid rounded to whole pixels (a point inside the shape when the centroid falls outside)

Method:
  block -> 120th district   Census 120th Congressional District Block Equivalency File (same file as build_zip_cd.py)
  block shapes              TIGER/Line 2020 tabulation blocks, one file per state (same file as build_zip_cd.py)
  Water blocks are kept (the page's shapes include coastal and Great Lakes water, as the Census district shapes do;
  --land-only leaves them out); holes left inside one district are filled back in. Blocks are joined per district, projected,
  then simplified together (shared borders stay shared, so no gaps or overlaps between neighbours), and parts under
  half a square pixel are dropped.
--check CO builds an unchanged state the same way, picks the simplification that gives it the page's level of detail, and
compares it with the page's current shapes: each district must overlap the page's by 85% or have its border within 1 px
of the page's on average (small city districts), labels within 4 px, and the overlap must average 92%. The run stops
without writing if the check fails or any state's district count does not match its apportionment.
Needs geopandas, pyogrio and shapely 2.1+ (pip install geopandas pyogrio shapely).
"""
import json, os, sys, time
from functools import reduce

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_zip_cd as Z   # same command-line options (--cache, --src, --states, --check) and the same download cache

import numpy as np
import shapely
from shapely.geometry import Polygon, MultiPolygon
import geopandas as gpd

ROOT = Z.ROOT
TOL = float(Z.opt('--tol', '0.35'))          # px; roughly the side of the smallest triangle the simplifier removes (--check picks it)
TOLS = [round(0.15 * 1.25 ** i, 2) for i in range(20)]   # 0.15 px to about 11 px
MIN_PART = 0.5                               # px^2; smaller islands and slivers are dropped
OUT = Z.opt('--out', os.path.join(ROOT, 'data', 'districts'))

# ------------------------------------------------------------------ projection (d3.geoAlbersUsa, lower 48)
_y0, _y1 = np.radians(29.5), np.radians(45.5)
_n = (np.sin(_y0) + np.sin(_y1)) / 2
_c = 1 + np.sin(_y0) * (2 * _n - np.sin(_y0))
_r0 = np.sqrt(_c) / _n


def _raw(lon, lat):
    x, y = np.radians(lon), np.radians(lat)
    r = np.sqrt(_c - 2 * _n * np.sin(y)) / _n
    return r * np.sin(x * _n), _r0 - r * np.cos(x * _n)


_CX, _CY = _raw(-0.6, 38.7)


def project_xy(a):
    """array of [lon, lat] -> array of [px, py] in the page's 975 x 610 map."""
    X, Y = _raw(a[:, 0] + 96.0, a[:, 1])
    return np.column_stack([487.5 + 1300 * (X - _CX), 305 - 1300 * (Y - _CY)])


# ------------------------------------------------------------------ paths
def _ring(coords):
    pts = [(round(x, 1), round(y, 1)) for x, y in coords]
    out = []
    for p in pts:
        if not out or p != out[-1]: out.append(p)
    if len(out) > 1 and out[0] == out[-1]: out.pop()
    if len(out) < 3: return ''
    return 'M' + 'L'.join('%.1f,%.1f' % p for p in out) + 'Z'


def to_path(g):
    parts = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
    s = ''
    for p in parts:
        p = shapely.geometry.polygon.orient(p, sign=-1.0)   # outer ring one way, holes the other: fills right under any rule
        s += _ring(p.exterior.coords) + ''.join(_ring(r.coords) for r in p.interiors)
    return s


def from_path(d):
    """The page's path back to a shape (subpaths combined even-odd), for --check."""
    polys = []
    for sub in d.split('M')[1:]:
        pts = [tuple(map(float, xy.split(','))) for xy in sub.rstrip('Z').split('L') if xy]
        if len(pts) >= 3:
            polys.append(shapely.make_valid(Polygon(pts)))
    return reduce(lambda a, b: a.symmetric_difference(b), polys) if polys else Polygon()


def label_point(g):
    c = g.centroid
    if not g.contains(c):
        big = max(g.geoms, key=lambda p: p.area) if isinstance(g, MultiPolygon) else g
        c = big.point_on_surface()
    return [int(round(c.x)), int(round(c.y))]


def drop_small(g):
    parts = [p for p in (g.geoms if isinstance(g, MultiPolygon) else [g]) if isinstance(p, Polygon) and p.area >= MIN_PART]
    if not parts:   # keep the largest part of a very small district rather than lose it
        parts = [max((p for p in getattr(g, 'geoms', [g]) if isinstance(p, Polygon)), key=lambda p: p.area)]
    return MultiPolygon(parts) if len(parts) > 1 else parts[0]


# ------------------------------------------------------------------ build
def block_file(st):
    url = Z.BLOCK_URL.format(s=Z.FIPS[st])
    name = url.rsplit('/', 1)[-1]
    if Z.SRC and os.path.exists(os.path.join(Z.SRC, name)):
        return os.path.join(Z.SRC, name)
    Z.fetch(url)   # downloads into the cache (or finds it there) and checks the zip
    return os.path.join(Z.CACHE, name)


def build_state(st, bef):
    t0 = time.time()
    g = gpd.read_file(block_file(st), columns=['GEOID20', 'ALAND20'], engine='pyogrio')
    g['cd'] = g['GEOID20'].map(bef)
    n_all = len(g)
    g = g[g['cd'].notna()]
    land = g[g['ALAND20'].astype('int64') > 0] if '--land-only' in Z.ARGV else g
    if land.empty: raise SystemExit('%s: no blocks matched the district file' % st)
    try:
        dis = land[['cd', 'geometry']].dissolve(by='cd', method='coverage')
    except Exception:
        dis = land[['cd', 'geometry']].dissolve(by='cd')
    ids = list(dis.index)
    geoms = [shapely.make_valid(x) for x in dis.geometry.values]
    # fill lakes that sit inside one district (holes not covered by any other district's land)
    filled = []
    for i, gm in enumerate(geoms):
        others = shapely.union_all([o for j, o in enumerate(geoms) if j != i])
        parts = []
        for p in (gm.geoms if hasattr(gm, 'geoms') else [gm]):
            if not isinstance(p, Polygon): continue
            keep = [r for r in p.interiors if Polygon(r).intersection(others).area > 0.01 * Polygon(r).area]
            parts.append(Polygon(p.exterior, keep))
        filled.append(shapely.union_all(parts))
    proj = [shapely.transform(x, project_xy) for x in filled]
    print('  %s: %d blocks, %d with a district, %d districts, %.0fs' % (st, n_all, len(g), len(ids), time.time() - t0), flush=True)
    return ids, proj


def simplify(ids, proj, tol, how='coverage'):
    if how == 'coverage':   # neighbours keep exactly the same border
        simp = list(shapely.coverage_simplify(np.array(proj, dtype=object), tol))
    else:                   # each shape on its own (fallback if the blocks do not form a clean coverage)
        simp = [shapely.simplify(x, tol, preserve_topology=True) for x in proj]
    out = {}
    for cid, raw, s in zip(ids, proj, simp):
        s = drop_small(shapely.make_valid(s))
        out[cid] = {'d': to_path(s), 'c': label_point(raw)}
    return out


def npts(cds):
    return sum(v['d'].count('L') + v['d'].count('M') for v in cds.values())


def check(states, bef, page_cds):
    """Build unchanged states, pick the simplification that matches the page's level of detail, compare the shapes."""
    built = [build_state(st, bef) for st in states]
    target = sum(npts({k: v}) for k, v in page_cds.items() if k[:2] in {Z.FIPS[s] for s in states})
    def pts(t, how): return sum(npts(simplify(i, p, t, how)) for i, p in built)
    cands = [(abs(pts(t, how) - target) / target, how, t) for how in ('coverage', 'each') for t in TOLS]
    best_cov = min(c for c in cands if c[1] == 'coverage')
    _, how, tol = best_cov if best_cov[0] <= 0.25 else min(cands)
    mine = {}
    for i, p in built: mine.update(simplify(i, p, tol, how))
    worst, bad = [], []
    for cid, v in sorted(mine.items()):
        old = page_cds.get(cid)
        if not old:
            bad.append('%s: not on the page' % cid); continue
        a, b = from_path(v['d']), from_path(old['d'])
        iou = a.intersection(b).area / max(a.union(b).area, 1e-9)
        dist = ((v['c'][0] - old['c'][0]) ** 2 + (v['c'][1] - old['c'][1]) ** 2) ** .5
        # how far the border sits from the page's on average (px): area that differs / border length. Small city
        # districts (a dozen px across) lose overlap from sub-pixel differences alone, so either test may pass.
        off = a.symmetric_difference(b).area / max(b.length, 1e-9)
        worst.append((round(iou, 3), cid, round(dist, 1), round(off, 2)))
        if (iou < 0.85 and off > 1.0) or dist > 4:
            bad.append('%s overlap %.2f, border %.2f px off on average, label %.1f px apart' % (cid, iou, off, dist))
    worst.sort()
    mean = sum(w[0] for w in worst) / max(len(worst), 1)
    print('  check: simplified %s at %.2f px (%d points, page has %d); districts %d, mean overlap %.3f, lowest (overlap, id, label px, border px) %s'
          % (how, tol, npts(mine), target, len(worst), mean, worst[:4]), flush=True)
    if mean < 0.92: bad.append('average overlap %.3f is under 0.92' % mean)
    return bad, mean, (how, tol)


def page_cds(root):
    page = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    i = page.index("const CDS = JSON.parse('") + len("const CDS = JSON.parse('")
    j = page.index("');", i)
    return json.loads(page[i:j].replace("\\'", "'"))


def main():
    states = Z.STATES
    current = page_cds(ROOT)
    bef = Z.read_bef(states + Z.CHECK)
    report = {'congress': Z.CONG, 'states': states, 'tolerance_px': TOL, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime())}
    how, tol = 'coverage', TOL
    if Z.CHECK:
        bad, mean, (how, tol) = check(Z.CHECK, bef, current)
        report['tolerance_px'] = tol; report['simplified'] = how
        report['check'] = {'states': Z.CHECK, 'mean_overlap': round(mean, 3), 'problems': bad}
        if bad:
            print(json.dumps(report, indent=1))
            raise SystemExit('check failed: the method does not reproduce the page\'s current shapes; nothing written')
    cds, probs = {}, []
    for st in states:
        part_f = os.path.join(Z.CACHE, 'cds%d_%s_%s_%s.json' % (Z.CONG, st, how, tol))   # resume after a stopped run
        if os.path.exists(part_f):
            part = json.load(open(part_f))
        else:
            part = simplify(*build_state(st, bef), tol, how)
            os.makedirs(Z.CACHE, exist_ok=True); json.dump(part, open(part_f, 'w'))
        want = {Z.FIPS[st] + '%02d' % k for k in range(1, Z.SEATS[st] + 1)}
        if set(part) != want:
            probs.append('%s: districts %s, expected %s' % (st, sorted(set(part) ^ want)[:6], len(want)))
        if any(not v['d'] for v in part.values()): probs.append('%s: an empty shape' % st)
        cds.update(part)
    report['districts'] = len(cds); report['problems'] = probs
    if probs:
        print(json.dumps(report, indent=1))
        raise SystemExit('stopped: ' + '; '.join(probs))
    report['points'] = npts(cds)
    report['points_before'] = npts({k: v for k, v in current.items() if k[:2] in {Z.FIPS[s] for s in states}})
    report['sources'] = Z.SOURCES[:3] + ([{'note': '%d more source files' % (len(Z.SOURCES) - 3)}] if len(Z.SOURCES) > 3 else [])
    os.makedirs(OUT, exist_ok=True)
    json.dump({'meta': report, 'cds': cds}, open(os.path.join(OUT, 'cds%d.json' % Z.CONG), 'w'), separators=(',', ':'))
    print(json.dumps({k: v for k, v in report.items() if k != 'sources'}, indent=1))


if __name__ == '__main__':
    main()
