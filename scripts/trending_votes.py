"""The vote behind every political trending story (used by scripts/trending_refresh.py every hour).

Source of truth: data/rolls.json, the House and Senate roll calls that scripts/update_votes.py copies from the
official records (clerk.house.gov, senate.gov) and checks member by member. Nothing here comes from news.

1. Stories that name a bill ("bill": ["H.R. 1520"]) get every recorded roll call on that bill, each time the
   refresh runs: the bill's own votes and the votes on resolutions that name it (rules, concurrence). A new vote on
   the bill shows up on its own, with no reminder. Hand-checked extra rolls go in "rolls_add".
   No roll call found -> the story says so plainly ("novote"); nothing is guessed.
2. Political news covered by 3+ straight-news outlets becomes a story on its own, only when an official roll call
   matches it exactly: the headline names the bill number, or the headline's tally (e.g. 344-74) equals a roll's
   official Yea-Nay count recorded within 3 days of the headline. More than one possible roll = no match.
   Its title and facts are written from the official record only.
3. check_rolls() recounts every roll from the member votes and refuses the story if the count differs from the
   official total, if a link is not an official House or Senate page, or if a member has no name.

Trending stories never count toward any grade: nothing here reads or writes a grade.
"""
import json, re
from collections import Counter
from datetime import datetime, timezone, timedelta
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import member_statements as MS

OFFICIAL = re.compile(r'^https://(clerk\.house\.gov|www\.senate\.gov)/')
CODES = {'Y', 'N', 'P', 'NV'}
WORD = {'Y': 'Yes', 'N': 'No', 'P': 'Present', 'NV': 'Did not vote'}
CH = {'H': 'House', 'S': 'Senate'}
# Bill numbers as headlines and records write them. A bare "S 12" is too common in ordinary text, so the Senate
# needs the dot ("S. 12") or a longer form.
BILL = re.compile(r'\b(H\.?\s?R\.?|H\.?\s?Res\.?|H\.?\s?J\.?\s?Res\.?|H\.?\s?Con\.?\s?Res\.?|S\.\s?|S\.?\s?Res\.?|S\.?\s?J\.?\s?Res\.?|S\.?\s?Con\.?\s?Res\.?|H\s+CON\s+RES\s+|H\s+RES\s+|H\s+J\s+RES\s+)\s?(\d{1,5})\b', re.I)
TALLY = re.compile(r'\b(\d{1,3})\s?[-–—]\s?(\d{1,3})\b')
STOP = set('that this with from have will after over into about their they what when were been than more says said vote votes voted passes passed house senate congress bill bills amid ahead could would week amid news just make made'.split())


def norm(b):
    """'H.R. 1520' / 'HR1520' / 'h r 1520' -> 'HR1520'."""
    return re.sub(r'[^A-Z0-9]', '', (b or '').upper())


def bills_in(text):
    return {norm(m.group(1)) + m.group(2) for m in BILL.finditer(text or '')}


def pretty(b):
    m = re.match(r'([A-Z]+)(\d+)$', norm(b))
    if not m:
        return b
    k = {'HR': 'H.R.', 'HRES': 'H.Res.', 'HJRES': 'H.J.Res.', 'HCONRES': 'H.Con.Res.', 'S': 'S.', 'SRES': 'S.Res.',
         'SJRES': 'S.J.Res.', 'SCONRES': 'S.Con.Res.'}.get(m.group(1), m.group(1))
    return k + ' ' + m.group(2)


def doc_bills(d):
    return ({norm(d.get('bill'))} | bills_in(d.get('title', ''))) - {''}


def rolls_for(bills, docs):
    want = {norm(b) for b in bills}
    return sorted([k for k, d in docs.items() if doc_bills(d) & want], key=lambda k: (docs[k]['date'], docs[k].get('time', ''), k))


def day_label(iso):
    d = datetime.fromisoformat(iso[:10])
    return d.strftime('%b ') + str(d.day) + d.strftime(', %Y')


# Stories that are not a vote by elected lawmakers. They show "No recorded vote" and why, never a guessed vote.
NOVOTE = {'court': 'This was a court ruling, not a vote by elected officials.',
          'executive': 'This was an executive order or action, not a vote by elected officials.',
          'agency': 'This was a decision by a government agency, not a vote by elected officials.'}


# Members who have left office since their votes: id -> [name, party, state, chamber] (data/former_members.json).
FORMER = {}


def load_former(path):
    try:
        FORMER.update({k: v for k, v in json.load(open(path))['members'].items()})
    except Exception:
        pass


def attach(s, docs, members):
    """Fill s['rolls'], s['cv'] (member -> one code per roll) and s['mem'] from the official record.

    A member who has since left office (no longer in the roster) keeps the name, party, state and chamber
    this story already recorded for them, with no grade, because their vote is still part of the record."""
    before = s.get('mem') or {}
    ids = []
    if s.get('bill'):
        ids = rolls_for(s['bill'], docs)
    for k in s.get('rolls_add') or []:
        if k in docs and k not in ids:
            ids.append(k)
    ids.sort(key=lambda k: (docs[k]['date'], docs[k].get('time', ''), k))
    if not ids:
        s.pop('rolls', None); s.pop('cv', None); s.pop('mem', None)
        if s.get('kind') in NOVOTE:
            s['novote'] = NOVOTE[s['kind']]
        elif s.get('bill') or s.get('rolls_add'):
            s['novote'] = 'No recorded roll-call vote on %s yet. When the House or Senate records one, it is added here on its own.' % ', '.join(pretty(b) for b in s.get('bill') or [])
        return
    s.pop('novote', None)
    rolls, cv, mem = [], {}, {}
    for i, k in enumerate(ids):
        d = docs[k]
        by = Counter()
        for b, v in d['vm'].items():
            cv.setdefault(b, [''] * len(ids))[i] = v
            p = (members.get(b) or {}).get('p') or (before.get(b) or FORMER.get(b) or ['', '?'])[1] or '?'
            by[p + v] += 1
        rolls.append({'id': k, 'ch': d['ch'], 'date': d['date'], 'time': d.get('time', ''), 'bill': d.get('bill', ''),
                      'what': d.get('title', ''), 'q': d.get('q', ''), 'res': d.get('res', ''), 'tot': d['tot'],
                      'by': {p: [by[p + 'Y'], by[p + 'N'], by[p + 'P'], by[p + 'NV']] for p in sorted({x[0] for x in by})},
                      'u': d['url']})
    for b in cv:
        m = members.get(b)
        if m:
            mem[b] = [m.get('n', ''), m.get('p', ''), m.get('st', ''), m.get('c', ''), m.get('g')]
        else:
            old = before.get(b) or FORMER.get(b) or ['', '', '', '']
            mem[b] = [old[0], old[1], old[2], old[3], None]
    s['rolls'], s['cv'], s['mem'] = rolls, cv, mem
    if s.get('auto'):
        last = rolls[-1]
        s['action'] = {'what': last['what'] or last['q'], 'date': last['date'],
                       's': '%s roll call %s, %s' % (CH[last['ch']], last['id'].split('-')[-1], day_label(last['date'])), 'u': last['u']}
        s['facts'] = [roll_fact(r) for r in rolls]


def bill_rx(bills):
    """'H.R. 1520' also matches 'HR 1520', 'H.R.1520' and 'H. R. 1520' in a statement title."""
    out = []
    for b in bills or []:
        m = re.match(r'([A-Za-z. ]+?)\s*(\d+)$', pretty(b))
        if m:
            letters = r'\.?\s*'.join(re.escape(c) for c in m.group(1).replace('.', '').replace(' ', ''))
            out.append(letters + r'\.?\s*' + m.group(2) + r'\b')
    return out


def said(s, st, members, now=None):
    """Each member's own words on this story, from their own official site (data/member_statements.json).
    s['said'][bioguide] = [{t,u,d,k}] for members whose site was read; a member missing from s['said'] is not checked yet.
    An item counts when it is on the member's own official site, dated inside the story's window, and names the bill
    or the story's subject (its 'must' words)."""
    s.pop('said', None)
    if not s.get('cv') or not st:
        return
    items, feeds = st.get('items') or {}, st.get('feeds') or {}
    pats = bill_rx(s.get('bill')) + ([s['must']] if s.get('must') else [])
    if not pats:
        return
    rx = re.compile('|'.join('(?:%s)' % p for p in pats), re.I)
    start = min([r['date'] for r in s.get('rolls') or []] + [s.get('d') or '9999'])
    lo = (datetime.strptime(start[:10], '%Y-%m-%d') - timedelta(days=3)).strftime('%Y-%m-%d')
    hi = s.get('until') or '9999'
    out = {}
    for b in s['cv']:
        f = feeds.get(b) or {}
        if not f.get('ok'):
            continue
        w = (members.get(b) or {}).get('w', '')
        hits = [x for x in items.get(b, []) if lo <= x['d'][:10] <= hi and rx.search(x['t']) and MS.same_site(x['u'], w)]
        out[b] = sorted(hits, key=lambda x: x['d'], reverse=True)[:2]
    if out:
        s['said'] = out


def check_said(s, members):
    """Every statement shown is the member's own, from their own official site, and marked for what it is."""
    bad = []
    for b, xs in (s.get('said') or {}).items():
        if b not in (s.get('cv') or {}):
            bad.append('%s has a statement but no recorded vote on this story' % b)
        w = (members.get(b) or {}).get('w', '')
        for x in xs:
            if not MS.same_site(x.get('u', ''), w):
                bad.append('%s: %s is not on their own official site' % (b, x.get('u')))
            if x.get('k') not in ('Statement', 'Video'):
                bad.append('%s: unknown kind %r' % (b, x.get('k')))
            if not x.get('t') or not re.match(r'\d{4}-\d\d-\d\d', x.get('d', '')):
                bad.append('%s: statement without a title or date' % b)
    return bad


def roll_fact(r):
    t = r['tot']
    nv = t.get('V', 0)
    x = 'On %s, the %s voted %d-%d%s. Question: %s%s. Result: %s.' % (
        day_label(r['date']), CH[r['ch']], t['Y'], t['N'], (', %d not voting' % nv) if nv else '', r['q'],
        (' (' + r['bill'] + ')') if r['bill'] else '', r['res'])
    src = ('Office of the Clerk, U.S. House, roll call ' if r['ch'] == 'H' else 'U.S. Senate, roll call vote ') + r['id'].split('-')[-1]
    return {'x': x, 's': src, 'u': r['u']}


def check_rolls(s, docs):
    bad = []
    rolls = s.get('rolls') or []
    cv, mem = s.get('cv') or {}, s.get('mem') or {}
    for i, r in enumerate(rolls):
        if docs and r.get('id') not in docs:
            bad.append('roll %s is not in the official roll file' % r.get('id'))
        if not OFFICIAL.match(r.get('u', '')):
            bad.append('roll %s link is not an official House or Senate page' % r.get('id'))
        c = Counter(v[i] for v in cv.values() if i < len(v) and v[i])
        t = r.get('tot') or {}
        if (c['Y'], c['N'], c['P'], c['NV']) != (t.get('Y'), t.get('N'), t.get('P'), t.get('V')):
            bad.append('roll %s recount %s does not equal the official total %s' % (r.get('id'), dict(c), t))
    for b, v in cv.items():
        if any(x and x not in CODES for x in v) or len(v) != len(rolls):
            bad.append('member %s has a bad vote list' % b)
        if not (mem.get(b) or [''])[0]:
            bad.append('member %s has no name' % b)
    if s.get('kind') is not None and s['kind'] not in NOVOTE:
        bad.append('unknown story kind %r' % s['kind'])
    if s.get('kind') in NOVOTE and (s.get('votes') or rolls or not s.get('novote')):
        bad.append('a %s story has no vote: it must say "No recorded vote" and list none' % s['kind'])
    if s.get('bill') is not None and not rolls and not s.get('novote'):
        bad.append('bill story with no roll call must say so (novote)')
    return bad


def match_roll(items, docs, now=None):
    """items: headlines about one news event. Returns the one roll id they point to, or None."""
    now = now or datetime.now(timezone.utc)
    hits = set()
    dates = [datetime.fromisoformat(n['d'][:10]) for n in items if n.get('d')]
    for n in items:
        for b in bills_in(n['t']):
            ks = [k for k in rolls_for([b], docs)]
            if ks:
                hits.add(ks[-1])                       # newest vote on that bill
        for m in TALLY.finditer(n['t']):
            y, no = int(m.group(1)), int(m.group(2))
            if y + no < 50:                           # a score or a county board, not a House or Senate vote
                continue
            for k, d in docs.items():
                if d['tot'].get('Y') == y and d['tot'].get('N') == no and dates and \
                        min(abs((datetime.fromisoformat(d['date']) - x).days) for x in dates) <= 3:
                    hits.add(k)
    return hits.pop() if len(hits) == 1 else None


def keywords(items, n=3):
    c = Counter()
    for it in items:
        c.update(set(w for w in re.findall(r"[a-z]{5,}", it['t'].lower()) if w not in STOP))
    return [w for w, k in c.most_common(n) if k >= 2]


def auto_story(items, docs, members, existing_bills):
    k = match_roll(items, docs)
    if not k:
        return None
    d = docs[k]
    bills = sorted(doc_bills(d))
    if set(bills) & existing_bills:
        return None
    main = norm(d.get('bill')) or bills[0]
    kw = keywords(items)
    s = {'id': 'us-' + main.lower() + '-' + d['date'][:4], 'auto': 1,
         't': '%s vote on %s. Official title on the record: "%s"' % (CH[d['ch']], pretty(main), (d.get('title') or d.get('q'))[:160]),
         'd': d['date'], 'level': 'Federal', 'place': 'U.S. Congress', 'st': 'US', 'bill': [pretty(b) for b in bills],
         'q': ' '.join(kw) or '"%s"' % pretty(main),
         'must': ''.join('(?=.*%s)' % re.escape(w) for w in kw[:2]) or re.escape(pretty(main)),
         'news': [{'t': i['t'], 's': i['s'], 'd': i['d'], 'u': i['u']} for i in items[:4]], 'votes': []}
    attach(s, docs, members)
    return s
