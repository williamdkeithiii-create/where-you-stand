"""Where You Stand: each member's official posts and videos, paired with the vote behind them (paid side, test version).

Will (Dec 15, 2026): when someone follows a rep and a live event like the G20 happens, they get that rep's official
video or statement right away, next to the related vote. Following chosen reps is paid; the administration ticker
stays free.

Reads data/social.json (official X, Bluesky and YouTube posts, from scripts/update_social.py), data/rolls.json
(House and Senate roll calls) and data/admin.json (live events). Writes data/rep_media.json:
  {"updated", "rule", "events", "m": {bioguide: [item]}}
  item: {"id","p","kind":"Video"|"Post","t","u","d","src","side":"said","v":"no","yt"?,"ev":[...],"bills":[...],
         "votes":[{"bill","q","date","res","vote","url"}]}
Every item is something the member said, shown as their own account posted it. Nothing here touches any grade.
bills use the key format "hr1234-119" (type letters + number + "-" + Congress).
Usage: python3 -I scripts/rep_media.py [ROOT]
"""
import datetime as dt, json, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
D = lambda n: os.path.join(ROOT, 'data', n)
NOW = dt.datetime.now(dt.timezone.utc)
KEEP_DAYS = 30
PER_MEMBER = 8

SRC = {'X': 'Official X account', 'Bluesky': 'Official Bluesky account', 'YouTube': 'Official YouTube channel'}
OK_URL = {'X': re.compile(r'^https://(x|twitter)\.com/'), 'Bluesky': re.compile(r'^https://bsky\.app/profile/'),
          'YouTube': re.compile(r'^https://www\.youtube\.com/watch\?v=([\w-]{11})$')}

# H.R. 1234 / HR 1234 / H.R.1234 / H.J.Res. 12 / S. 56 / S.J.Res. 3 / H.Res. 9 / H.Con.Res. 2 / S.Amdt. 1
BILL_RX = re.compile(r'\b(H\.?\s?R|H\.?\s?J\.?\s?Res|H\.?\s?Con\.?\s?Res|H\.?\s?Res|S\.?\s?J\.?\s?Res|S\.?\s?Con\.?\s?Res|S\.?\s?Res|S\.?\s?Amdt|S)\.?\s?(\d{1,5})\b', re.I)


def norm_type(t):
    return re.sub(r'[^a-z]', '', t.lower())


def congress_of(day):
    y = int(day[:4])
    c = (y - 1789) // 2 + 1
    if day[5:] < '01-03' and y % 2 == 1:
        c -= 1
    return c


def bills_in(text, day):
    out = []
    for m in BILL_RX.finditer(text or ''):
        t = norm_type(m.group(1))
        if t == 's' and not re.match(r'S\.', m.group(0)):   # a bare "S 12" is too loose; need "S." or "S.12"
            continue
        k = '%s%s-%d' % (t, int(m.group(2)), congress_of(day))
        if k not in out:
            out.append(k)
    return out


def roll_keys(r):
    """bill keys a roll call is about: its own bill, and the bill an amendment is to."""
    b = r.get('bill') or ''
    day = r.get('date') or '2026-01-01'
    keys = [k for k in bills_in(b.replace('CON RES', 'Con.Res.'), day)]
    return keys


def iso(s):
    try:
        d = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def grades():
    try:
        M = json.load(open(D('app.json')))['members']
    except Exception:
        return {}
    out = {}
    for k, v in M.items():
        g = (v or {}).get('gr') or {}
        if g.get('g') in ('A', 'B', 'C', 'D', 'F') and isinstance(g.get('pct'), (int, float)):
            out[k] = {'g': g['g'], 'pct': g['pct']}
    return out


def main():
    social = json.load(open(D('social.json')))['docs']
    posts = {}
    for k, v in social.items():
        if k.startswith('posts_') and isinstance(v, dict) and isinstance(v.get('m'), dict):
            for mid, L in v['m'].items():
                posts.setdefault(mid, []).extend(L or [])
    rolls = json.load(open(D('rolls.json')))['docs']
    by_bill = {}
    for rid, r in rolls.items():
        for k in roll_keys(r):
            by_bill.setdefault(k, []).append(r)
    for L in by_bill.values():
        L.sort(key=lambda r: (r.get('date') or '', r.get('roll') or 0), reverse=True)
    admin = json.load(open(D('admin.json')))
    events = admin.get('events', [])
    try:
        current = set(json.load(open(D('app.json')))['members'])
    except Exception:
        current = set()

    def events_for(t):
        return [e['id'] for e in events if any(x and x.lower() in (t or '').lower() for x in e.get('match', []))]

    cutoff = NOW - dt.timedelta(days=KEEP_DAYS)
    out = {}
    for mid, L in posts.items():
        seen, items = set(), []
        for p in L:
            pl = p.get('p') or 'X'
            if pl not in OK_URL or not OK_URL[pl].match(p.get('u') or ''):
                continue
            d = iso(p.get('d'))
            if not d or d < cutoff or p.get('i') in seen:
                continue
            seen.add(p.get('i'))
            t = re.sub(r'\s+', ' ', p.get('t') or '').strip()
            day = d.strftime('%Y-%m-%d')
            it = {'id': '%s:%s' % (pl.lower(), p.get('i')), 'p': pl, 'kind': 'Video' if pl == 'YouTube' else 'Post',
                  't': t[:400], 'u': p['u'], 'd': d.strftime('%Y-%m-%dT%H:%M:%SZ'), 'src': SRC[pl], 'side': 'said', 'v': 'no'}
            if pl == 'YouTube':
                it['yt'] = OK_URL['YouTube'].match(p['u']).group(1)
            ev = events_for(t)
            if ev:
                it['ev'] = ev
            bl = bills_in(t, day)
            if bl:
                it['bills'] = bl
                votes = []
                for b in bl:
                    for r in by_bill.get(b, [])[:3]:
                        v = (r.get('vm') or {}).get(mid)
                        if not v:
                            continue
                        votes.append({'bill': r.get('bill'), 'q': r.get('q'), 'title': (r.get('title') or '')[:160], 'date': r.get('date'),
                                      'res': r.get('res'), 'vote': v, 'url': r.get('url') if str(r.get('url', '')).startswith('https://') else ''})
                it['votes'] = votes
            items.append(it)
        items.sort(key=lambda x: x['d'], reverse=True)
        live = [x for x in items if x.get('ev')]
        rest = [x for x in items if not x.get('ev')]
        keep = (live + rest)[:PER_MEMBER]
        keep.sort(key=lambda x: (0 if x.get('ev') else 1, x['d']), reverse=False)
        keep = sorted(keep, key=lambda x: x['d'], reverse=True)
        if keep and (mid in current or not current):   # people who left office are not shown
            out[mid] = keep
    res = {
        'updated': NOW.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'rule': {'paragraphs': [
            'Each item is a post or video from the member\'s own official account, shown as they posted it. It is something they said, not a verified action, and it never counts toward any grade.',
            'When a post names a bill, the vote behind it is the member\'s own recorded vote on that bill from the House or Senate roll call. "No recorded vote" means no roll call vote by this member on that bill is on record.',
            'Live events such as the G20 come first, so followers see what their reps said during the event right away.'],
            'paid': True, 'free_note': 'The live administration ticker and its alerts stay free for everyone.'},
        'events': [{'id': e['id'], 'name': e['name'], 'start': e.get('start'), 'end': e.get('end')} for e in events],
        'm': out,
        # Each member's Where You Stand grade (attendance, lawmaking, funding), copied as is from data/app.json so a picked
        # rep's ticker chip matches the grade everywhere else. Posts above never change it.
        'grades': grades(),
    }
    for m, L in out.items():
        for x in L:
            assert x['side'] == 'said' and 'g' not in x and 'rating' not in x
    with open(D('rep_media.json'), 'w') as f:
        json.dump(res, f, separators=(',', ':'), ensure_ascii=False)
    n = sum(len(L) for L in out.values())
    nb = sum(1 for L in out.values() for x in L if x.get('bills'))
    nv = sum(1 for L in out.values() for x in L if x.get('votes'))
    ne = sum(1 for L in out.values() for x in L if x.get('ev'))
    ny = sum(1 for L in out.values() for x in L if x.get('yt'))
    print('REP MEDIA: %d members, %d items, %d videos, %d name a bill, %d with a recorded vote, %d at live events' % (len(out), n, ny, nb, nv, ne))


if __name__ == '__main__':
    main()
