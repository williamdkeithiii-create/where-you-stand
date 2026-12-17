"""Official legislature links for state lawmakers: data/leg_links.json -> LEGP in index.html -> data/app.json.

data/leg_links.json holds, for each district key (L/U + state FIPS + district), the lawmakers whose official
page was found on the state legislature's own member list, matched by name, chamber and district:
  {"links": {"L46001": [{"n": "Nick Fosness", "u": "https://sdlegislature.gov/Legislators/Profile/...", "src": "...", "how": "..."}]}}
An entry with "r": 1 is the chamber's official member list (the legislature has no page per member).

This script adds each link to LEGP in index.html (the page's state lawmaker cards read it), only where the
lawmaker is still on the page's roster (LEGN) and has no https link yet; it never replaces an existing link.
Then it rebuilds the "leg" part of data/app.json the same way scripts/build_app_home.py does, so the page and the
app show the same links. build_app_home.py keeps them on every hourly run because they now live in LEGP.

Roster changes: data/leg_roster_changes.json lists seats where the legislature's own member page shows a
different member than the page had. Each change replaces the old name with the new one in LEGN, gives the new
member the party and official link from that page in LEGP (the old member's LEGP entry is dropped), and swaps the
name in scripts/people.json (the names the headline search uses). It runs before the links step, and is a no-op
once applied, so every rebuild keeps the change. A seat whose roster shows neither name is left alone and reported.

Run:  python3 scripts/build_leg_links.py            (writes index.html and data/app.json)
      python3 scripts/build_leg_links.py --check    (only reports what it would change)
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from build_app_home import js_string, state_local  # noqa: E402

MARK = "const LEGP=JSON.parse('"
NMARK = "const LEGN=JSON.parse('"


def apply_roster_changes(legn, legp):
    """Apply data/leg_roster_changes.json to LEGN/LEGP (in place). Returns (applied, already, skipped, people_changes)."""
    f = os.path.join(ROOT, 'data', 'leg_roster_changes.json')
    if not os.path.exists(f):
        return 0, 0, [], []
    changes = json.load(open(f, encoding='utf-8')).get('changes', [])
    applied = already = 0
    skipped, moves = [], []
    for c in changes:
        key, old, new, u, party = c['seat'], c['old'], c['new'], c.get('link', ''), c.get('party', '')
        names = [x.strip() for x in legn.get(key, '').split(';') if x.strip()]
        if new in names:
            already += 1
        elif not old and not names:
            legn[key] = new
            applied += 1
        elif old in names:
            names[names.index(old)] = new
            legn[key] = ';'.join(names)
            applied += 1
        else:
            skipped.append(f'{key}: roster shows {names}, not {old!r} or {new!r}')
            continue
        cur = legp.get(key)
        lst = [x for x in (cur if isinstance(cur, list) else [cur] if cur else []) if x and x.get('n') != old]
        hit = next((x for x in lst if x.get('n') == new), None)
        if not hit:
            hit = {'n': new}
            lst.append(hit)
        if u.startswith('https://'):
            hit['u'] = u
        if party:
            hit['p'] = party
        else:
            hit.pop('p', None)
        hit.pop('r', None)
        if lst:
            legp[key] = lst[0] if len(lst) == 1 else lst
        else:
            legp.pop(key, None)
        moves.append((key, c['state'], old, new))
    return applied, already, skipped, moves


def update_people(legn, moves, check):
    """Swap changed names in scripts/people.json (tier-2 state lawmaker rows) so headlines follow the new member.
    An old name's row is dropped only when that name sits in no other seat of the same state."""
    if not moves:
        return 0
    pf = os.path.join(ROOT, 'scripts', 'people.json')
    pj = json.load(open(pf, encoding='utf-8'))
    rows = pj['rows']
    serving = {(key[1:3], nm.strip()) for key, txt in legn.items() for nm in txt.split(';') if nm.strip()}
    n = 0
    for key, st, old, new in moves:
        fips = key[1:3]
        ok, nk = st + '|' + old, st + '|' + new
        idx = next((i for i, r in enumerate(rows) if r[0] == ok and len(r) > 4 and r[4] == 2), None)
        drop_old = idx is not None and (fips, old) not in serving
        if not any(r[0] == nk for r in rows):
            sname = rows[idx][3] if idx is not None else next((r[3] for r in rows if r[2] == st), st)
            row = [nk, new, st, sname, 2]
            if drop_old:
                rows[idx] = row
                drop_old = False
            else:
                rows.insert(idx + 1 if idx is not None else len(rows), row)
            n += 1
        if drop_old:
            del rows[idx]
            n += 1
    if not check and n:
        open(pf, 'w', encoding='utf-8').write(json.dumps(pj, ensure_ascii=False, separators=(',', ':')))
    return n


def enc(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False).replace('\\', '\\\\').replace("'", "\\'")


def main():
    check = '--check' in sys.argv
    page = os.path.join(ROOT, 'index.html')
    html = open(page, encoding='utf-8').read()
    i = html.index(MARK) + len(MARK)
    txt, end = js_string(html, i, "'")
    legp = json.loads(txt)
    if enc(legp) != html[i:end - 1]:
        sys.exit('LEGP in index.html is not in the expected form; nothing changed')
    i2 = html.index(NMARK) + len(NMARK)
    txt2, end2 = js_string(html, i2, "'")
    legn = json.loads(txt2)
    if enc(legn) != html[i2:end2 - 1]:
        sys.exit('LEGN in index.html is not in the expected form; nothing changed')
    applied, already, rskip, moves = apply_roster_changes(legn, legp)
    print(f'roster changes: {applied} applied now, {already} already in place, {len(rskip)} left as is')
    for x in rskip:
        print('  left as is:', x)
    data = json.load(open(os.path.join(ROOT, 'data', 'leg_links.json'), encoding='utf-8'))
    added = skipped = 0
    for key, rows in data.get('links', {}).items():
        roster = [x.strip() for x in legn.get(key, '').split(';') if x.strip()]
        for r in rows:
            n, u = r.get('n'), r.get('u', '')
            if n not in roster or not u.startswith('https://'):
                skipped += 1
                continue
            cur = legp.get(key)
            lst = cur if isinstance(cur, list) else [cur] if cur else []
            hit = next((x for x in lst if x and x.get('n') == n), None)
            if hit and str(hit.get('u', '')).startswith('https://'):
                continue
            if hit:
                hit['u'] = u
            else:
                hit = {'n': n, 'u': u}
                lst.append(hit)
            if r.get('p') and not hit.get('p'):
                hit['p'] = r['p']
            if r.get('r'):
                hit['r'] = 1
            legp[key] = lst[0] if len(lst) == 1 else lst
            added += 1
    print(f'{added} links added to LEGP, {skipped} skipped (not on the page roster or not https)')
    if check:
        return
    if NMARK in html[:i]:   # LEGN comes before LEGP: replace the later one first so offsets stay right
        html = html[:i] + enc(legp) + html[end - 1:]
        html = html[:i2] + enc(legn) + html[end2 - 1:]
    else:
        html = html[:i2] + enc(legn) + html[end2 - 1:]
        html = html[:i] + enc(legp) + html[end - 1:]
    print(f'scripts/people.json: {update_people(legn, moves, check)} headline-search rows changed')
    open(page, 'w', encoding='utf-8').write(html)
    dst = os.path.join(ROOT, 'data', 'app.json')
    app = json.load(open(dst, encoding='utf-8'))
    app['leg'] = state_local(html)['leg']
    open(dst, 'w', encoding='utf-8').write(json.dumps(app, separators=(',', ':'), ensure_ascii=False))
    n = sum(1 for v in app['leg'].values() for r in v if len(r) > 2 and r[2])
    print(f'data/app.json leg: {n} of {sum(len(v) for v in app["leg"].values())} state lawmakers have an official link')


if __name__ == '__main__':
    main()
