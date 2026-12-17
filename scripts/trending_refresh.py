"""Hourly refresh of data/trending.json (runs on GitHub's servers, in update.yml).

What it does, for every story:
  1. Newest coverage: searches Google News for the story (its "q"), keeps headlines from the last 7 days whose
     title matches the story ("must"), with the same outlet and title rules as the rest of the site
     (scripts/news_rules.json), one headline per outlet, hand-checked headlines ("k": 1) always kept.
  2. ZIPs: for a county story ("fips"), the ZIP codes that touch that county, from the Census ZCTA-to-county
     file, so the page can mark the story for people who live there. Filled once, then kept.
  3. End date: a story shows until keep_days (14) after its newest development or headline. After that it
     moves to data/trending_archive.json and stops showing. The page checks the same date, so a stopped
     refresh can never leave an old story up.
  4. Checks: every story must pass validate() (required fields, https links only, votes Yes/No/Abstain/Absent,
     official record present, no grade fields, no loaded words in our own wording). If any check fails, the
     file is NOT saved, the old file stays, and the step fails so the run shows red.
  5. Candidates: searches for new government votes and political news (last 24 hours) and writes
     data/trending_candidates.json, each with the official roll call it matches or "no recorded roll call".
  6. The vote behind the story (scripts/trending_votes.py): every story that names a bill gets every House and
     Senate roll call on it from data/rolls.json (the official record), member by member, recounted against the
     official totals. Political news covered by 3+ straight-news outlets that matches exactly one official roll
     call (by bill number, or by its exact tally within 3 days) becomes a story on its own, written from the
     official record only. News with no recorded vote is never given one: it says so plainly.

Trending stories never change a grade: this script writes nothing but data/trending*.json.

Usage: python3 -I scripts/trending_refresh.py REPO_DIR [--offline]
"""
import csv, html, io, json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trending_votes as TV
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
OFFLINE = '--offline' in sys.argv
P = lambda *a: os.path.join(ROOT, *a)
NOW = datetime.now(timezone.utc)
UA = {'User-Agent': 'Mozilla/5.0 (WhereYouStand trending check)'}
ZCTA_COUNTY = 'https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt'

RULES = json.load(open(P('scripts', 'news_rules.json')))
BAD_SRC = re.compile(RULES['not_news_sources'], re.I)
BAD_TITLE = re.compile(RULES['not_news_titles'], re.I)
_TO = json.load(open(P('scripts', 'trending_outlets.json')))
NEWSROOM = re.compile(_TO['outlets'], re.I)          # only straight-news outlets are added on their own
OPINION = re.compile(_TO['opinion_titles'], re.I)
# Our own wording (titles, facts, action) stays neutral. Outlets' headlines are shown as written, like everywhere else on the site.
LOADED = re.compile(r'\b(slams?|blasts?|destroys?|radical|disgrace\w*|shameful|outrage\w*|heroic|evil|woke|extremist|corrupt|bombshell|caves?|meltdown|libs?|maga|socialist|fascist|racist)\b', re.I)
VOTE_OK = {'Yes', 'No', 'Abstain', 'Absent', 'Recused'}


def get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def gnews(q):
    url = 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=en-US&gl=US&ceid=US:en'
    raw = get(url, 12).decode('utf-8', 'replace')
    out = []
    for item in re.findall(r'<item>(.*?)</item>', raw, re.S):
        def tag(t):
            m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), item, re.S)
            return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''
        title, link, src, pub = tag('title'), tag('link'), tag('source'), tag('pubDate')
        if not link.startswith('https://') or not src:
            continue
        if title.endswith(' - ' + src):
            title = title[: -len(' - ' + src)]
        try:
            iso = parsedate_to_datetime(pub).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
        except Exception:
            continue
        if BAD_SRC.search(src) or BAD_TITLE.search(title):
            continue
        out.append({'t': title[:220], 's': src[:80], 'd': iso, 'u': link})
    return out


def day(s):
    return datetime.fromisoformat(s[:10]).replace(tzinfo=timezone.utc)


def refresh_news(s):
    old = s.get('news', [])
    kept = [n for n in old if n.get('k')]                         # hand-checked: always kept
    if OFFLINE:
        found = [n for n in old if not n.get('k')]
    else:
        must = re.compile(s['must'], re.I)
        try:
            found = [n for n in gnews(s['q'] + ' when:7d')
                     if must.search(n['t']) and NEWSROOM.search(n['s'].strip()) and not OPINION.search(n['t'])]
        except Exception as e:
            print('  coverage search failed, keeping last coverage:', e)
            found = [n for n in old if not n.get('k')]
    cut = (NOW - timedelta(days=7)).strftime('%Y-%m-%dT%H:%MZ')
    seen, auto = {n['s'].lower() for n in kept}, []
    for n in sorted(found, key=lambda x: x['d'], reverse=True):
        if n['d'] < cut or n['s'].lower() in seen:
            continue
        seen.add(n['s'].lower()); auto.append(n)
    # Newest coverage first (up to 4, one per outlet, last 7 days), then the hand-checked reporting the facts rest on.
    s['news'] = sorted(auto[:4], key=lambda x: x['d'], reverse=True) + sorted(kept, key=lambda x: x['d'], reverse=True)


ZMAP = None
def county_zips(fips):
    global ZMAP
    if ZMAP is None:
        txt = get(ZCTA_COUNTY, 120).decode('utf-8-sig', 'replace')
        ZMAP = {}
        for r in csv.DictReader(io.StringIO(txt), delimiter='|'):
            z, c = r.get('GEOID_ZCTA5_20', ''), r.get('GEOID_COUNTY_20', '')
            if re.fullmatch(r'\d{5}', z or '') and c:
                ZMAP.setdefault(c, set()).add(z)
    return sorted(ZMAP.get(fips, ()))


DOCS, MEMBERS, STATEMENTS = {}, {}, {}


def validate(s):
    bad = []
    for f in ('id', 't', 'd', 'level', 'place', 'st', 'facts', 'action', 'q', 'must'):
        if not s.get(f):
            bad.append('missing ' + f)
    if not (s.get('votes') or s.get('rolls') or s.get('novote')):
        bad.append('no votes: needs the vote record, official roll calls, or a plain "no recorded vote" line')
    bad += TV.check_rolls(s, DOCS)
    bad += TV.check_said(s, MEMBERS)
    for f in ('grade', 'score', 'points', 'weight'):
        if f in s:
            bad.append('grade field not allowed: ' + f)
    a = s.get('action') or {}
    if not str(a.get('u', '')).startswith('https://'):
        bad.append('official record link must be https')
    for i, x in enumerate(s.get('facts') or []):
        if not x.get('x') or not x.get('s') or not str(x.get('u', '')).startswith('https://'):
            bad.append('fact %d needs text, source and https link' % i)
    for v in s.get('votes') or []:
        if v.get('v') not in VOTE_OK:
            bad.append('vote for %s is %r' % (v.get('n'), v.get('v')))
        if not v.get('n') or not v.get('o') or not str(v.get('u', '')).startswith('https://'):
            bad.append('vote row needs name, office, https link: %r' % v.get('n'))
    for n in s.get('news') or []:
        if not str(n.get('u', '')).startswith('https://') or not n.get('s') or not re.match(r'\d{4}-\d\d-\d\dT', n.get('d', '')):
            bad.append('headline needs https link, outlet and date')
    own = ' '.join([s.get('t', ''), a.get('what', '')] + [x.get('x', '') for x in s.get('facts') or []])
    m = LOADED.search(own)
    if m:
        bad.append('loaded word in our own wording: ' + m.group(0))
    if s.get('fips') and not s.get('zips'):
        bad.append('county story has no ZIP list')
    if s.get('zips') and not all(re.fullmatch(r'\d{5}', z) for z in s['zips']):
        bad.append('bad ZIP in list')
    try:
        day(s['d'])
    except Exception:
        bad.append('bad date')
    return bad


def candidates():
    qs = ['"board of supervisors" voted', '"city council" voted', '"county commission" voted',
          '"House passes"', '"Senate passes"', 'legislature passes bill', 'governor signs',
          '"House votes"', '"Senate votes"', 'Congress vote bill', 'government shutdown vote', '"roll call" vote']
    groups = {}
    for q in qs:
        try:
            items = gnews(q + ' when:1d')
        except Exception:
            continue
        for n in items:
            key = ' '.join(sorted(set(w for w in re.findall(r'[a-z]{4,}', n['t'].lower())))[:12])
            words = set(re.findall(r'[a-z]{4,}', n['t'].lower()))
            hit = next((k for k in groups if len(words & groups[k]['w']) >= max(3, len(words) // 2)), None)
            g = groups.setdefault(hit or key, {'w': words, 'items': [], 'outlets': set()})
            if n['s'] not in g['outlets']:
                g['outlets'].add(n['s']); g['items'].append(n)
        time.sleep(1)
    out = []
    for g in groups.values():
        if len(g['outlets']) < 3:
            continue
        k = TV.match_roll(g['items'], DOCS)
        out.append({'outlets': len(g['outlets']), 'items': g['items'][:5],
                    'roll': k or '', 'record': DOCS[k]['url'] if k else 'no recorded roll call matched'})
    out.sort(key=lambda x: -x['outlets'])
    return out[:20]


def main():
    path = P('data', 'trending.json')
    D = json.load(open(path))
    try:
        DOCS.update(json.load(open(P('data', 'rolls.json')))['docs'])
    except Exception as e:
        print('official roll file missing, roll calls not updated this run:', e)
    try:
        MEMBERS.update(json.load(open(P('data', 'app.json')))['members'])
    except Exception as e:
        print('member names missing:', e)
    TV.load_former(P('data', 'former_members.json'))
    try:
        STATEMENTS.update(json.load(open(P('data', 'member_statements.json'))))
    except Exception as e:
        print('member statements not read yet (shown as not checked):', e)
    keep_days = int(D.get('keep_days', 14))
    archive_p = P('data', 'trending_archive.json')
    archive = json.load(open(archive_p)) if os.path.exists(archive_p) else {'stories': []}
    live, problems = [], []
    for s in D['stories']:
        print('story', s.get('id'))
        if (DOCS and (s.get('bill') or s.get('rolls_add') or s.get('auto'))) or s.get('kind'):
            TV.attach(s, DOCS, MEMBERS)
            print('  roll calls:', len(s.get('rolls') or []), s.get('novote', ''))
        refresh_news(s)
        if s.get('fips') and not s.get('zips') and not OFFLINE:
            try:
                s['zips'] = county_zips(s['fips'])
                print('  ZIPs in county', s['fips'], len(s['zips']))
            except Exception as e:
                print('  ZIP list failed (will try next run):', e)
        newest = max([s['d']] + [n['d'][:10] for n in s.get('news', [])])
        s['last'] = newest
        s['until'] = (day(newest) + timedelta(days=keep_days)).strftime('%Y-%m-%d')
        TV.said(s, STATEMENTS, MEMBERS)
        if s.get('said'):
            print('  own words from official sites:', sum(len(v) for v in s['said'].values()), 'from', len(s['said']), 'members read')
        bad = validate(s)
        if bad:
            problems.append((s.get('id'), bad))
            continue
        if s['until'] < NOW.strftime('%Y-%m-%d'):
            print('  ended', s['until'], '-> archive')
            archive['stories'] = [x for x in archive['stories'] if x.get('id') != s['id']] + [s]
            continue
        print('  ok: %d headlines, shows until %s' % (len(s.get('news', [])), s['until']))
        live.append(s)
    if problems:
        for i, b in problems:
            print('REFUSED', i, '; '.join(b))
        print('Not saved: the old data/trending.json stays up until this is fixed.')
        sys.exit(1)
    D['updated'] = NOW.strftime('%Y-%m-%dT%H:%MZ')
    if not OFFLINE and DOCS:
        c = candidates()
        have = set().union(*[{TV.norm(b) for b in (s.get('bill') or [])} | {TV.norm((r.get('bill') or '')) for r in s.get('rolls') or []} for s in live + archive['stories']] or [set()])
        added = 0
        for g in c:
            if added >= 3 or not g['roll']:
                continue
            items = [i for i in g['items'] if NEWSROOM.search(i['s'].strip()) and not OPINION.search(i['t'])]
            if len({i['s'] for i in items}) < 3:
                g['note'] = 'fewer than 3 straight-news outlets'; continue
            ns = TV.auto_story(items, DOCS, MEMBERS, have)
            if not ns:
                continue
            newest = max([ns['d']] + [n['d'][:10] for n in ns['news']])
            ns['last'], ns['until'] = newest, (day(newest) + timedelta(days=keep_days)).strftime('%Y-%m-%d')
            TV.said(ns, STATEMENTS, MEMBERS)
            bad = validate(ns)
            if bad:
                print('auto story left out', ns['id'], '; '.join(bad)); g['note'] = 'left out: ' + '; '.join(bad); continue
            print('auto story added', ns['id'], ns['t'])
            live.append(ns); have |= {TV.norm(b) for b in ns['bill']}; added += 1; g['story'] = ns['id']
        json.dump({'checked': D['updated'], 'about': 'Not shown on the site. Government votes and political news in the last day, covered by 3+ outlets, each with the official roll call it matches. News that matches exactly one official roll call becomes a story on its own; news with no recorded roll call is never given one.', 'candidates': c},
                  open(P('data', 'trending_candidates.json'), 'w'), indent=1, ensure_ascii=False)
        print('candidates:', len(c))
    D['stories'] = live
    json.dump(D, open(path, 'w'), indent=1, ensure_ascii=False)
    if archive['stories']:
        json.dump(archive, open(archive_p, 'w'), indent=1, ensure_ascii=False)
    print('saved', len(live), 'stories')


if __name__ == '__main__':
    main()
