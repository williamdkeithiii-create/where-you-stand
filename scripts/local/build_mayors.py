#!/usr/bin/env python3
"""Mayor Said vs. Done cards -> data/local/mayors.json (what the page and data/app.json read).

Takes the researched mayor cards (one JSON file per city) and keeps ONLY cards with
"checked_independent": true. Cards that are held, or not yet checked by a second,
independent review, are left out, so those cities keep showing "Grade coming".

Same rules and scale as the governor report cards:
  grade = share of testable promises kept (partly kept and blocked count as in the
  governor rules: partly = half, blocked = kept, not_testable = not counted),
  A 90+, B 80+, C 70+, D 60+, F below 60. Fewer than 5 testable promises: "Not enough record".
The letter is always worked out from the percent here, the same way the page does for
governors, so a card's own letter never overrides the scale.

Output (data/local/mayors.json):
  {"rule": "...", "built": "YYYY-MM-DD",
   "cities": {"<City>|<ST>": {
      "city", "st", "name", "party", "term" (only where the mayor is leaving office),
      "status": "graded" | "not_enough_record",
      "grade", "pct"                          (graded only),
      "speech", "ssrc",                       (the address the promises come from, and its source)
      "p": [{"r": rating, "s": promise, "why": one sentence, "src": https source}]   (graded only)
      "n": testable promises, "total": promises found,
      "nr": "Not enough record. ..."          (not_enough_record only)
      "checked": "YYYY-MM-DD"                 (date of the independent check)
   }}}

Run: python3 scripts/local/build_mayors.py <folder with the mayor cards>
"""
import json, os, sys, glob, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RATINGS = {'kept', 'partly', 'broken', 'blocked', 'no_action_found', 'not_testable'}
SCORE = {'kept': 1, 'blocked': 1, 'partly': 0.5, 'broken': 0, 'no_action_found': 0}
import re
def shown_name(n):
    """'Robert M. "Bobby" Dyer' -> 'Bobby Dyer', the name the city itself uses for the mayor"""
    m = re.match(r'^.*"([^"]+)".*?(\S+)$', n)
    return f'{m.group(1)} {m.group(2)}' if m else n

# a mayor leaving office: the card is labeled with the term it covers
TERM = {'Los Angeles|CA': '2022–2026 term, ended Dec 13, 2026', 'Long Beach|CA': '2022–2026 term, ends Dec 14, 2026'}
RULE = ('Mayor grade: Said vs. Done score, the share of testable promises kept from the first major address of the '
        "mayor's current term (partly kept counts half). A 90+, B 80+, C 70+, D 60+. Fewer than 5 testable promises: "
        'Not enough record.')


def letter(pct):
    return 'A' if pct >= 90 else 'B' if pct >= 80 else 'C' if pct >= 70 else 'D' if pct >= 60 else 'F'


def https(u):
    return isinstance(u, str) and u.startswith('https://') and ' ' not in u


def speech_short(s):
    s = (s or '').split(' (')[0].strip()
    if ', ' in s:
        s = s.replace(', ', ' of ', 1)
    return s[0].lower() + s[1:] if s[:5] in ('First', 'Inaug') else s


def build(folder):
    out, notes = {}, []
    for f in sorted(glob.glob(os.path.join(folder, '*.json'))):
        try:
            c = json.load(open(f, encoding='utf-8'))
        except Exception as e:
            notes.append(f'{os.path.basename(f)}: not readable ({e}), skipped'); continue
        if c.get('checked_independent') is not True:
            continue
        key = f"{c['city']}|{c['st']}"
        status = c.get('status')
        if status not in ('rated', 'not_enough_record'):
            notes.append(f'{key}: status {status!r}, skipped'); continue
        ps = c.get('p') or []
        bad = [x for x in ps if x.get('r') not in RATINGS or not https(x.get('src'))]
        if bad or not https(c.get('ssrc')):
            notes.append(f'{key}: rating or source not usable, skipped'); continue
        testable = [x for x in ps if x['r'] != 'not_testable']
        n = len(testable)
        o = {'city': c['city'], 'st': c['st'], 'name': shown_name(c['name']), 'party': c.get('party') or '',
             'speech': c.get('speech') or '', 'ssrc': c['ssrc'], 'n': n, 'total': len(ps),
             'checked': (c.get('check') or {}).get('date') or c.get('checked') or ''}
        if key in TERM:
            o['term'] = TERM[key]
        if n < 5:
            if status != 'not_enough_record':
                notes.append(f'{key}: only {n} testable promises but card says {status}; shown as Not enough record')
            tail = (f'only {len(ps)} specific, checkable promise{"s" if len(ps) != 1 else ""}'
                    + (f', and only {n} can be tested yet' if n != len(ps) else ''))
            o['status'] = 'not_enough_record'
            o['nr'] = (f"Not enough record. The {speech_short(c.get('speech'))} had {tail}. "
                       'The rules need at least 5 testable promises before a grade is given.')
        else:
            if status != 'rated':
                notes.append(f'{key}: {n} testable promises but card says {status}; skipped'); continue
            pct = int(100 * sum(SCORE[x['r']] for x in testable) / n + 0.5)
            if isinstance(c.get('pct'), (int, float)) and int(c['pct']) != pct:
                notes.append(f'{key}: card percent {c["pct"]} differs from the promises ({pct}); skipped'); continue
            o['status'] = 'graded'
            o['pct'] = pct
            o['grade'] = letter(pct)
            if c.get('grade') and c['grade'] != o['grade']:
                notes.append(f'{key}: card letter {c["grade"]} at {pct}% -> {o["grade"]} on the site scale')
            o['p'] = [{'r': x['r'], 's': x.get('t') or '', 'why': x.get('s') or '', 'src': x['src']} for x in ps]
        out[key] = o
    return {'rule': RULE, 'built': dt.date.today().isoformat(), 'cities': out}, notes


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    data, notes = build(sys.argv[1])
    dst = os.path.join(ROOT, 'data', 'local', 'mayors.json')
    open(dst, 'w', encoding='utf-8').write(json.dumps(data, ensure_ascii=False, indent=1) + '\n')
    for n in notes:
        print('note:', n)
    g = [k for k, v in data['cities'].items() if v['status'] == 'graded']
    r = [k for k, v in data['cities'].items() if v['status'] == 'not_enough_record']
    print(f'data/local/mayors.json: {len(g)} graded ({", ".join(g)}); {len(r)} not enough record ({", ".join(r)})')


if __name__ == '__main__':
    main()
