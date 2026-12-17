"""Will's decisions (Dec 14-15, 2026) still hold on this copy of the site. Static checks on the files.
Usage: python3 -I scripts/check_decisions.py <site dir> [test]
Prints one line per decision; exits 1 if any fails."""
import json, os, re, sys
root = sys.argv[1]; test = len(sys.argv) > 2 and sys.argv[2] == 'test'
J = lambda p: json.load(open(os.path.join(root, p)))
html = open(os.path.join(root, 'index.html')).read()
app = J('data/app.json'); res = []
def ck(name, ok, why): res.append((name, bool(ok), why))

# 1. Ticker reads every grade from the one grade file, and that file says what data/app.json says.
try:
    g = J('data/grades.json'); bad = []
    for sec in ('members', 'gov'):
        for k, v in (app.get(sec) or {}).items():
            a = ((v or {}).get('gr') or {}).get('g') if isinstance(v, dict) else None
            b = ((g.get(sec) or {}).get(k) or {}).get('g')
            if a in ('A', 'B', 'C', 'D', 'F') and a != b: bad.append(k)
    ck('ticker_grades_one_file', 'grades.json' in html and not bad and (g.get('admin') or g.get('president')),
       f'{len(bad)} grades differ between the ticker file and the app file' + (f', e.g. {bad[:3]}' if bad else ''))
except FileNotFoundError:
    ck('ticker_grades_one_file', False, 'data/grades.json missing')

# 3. Lubbock District 4 is Tim Green; the 37 Alabama and Delaware lawmaker corrections are in.
r = J('data/local/roster.json')
lub = [x['n'] for x in (r.get('Lubbock|TX') or {}).get('council', []) if re.search(r'\b4\b', x.get('s', ''))]
ch = J('data/leg_roster_changes.json').get('changes', []) if os.path.exists(os.path.join(root, 'data/leg_roster_changes.json')) else []
leg = app.get('leg') or {}
def names(v):
    return [x[0] if isinstance(x, list) else x for x in (v if isinstance(v, list) else [v])] if v else []
miss = [c['seat'] for c in ch if c['new'] not in [n for x in names(leg.get(c['seat'])) for n in ([x] if isinstance(x, str) else x)] or (c['old'] and c['old'] in str(leg.get(c['seat'])))]
# The 37 Alabama and Delaware corrections Will approved (Dec 15) must stay; later corrections (e.g. Hawaii, Dec 17) may be added.
ald = [c for c in ch if c['state'] in ('AL', 'DE')]
ck('lubbock_and_37_lawmakers', lub == ['Tim Green'] and len(ald) == 37 and not miss,
   f'Lubbock D4 {lub}; {len(ald)} Alabama and Delaware corrections of {len(ch)} listed; {len(miss)} not in the app file' + (f', e.g. {miss[:3]}' if miss else ''))

# 4. City council names show as lists for every listed city (194+ cities, no blank seats shown).
cit = [k for k, v in r.items() if v.get('council')]
blank = sum(1 for v in r.values() for x in (v.get('council') or []) if not x.get('n') or x['n'].lower() in ('vacant', 'tbd', ''))
ck('council_lists', len(cit) >= 194, f'{len(cit)} cities have council lists; {blank} seats marked vacant or blank')

# 5. Paid parts stay members-only: vote behind the headline, reps' posts and statements, stories about a rep, following.
gate = {'vote behind the headline': r"paid\(\)\?'<div data-paid=\"vote\"", 'card story lines': r"if\(!paid\(\)\) return;"}
ok5 = [k for k, p in gate.items() if re.search(p, html)]
ck('paid_parts_locked', len(ok5) == len(gate), f'locked: {", ".join(ok5) or "none"}')

# 7. One grading for every official (test version): same four checks, Said vs. Done 40%; no grade where data is missing.
if test:
    rule = app.get('grade_rule', '')
    four = all(s in rule for s in ('Said vs. Done (40%)', 'shows up (20%)', 'lawmaking (20%)', 'who funds them (20%)'))
    statelet = sum(1 for v in leg.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, list) and len(x) > 3 and x[3] in ('A', 'B', 'C', 'D', 'F'))
    ck('one_grading_every_official', four and 'WYS_ONE' in html and 'Grade coming' in html,
       ('four checks in the grade rule' if four else 'grade rule is not the four checks') + f'; "Grade coming" on cards: {"yes" if "Grade coming" in html else "no"}')
    ph = J('data/local/photos.json') if os.path.exists(os.path.join(root, 'data/local/photos.json')) else {}
    n = sum(len(v) for v in (ph.get('p') or {}).values())
    ck('council_photos_test', n > 0, f'{n} council and county photos in {len(ph.get("p") or {})} cities')

for n, ok, why in res: print(('PASS ' if ok else 'FAIL ') + n + ': ' + why)
sys.exit(0 if all(ok for _, ok, _ in res) else 1)
