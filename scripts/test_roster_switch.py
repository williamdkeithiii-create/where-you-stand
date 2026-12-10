"""Rehearsal of the Jan 3 new-Congress switch, without touching the real page.

  python3 -I scripts/test_roster_switch.py [ROOT]

Makes stand-in copies of the official lists in their official formats (House Clerk MemberData.xml, senate.gov
senators_cfm.xml) from the roster the page shows today, plus a made-up "120th Congress" version of them with the kinds of
changes a new Congress brings (retirements, new members, a House member moving to the Senate, a renumbered district, a vacant
seat, a party change, American Samoa written as AQ, a senator listed as ID). Then, in a temp copy of the page files, it plays
the hourly job through Jan 2-Feb 2, 2027 with a fake network (no real requests) and checks each step:

  * nothing happens before noon Eastern on Jan 3; while the Clerk's list still says 119 nothing is written
  * a network failure writes nothing; a list with a missing seat is refused
  * the switch writes the new roster, vacancies, delegates, parties, a fresh attendance count, and the page still works
    (all inline scripts parse; every map district has a member or a vacancy; every ZIP district has one)
  * a Senate list that is updated later is caught up in the next run, without resetting attendance
  * the vote updater skips the Election of the Speaker instead of crashing, counts the first real roll call for the new
    members, and on Jan 1-2 reads the 119th Congress's 2nd session (not the 1st)
  * the --dry-run mode works on the stand-in lists
Exit code 1 if any check fails.
"""
import contextlib, copy, io, json, os, re, runpy, shutil, subprocess, sys, tempfile, urllib.error, urllib.request

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
HERE = os.path.join(ROOT, 'scripts')
sys.path.insert(0, HERE)
import importlib.util
_spec = importlib.util.spec_from_file_location('build_roster_lib', os.path.join(HERE, 'build_roster.py'))
_saved = sys.argv; sys.argv = ['build_roster.py', ROOT]
BR = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(BR)
sys.argv = _saved
HOUSE_URL, SENATE_URL = BR.HOUSE_URL, BR.SENATE_URL
FAILS, PASSES = [], []


def ok(cond, what):
    (PASSES if cond else FAILS).append(what)
    print(('  ok   ' if cond else '  FAIL ') + what)


# ------------------------------------------------------------------ stand-in official lists
def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def house_xml(cong, members, vacant):
    """members: dicts b,n,st,d,party,sworn; vacant: list of (st,d). Official MemberData.xml layout."""
    rows = []
    for st, d, m in sorted([(x['st'], x['d'], x) for x in members] + [(st, d, None) for st, d in vacant], key=lambda t: (t[0], t[1])):
        code = ('AQ' if st == 'AS' else st) + d
        if m is None:
            rows.append('<member><statedistrict>%s</statedistrict><member-info><namelist/><bioguideID/><lastname/><firstname/>'
                        '<official-name/><party/><caucus/><state postal-code="%s"><state-fullname>%s</state-fullname></state>'
                        '<district>%s</district></member-info><committee-assignments/><predecessor-info cause="R"><pred-lastname>X</pred-lastname>'
                        '</predecessor-info></member>' % (code, st, BR.STN[st], d))
            continue
        first, last = m['n'].split(' ', 1)[0], m['n'].split(' ')[-1]
        rows.append('<member><statedistrict>%s</statedistrict><member-info><namelist>%s, %s</namelist><bioguideID>%s</bioguideID>'
                    '<lastname>%s</lastname><firstname>%s</firstname><middlename/><sort-name>%s,%s</sort-name><suffix/><courtesy>Rep.</courtesy>'
                    '<prior-congress>%d</prior-congress><official-name>%s</official-name><formal-name>Rep. %s of %s</formal-name>'
                    '<party>%s</party><caucus>%s</caucus><state postal-code="%s"><state-fullname>%s</state-fullname></state>'
                    '<district>%s</district><townname>Town</townname><office-building>RHOB</office-building><office-room>1</office-room>'
                    '<office-zip>20515</office-zip><office-zip-suffix>0001</office-zip-suffix><phone>(202) 225-0000</phone>'
                    '<elected-date date="20261103">November 3, 2026</elected-date><sworn-date date="%s">x</sworn-date></member-info>'
                    '<committee-assignments><committee comcode="AG00" rank="1"/><subcommittee subcomcode="AG15" rank="1"/></committee-assignments></member>'
                    % (code, esc(last), esc(first), m['b'], esc(last), esc(first), esc(last.upper()), esc(first.upper()), cong - 1, esc(m['n']),
                       esc(last), BR.STN[st], m['party'], m['party'], st, BR.STN[st], 'At Large' if d == '00' else d, m.get('sworn') or '20270103'))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<MemberData publish-date="January 3, 2027"><title-info><congress-num>%d</congress-num>'
            '<congress-text>%dth Congress</congress-text><session>1</session><majority>R</majority><minority>D</minority></title-info>'
            '<members>%s</members><committees><committee type="standing" comcode="AG00"><committee-fullname>Agriculture</committee-fullname>'
            '<ratio><majority>29</majority><minority>25</minority></ratio></committee></committees></MemberData>\n' % (cong, cong, ''.join(rows)))


def senate_xml(senators):
    rows = []
    for s in sorted(senators, key=lambda x: (x['st'], x['n'])):
        first, last = s['n'].split(' ', 1)[0], s['n'].split(' ', 1)[-1]
        rows.append('<member><member_full>%s (%s-%s)</member_full><last_name>%s</last_name><first_name>%s</first_name><party>%s</party>'
                    '<state>%s</state><address>1 Senate Office Building Washington DC 20510</address><phone>(202) 224-0000</phone>'
                    '<email>https://www.senate.gov/</email><website>https://www.senate.gov/</website><class>Class II</class>'
                    '<bioguide_id>%s</bioguide_id><leadership_position/></member>'
                    % (esc(s['n']), s['party'], s['st'], esc(last), esc(first), s['party'], s['st'], s['b']))
    return '<?xml version="1.0" encoding="UTF-8"?>\n<contact_information>%s<last_updated>Sunday, January 3, 2027</last_updated></contact_information>\n' % ''.join(rows)


def lists_today(root):
    """The official lists as they read today, rebuilt from the page (members who resigned are vacant seats)."""
    page = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    _, _, C = BR.sq_block(page, "const CONG = JSON.parse('")
    _, _, V = BR.obj_block(page, 'const VACANT = ')
    _, _, G = BR.obj_block(page, 'const GONE=')
    party = json.load(open(os.path.join(root, 'data', 'congress.json'), encoding='utf-8'))['docs']['party']['data']
    house = [{'b': r['b'], 'n': r['n'], 'st': r['st'], 'd': r['g'][2:], 'party': party[r['b']], 'sworn': '20250103'}
             for r in C if r['c'] == 'H' and r['b'] not in G]
    vac = [(BR.ABBR[g[:2]], g[2:]) for g in V] + [(r['st'], r['g'][2:]) for r in C if r['c'] == 'H' and r['b'] in G]
    senate = [{'b': r['b'], 'n': r['n'], 'st': r['st'], 'party': party[r['b']]} for r in C if r['c'] == 'S']
    return house, vac, senate


BR.ABBR = {v: k for k, v in BR.FIPS.items()}


def lists_120(house, vac, senate):
    """A made-up 120th Congress with the usual kinds of change. Returns (house, vac, senate, expectations)."""
    h = copy.deepcopy(house); s = copy.deepcopy(senate); exp = {}
    by = lambda st, d: next(x for x in h if x['st'] == st and x['d'] == d)
    # 1. three retirements replaced by newcomers, one at-large
    for i, (st, d) in enumerate([('WY', '00'), ('OH', '09'), ('CA', '12')]):
        x = by(st, d); exp.setdefault('retired', []).append(x['b'])
        x.update({'b': 'Z9%05d' % (i + 1), 'n': 'Newcomer%d Member' % (i + 1), 'sworn': '20270103'})
    exp['newcomers'] = ['Z900001', 'Z900002', 'Z900003']
    # 2. a House member moves to the Senate (replacing a retiring senator of the same state); their House seat gets a newcomer
    for x in h:
        if x['st'] == 'MI':
            mover = x; break
    old_sen = next(y for y in s if y['st'] == 'MI')
    exp['to_senate'] = mover['b']; exp['retired'].append(old_sen['b'])
    s.remove(old_sen); s.append({'b': mover['b'], 'n': mover['n'], 'st': 'MI', 'party': mover['party']})
    mover.update({'b': 'Z900004', 'n': 'Newcomer4 Member', 'sworn': '20270103'}); exp['newcomers'].append('Z900004')
    # 3. redistricting renumbers two returning Texas members
    a, b = by('TX', '07'), by('TX', '09'); a['d'], b['d'] = '09', '07'; exp['renumbered'] = {a['b']: '4809', b['b']: '4807'}
    # 4. vacancies: old ones filled, one new one
    for st, d in list(vac):
        h.append({'b': 'Z8%05d' % len(h), 'n': 'Filled %s%s' % (st, d), 'st': st, 'd': d, 'party': 'R', 'sworn': '20270103'})
    vac = [('NY', '21')]; y = by('NY', '21'); h.remove(y); exp['vacant'] = ['3621']; exp['retired'].append(y['b'])
    # 5. a party change, and a senator listed as ID
    z = by('PA', '01'); z['party'] = 'I'; exp['party'] = {z['b']: 'I'}
    w = next(y for y in s if y['st'] == 'VT'); w['party'] = 'ID'; exp['party'][w['b']] = 'I'
    return h, vac, s, exp


# ------------------------------------------------------------------ fake network
class Net:
    def __init__(self):
        self.pages, self.down, self.seen = {}, False, []

    def urlopen(self, req, timeout=None):
        u = req.full_url if hasattr(req, 'full_url') else req
        self.seen.append(u)
        if self.down: raise urllib.error.URLError('network down (test)')
        if u not in self.pages: raise urllib.error.HTTPError(u, 404, 'Not Found', {}, io.BytesIO(b''))
        body = self.pages[u].encode()

        class R(io.BytesIO):
            status = 200
            def __enter__(s): return s
            def __exit__(s, *a): return False
        return R(body)


NET = Net()
urllib.request.urlopen = NET.urlopen
import time as _time
_time.sleep = lambda s: None


def run(script, args, now):
    """Run a repo script in-process with the fake network. -> (exit code, parsed JSON lines)."""
    os.environ['WYS_NOW'] = now
    buf = io.StringIO(); code = 0
    old = sys.argv; sys.argv = [script] + args
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(os.path.join(HERE, script), run_name='__main__')
    except SystemExit as e:
        code = e.code or 0
    except Exception as e:
        code = 'crash: %r' % e
    finally:
        sys.argv = old
    outs = []
    for line in buf.getvalue().splitlines():
        try: outs.append(json.loads(line))
        except Exception: pass
    if not outs and buf.getvalue().strip():
        try: outs.append(json.loads(buf.getvalue()))
        except Exception: outs.append({'raw': buf.getvalue()[-400:]})
    return code, outs


def snap(root):
    return {f: open(os.path.join(root, f), 'rb').read() for f in BR.FILES + ['data/rolls.json']}


def page_state(root):
    page = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    _, _, C = BR.sq_block(page, "const CONG = JSON.parse('")
    _, _, V = BR.obj_block(page, 'const VACANT = ')
    _, _, G = BR.obj_block(page, 'const GONE=')
    _, _, N = BR.obj_block(page, 'const NEWPH=')
    num = int(re.search(r'/\*CONG-NUM:(\d+)\*/', page).group(1))
    cj = json.load(open(os.path.join(root, 'data', 'congress.json'), encoding='utf-8'))['docs']
    return {'num': num, 'C': {r['b']: r for r in C}, 'V': V, 'G': G, 'N': N, 'docs': cj}


def house_roll_xml(n, date, votes, question='On Passage', speaker=False):
    """A House roll call in the Clerk's EVS layout. votes: {bioguide: 'Yea'|'Nay'|'Not Voting'|name}"""
    rec = ''.join('<recorded-vote><legislator name-id="%s" party="R" state="XX" role="legislator">M</legislator><vote>%s</vote></recorded-vote>' % (b, v)
                  for b, v in votes.items())
    if speaker:
        tot = '<totals-by-candidate><candidate>Name A</candidate><candidate-total>%d</candidate-total></totals-by-candidate>' % len(votes)
    else:
        c = lambda k: sum(1 for v in votes.values() if v == k)
        tot = ('<totals-by-vote><totals-by-party-header/><yea-total>%d</yea-total><nay-total>%d</nay-total><present-total>0</present-total>'
               '<not-voting-total>%d</not-voting-total></totals-by-vote>' % (c('Yea'), c('Nay'), c('Not Voting')))
    return ('<?xml version="1.0"?><rollcall-vote><vote-metadata><majority>R</majority><congress>120th</congress><session>1st</session>'
            '<chamber>U.S. House of Representatives</chamber><rollcall-num>%d</rollcall-num><legis-num>H RES 1</legis-num>'
            '<vote-question>%s</vote-question><vote-type>YEA-AND-NAY</vote-type><vote-result>Passed</vote-result>'
            '<action-date>%s</action-date><action-time time-etz="14:00">2:00 PM</action-time><vote-desc>Test vote</vote-desc>'
            '<vote-totals>%s</vote-totals></vote-metadata><vote-data>%s</vote-data></rollcall-vote>' % (n, question, date, tot, rec))


# ------------------------------------------------------------------ the rehearsal
def main():
    work = tempfile.mkdtemp(prefix='wys-jan3-')
    BR.copy_page(ROOT, work)
    os.makedirs(os.path.join(work, 'scripts'), exist_ok=True)
    shutil.copy2(os.path.join(ROOT, 'data', 'rolls.json'), os.path.join(work, 'data', 'rolls.json'))
    fx = os.path.join(work, 'fixtures'); os.makedirs(fx)
    h119, v119, s119 = lists_today(ROOT)
    h120, v120, s120, exp = lists_120(h119, v119, s119)
    files = {'house119': house_xml(119, h119, v119), 'senate119': senate_xml(s119), 'house120': house_xml(120, h120, v120), 'senate120': senate_xml(s120)}
    for k, v in files.items():
        open(os.path.join(fx, k + '.xml'), 'w', encoding='utf-8').write(v)
    print('stand-in lists in', fx)
    # parsing the stand-in lists gives back exactly the page's roster (the parser reads the official layout correctly)
    hn, hh, hv = BR.parse_house(files['house119'])
    ok(hn == 119 and len(hh) == len(h119) and len(hv) == len(v119), 'House list parses: %d members, %d vacant, Congress %d' % (len(hh), len(hv), hn))
    ok(any(x['st'] == 'AS' for x in hh), 'American Samoa written as AQ is read as AS')
    ok({x['b']: x['party'] for x in BR.parse_senate(files['senate120'])}.get(exp['to_senate']) and
       {x['b']: x['party'] for x in BR.parse_senate(files['senate120'])}[next(b for b, p in exp['party'].items() if p == 'I' and b not in {y['b'] for y in h120})] == 'I',
       'senator listed as ID is read as I')
    p, w = BR.check_lists(hh, hv, BR.parse_senate(files['senate119']))
    ok(not p, "today's lists pass every seat check (%s)" % ('; '.join(p) or 'filled or vacant, 435 + 6 delegates, 2 senators per state'))

    R = work
    NET.pages = {HOUSE_URL: files['house119'], SENATE_URL: files['senate119']}
    print('\nJan 2 to Jan 3, 2027 (page shows the 119th Congress)')
    before = snap(R)
    NET.seen.clear(); c, o = run('build_roster.py', [R], '2027-01-02T23:17:00Z')
    ok(c == 0 and 'up to date' in json.dumps(o) and not NET.seen and snap(R) == before, 'Jan 2: nothing to do, no requests')
    c, o = run('build_roster.py', [R], '2027-01-03T16:17:00Z')
    ok(c == 0 and 'up to date' in json.dumps(o) and snap(R) == before, 'Jan 3, 11:17 a.m. Eastern (before noon): still the 119th, nothing written')
    c, o = run('build_roster.py', [R], '2027-01-03T17:17:00Z')
    ok(c == 0 and 'still shows the 119th' in json.dumps(o) and snap(R) == before, 'Jan 3 after noon, Clerk list not updated yet: waits, nothing written')
    NET.down = True
    c, o = run('build_roster.py', [R], '2027-01-03T18:17:00Z')
    NET.down = False
    ok(c == 0 and 'try again next hour' in json.dumps(o) and snap(R) == before, 'network down: nothing written, tries again next hour')
    bad = re.sub(r'<member><statedistrict>OH05</statedistrict>.*?</member>', '', files['house120'].replace('<congress-num>120', '<congress-num>120'), count=1, flags=re.S)
    NET.pages = {HOUSE_URL: bad, SENATE_URL: files['senate119']}
    c, o = run('build_roster.py', [R], '2027-01-03T19:17:00Z')
    ok(c == 0 and 'OH-5' in json.dumps(o) and snap(R) == before, 'Clerk list missing a seat (OH-5): refused, nothing written')

    # votes on the old Congress side
    NET.pages = {}
    NET.seen.clear(); c, o = run('update_votes.py', [R], '2027-01-02T12:17:00Z')
    menu = [u for u in NET.seen if 'vote_menu' in u]
    ok(c == 0 and menu and menu[0].endswith('vote_menu_119_2.xml'), 'Jan 2: vote updater reads the 119th Congress 2nd session (%s)' % (menu[0].rsplit('/', 1)[-1] if menu else 'none'))
    c, o = run('update_votes.py', [R], '2027-01-03T19:17:00Z')
    ok(c == 0 and 'waiting' in json.dumps(o), 'Jan 3 after noon, roster not switched yet: vote updater waits')

    print('\nJan 3, 3:17 p.m. Eastern: Clerk list says 120th; Senate list not updated yet')
    NET.pages = {HOUSE_URL: files['house120'], SENATE_URL: files['senate119']}
    c, o = run('build_roster.py', [R], '2027-01-03T20:17:00Z')
    st = page_state(R)
    ok(c == 0 and 'switched' in o[-1], 'switch ran: %s' % (json.dumps(o[-1])[:300]))
    ok(st['num'] == 120, 'page marked as the 120th Congress')
    ok(all(b in st['C'] and st['C'][b]['c'] == 'H' and st['C'][b]['p'] == {} for b in exp['newcomers']), 'new House members on the roster with no record yet')
    ok(all(st['C'][b]['g'] == g for b, g in exp['renumbered'].items()) and all(st['C'][b]['r'] for b in exp['renumbered']),
       'renumbered Texas members moved seats and kept their records')
    ok(set(st['V']) == set(exp['vacant']), 'vacant seats now %s (old FL-20/TX-23 entries cleared)' % sorted(st['V'].values()))
    ok(st['G'] == {}, 'resigned-members list cleared')
    fresh_ids = set(exp['newcomers']) | {b for b in st['C'] if b.startswith('Z8')}
    ok(set(st['N']) == fresh_ids, 'photos queued for the %d new members (4 newcomers, 3 filled vacancies)' % len(fresh_ids))
    ok(st['C']['Z900001']['g'] == '5600' and st['C']['Z900001']['st'] == 'WY', 'at-large seat (WY) stored as 5600')
    ok(all(r['g'] == BR.FIPS[r['st']] + '00' for r in st['C'].values() if r['st'] in BR.TERR), 'delegates (DC, PR, GU, VI, AS, MP) kept on FIPS+00 seats')
    ok(st['docs']['att_H']['data']['n'] == 0 and st['docs']['att_H']['data']['from'] == '2027-01-03' and st['docs']['att_S']['data']['m'] == {},
       'attendance restarted on Jan 3, 2027')
    ok(st['docs']['party']['data'][next(iter(exp['party']))] == 'I', 'party change picked up')
    ok(exp['to_senate'] not in st['C'] and any(r['st'] == 'MI' and r['c'] == 'S' and r['b'] in {y['b'] for y in s119} for r in st['C'].values()),
       'Senate side still old (list not updated yet); the member leaving the House for the Senate is off until it is')
    probs, notes = BR.verify(R)
    ok(not probs, 'rebuilt page passes all checks: ' + ('; '.join(probs) or '; '.join(notes)))

    print('\nvotes after the switch')
    NET.pages = {HOUSE_URL: files['house120'], SENATE_URL: files['senate119']}
    members = [b for b, r in st['C'].items() if r['c'] == 'H' and r['st'] not in BR.TERR]
    NET.pages['https://clerk.house.gov/evs/2027/roll001.xml'] = house_roll_xml(1, '03-Jan-2027', {b: 'Name A' for b in members}, 'Election of the Speaker', speaker=True)
    NET.pages['https://clerk.house.gov/evs/2027/roll002.xml'] = house_roll_xml(2, '03-Jan-2027', {b: ('Yea' if i % 3 else 'Nay') if i % 50 else 'Not Voting' for i, b in enumerate(members)})
    c, o = run('update_votes.py', [R], '2027-01-03T23:17:00Z')
    st = page_state(R)
    aH = st['docs']['att_H']['data']
    ok(c == 0, 'vote updater did not crash on the Election of the Speaker (%s)' % json.dumps(o)[:200])
    ok(aH['rolls'] == [2] and aH['n'] == 1 and aH['m'].get('Z900001') == [0, 1], 'roll 2 counted, new member Z900001 has 1 vote, speaker vote skipped')
    rolls = json.load(open(os.path.join(R, 'data', 'rolls.json'), encoding='utf-8'))['docs']
    ok('H-2027-2' in rolls and 'H-2027-1' not in rolls, 'rolls.json has H-2027-2 only')
    ok(st['docs']['latest_H']['data']['roll'] == 2, 'latest House vote is the new roll 2')

    print('\nJan 3, 4:17 p.m. Eastern: Senate list updated')
    NET.pages.update({SENATE_URL: files['senate120']})
    c, o = run('build_roster.py', [R], '2027-01-03T21:17:00Z')
    st = page_state(R)
    ok(c == 0 and 'caught_up' in o[-1], 'settling run caught up the Senate: %s' % json.dumps(o[-1])[:200])
    ok(st['C'][exp['to_senate']]['c'] == 'S' and st['C'][exp['to_senate']]['r'] == {}, 'House member now listed as senator (new Senate record)')
    ok(not any(b in st['C'] for b in exp['retired']), 'retired members gone from the roster')
    ok(st['docs']['att_H']['data']['n'] == 1, 'attendance kept (not reset again)')
    probs, notes = BR.verify(R, *[BR.parse_house(files['house120'])[i] for i in (1, 2)], BR.parse_senate(files['senate120']))
    ok(not probs, 'page matches the 120th lists exactly and passes all checks' + (': ' + '; '.join(probs) if probs else ''))
    before = snap(R)
    c, o = run('build_roster.py', [R], '2027-01-03T22:17:00Z')
    ok(c == 0 and 'matches the official lists' in json.dumps(o) and snap(R) == before, 'next hour: nothing changes')
    NET.seen.clear(); c, o = run('build_roster.py', [R], '2027-02-02T10:17:00Z')
    ok(c == 0 and not NET.seen and snap(R) == before, 'Feb 2: settled, no requests')

    print('\ndry-run mode on the stand-in lists (writes only to a temp folder)')
    real = snap(ROOT)
    out = os.path.join(work, 'dry')
    p = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'build_roster.py'), ROOT, '--dry-run', '--house', os.path.join(fx, 'house120.xml'),
                        '--senate', os.path.join(fx, 'senate120.xml'), '--out', out], capture_output=True, text=True)
    res = json.loads(p.stdout) if p.stdout.strip().startswith('{') else {}
    ok(p.returncode == 0 and res.get('ok'), 'dry run against the 120th stand-in lists: %s' % (res.get('problems') or res.get('stopped') or p.stderr[-300:] or 'ok'))
    p = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'build_roster.py'), ROOT, '--dry-run', '--house', os.path.join(fx, 'house119.xml'),
                        '--senate', os.path.join(fx, 'senate119.xml'), '--out', out + '119'], capture_output=True, text=True)
    res = json.loads(p.stdout) if p.stdout.strip().startswith('{') else {}
    ok(p.returncode == 0 and res.get('ok'), "dry run against today's (119th) lists, switched as if new: %s" % (res.get('problems') or res.get('stopped') or 'ok'))
    ok(snap(ROOT) == real, 'real page files untouched')

    print('\n%d passed, %d failed. Work folder: %s' % (len(PASSES), len(FAILS), work))
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
