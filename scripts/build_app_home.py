#!/usr/bin/env python3
"""Builds data/app.json, the small file the phone app's own first screen reads.

The app's first screen (app/www) works without the website: type a ZIP, see your
House member and two senators with their record grade, party, class year, phone
and website, and turn on vote alerts. Everything it needs comes from this file.
Only free parts go in here (grades and contact details). Voting records, Said vs
Done, campaign money and headlines stay on the site, behind the paywall.

Sources (all already in the repo, nothing fetched):
  index.html          roster (CONG), contacts (CT), class year (CLS), vacant seats,
                      members who left (GONE), lawmaking grades (CG_GRADES),
                      websites (CSOC), ZIP-to-district table (ZIPB64, ZPFX_S)
  data/congress.json  attendance (att_H, att_S) and party, refreshed hourly

Record grade = the site's own formula (index.html recGrade):
  attendance score = clamp(100 - 4 x missed %), lawmaking Above/Meets/Below = 100/75/40,
  average of the parts present, then A 90+, B 80+, C 70+, D 60+, else F.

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


def rec_grade(att_pair, law_label):
    m = None
    if att_pair and att_pair[1]:
        m = round(1000 * att_pair[0] / att_pair[1]) / 10
    att = None if m is None else max(0, min(100, 100 - 4 * m))
    lg = law_label.split(' ')[0] if law_label else None
    law = {'Above': 100, 'Meets': 75, 'Below': 40}.get(lg)
    parts = [x for x in (att, law) if isinstance(x, (int, float))]
    if not parts:
        return None
    # JS Math.round rounds .5 up; Python round() rounds to even
    avg = sum(parts) / len(parts)
    pct = int(avg + 0.5)
    return {'g': letter(pct), 'pct': pct, 'm': m, 'lg': lg}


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

    members = {}
    for r in cong:
        k = r['b']
        c = contact.get(k, {})
        site = c.get('w') or ((csoc.get('m') or {}).get(k) or {}).get('s') or ''
        cy = (cls.get('m') or {}).get(k) or {}
        g = grades.get(k)
        m = {'n': r['n'], 'c': r['c'], 'st': r['st'], 'g': r.get('g'), 'p': party.get(k)}
        gr = rec_grade(att[r['c']].get(k), g and g.get('label'))
        if gr:
            m['gr'] = gr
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
        'grade_rule': 'Record grade: attendance (100 minus 4 x missed %) and lawmaking (Above 100, Meets 75, Below 40), averaged. A 90+, B 80+, C 70+, D 60+.',
        'att': att_meta,
        'law_src': 'https://thelawmakers.org/',
        'members': members,
        'vacant': vacant,
        'zip': zipb64,
        'zpfx': zpfx,
    }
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
    print(f'data/app.json: {n} members, {graded} graded, {len(txt)//1024} KB')
    if '--www' in sys.argv:
        www = os.path.join(ROOT, 'app', 'www', 'app-data.json')
        open(www, 'w', encoding='utf-8').write(txt)
        print('copied to app/www/app-data.json')


if __name__ == '__main__':
    main()
