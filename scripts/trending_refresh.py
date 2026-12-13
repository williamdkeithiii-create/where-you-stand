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
  5. Candidates: searches for new government votes in the news (last 24 hours) and writes
     data/trending_candidates.json. Candidates are never shown; a story is added only after its official
     record is checked.

Trending stories never change a grade: this script writes nothing but data/trending*.json.

Usage: python3 -I scripts/trending_refresh.py REPO_DIR [--offline]
"""
import csv, html, io, json, os, re, sys, time, urllib.parse, urllib.request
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


def validate(s):
    bad = []
    for f in ('id', 't', 'd', 'level', 'place', 'st', 'facts', 'action', 'votes', 'q', 'must'):
        if not s.get(f):
            bad.append('missing ' + f)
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
          '"House passes"', '"Senate passes"', 'legislature passes bill', 'governor signs']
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
    out = [{'outlets': len(g['outlets']), 'items': g['items'][:5]} for g in groups.values() if len(g['outlets']) >= 3]
    out.sort(key=lambda x: -x['outlets'])
    return out[:20]


def main():
    path = P('data', 'trending.json')
    D = json.load(open(path))
    keep_days = int(D.get('keep_days', 14))
    archive_p = P('data', 'trending_archive.json')
    archive = json.load(open(archive_p)) if os.path.exists(archive_p) else {'stories': []}
    live, problems = [], []
    for s in D['stories']:
        print('story', s.get('id'))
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
    D['stories'] = live
    D['updated'] = NOW.strftime('%Y-%m-%dT%H:%MZ')
    json.dump(D, open(path, 'w'), indent=1, ensure_ascii=False)
    if archive['stories']:
        json.dump(archive, open(archive_p, 'w'), indent=1, ensure_ascii=False)
    if not OFFLINE:
        c = candidates()
        json.dump({'checked': D['updated'], 'about': 'Not shown on the site. News of government votes in the last day, covered by 3+ outlets. A story is added only after its official record is checked.', 'candidates': c},
                  open(P('data', 'trending_candidates.json'), 'w'), indent=1, ensure_ascii=False)
        print('candidates:', len(c))
    print('saved', len(live), 'stories')


if __name__ == '__main__':
    main()
