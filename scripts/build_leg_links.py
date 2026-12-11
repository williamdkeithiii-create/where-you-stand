"""Official legislature links for state lawmakers: data/leg_links.json -> LEGP in index.html -> data/app.json.

data/leg_links.json holds, for each district key (L/U + state FIPS + district), the lawmakers whose official
page was found on the state legislature's own member list, matched by name, chamber and district:
  {"links": {"L46001": [{"n": "Nick Fosness", "u": "https://sdlegislature.gov/Legislators/Profile/...", "src": "...", "how": "..."}]}}
An entry with "r": 1 is the chamber's official member list (the legislature has no page per member).

This script adds each link to LEGP in index.html (the page's state lawmaker cards read it), only where the
lawmaker is still on the page's roster (LEGN) and has no https link yet; it never replaces an existing link.
Then it rebuilds the "leg" part of data/app.json the same way scripts/build_app_home.py does, so the page and the
app show the same links. build_app_home.py keeps them on every hourly run because they now live in LEGP.

Run:  python3 scripts/build_leg_links.py            (writes index.html and data/app.json)
      python3 scripts/build_leg_links.py --check    (only reports what it would change)
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from build_app_home import js_string, state_local  # noqa: E402

MARK = "const LEGP=JSON.parse('"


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
    i2 = html.index("const LEGN=JSON.parse('") + len("const LEGN=JSON.parse('")
    legn = json.loads(js_string(html, i2, "'")[0])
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
    html = html[:i] + enc(legp) + html[end - 1:]
    open(page, 'w', encoding='utf-8').write(html)
    dst = os.path.join(ROOT, 'data', 'app.json')
    app = json.load(open(dst, encoding='utf-8'))
    app['leg'] = state_local(html)['leg']
    open(dst, 'w', encoding='utf-8').write(json.dumps(app, separators=(',', ':'), ensure_ascii=False))
    n = sum(1 for v in app['leg'].values() for r in v if len(r) > 2 and r[2])
    print(f'data/app.json leg: {n} of {sum(len(v) for v in app["leg"].values())} state lawmakers have an official link')


if __name__ == '__main__':
    main()
