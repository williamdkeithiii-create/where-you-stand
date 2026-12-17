#!/usr/bin/env python3
"""Builds data/app.json, the small file the phone app's own first screen reads.

The app's first screen (app/www) works without the website: type a ZIP, see your
House member and two senators with their record grade, party, class year, phone
and website, and turn on vote alerts. Everything it needs comes from this file.
It also carries the state and local layer for the same ZIP: the governor (with the
Said vs Done grade where one is published), state senators and representatives
(name, party, official page), and mayors of the 50 largest cities. Mayor grades
come from data/local/mayors.json (the same Said vs. Done cards the site shows; "gr" for a
graded mayor, "gs": "Not enough record" where the record is too thin). Grades for state
lawmakers are not published yet; the app shows "Grade coming" and picks a grade up from
data/state_grades.json as soon as that file has one.
Only free parts go in here (grades and contact details). Voting records, the Said vs
Done promise list, campaign money and headlines stay on the site, behind the paywall.

Sources (all already in the repo, nothing fetched):
  index.html          roster (CONG), contacts (CT), class year (CLS), vacant seats,
                      members who left (GONE), lawmaking grades (CG_GRADES),
                      websites (CSOC), ZIP-to-district table (ZIPB64, ZPFX_S)
  data/congress.json  attendance (att_H, att_S) and party, refreshed hourly
  index.html          governors (GOVS) and their Said vs Done grades, state lawmakers
                      (LEGN, LEGP, LOW), the 50 largest cities (CITIES)
  data/state_grades.json (optional) grades for state lawmakers and mayors:
      {"legislators": {"<district key>|<name>": {"g": "B", "pct": 84}},
       "mayors": {"<City>|<ST>": {"g": "B", "pct": 84}}, "rule": "<how the grade is made>"}
      District keys are the site's: U or L, then state FIPS and district, e.g. U06024.

Grade = the site's own formula (index.html recGrade and window.WYS_ONE):
  attendance score = clamp(100 - 4 x missed %), lawmaking Above/Meets/Below = 100/75/40,
  funding score from data/funding.json (scripts/build_funding.py),
  one_grade(): the same four checks for every official (Said vs. Done x2; shows up, lawmaking, funding x1),
  averaged over the checks present, then A 90+, B 80+, C 70+, D 60+, else F.

Run:  python3 scripts/build_app_home.py            (writes data/app.json)
      python3 scripts/build_app_home.py --www      (also copies it into app/www for the bundled offline copy)
"""
import json, os, re, sys, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def js_string(s, i, quote):
    """Read a JS string literal whose body starts at s[i]; return (text, index after closing quote)."""
    out = []
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == '\\':
            nx = s[i + 1]
            if nx == 'u':
                out.append(chr(int(s[i + 2:i + 6], 16))); i += 6; continue
            if nx == 'x':
                out.append(chr(int(s[i + 2:i + 4], 16))); i += 4; continue
            out.append({'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', '0': '\0'}.get(nx, nx))
            i += 2; continue
        if ch == quote:
            return ''.join(out), i + 1
        out.append(ch); i += 1
    raise ValueError('unterminated string')


def parse_literal(s, marker):
    """Value after `marker` in index.html: JSON.parse('...'), a quoted string, or an object literal."""
    p = s.find(marker)
    if p < 0:
        raise KeyError(marker)
    p += len(marker)
    while s[p] in ' =\t\n':
        p += 1
    if s.startswith('/*', p):
        p = s.index('*/', p) + 2
    if s.startswith("JSON.parse(", p):
        q = s[p + 11]
        txt, _ = js_string(s, p + 12, q)
        return json.loads(txt)
    if s[p] in '"\'':
        txt, _ = js_string(s, p + 1, s[p])
        return txt
    val, _ = json.JSONDecoder().raw_decode(s, p)
    return val


def letter(pct):
    return 'A' if pct >= 90 else 'B' if pct >= 80 else 'C' if pct >= 70 else 'D' if pct >= 60 else 'F'


# One grade for every elected official (Will, Dec 15, 2026): the same four checks, same weights, same scale
# at every level. Weights set by the Current Hue agency: Said vs. Done x2 (40%), shows up, lawmaking and
# who funds them x1 (20% each). Graded on the checks that have data; funding alone never makes a grade.
# Must match window.WYS_ONE in index.html.
ONE_W = {'said': 2, 'show': 1, 'law': 1, 'fund': 1}
ONE_RULE = ('One grade for every official, from Congress to city council, on the same four checks: Said vs. Done (40%), '
            'shows up (20%), lawmaking (20%) and who funds them (20%). Graded on the checks that have data; the rest say '
            '"not checked yet". A check counts only once there is enough record: 5 testable promises for Said vs. Done and '
            '50 recorded votes for shows up; until then it says "not enough record yet", and an official with no check '
            'that counts shows "Grade coming". Funding alone never makes a grade. A 90+, B 80+, C 70+, D 60+.')
MIN_VOTES = 50  # shows up counts only from 50 recorded votes (agency, Dec 16, 2026)


def one_grade(checks):
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    c = {k: v for k, v in (checks or {}).items() if k in ONE_W and num(v)}
    if not any(k in c for k in ('said', 'show', 'law')):
        return None
    tot = 0.0   # plain left-to-right adding in the site's order (Python 3.12's sum() rounds differently from JS)
    for k in ('said', 'show', 'law', 'fund'):
        if k in c:
            tot = tot + c[k] * ONE_W[k]
    pct = int(tot / sum(ONE_W[k] for k in c) + 0.5)   # JS Math.round
    return {'g': letter(pct), 'pct': pct}


def rec_grade(att_pair, law_label, fund=None):
    """Congress: shows up, lawmaking and who funds them (Said vs. Done for Congress isn't checked yet)."""
    m = None
    if att_pair and att_pair[1]:
        m = round(1000 * att_pair[0] / att_pair[1]) / 10
    nv = att_pair[1] if att_pair else 0
    att = None if (m is None or nv < MIN_VOTES) else max(0, min(100, 100 - 4 * m))
    lg = law_label.split(' ')[0] if law_label else None
    law = {'Above': 100, 'Meets': 75, 'Below': 40}.get(lg)
    o = one_grade({'show': att, 'law': law, 'fund': fund})   # funding: data/funding.json
    if not o:
        return None
    out = {'g': o['g'], 'pct': o['pct'], 'm': None if att is None else m, 'lg': lg}
    if isinstance(fund, (int, float)): out['f'] = fund
    return out


GOV_HOLD = ['Kansas']  # owner hold: "Grade coming" until re-checked (same list as the site)


def party_letter(p):
    p = (p or '').strip()
    if not p:
        return ''
    if p.startswith('Democrat') or p in ('D', 'DFL'):
        return 'D'
    if p.startswith('Republican') or p == 'R':
        return 'R'
    if p.startswith('Independent') or p == 'I':
        return 'I'
    return p[:20]


def name_key(n):
    """Same as the page's mayNameKey: lower case, no parentheses, no middle initials."""
    n = re.sub(r'\([^)]*\)', ' ', str(n or '').lower())
    return ' '.join(w for w in n.split() if not re.fullmatch(r'[a-z]\.', w))


def ok_grade(x):
    if not isinstance(x, dict):
        return None
    g, pct = x.get('g') or x.get('grade'), x.get('pct')
    if isinstance(pct, (int, float)) and 0 <= pct <= 100:
        return {'g': letter(int(pct + 0.5)), 'pct': int(pct + 0.5)}
    if isinstance(g, str) and g in ('A', 'B', 'C', 'D', 'F'):
        return {'g': g}
    return None


def state_local(html):
    """Governors, state lawmakers by district, and big-city mayors."""
    try:
        extra = json.load(open(os.path.join(ROOT, 'data', 'state_grades.json'), encoding='utf-8'))
    except FileNotFoundError:
        extra = {}
    except Exception as e:
        print('data/state_grades.json not usable:', e, file=sys.stderr)
        extra = {}
    leg_gr = extra.get('legislators') or {}
    city_gr = extra.get('mayors') or {}
    try:   # mayor Said vs. Done cards the page shows (only independently checked cards are in this file)
        mj = json.load(open(os.path.join(ROOT, 'data', 'local', 'mayors.json'), encoding='utf-8'))
    except FileNotFoundError:
        mj = {}
    except Exception as e:
        print('data/local/mayors.json not usable:', e, file=sys.stderr)
        mj = {}
    may = mj.get('cities') or {}
    may_rule = mj.get('rule') or '' if may else ''

    i = html.find('const NAME_BY_ABBR')
    names = dict(re.findall(r"([A-Z]{2}):'([^']+)'", html[i:i + 1500]))
    svd = {g['st']: g for g in parse_literal(html, 'var G=')}
    gov = {}
    for r in parse_literal(html, 'const GOVS'):
        ab, nm = r['st'], r['governor']
        x = svd.get(names.get(ab))
        o = {'n': nm}
        if x and x.get('name') == nm:
            o['p'] = party_letter(x.get('party'))
            if x.get('st') not in GOV_HOLD and isinstance(x.get('pct'), (int, float)):
                o['gr'] = one_grade({'said': x['pct']})
        gov[ab] = o

    legn = parse_literal(html, 'const LEGN=')
    legp = parse_literal(html, 'const LEGP=')
    leg = {}
    for key, txt in legn.items():
        info = legp.get(key)
        info = info if isinstance(info, list) else [info] if info else []
        rows = []
        for nm in [x.strip() for x in txt.split(';') if x.strip()]:
            p = next((x for x in info if x and x.get('n') == nm), None)
            row = [nm, party_letter(p.get('p')) if p else '', (p.get('u') or '') if p and str(p.get('u', '')).startswith('https://') else '']
            gr = ok_grade(leg_gr.get(key + '|' + nm))
            if gr:
                row.append(gr)
            while row and row[-1] == '':
                row.pop()
            rows.append(row)
        leg[key] = rows

    i = html.find('const LOW=')
    low = dict(re.findall(r"'(\d{2})':'([^']+)'", html[i:html.find(';', i)]))

    cities = []
    for c in parse_literal(html, 'const CITIES='):
        m = c.get('mayor') or ''
        if c.get('next') and c.get('nextFrom'):
            import datetime as _dt
            if _dt.date.today().isoformat() >= c['nextFrom']:
                m = c['next']
        o = {'c': c['city'], 'st': c['st'], 'm': m}
        if c.get('next') and m != c.get('next'):
            o['next'] = {'n': c['next'], 'from': c['nextFrom']}
        if c.get('councilUrl', '').startswith('https://'):
            o['u'] = c['councilUrl']
        gr = ok_grade(city_gr.get(c['city'] + '|' + c['st']))
        mc = may.get(c['city'] + '|' + c['st'])
        if mc and name_key(mc.get('name')) == name_key(m):   # the page's mayor card (data/local/mayors.json), current mayor only
            if mc.get('status') == 'graded' and isinstance(mc.get('pct'), (int, float)):
                gr = one_grade({'said': mc['pct']})
            elif mc.get('status') == 'not_enough_record':
                gr = None
                o['gs'] = 'Not enough record'
        if gr:
            o['gr'] = gr
        cities.append(o)
    return {'gov': gov, 'leg': leg, 'low': low, 'cities': cities,
            'local_rule': 'State lawmakers, city councils and county boards: Grade coming, on the same four checks.'}


def build():
    html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    cong = parse_literal(html, 'const CONG')
    ct = parse_literal(html, 'const CT')
    cls = parse_literal(html, 'const CLS')
    vacant = parse_literal(html, 'const VACANT')
    gone = parse_literal(html, 'const GONE')
    grades = parse_literal(html, 'window.CG_GRADES')
    csoc = parse_literal(html, 'const CSOC')
    zipb64 = parse_literal(html, 'const ZIPB64')
    zpfx = parse_literal(html, 'ZPFX_S')

    # attendance and party: hourly data file first, inline copy as fallback
    inline_cg = None
    att = {'H': {}, 'S': {}}
    party = {}
    att_meta = {}
    try:
        docs = json.load(open(os.path.join(ROOT, 'data', 'congress.json'), encoding='utf-8'))['docs']
        for ch in 'HS':
            d = docs['att_' + ch]['data']
            att[ch] = d.get('m') or {}
            att_meta[ch] = {'from': d.get('from'), 'to': d.get('to'), 'n': d.get('n')}
        party = docs['party']['data'] or {}
    except Exception as e:  # keep going on the inline copy
        print('congress.json not usable, using index.html copy:', e, file=sys.stderr)
        p = html.find('CG=JSON.parse(')
        inline_cg = json.loads(js_string(html, p + 15, html[p + 14])[0])
        for ch in 'HS':
            att[ch] = (inline_cg.get('att_' + ch) or {}).get('m') or {}
        party = inline_cg.get('party') or {}

    contact = {}
    hb = {'C': 'Cannon', 'L': 'Longworth', 'R': 'Rayburn'}
    sb = {'R': 'Russell', 'D': 'Dirksen', 'H': 'Hart'}
    for k, v in ct.get('H', {}).items():
        r, b, z, p = v.split('|')
        contact[k] = {'a': f'{r} {hb.get(b, b)} House Office Building, Washington, DC 20515-{z}', 'ph': f'(202) 225-{p}'}
    for k, v in ct.get('S', {}).items():
        a, p, cf, w = v
        r, b = a.split('|')
        contact[k] = {'a': f'{r} {sb.get(b, b)} Senate Office Building, Washington, DC 20510', 'ph': f'(202) 224-{p}',
                      'cf': ('https://' + cf) if cf else '', 'w': ('https://' + w) if w else ''}

    funding = {}
    try: funding = json.load(open(os.path.join(ROOT, 'data', 'funding.json'), encoding='utf-8'))['docs']['funding']['m']
    except Exception: pass
    members = {}
    for r in cong:
        k = r['b']
        c = contact.get(k, {})
        site = c.get('w') or ((csoc.get('m') or {}).get(k) or {}).get('s') or ''
        cy = (cls.get('m') or {}).get(k) or {}
        g = grades.get(k)
        m = {'n': r['n'], 'c': r['c'], 'st': r['st'], 'g': r.get('g'), 'p': party.get(k)}
        gr = rec_grade(att[r['c']].get(k), g and g.get('label'), (funding.get(k) or [None])[0])
        if gr:
            m['gr'] = gr
        elif isinstance((funding.get(k) or [None])[0], (int, float)):
            m['fs'] = (funding.get(k) or [None])[0]   # funding score with no record grade (e.g. delegates), same number the site shows
        if c.get('ph'):
            m['ph'] = c['ph']
        if c.get('a'):
            m['a'] = c['a']
        if c.get('cf'):
            m['cf'] = c['cf']
        if site:
            m['w'] = site
        if cy.get('y'):
            m['y'] = cy['y']
        if cy.get('since'):
            m['since'] = cy['since']
        if k in gone:
            m['gone'] = gone[k].get('t')
            if gone[k].get('ph'):
                m['ph'] = gone[k]['ph']
        members[k] = m

    out = {
        'v': 1,
        'built': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
        'note': 'Free parts only: grades and contact details. Full records live on whereyoustand.app.',
        'grade_rule': ONE_RULE + ' For Congress now: shows up (100 minus 4 x missed %), lawmaking (Above 100, Meets 75, Below 40) and who funds them (PAC money, small donors, home-state donors and lobby money tied to their committees, compared with their chamber); Said vs. Done for Congress is being built.',
        'att': att_meta,
        'law_src': 'https://thelawmakers.org/',
        'members': members,
        'vacant': vacant,
        'zip': zipb64,
        'zpfx': zpfx,
    }
    sl = state_local(html)
    out.update(sl)
    out['gov_rule'] = 'Governors and mayors are graded on Said vs. Done now (the share of promises from their first major address kept, partly kept counts half); their other three checks are being built. Fewer than 5 testable promises: Not enough record.'
    return out


def main():
    out = build()
    dst = os.path.join(ROOT, 'data', 'app.json')
    try:  # keep the old build time when nothing else changed, so the hourly run makes no empty commit
        old = json.load(open(dst, encoding='utf-8'))
        if {k: v for k, v in old.items() if k != 'built'} == {k: v for k, v in out.items() if k != 'built'}:
            out['built'] = old['built']
    except Exception:
        pass
    txt = json.dumps(out, separators=(',', ':'), ensure_ascii=False)
    open(dst, 'w', encoding='utf-8').write(txt)
    n = len(out['members']); graded = sum(1 for m in out['members'].values() if 'gr' in m)
    ng = sum(1 for g in out['gov'].values() if 'gr' in g)
    nl = sum(len(v) for v in out['leg'].values())
    print(f'data/app.json: {n} members, {graded} graded; {ng} of {len(out["gov"])} governors graded; {nl} state lawmakers; {len(out["cities"])} cities; {len(txt)//1024} KB')
    if '--www' in sys.argv:
        www = os.path.join(ROOT, 'app', 'www', 'app-data.json')
        open(www, 'w', encoding='utf-8').write(txt)
        print('copied to app/www/app-data.json')


if __name__ == '__main__':
    main()
