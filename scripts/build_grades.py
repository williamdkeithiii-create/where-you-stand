"""One grade file for the ticker: data/grades.json.

The ticker reads every grade it shows from here, so it never grades on its own.
- members: Congress grades exactly as data/app.json carries them (the one grading build_app_home.py writes).
- gov: governors' Said vs. Done grades exactly as data/app.json carries them.
- admin: the president's and each department head's Said vs. Done grade from data/admin.json, same points
  and the same 5-check minimum the site uses for every official.
Run after build_app_home.py and admin_refresh.py. Refuses to write a file with no grades in it.
Usage: python3 -I scripts/build_grades.py <repo dir>
"""
import json, os, sys, datetime

PTS = {'Kept': 1, 'Blocked': 1, 'Partly kept': .5, 'Broken': 0, 'No action found': 0,
       'Matches the record': 1, 'Partly matches': .5, 'Does not match the record': 0, 'No record found': 0}


def letter(p):
    return 'A' if p >= 90 else 'B' if p >= 80 else 'C' if p >= 70 else 'D' if p >= 60 else 'F'


def score(lst):
    t = [x for x in (lst or []) if x.get('rating') in PTS]
    if len(t) < 5:
        return None
    p = round(100 * sum(PTS[x['rating']] for x in t) / len(t) + 1e-9)
    return {'g': letter(p), 'pct': p, 'n': len(t)}


def main(root):
    d = os.path.join(root, 'data')
    app = json.load(open(os.path.join(d, 'app.json')))
    adm = json.load(open(os.path.join(d, 'admin.json')))
    members = {}
    for k, m in (app.get('members') or {}).items():
        gr = m.get('gr') or {}
        if gr.get('g') in ('A', 'B', 'C', 'D', 'F'):
            members[k] = {'g': gr['g'], 'pct': gr.get('pct')}
    gov = {}
    for k, g in (app.get('gov') or {}).items():
        gr = (g or {}).get('gr') if isinstance(g, dict) else None
        if gr and gr.get('g') in ('A', 'B', 'C', 'D', 'F'):
            gov[k] = {'g': gr['g'], 'pct': gr.get('pct')}
    admin = {'president': score((adm.get('president') or {}).get('promises')), 'heads': {}}
    for h in adm.get('heads') or []:
        if h.get('slug'):
            admin['heads'][h['slug']] = score(h.get('promises'))
    out = {'built': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
           'rule': app.get('grade_rule') or '', 'app_built': app.get('built'),
           'members': members, 'gov': gov, 'admin': admin}
    assert len(members) > 400, 'too few Congress grades: %d' % len(members)
    tmp = os.path.join(d, 'grades.json.tmp')
    json.dump(out, open(tmp, 'w'), separators=(',', ':'), sort_keys=True)
    os.replace(tmp, os.path.join(d, 'grades.json'))
    print('grades.json: %d Congress, %d governors, president %s, %d department heads'
          % (len(members), len(gov), (admin['president'] or {}).get('g'), len(admin['heads'])))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
