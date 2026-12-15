#!/usr/bin/env python3
"""Sync check (Will, Dec 11 and Dec 14): the website, the app data and the test version show the same facts.
Compares a site checkout (the test version) with the live site (main): the same members of Congress, governors,
state lawmakers, mayors and council or county members, and whether any grade differs between the two.
Usage: python3 -I scripts/check_sync.py <test_dir> <live_dir>   Exits 1 on any mismatch."""
import json, sys, os, re
T, L = sys.argv[1], sys.argv[2]
def load(d, p):
    f = os.path.join(d, p)
    return json.load(open(f)) if os.path.exists(f) else {}
at, al = load(T, 'data/app.json'), load(L, 'data/app.json')
rt, rl = load(T, 'data/local/roster.json'), load(L, 'data/local/roster.json')
bad = 0
def ok(c, w, detail=''):
    global bad
    if not c: bad += 1
    print(('  ok   ' if c else '  FAIL ') + w + (' (' + detail + ')' if detail and not c else ''))
mt, ml = at.get('members', {}), al.get('members', {})
diff = [k for k in set(mt) | set(ml) if (mt.get(k) or {}).get('n') != (ml.get(k) or {}).get('n') or (mt.get(k) or {}).get('p') != (ml.get(k) or {}).get('p')]
ok(not diff, f'Congress: the same {len(ml)} members, names and parties, on both', ', '.join(sorted(diff)[:8]))
gt, gl = at.get('gov', {}), al.get('gov', {})
diff = [k for k in set(gt) | set(gl) if (gt.get(k) or {}).get('n') != (gl.get(k) or {}).get('n')]
ok(not diff, f'Governors: the same {len(gl)} governors on both', ', '.join(sorted(diff)))
lt, ll = at.get('leg', {}), al.get('leg', {})
def legn(x):
    out = set()
    for dist, v in (x or {}).items():
        for m in (v if isinstance(v, list) else []):
            if isinstance(m, (list, tuple)) and m: out.add((dist, m[0], m[1] if len(m) > 1 else ''))
            elif isinstance(m, dict): out.add((dist, m.get('n'), m.get('p')))
    return out
a, b = legn(lt), legn(ll)
ok(a == b, f'State lawmakers: the same {len(b)} lawmakers on both', f'{len(a - b)} only on the test version, {len(b - a)} only live')
ct = {(c['c'], c['st']): c for c in at.get('cities', [])}; cl = {(c['c'], c['st']): c for c in al.get('cities', [])}
shared = set(ct) & set(cl)
diff = [f'{k[0]} {k[1]}: test {ct[k].get("m")} vs live {cl[k].get("m")}' for k in shared if ct[k].get('m') != cl[k].get('m')]
ok(not diff, f'Mayors: the {len(shared)} cities on both name the same mayor', '; '.join(sorted(diff)[:6]))
only_t, only_l = sorted(set(ct) - set(cl)), sorted(set(cl) - set(ct))
ok(not only_t and not only_l, f'Cities: the same cities on both ({len(ct)} test, {len(cl)} live)', f'only on test: {", ".join(c for c, s in only_t[:6])}{"…" if len(only_t) > 6 else ""}; only live: {", ".join(c for c, s in only_l[:6])}')
def names(r):
    out = {}
    for k, v in (r or {}).items():
        if not isinstance(v, dict): continue
        s = set()
        for part in ('council', 'county'):
            for m in v.get(part) or []:
                if isinstance(m, dict) and m.get('n'): s.add((part, m.get('s', ''), m['n']))
        out[k] = s
    return out
nt, nl = names(rt), names(rl)
both = set(nt) & set(nl)
diff = [k for k in both if nt[k] != nl[k]]
ok(not diff, f'Council and county members: the {len(both)} cities with rosters on both list the same people', f'{len(diff)} cities differ: ' + ', '.join(sorted(diff)[:8]))
gd = [k for k in set(mt) & set(ml) if ((mt[k].get('gr') or {}).get('g')) != ((ml[k].get('gr') or {}).get('g'))]
gg = [k for k in set(gt) & set(gl) if ((gt[k].get('gr') or {}).get('g')) != ((gl[k].get('gr') or {}).get('g'))]
ok(not gd and not gg, 'Grades: every Congress and governor letter grade is the same on both',
   f'{len(gd)} Congress and {len(gg)} governor grades differ, e.g. ' + ', '.join(f'{(mt[k].get("n"))} test {mt[k]["gr"]["g"] if mt[k].get("gr") else "-"} vs live {ml[k]["gr"]["g"] if ml[k].get("gr") else "-"}' for k in sorted(gd)[:3]))
print(f'SYNC: {bad} mismatches'); sys.exit(1 if bad else 0)
