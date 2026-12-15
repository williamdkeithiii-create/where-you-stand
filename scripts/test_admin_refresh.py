"""Checks for scripts/admin_refresh.py, offline (fixtures in scripts/fixtures_admin), then online if --live.
  1. A normal run writes the three files, every link https, no grade fields, admin.json untouched.
  2. A feed that fails keeps its last good items (one bad hour never empties the ticker).
  3. A bad (http) link makes the run fail and leaves the old files in place.
  4. A new president in the Federal Register marks the switch and stops promise matching.
  5. Promise matching marks related items but never changes the grade.
Usage: python3 -I scripts/test_admin_refresh.py REPO_DIR [--live]
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
os.environ.setdefault('ADMIN_NOW', '2026-12-14T05:00:00+00:00')
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
FX = os.path.join(ROOT, 'scripts', 'fixtures_admin')
ok = fail = 0
def check(name, cond):
    global ok, fail
    print(('PASS ' if cond else 'FAIL ') + name); ok += bool(cond); fail += (not cond)
def run(repo, fx, *extra):
    return subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'scripts', 'admin_refresh.py'), repo, '--offline', fx] + list(extra), capture_output=True, text=True)
def copy():
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data'))
    shutil.copy(os.path.join(ROOT, 'data', 'admin.json'), os.path.join(d, 'data'))
    src = os.path.join(ROOT, 'data', 'admin_sources.json')
    if os.path.exists(src):
        shutil.copy(src, os.path.join(d, 'data'))
    return d
h = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

d = copy(); before = h(os.path.join(d, 'data', 'admin.json'))
r = run(d, FX); print(r.stdout.strip(), r.stderr.strip()[-400:])
check('normal run succeeds', r.returncode == 0)
T = json.load(open(os.path.join(d, 'data', 'admin_ticker.json')))
check('ticker has items from all 4 feeds', len({i['feed'] for i in T['items']} - {'World leaders at summits'}) == 4)
_w = [i for i in T['items'] if i['feed'] == 'World leaders at summits']
check('world leader speech shows as Said, tied to the summit, never graded', _w and all(i['side'] == 'said' and i.get('foreign') and not i.get('related') and not i.get('head_related') and 'g20-2026' in (i.get('event') or []) for i in _w))
check('every ticker link is https', all(i['u'].startswith('https://') for i in T['items']))
Hh = json.load(open(os.path.join(d, 'data', 'admin_history.json')))
check('statement history file is written and keeps every ticker item', {i['id'] for i in T['items']} <= {i['id'] for i in Hh['items']})
check('no grade fields in the statement history', not any({'grade', 'pct', 'score'} & set(i) for i in Hh['items']))
check('no grade fields in ticker', not any({'grade', 'pct', 'score'} & set(i) for i in T['items']))
check('admin.json (the grade) untouched', h(os.path.join(d, 'data', 'admin.json')) == before)
check('White House copy of a Federal Register order shown once', sum('Critical Minerals' in i['t'] for i in T['items']) == 1)
check('related promise marked on a matching title', any(i.get('related') for i in T['items']))
check('summit joint statement on the ticker', any(i['kind'] == 'Joint statement' and 'G20' in i['t'] for i in T['items']))
check('meeting readout on the ticker', any(i['kind'] == 'Meeting readout' for i in T['items']))
check('fact sheets and plain statements show as Statement (said), never as actions', all(i['side'] == 'said' and i['kind'] == 'Statement' for i in T['items'] if 'Fact Sheet' in i['t']))
check('every ticker item is marked said or done', all(i.get('side') in ('said', 'done') for i in T['items']))
check('no statement is linked to a promise as an action', not any(i['side'] == 'said' and (i.get('related') or i.get('head_related')) for i in T['items']))
check('summit found as an event', any('g20' in e for i in T['items'] for e in i.get('event', [])))
check('newest first', [i['d'] for i in T['items']] == sorted([i['d'] for i in T['items']], reverse=True))
check('no clips without a YouTube key', json.load(open(os.path.join(d, 'data', 'admin_moments.json')))['items'] == [])
Q = json.load(open(os.path.join(d, 'data', 'admin_queue.json')))
check('Sunday-show release queued for a check', any('Sunday' in q['t'] for q in Q['items']))
check('interview with a listed official queued from the outlet feed', any('Todd Blanche' in q.get('who', []) and q['outlet'] == 'CBS News' for q in Q['items']))
check('item naming no official is not queued', not any('Hugging Face' in q['t'] for q in Q['items']))
check('http link never queued', all(q['u'].startswith('https://') for q in Q['items']))
check('queue rows carry no grade', not any({'grade', 'pct', 'score'} & set(q) for q in Q['items']))
# a row the scheduled check already handled keeps its status on the next hourly run
for q in Q['items']:
    if 'Todd Blanche' in q.get('who', []): q['status'] = 'graded'; q['note'] = 'published'
json.dump(Q, open(os.path.join(d, 'data', 'admin_queue.json'), 'w'))
run(d, FX)
Q2 = json.load(open(os.path.join(d, 'data', 'admin_queue.json')))
check('checked interview keeps its status on the next run', any('Todd Blanche' in q.get('who', []) and q['status'] == 'graded' for q in Q2['items']))

# 2. a feed fails -> its last good items stay
fx2 = tempfile.mkdtemp(); [shutil.copy(os.path.join(FX, f), fx2) for f in os.listdir(FX) if 'senate' not in f]
r = run(d, fx2)
T2 = json.load(open(os.path.join(d, 'data', 'admin_ticker.json')))
check('failed feed keeps its last good items', r.returncode == 0 and any(i['feed'] == 'Senate confirmations' for i in T2['items']) and 'kept' in T2['feeds']['Senate confirmations'])

# 3. http link -> run fails, old file stays
fx3 = tempfile.mkdtemp(); [shutil.copy(os.path.join(FX, f), fx3) for f in os.listdir(FX)]
p = os.path.join(fx3, 'www_whitehouse_gov_presidential_actions_feed')
t = open(p).read(); open(p, 'w').write(t.replace('<link>https://www.whitehouse.gov/presidential-actions/2026/12/test-2/', '<link>http://www.whitehouse.gov/presidential-actions/2026/12/test-2/'))
old = h(os.path.join(d, 'data', 'admin_ticker.json'))
r = run(d, fx3)
check('http link fails the run', r.returncode != 0)
check('old ticker file left in place', h(os.path.join(d, 'data', 'admin_ticker.json')) == old)

# 4. new president
fx4 = tempfile.mkdtemp(); [shutil.copy(os.path.join(FX, f), fx4) for f in os.listdir(FX)]
p = os.path.join(fx4, 'www_federalregister_gov_api_v1_documents_json')
t = open(p).read(); open(p, 'w').write(t.replace('donald-trump', 'next-president'))
d4 = copy(); r = run(d4, fx4); print(r.stdout.strip(), r.stderr.strip()[-300:])
T4 = json.load(open(os.path.join(d4, 'data', 'admin_ticker.json')))
check('new president detected (page shows Grade coming)', T4['new_administration'] is True)
check('no promise matching for a new president', not any(i.get('related') for i in T4['items']))

import importlib.util as _iu
_sp = _iu.spec_from_file_location('ar', os.path.join(ROOT, 'scripts', 'admin_refresh.py')); _ar = _iu.module_from_spec(_sp); _sp.loader.exec_module(_ar)
_x = [{'id': 'a', 'src': 'whitehouse.gov', 't': 'Joint Statement on the United States and Viet Nam Reciprocal Trade Agreement', 'd': '2026-12-14T20:00:00Z'},
      {'id': 'b', 'src': 'ustr.gov', 't': 'United States and Viet Nam Sign Reciprocal Trade Agreement', 'd': '2026-12-14T22:00:00Z'},
      {'id': 'c', 'src': 'whitehouse.gov', 't': 'Presidential Message on Hanukkah', 'd': '2026-12-14T21:00:00Z'}]
_ar.cross_check(_x)
check('cross-check matches the same story from two official sources', _x[0].get('matched') == ['b'] and _x[1].get('matched') == ['a'])
check('cross-check leaves an unrelated item unmatched', not _x[2].get('matched'))

if '--live' in sys.argv:
    d5 = copy()
    r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'scripts', 'admin_refresh.py'), d5], capture_output=True, text=True)
    print(r.stdout.strip(), r.stderr.strip()[-600:])
    T5 = json.load(open(os.path.join(d5, 'data', 'admin_ticker.json'))) if r.returncode == 0 else {'feeds': {}, 'items': []}
    for f, s in T5['feeds'].items():
        check('live feed works: ' + f, s == 'ok')
    check('live ticker has at least 10 items', len(T5['items']) >= 10)

print('%d passed, %d failed' % (ok, fail)); sys.exit(1 if fail else 0)
