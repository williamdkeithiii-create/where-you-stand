"""Checks that scripts/trending_refresh.py refuses bad files and never touches grades.
Run: python3 -I scripts/test_trending_refresh.py REPO_DIR"""
import json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
SCRIPT = os.path.join(ROOT, 'scripts', 'trending_refresh.py')
base = json.load(open(os.path.join(ROOT, 'data', 'trending.json')))
bad = n = 0


def ok(c, w):
    global bad, n
    n += 1; bad += 0 if c else 1
    print(('  ok   ' if c else '  FAIL ') + w)


def run(mutate):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'data')); os.makedirs(os.path.join(d, 'scripts'))
    for f in ('news_rules.json', 'trending_outlets.json'):
        shutil.copy(os.path.join(ROOT, 'scripts', f), os.path.join(d, 'scripts'))
    D = json.loads(json.dumps(base))
    for s in D['stories']:
        s['zips'] = s.get('zips') or ['92626']
    mutate(D)
    p = os.path.join(d, 'data', 'trending.json')
    json.dump(D, open(p, 'w'))
    before = open(p).read()
    r = subprocess.run([sys.executable, '-I', SCRIPT, d, '--offline'], capture_output=True, text=True)
    after = open(p).read()
    shutil.rmtree(d)
    return r.returncode, before == after, r.stdout + r.stderr


code, same, out = run(lambda D: None)
ok(code == 0 and not same, 'a good file is saved (exit %d)' % code)

def loaded(D): D['stories'][0]['facts'][0]['x'] += ' Critics slam the vote.'
code, same, out = run(loaded)
ok(code == 1 and same, 'a loaded word in our own wording is refused and the old file stays')

def badvote(D): D['stories'][0]['votes'][0]['v'] = 'Maybe'
code, same, out = run(badvote)
ok(code == 1 and same, 'a vote that is not Yes/No/Abstain/Absent/Recused is refused')

def nohttps(D): D['stories'][0]['action']['u'] = 'http://example.com'
code, same, out = run(nohttps)
ok(code == 1 and same, 'an official record link that is not https is refused')

def grade(D): D['stories'][0]['grade'] = 5
code, same, out = run(grade)
ok(code == 1 and same, 'a story that carries a grade field is refused')

def nozip(D): D['stories'][0]['zips'] = []
code, same, out = run(nozip)
ok(code == 1 and same, 'a county story with no ZIP list is refused')

def expired(D):
    s = D['stories'][0]; s['d'] = '2026-01-01'; s['news'] = []
code, same, out = run(expired)
ok(code == 0 and 'archive' in out, 'a story past its end date moves to the archive')

# Auto headlines: straight-news outlets only, no opinion columns, and the hand-checked sources always stay.
O = json.load(open(os.path.join(ROOT, 'scripts', 'trending_outlets.json')))
NR, OP = re.compile(O['outlets'], re.I), re.compile(O['opinion_titles'], re.I)
ok(NR.search('Associated Press') and NR.search('Orange County Register') and not NR.search('National Review')
   and not NR.search('AOL.com') and not NR.search('Daily Kos'), 'only straight-news outlets are added on their own')
ok(OP.search('Reflections | John Wayne Airport renaming recalls') and OP.search('Renaming Exposes a Cultural Double Standard')
   and not OP.search('Orange County supervisors vote 3-2 to rename airport'), 'opinion headlines are left out')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
src = open(SCRIPT).read()
ok('auto[:4]' in src and '+ sorted(kept' in src, 'hand-checked headlines always stay (newest auto coverage capped at 4)')
writes = re.findall(r"open\((P\([^)]*\)|path|archive_p)[^)]*'w'", src)
targets = re.findall(r"P\('data', '([^']+)'\)", src)
ok(all(t.startswith('trending') for t in targets), 'the refresh writes only data/trending*.json: ' + ', '.join(sorted(set(targets))))

print('\n%d of %d passed' % (n - bad, n))
sys.exit(1 if bad else 0)
