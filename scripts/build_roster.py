"""Where You Stand: switch the member roster to a new Congress, from the official lists.

Runs every hour (in update.yml) but only does something when a new Congress has started
(noon Eastern on Jan 3 of every odd year, e.g. the 120th Congress on Jan 3, 2027) and the page still shows the old one.

Sources (official only):
  House:  https://clerk.house.gov/xml/lists/MemberData.xml   (must already say the new Congress number)
  Senate: https://www.senate.gov/general/contact_information/senators_cfm.xml
What it changes:
  index.html          the embedded roster (CONG), the Congress number marker, vacant House seats (VACANT),
                      the resigned-members list (GONE), photos for new members (NEWPH, public-domain photos from
                      unitedstates/images) and the embedded party/attendance snapshot (CG)
  data/congress.json  party for every member; attendance restarts for the new Congress
  scripts/people.json the names the headline search uses
  ZIP lookup          if data/districts/cd<N>_zip.b64 exists (built by scripts/build_zip_cd.py), the page's ZIP-to-district
                      table is swapped for it, so ZIP lookups use the new Congress's district lines
  District map        if data/districts/cds<N>.json exists (built by scripts/build_cd120_shapes.py), the map shapes (CDS) of
                      the states it covers (AL, CA, FL, LA, NC, OH, TN, TX, UT for the 120th) are swapped for its shapes; the
                      other states keep theirs. It is used only if it has exactly one shape for every seat of each state it covers.
Returning members keep their voting record. New members start with no record ("no key votes yet"),
which fills in from their first roll calls.

Timeline on a switch day:
  * Before noon Eastern on Jan 3 nothing happens. After that, each hourly run reads the Clerk's list; until it says the
    new Congress number, the run writes nothing ("will try again next hour"). A run that can't reach a list also writes
    nothing and the next hour tries again.
  * When the Clerk's list has switched, the roster is rebuilt from both lists. Every House seat must be listed (filled or
    vacant), every state must have its full number of seats, no state more than 2 senators. The rebuilt page is then
    checked (all inline scripts parse, every district on the map has a member or is marked vacant, the page matches the
    lists) before anything is saved.
  * Until Jan 31 the hourly run keeps comparing the page with the official lists and catches up (for example when the
    Senate list is updated hours after the House list, or a member is sworn in late). Attendance is not reset again.

Usage:
  python3 -I scripts/build_roster.py [ROOT]                 hourly run (default; behavior described above)
  python3 -I scripts/build_roster.py [ROOT] --simulate      today's lists, writes nothing, prints the diff
  python3 -I scripts/build_roster.py [ROOT] --dry-run [--house FILE] [--senate FILE] [--out DIR] [--now ISO]
      Full switch rehearsal: copies the page files to DIR (a new temp folder by default), runs the whole switch there
      against today's official lists (or the saved FILEs), treating them as the next Congress, then checks the result.
      Never touches ROOT. Exit code 1 if any check fails. Setting WYS_ROSTER_DRY_RUN=1 does the same.
  --now 2027-01-03T18:00Z (or WYS_NOW) sets the clock, for tests.
"""
import datetime as dt, gzip, base64, html, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request

ARGV = sys.argv[1:]


def opt(name):
    if name in ARGV:
        i = ARGV.index(name)
        if i + 1 < len(ARGV):
            return ARGV[i + 1]
    return None


_vals = {opt(k) for k in ('--house', '--senate', '--out', '--now')}
ROOT = next((a for a in ARGV if not a.startswith('--') and a not in _vals), '.')
SIM = '--simulate' in ARGV
FORCE = '--force-test' in ARGV   # testing only: write into ROOT even though no new Congress has started
DRY = '--dry-run' in ARGV or os.environ.get('WYS_ROSTER_DRY_RUN') == '1'
HOUSE_URL = 'https://clerk.house.gov/xml/lists/MemberData.xml'
SENATE_URL = 'https://www.senate.gov/general/contact_information/senators_cfm.xml'
UA = {'User-Agent': 'WhereYouStand/1.0 (nonpartisan voter guide)'}
FIPS = {'AL': '01', 'AK': '02', 'AZ': '04', 'AR': '05', 'CA': '06', 'CO': '08', 'CT': '09', 'DE': '10', 'DC': '11', 'FL': '12', 'GA': '13', 'HI': '15',
        'ID': '16', 'IL': '17', 'IN': '18', 'IA': '19', 'KS': '20', 'KY': '21', 'LA': '22', 'ME': '23', 'MD': '24', 'MA': '25', 'MI': '26', 'MN': '27',
        'MS': '28', 'MO': '29', 'MT': '30', 'NE': '31', 'NV': '32', 'NH': '33', 'NJ': '34', 'NM': '35', 'NY': '36', 'NC': '37', 'ND': '38', 'OH': '39',
        'OK': '40', 'OR': '41', 'PA': '42', 'RI': '44', 'SC': '45', 'SD': '46', 'TN': '47', 'TX': '48', 'UT': '49', 'VT': '50', 'VA': '51', 'WA': '53',
        'WV': '54', 'WI': '55', 'WY': '56', 'AS': '60', 'GU': '66', 'MP': '69', 'PR': '72', 'VI': '78'}
TERR = {'DC', 'PR', 'GU', 'VI', 'AS', 'MP'}
# House seats per state, 2020 apportionment (in force for the 118th-122nd Congresses, 2023-2033). Delegates: 1 each.
SEATS = {'AL': 7, 'AK': 1, 'AZ': 9, 'AR': 4, 'CA': 52, 'CO': 8, 'CT': 5, 'DE': 1, 'FL': 28, 'GA': 14, 'HI': 2, 'ID': 2, 'IL': 17, 'IN': 9, 'IA': 4,
         'KS': 4, 'KY': 6, 'LA': 6, 'ME': 2, 'MD': 8, 'MA': 9, 'MI': 13, 'MN': 8, 'MS': 4, 'MO': 8, 'MT': 2, 'NE': 3, 'NV': 4, 'NH': 2, 'NJ': 12,
         'NM': 3, 'NY': 26, 'NC': 14, 'ND': 1, 'OH': 15, 'OK': 5, 'OR': 6, 'PA': 17, 'RI': 2, 'SC': 7, 'SD': 1, 'TN': 9, 'TX': 38, 'UT': 4, 'VT': 1,
         'VA': 11, 'WA': 10, 'WV': 2, 'WI': 8, 'WY': 1, 'DC': 1, 'PR': 1, 'GU': 1, 'VI': 1, 'AS': 1, 'MP': 1}
assert sum(v for k, v in SEATS.items() if k not in TERR) == 435
STN = {'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado', 'CT': 'Connecticut', 'DE': 'Delaware',
       'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia', 'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa',
       'KS': 'Kansas', 'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland', 'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota',
       'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey',
       'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma', 'OR': 'Oregon',
       'PA': 'Pennsylvania', 'RI': 'Rhode Island', 'SC': 'South Carolina', 'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah',
       'VT': 'Vermont', 'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming', 'AS': 'American Samoa',
       'GU': 'Guam', 'MP': 'Northern Mariana Islands', 'PR': 'Puerto Rico', 'VI': 'U.S. Virgin Islands'}
PARTIES = {'R', 'D', 'I'}
FILES = ['index.html', 'data/congress.json', 'scripts/people.json']   # everything a switch may rewrite


# ---------------------------------------------------------------- time
def now_utc():
    s = opt('--now') or os.environ.get('WYS_NOW')
    if s:
        t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    return dt.datetime.now(dt.timezone.utc)


def congress_start(c):
    """Terms begin at noon Eastern (17:00 UTC) on Jan 3 (20th Amendment)."""
    return dt.datetime(1789 + 2 * (c - 1), 1, 3, 17, 0, tzinfo=dt.timezone.utc)


def congress_on(t):
    c = 1 + (t.year - 1789) // 2
    if t < congress_start(c):
        c -= 1
    return c


def done(msg, code=0):
    print(json.dumps({'roster': msg}))
    sys.exit(code)


# ---------------------------------------------------------------- official lists
def get(u, tries=3):
    err = None
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read().decode('utf-8', 'replace')
        except Exception as e:  # network trouble: wait a little and try again; the next hourly run tries again anyway
            err = e
            if i + 1 < tries:
                time.sleep(15 * (i + 1))
    raise RuntimeError('%s: %s' % (u, err))


def tag(x, t):
    m = re.search(r'<%s(?:\s[^>]*)?>(.*?)</%s>' % (t, t), x, re.S)
    return html.unescape(m.group(1)).strip() if m else ''


def parse_house(hx):
    """-> (Congress number, members, vacant seats). The Clerk lists a vacant seat as a <member> with no bioguideID."""
    hnum = int(re.sub(r'\D', '', tag(hx, 'congress-num')) or 0)
    house, vac = [], []
    for m in re.findall(r'<member>(.*?)</member>', hx, re.S):
        sd = tag(m, 'statedistrict')
        st = {'AQ': 'AS'}.get(sd[:2], sd[:2]); d = sd[2:]   # the Clerk has written American Samoa as AQ
        b = tag(m, 'bioguideID')
        if not b:
            vac.append({'st': st, 'd': d})
            continue
        name = tag(m, 'official-name') or (tag(m, 'firstname') + ' ' + tag(m, 'lastname')).strip()
        house.append({'b': b, 'n': name, 'st': st, 'd': d, 'party': tag(m, 'party'),
                      'sworn': (re.search(r'<sworn-date date="(\d{8})"', m) or [None, ''])[1]})
    return hnum, house, vac


def parse_senate(sx):
    senate = []
    for m in re.findall(r'<member>(.*?)</member>', sx, re.S):
        b = tag(m, 'bioguide_id')
        if b:
            p = tag(m, 'party'); p = {'ID': 'I'}.get(p, p)
            senate.append({'b': b, 'n': (tag(m, 'first_name') + ' ' + tag(m, 'last_name')).strip(), 'st': tag(m, 'state'), 'party': p})
    return senate


def seat_d(st, d):
    """Clerk district ('00', 'AL', '7', '07') -> 2-digit district; delegates and at-large seats are '00'."""
    d = (d or '').strip().upper()
    return '00' if d in ('', '0', '00', 'AL', '98') else d.zfill(2)


def seat_g(st, d):
    return FIPS[st] + seat_d(st, d)   # page convention: delegates are FIPS+'00' too (REP_BY_G['1198'] covers DC's map shape)


def seat_label(st, d):
    d = seat_d(st, d)
    return '%s-%s' % (st, 'AL' if d == '00' else int(d))


def list_roster(house, vac, senate):
    return ({(x['b'], 'H', x['st'], seat_g(x['st'], x['d'])) for x in house} | {(x['b'], 'S', x['st'], None) for x in senate},
            {seat_g(x['st'], x['d']) for x in vac})


def check_lists(house, vac, senate):
    """-> (problems that stop the switch, warnings)."""
    probs, warn = [], []
    if len(house) < 425: probs.append('only %d House members listed' % len(house))
    if len(senate) < 98: probs.append('only %d senators listed' % len(senate))
    for x in house + vac + senate:
        if x['st'] not in FIPS: probs.append('unknown state %r' % x['st'])
    if probs:
        return probs, warn
    seats = {}
    for x in house:
        seats.setdefault((x['st'], seat_d(x['st'], x['d'])), []).append(x['n'])
    for x in vac:
        seats.setdefault((x['st'], seat_d(x['st'], x['d'])), []).append('(vacant)')
    for (st, d), who in sorted(seats.items()):
        if len(who) > 1: probs.append('%s listed %d times (%s)' % (seat_label(st, d), len(who), ', '.join(who)))
    for st, n in SEATS.items():
        want = {'00'} if n == 1 else {'%02d' % i for i in range(1, n + 1)}
        have = {d for (s, d) in seats if s == st}
        miss, extra = sorted(want - have), sorted(have - want)
        if miss: probs.append('%s seats not in the list: %s' % (st, ', '.join(seat_label(st, d) for d in miss)))
        if extra: probs.append('%s has seats that do not exist: %s' % (st, ', '.join(seat_label(st, d) for d in extra)))
    cnt = {}
    for s in senate:
        cnt[s['st']] = cnt.get(s['st'], 0) + 1
        if s['st'] in TERR: probs.append('senator listed for %s' % s['st'])
    probs += ['%s has %d senators' % (k, v) for k, v in cnt.items() if v > 2]
    warn += ['%s has %d senator(s) listed (seat vacant or list not updated yet)' % (k, cnt.get(k, 0)) for k in SEATS if k not in TERR and cnt.get(k, 0) < 2]
    ids = [x['b'] for x in house + senate]
    dup = sorted({b for b in ids if ids.count(b) > 1})
    if dup: probs.append('same member listed twice: ' + ', '.join(dup))
    bad = [b for b in ids if not re.fullmatch(r'[A-Z]\d{6}', b)]
    if bad: probs.append('odd bioguide ids: ' + ', '.join(bad[:5]))
    odd = sorted({'%s (%s)' % (x['n'], x['party']) for x in house + senate if x['party'] not in PARTIES})
    if odd: warn.append('party not R/D/I: ' + ', '.join(odd))
    if vac: warn.append('vacant House seats: ' + ', '.join(seat_label(x['st'], x['d']) for x in vac))
    return probs, warn


# ---------------------------------------------------------------- page helpers
def js_sq_end(s, i):
    """Index of the closing quote of the JS single-quoted string whose first character is s[i]."""
    while True:
        c = s[i]
        if c == '\\': i += 2; continue
        if c == "'": return i
        i += 1


def sq_decode(x):
    return json.loads(re.sub(r"\\(.)", lambda m: m.group(1) if m.group(1) in "'\\" else '\\' + m.group(1), x))


def sq_encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('\\', '\\\\').replace("'", "\\'")


def sq_block(page, prefix):
    """(start, end, value) of the JSON.parse('...') string that follows prefix."""
    i = page.index(prefix) + len(prefix)
    j = js_sq_end(page, i)
    return i, j, sq_decode(page[i:j])


def obj_block(page, prefix):
    """(start, end, value) of the {...} object literal (valid JSON) that follows prefix."""
    i = page.index(prefix) + len(prefix)
    val, j = json.JSONDecoder().raw_decode(page, i)
    return i, j, val


def zip_districts(b64):
    """All district codes in an encoded ZIP table (its 'CD' line), and the number of runs in that line."""
    t = gzip.decompress(base64.b64decode(b64)).decode()
    line = next((l for l in t.split('\n') if l.startswith('CD')), '')
    vals = [e.split('=', 1)[1] for e in line[3:].split(',') if '=' in e]
    return {g for v in vals for g in v.split('/')}, len(vals)


# ---------------------------------------------------------------- the switch itself
def build(root, house, vac, senate, want, fresh, today):
    """Rewrite the page files under root for Congress `want`. fresh=True: a new Congress (attendance restarts, GONE clears);
    fresh=False: catching up during the settling window (records and attendance kept). Returns a summary."""
    HTML = os.path.join(root, 'index.html')
    page = open(HTML, encoding='utf-8').read()
    i, j, old = sq_block(page, "const CONG = JSON.parse('")
    byb = {r['b']: r for r in old}
    new, added, kept, moved = [], [], 0, []
    sworn = {h['b']: h['sworn'] for h in house}

    def take(b, n, c):
        nonlocal kept
        o = byb.get(b)
        if o and o.get('c') == c:
            kept += 1
            return dict(o), False
        r = dict(o) if o else {'b': b, 'n': n}
        r.update({'p': {}, 'r': {}}); r.pop('f', None); r.pop('lim', None)
        s = sworn.get(b) or ''
        r['new'] = '%s-%s-%s' % (s[:4], s[4:6], s[6:]) if len(s) == 8 else today
        added.append(r)
        return r, True

    for s in senate:
        r, _ = take(s['b'], s['n'], 'S'); r.update({'c': 'S', 'st': s['st'], 'g': None}); new.append(r)
    for h in sorted(house, key=lambda x: (x['st'], seat_d(x['st'], x['d']))):
        r, is_new = take(h['b'], h['n'], 'H')
        g = seat_g(h['st'], h['d'])
        if not is_new and r.get('g') != g: moved.append('%s %s -> %s' % (r['n'], r.get('g'), g))
        r.update({'c': 'H', 'st': h['st'], 'g': g}); new.append(r)
    newb = {x['b'] for x in new}
    gone = [r for r in old if r['b'] not in newb]
    page = page[:i] + sq_encode(new) + page[j:]

    vacant = {seat_g(x['st'], x['d']): seat_label(x['st'], x['d']) + ' (vacant)' for x in vac}
    a, b, oldvac = obj_block(page, 'const VACANT = ')
    page = page[:a] + json.dumps(vacant, ensure_ascii=False) + page[b:]
    if fresh:
        a, b, _ = obj_block(page, 'const GONE=')
        page = page[:a] + '{}' + page[b:]
    a, b, newph = obj_block(page, 'const NEWPH=')
    if fresh: newph = {}
    newph = {k: v for k, v in newph.items() if k in newb}
    newph.update({r['b']: 'https://unitedstates.github.io/images/congress/225x275/%s.jpg' % r['b'] for r in added})
    page = page[:a] + json.dumps(newph) + page[b:]
    if re.search(r'/\*CONG-NUM:\d+\*/', page):
        page = re.sub(r'/\*CONG-NUM:\d+\*/', '/*CONG-NUM:%d*/' % want, page, count=1)
    else:
        page = page.replace("const CONG = JSON.parse(", '/*CONG-NUM:%d*/const CONG = JSON.parse(' % want, 1)

    # party for every member; on a new Congress attendance restarts
    nowz = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    party = {x['b']: x['party'] for x in house + senate}
    st0 = congress_start(want)
    att = {k: {'from': st0.strftime('%Y-%m-%d'), 'to': st0.strftime('%Y-%m-%d'), 'm': {}, 'n': 0, 'rolls': [], 'cong': want, 'yr': st0.year}
           for k in ('att_H', 'att_S')}
    CF = os.path.join(root, 'data', 'congress.json')
    C = json.load(open(CF, encoding='utf-8')); docs = C['docs']
    docs['party'] = {'data': party, 'updated': nowz}
    if fresh:
        for k in att: docs[k] = {'data': att[k], 'updated': nowz}
    C['exported'] = nowz
    # the same in the page's embedded snapshot (used when the data file can't be loaded)
    a, b, CG = sq_block(page, "const CG=JSON.parse('")
    CG['party'] = party
    if fresh: CG.update(att)
    CG['updated'] = nowz
    page = page[:a] + sq_encode(CG) + page[b:]
    open(HTML, 'w', encoding='utf-8').write(page)
    with open(CF, 'w', encoding='utf-8') as f:
        json.dump(C, f, separators=(',', ':'), ensure_ascii=False)

    # headline search names
    PF = os.path.join(root, 'scripts', 'people.json')
    P = json.load(open(PF, encoding='utf-8')); rows = P['rows']
    drop = {r['st'] + '|' + r['n'] for r in gone}
    rows = [x for x in rows if not (x[4] == 1 and x[0] in drop)]
    have_keys = {x[0] for x in rows}
    for r in new:
        k = r['st'] + '|' + r['n']
        if k not in have_keys: rows.append([k, r['n'], r['st'], STN[r['st']], 1]); have_keys.add(k)
    P['rows'] = rows
    with open(PF, 'w', encoding='utf-8') as f:
        json.dump(P, f, separators=(',', ':'), ensure_ascii=False)
    return {'congress': want, 'members': len(new), 'house': len(house), 'senate': len(senate), 'returning': kept,
            'new': [r['n'] + ' (' + r['c'] + '-' + r['st'] + ')' for r in added],
            'leaving': [r['n'] + ' (' + r['c'] + '-' + r['st'] + ')' for r in gone],
            'district_changes': moved, 'vacant': sorted(vacant.values()), 'vacant_before': sorted(oldvac.values())}


def apply_staged_zip(root, cong):
    """Swap in data/districts/cd<cong>_zip.b64 (the ZIP table for that Congress's district lines) if it exists and differs."""
    f = os.path.join(root, 'data', 'districts', 'cd%d_zip.b64' % cong)
    if not os.path.exists(f):
        return 'no staged ZIP table for the %dth Congress (data/districts/cd%d_zip.b64); ZIP lookup keeps its current district lines' % (cong, cong)
    new = open(f, encoding='ascii').read().strip()
    try:
        cds, runs = zip_districts(new)
    except Exception as e:
        return 'staged ZIP table %s is unreadable (%s); not used' % (f, e)
    if runs < 10000 or len(cds) < 430:
        return 'staged ZIP table %s looks incomplete (%d runs, %d districts); not used' % (f, runs, len(cds))
    HTML = os.path.join(root, 'index.html')
    page = open(HTML, encoding='utf-8').read()
    m = re.search(r'const ZIPB64="([^"]*)"', page)
    if not m:
        return 'ZIPB64 not found in index.html'
    if m.group(1) == new:
        return 'ZIP table already uses the %dth Congress district lines' % cong
    page = page[:m.start(1)] + new + page[m.end(1):]
    page = re.sub(r'(nationwide ZIP lookup \(Census 2020 ZCTA crosswalks, )\d+th Congress', r'\g<1>%dth Congress' % cong, page, count=1)
    open(HTML, 'w', encoding='utf-8').write(page)
    return 'ZIP table switched to the %dth Congress district lines' % cong


def staged_shapes(root, cong):
    """-> (shapes, None) from data/districts/cds<cong>.json if it is complete, else (None, reason)."""
    f = os.path.join(root, 'data', 'districts', 'cds%d.json' % cong)
    if not os.path.exists(f):
        return None, 'no staged district shapes for the %dth Congress (data/districts/cds%d.json); the map keeps its current district lines' % (cong, cong)
    try:
        new = json.load(open(f, encoding='utf-8'))['cds']
    except Exception as e:
        return None, 'staged district shapes %s are unreadable (%s); not used' % (f, e)
    code = {v: k for k, v in FIPS.items()}
    states = sorted({code.get(g[:2], '?') for g in new})
    bad = [g for g, v in new.items() if not (isinstance(v, dict) and isinstance(v.get('d'), str) and v['d'].startswith('M')
           and isinstance(v.get('c'), list) and len(v['c']) == 2 and all(isinstance(n, (int, float)) for n in v['c']))]
    for st in states:
        if st not in SEATS or SEATS[st] < 2:
            bad.append('state %s' % st); continue
        want = {FIPS[st] + '%02d' % d for d in range(1, SEATS[st] + 1)}
        have = {g for g in new if g[:2] == FIPS[st]}
        if have != want:
            bad.append('%s: missing %s, extra %s' % (st, sorted(want - have)[:5], sorted(have - want)[:5]))
    if bad or not new:
        return None, 'staged district shapes %s are incomplete (%s); not used' % (f, '; '.join(bad[:6]) or 'empty')
    return new, '%d districts in %s' % (len(new), ', '.join(states))


def apply_staged_shapes(root, cong):
    """Swap the map shapes (CDS) of the states in data/districts/cds<cong>.json for its shapes, if it is complete."""
    new, why = staged_shapes(root, cong)
    if new is None:
        return why
    HTML = os.path.join(root, 'index.html')
    page = open(HTML, encoding='utf-8').read()
    try:
        i, j, cds = sq_block(page, "const CDS = JSON.parse('")
    except ValueError:
        return 'CDS not found in index.html'
    pre = {g[:2] for g in new}
    merged = {g: new.get(g, v) for g, v in cds.items() if g in new or g[:2] not in pre}   # keep the page's order
    merged.update({g: v for g, v in new.items() if g not in merged})
    if merged == cds:
        return 'district map already uses the %dth Congress lines (%s)' % (cong, why)
    open(HTML, 'w', encoding='utf-8').write(page[:i] + sq_encode(merged) + page[j:])
    return 'district map switched to the %dth Congress lines (%s)' % (cong, why)


# ---------------------------------------------------------------- checks on a rebuilt page
NODE_CHECK = r"""
const fs=require('fs'); const p=fs.readFileSync(process.argv[2],'utf8'); const out={errors:[]};
const re=/<script(\s[^>]*)?>([\s\S]*?)<\/script>/g; let m, n=0;
while((m=re.exec(p))){ n++; const a=m[1]||''; if(/type=["'](application\/(ld\+)?json|text\/template)/.test(a)) continue;
  try{ new Function(m[2]); }catch(e){ out.errors.push('inline script '+n+': '+e.message); } }
out.scripts=n;
function grab(start,end){ const i=p.indexOf(start); if(i<0) throw new Error('missing '+start); const j=p.indexOf(end,i); return p.slice(i,j+end.length); }
try{
  const src=[grab('const CONG = JSON.parse(',"');"),grab('const VACANT = ','};'),grab('const GONE=','};'),grab('const NEWPH=','};'),
             grab('const CG=JSON.parse(',"');"),grab('const CDS = JSON.parse(',"');")].join('\n');
  const r=new Function(src+'\nreturn {CONG,VACANT,GONE,NEWPH,CG,CDS};')();
  const H=r.CONG.filter(x=>x.c==='H'), S=r.CONG.filter(x=>x.c==='S');
  const REP={}; H.filter(x=>x.g).forEach(x=>REP[x.g]=x); const dc=r.CONG.find(x=>x.st==='DC'); if(dc) REP['1198']=dc;
  out.house=H.length; out.senate=S.length; out.vacant=Object.keys(r.VACANT).length; out.newph=Object.keys(r.NEWPH).length;
  out.cds_without_member=Object.keys(r.CDS).filter(g=>!REP[g]&&!r.VACANT[g]);
  out.vacant_but_filled=Object.keys(r.VACANT).filter(g=>H.some(x=>x.g===g));
  out.party_missing=r.CONG.filter(x=>!(r.CG.party||{})[x.b]).map(x=>x.n);
  out.gone_not_on_roster=Object.keys(r.GONE).filter(b=>!r.CONG.some(x=>x.b===b));
}catch(e){ out.errors.push('roster data: '+e.message); }
console.log(JSON.stringify(out));
"""


def verify(root, house=None, vac=None, senate=None):
    """Checks a (rebuilt) page folder. -> (problems, notes)."""
    probs, notes = [], []
    page = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    try:
        _, _, C = sq_block(page, "const CONG = JSON.parse('")
        _, _, V = obj_block(page, 'const VACANT = ')
    except Exception as e:
        return ['page data unreadable: %s' % e], notes
    H = [r for r in C if r['c'] == 'H']; S = [r for r in C if r['c'] == 'S']
    gs = [r['g'] for r in H]
    if len(gs) != len(set(gs)): probs.append('two members on one House seat')
    if set(gs) & set(V): probs.append('seat both filled and marked vacant: %s' % sorted(set(gs) & set(V)))
    if len(H) + len(V) != 441: probs.append('%d House members + %d vacant = %d seats, expected 441' % (len(H), len(V), len(H) + len(V)))
    for st, n in SEATS.items():
        k = sum(1 for g in gs + list(V) if g and g[:2] == FIPS[st])
        if k != n: probs.append('%s: %d seats on the page, expected %d' % (st, k, n))
    sc = {}
    for r in S: sc[r['st']] = sc.get(r['st'], 0) + 1
    if any(v > 2 for v in sc.values()) or any(k in TERR for k in sc): probs.append('bad senator counts %s' % sc)
    for r in C:
        if r['st'] not in FIPS: probs.append('bad state %r for %s' % (r['st'], r['n']))
        if r['c'] == 'H' and (not r['g'] or r['g'][:2] != FIPS.get(r['st'])): probs.append('bad seat %r for %s' % (r['g'], r['n']))
    if house is not None:   # the page says exactly what the official lists say
        want_r, want_v = list_roster(house, vac, senate)
        got = {(r['b'], r['c'], r['st'], r['g']) for r in C}
        if want_r != got: probs.append('page roster differs from the lists: %d missing, %d extra' % (len(want_r - got), len(got - want_r)))
        if set(V) != want_v: probs.append('vacant seats differ from the Clerk list')
        pm = json.load(open(os.path.join(root, 'data', 'congress.json'), encoding='utf-8'))['docs']['party']['data']
        wrong = [x['n'] for x in house + senate if pm.get(x['b']) != x['party']]
        if wrong: probs.append('party wrong for %s' % wrong[:5])
    m = re.search(r'const ZIPB64="([^"]*)"', page)
    try:
        cds, runs = zip_districts(m.group(1))
        norm = {(g[:2] + '00' if g.endswith('98') else g) for g in cds}
        orphan = sorted(g for g in norm if g not in set(gs) and g not in V)
        if orphan: probs.append('ZIP table has districts with no member and no vacancy: %s' % orphan[:10])
        notes.append('ZIP table: %d runs, %d districts, all with a member or a vacancy' % (runs, len(cds)) if not orphan else 'ZIP table: %d runs' % runs)
    except Exception as e:
        probs.append('ZIP table unreadable: %s' % e)
    try:
        CF = json.load(open(os.path.join(root, 'data', 'congress.json'), encoding='utf-8'))
        for k in ('att_H', 'att_S', 'party'): CF['docs'][k]['data']
        json.load(open(os.path.join(root, 'scripts', 'people.json'), encoding='utf-8'))['rows']
    except Exception as e:
        probs.append('data file problem: %s' % e)
    node = shutil.which('node')
    if not node:
        notes.append('node not found; inline scripts not checked')
    else:
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
            f.write(NODE_CHECK)
        try:
            out = subprocess.run([node, f.name, os.path.join(root, 'index.html')], capture_output=True, text=True, timeout=300)
            res = json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else {'errors': [out.stderr[-500:]]}
        finally:
            os.unlink(f.name)
        probs += res.get('errors', [])
        if res.get('cds_without_member'): probs.append('map districts with no member and no vacancy: %s' % res['cds_without_member'][:10])
        if res.get('vacant_but_filled'): probs.append('map districts marked vacant but filled: %s' % res['vacant_but_filled'])
        if res.get('party_missing'): probs.append('no party in the embedded snapshot for %s' % res['party_missing'][:5])
        if res.get('house') is not None and res['house'] != len(H): probs.append('browser reads %s House members, expected %d' % (res['house'], len(H)))
        notes.append('browser check: %s inline scripts parse; roster reads as %s House, %s Senate, %s vacant; every map district has a member or a vacancy'
                     % (res.get('scripts'), res.get('house'), res.get('senate'), res.get('vacant')))
    return probs, notes


def copy_page(src, dst):
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(dst, f)), exist_ok=True)
        shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
    d = os.path.join(src, 'data', 'districts')
    if os.path.isdir(d):
        shutil.copytree(d, os.path.join(dst, 'data', 'districts'), dirs_exist_ok=True)


def roster_of(page):
    _, _, C = sq_block(page, "const CONG = JSON.parse('")
    _, _, V = obj_block(page, 'const VACANT = ')
    return {(r['b'], r['c'], r['st'], r['g']) for r in C}, set(V)


# ---------------------------------------------------------------- main
def main():
    now = now_utc()
    today = now.strftime('%Y-%m-%d')
    page = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    mk = re.search(r'/\*CONG-NUM:(\d+)\*/', page)
    have = int(mk.group(1)) if mk else 119
    want = congress_on(now)

    if DRY:
        out = opt('--out') or tempfile.mkdtemp(prefix='wys-roster-dryrun-')
        os.makedirs(out, exist_ok=True)
        copy_page(ROOT, out)
        try:
            hf, sf = opt('--house'), opt('--senate')
            hx = open(hf, encoding='utf-8').read() if hf else get(HOUSE_URL)
            sx = open(sf, encoding='utf-8').read() if sf else get(SENATE_URL)
        except Exception as e:
            done('dry run: could not read the official lists (%s); pass saved copies with --house FILE --senate FILE' % e, 1)
        hnum, house, vac = parse_house(hx); senate = parse_senate(sx)
        target = max(have + 1, hnum)
        probs, warn = check_lists(house, vac, senate)
        res = {'dry_run': True, 'out': out, 'lists_say_congress': hnum, 'page_had': have, 'switched_to': target, 'warnings': warn}
        if probs:
            res['stopped'] = probs; res['ok'] = False
            print(json.dumps(res, indent=1, ensure_ascii=False)); sys.exit(1)
        res['summary'] = build(out, house, vac, senate, target, True, today)
        res['zip'] = apply_staged_zip(out, target)
        res['shapes'] = apply_staged_shapes(out, target)
        if 'incomplete' in res['shapes'] or 'unreadable' in res['shapes']:
            vp_shapes = [res['shapes']]
        else:
            vp_shapes = []
        vp, notes = verify(out, house, vac, senate)
        vp += vp_shapes
        # the hourly job runs again an hour later; with the same lists it must find nothing to change
        if roster_of(open(os.path.join(out, 'index.html'), encoding='utf-8').read()) != list_roster(house, vac, senate):
            vp.append('a second run would change the roster again')
        res['checks'] = notes; res['problems'] = vp; res['ok'] = not vp
        print(json.dumps(res, indent=1, ensure_ascii=False))
        sys.exit(0 if not vp else 1)

    fresh = want > have or FORCE
    settling = (not fresh and want == have and congress_start(have) <= now < dt.datetime(congress_start(have).year, 2, 1, tzinfo=dt.timezone.utc))
    if not fresh and not settling and not SIM:
        if have >= 120:
            print(json.dumps({'zip': apply_staged_zip(ROOT, have), 'shapes': apply_staged_shapes(ROOT, have)}))
        done('up to date (%dth Congress)' % have)
    if FORCE: want = have + 1

    try:
        hx = get(HOUSE_URL)
        hnum, house, vac = parse_house(hx)
        if hnum < want and fresh and not SIM and not FORCE:
            done('House list still shows the %dth Congress; will try again next hour' % hnum)
        sx = get(SENATE_URL)
    except RuntimeError as e:
        done('could not read an official list (%s); nothing written, will try again next hour' % e)
    senate = parse_senate(sx)
    probs, warn = check_lists(house, vac, senate)
    if probs:
        done('stopped, nothing written: ' + '; '.join(probs))

    if settling and not SIM:
        C = json.load(open(os.path.join(ROOT, 'data', 'congress.json'), encoding='utf-8'))
        pm = C['docs'].get('party', {}).get('data', {})
        if roster_of(page) == list_roster(house, vac, senate) and all(pm.get(x['b']) == x['party'] for x in house + senate):
            print(json.dumps({'zip': apply_staged_zip(ROOT, have), 'shapes': apply_staged_shapes(ROOT, have)}))
            done('up to date (%dth Congress; matches the official lists)' % have)

    tmp = tempfile.mkdtemp(prefix='wys-roster-')
    try:
        copy_page(ROOT, tmp)
        summary = build(tmp, house, vac, senate, want, fresh, today)
        summary['warnings'] = warn
        summary['zip'] = apply_staged_zip(tmp, want)
        summary['shapes'] = apply_staged_shapes(tmp, want)
        if SIM:
            print(json.dumps({'simulate': summary}, indent=1, ensure_ascii=False)); return
        vp, notes = verify(tmp, house, vac, senate)
        if vp:
            done('stopped, nothing written: the rebuilt page failed its checks: ' + '; '.join(vp))
        for f in FILES:
            shutil.copy2(os.path.join(tmp, f), os.path.join(ROOT, f))
        summary['checks'] = notes
        print(json.dumps({'switched' if fresh else 'caught_up': summary}, ensure_ascii=False))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
