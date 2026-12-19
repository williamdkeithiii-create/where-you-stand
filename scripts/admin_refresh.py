"""Hourly refresh of the administration ticker and moments (runs on GitHub's servers).

Writes only:
  data/admin_ticker.json   official actions of the sitting administration, newest first (last 45 days, up to 80)
  data/admin_moments.json  on-camera clips of administration officials, from the outlets' own YouTube channels
  data/admin_queue.json    interviews found for any elected official or administration official, waiting for the
                           scheduled interview check (never shown as graded)

Sources (all official, free; see data/admin.json and the agency notes):
  - Federal Register API, presidential documents (executive orders, proclamations, memoranda, notices ...). No key.
  - White House presidential actions RSS (same-day orders, proclamations, memoranda, nominations).
  - White House briefings and statements RSS: "Signed into Law" and "Vetoed" items, joint statements and declarations
    with other countries, signed agreements, and readouts of the president's meetings (summits like the G20). Plain
    statements, remarks and fact sheets are left out: they are what the White House says, not what it did.
  - Senate confirmed civilian nominations XML.
  - YouTube Data API (only when the YOUTUBE_API_KEY secret is set). Without a key no clips are pulled:
    YouTube's robots.txt does not allow automated reads of its public feeds.

Rules:
  - Nothing here touches a grade. A ticker item whose title shares words with one of the president's promises
    is marked "related to promise N" so a reviewer can look; the grade changes only after a checked review.
  - Every link must be https. Our own wording comes from fixed labels; official titles are shown as written.
  - If a source fails, its items from the last good run are kept, so one bad hour never empties the ticker.
  - If the checks fail, nothing is written and the step fails (the run shows red).
  - The president is read from the newest Federal Register document. If it differs from data/admin.json,
    the ticker shows the new administration's actions and the page shows "Grade coming" for the new president.

Usage: python3 -I scripts/admin_refresh.py REPO_DIR [--offline FIXTURE_DIR] [--ticker-only]
  --ticker-only   write data/admin_ticker.json and nothing else (ticker.yml runs this about every 5 minutes)
"""
import html, json, os, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
FIX = sys.argv[sys.argv.index('--offline') + 1] if '--offline' in sys.argv else None
P = lambda *a: os.path.join(ROOT, *a)
NOW = datetime.fromisoformat(os.environ['ADMIN_NOW']) if os.environ.get('ADMIN_NOW') else datetime.now(timezone.utc)
UA = {'User-Agent': 'WhereYouStand-admin/1.0 (nonpartisan voter guide; whereyoustand.app)',
      'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml, application/json, text/html;q=0.5'}   # same request as admin_sources.py
ADMIN = json.load(open(P('data', 'admin.json')))
LABELS = ADMIN['labels']['ticker']
LOADED = re.compile(r'\b(' + '|'.join(map(re.escape, ADMIN['labels'].get('avoid_words', []))) + r')\b', re.I)
KEEP_DAYS, MAX_ITEMS = 45, 220
GRADE_KEYS = {'grade', 'pct', 'score', 'score_pct', 'points'}


def get(url, timeout=25):
    if FIX:
        name = re.sub(r'[^a-z0-9]+', '_', urllib.parse.urlparse(url).netloc + urllib.parse.urlparse(url).path.lower()).strip('_')
        fp = os.path.join(FIX, name)
        if not os.path.exists(fp):
            raise IOError('no fixture ' + name)
        return open(fp, 'rb').read()
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def z(d):
    return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def day(s):
    return datetime.strptime(s[:10], '%Y-%m-%d').replace(tzinfo=timezone.utc, hour=12)


def rss_items(raw):
    out = []
    for it in re.findall(r'<item>(.*?)</item>', raw, re.S):
        def tag(t):
            m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), it, re.S)
            return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''
        cats = [html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', c)).strip() for c in re.findall(r'<category[^>]*>(.*?)</category>', it, re.S)]
        out.append({'title': tag('title'), 'link': tag('link'), 'pub': tag('pubDate'), 'cats': cats})
    return out


def promise_hits(title):
    t = title.lower()
    hits = []
    for p in ADMIN['president']['promises']:
        if any(k and re.search(r'\b' + re.escape(k.lower()) + r'\b', t) for k in p.get('keywords', [])):
            hits.append(p['n'])
    return hits


def fed_register():
    since = (NOW - timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
    q = [('conditions[type][]', 'PRESDOCU'), ('conditions[publication_date][gte]', since), ('order', 'newest'), ('per_page', '100')]
    for f in ['title', 'document_number', 'html_url', 'signing_date', 'publication_date', 'subtype', 'executive_order_number',
              'proclamation_number', 'citation', 'president']:
        q.append(('fields[]', f))
    x = json.loads(get('https://www.federalregister.gov/api/v1/documents.json?' + urllib.parse.urlencode(q)))
    out, pres = [], None
    for r in x.get('results', []):
        sub = (r.get('subtype') or 'other').lower().replace(' ', '_')
        num = r.get('executive_order_number') or r.get('proclamation_number')
        p = r.get('president') or {}
        pres = pres or (p.get('identifier') if isinstance(p, dict) else None)
        d = r.get('signing_date') or r.get('publication_date')
        out.append({'id': 'fr:' + r['document_number'], 'kind': LABELS.get(sub, LABELS.get('other', 'Presidential document')),
                    'n': str(num) if num else '', 't': r['title'], 'u': r['html_url'], 'd': z(day(d)),
                    'src': 'Federal Register', 'note': ('Published ' + r['publication_date']) if r.get('publication_date') else ''})
    return out, pres


WH_CATS = {'Executive Orders': 'executive_order', 'Proclamations': 'proclamation', 'Presidential Memoranda': 'memorandum',
           'Nominations & Appointments': 'nomination'}


def white_house():
    out = []
    for it in rss_items(get('https://www.whitehouse.gov/presidential-actions/feed/').decode('utf-8', 'replace')):
        k = next((WH_CATS[c] for c in it['cats'] if c in WH_CATS), 'other')
        out.append({'id': 'wh:' + it['link'], 'kind': LABELS.get(k, 'Presidential document'), 'n': '', 't': it['title'],
                    'u': it['link'], 'd': z(parsedate_to_datetime(it['pub'])), 'src': 'The White House', 'note': ''})
    return out


def bills():
    out = []
    for it in rss_items(get('https://www.whitehouse.gov/briefings-statements/feed/').decode('utf-8', 'replace')):
        t = it['title']
        if re.search(r'signed into law', t, re.I):
            k = 'signed_into_law'
        elif re.search(r'\bveto', t, re.I):
            k = 'veto'
        elif re.search(r'\bjoint (statement|declaration|communiqu)|leaders.{0,3} declaration|\bdeclaration (of|on)\b', t, re.I):
            k = 'joint_statement'
        elif re.search(r'\b(agreement|memorandum of understanding|accord)\b', t, re.I) and not re.search(r'\bstatement (on|from)\b', t, re.I):
            k = 'agreement'
        elif re.search(r'^readout\b|\breadout of\b', t, re.I):
            k = 'readout'
        elif re.search(r'press briefing|press gaggle', t, re.I):
            k = 'briefing'
        elif re.search(r'^remarks\b|\bremarks (by|of)\b', t, re.I):
            k = 'remarks'
        else:
            k = 'statement'   # statements and fact sheets: what the White House SAYS, never counted as an action
        side = 'done' if k in ('signed_into_law', 'veto', 'agreement') else 'said'
        out.append({'id': 'wh:' + it['link'], 'kind': LABELS[k], 'n': '', 't': t, 'u': it['link'], 'side': side,
                    'd': z(parsedate_to_datetime(it['pub'])), 'src': 'The White House', 'note': ''})
    return out


# ---------------------------------------------------------------------------------------------------------------
# Department heads in real time (Will, Dec 14, 2026: "each individual head of department ... graded individually,
# just like the senators ... in real time"). Two inputs per department:
#   done: the department's own rules and proposed rules in the Federal Register (official record of what it did)
#   said: the department's own official news feed (statements), only where data/admin_sources.json found it working
HEADS = ADMIN.get('heads', [])


def head_hits(text):
    t = text or ''
    return [h['slug'] for h in HEADS if any(m and re.search(r'\b' + re.escape(m) + r'\b', t, re.I) for m in h.get('match', []))]


def agencies():
    slugs = sorted({h['agency_fr_slug'] for h in HEADS if h.get('agency_fr_slug')})
    if not slugs:
        return []
    since = (NOW - timedelta(days=14)).strftime('%Y-%m-%d')
    q = [('conditions[type][]', 'RULE'), ('conditions[type][]', 'PRORULE'), ('conditions[publication_date][gte]', since),
         ('order', 'newest'), ('per_page', '150')] + [('conditions[agencies][]', a) for a in slugs]
    for f in ['title', 'document_number', 'html_url', 'publication_date', 'type', 'agencies', 'significant']:
        q.append(('fields[]', f))
    x = json.loads(get('https://www.federalregister.gov/api/v1/documents.json?' + urllib.parse.urlencode(q)))
    out = []
    for r in x.get('results', []):
        ag = [a.get('slug') for a in (r.get('agencies') or []) if isinstance(a, dict)]
        who = []
        for h in HEADS:
            if h.get('agency_fr_slug') in ag and h['agency_fr_slug'] not in [HH.get('agency_fr_slug') for HH in HEADS if HH['slug'] in who]:
                who.append(h['slug'])
        if not who:
            continue
        k = 'rule' if r.get('type') == 'Rule' else 'proposed_rule'
        out.append({'id': 'fra:' + r['document_number'], 'kind': LABELS[k], 'n': '', 't': r['title'], 'u': r['html_url'],
                    'd': z(day(r['publication_date'])), 'src': 'Federal Register', 'note': '', 'side': 'done', 'who': who[:1]})
        if r.get('significant') is True:
            out[-1]['significant'] = True
    return out


def atom_or_rss(raw):
    items = rss_items(raw)
    for en in re.findall(r'<entry[\s>](.*?)</entry>', raw, re.S):
        tt = re.search(r'<title[^>]*>(.*?)</title>', en, re.S)
        ln = re.search(r'<link[^>]*href=["\']([^"\']+)', en)
        dt = re.search(r'<(?:updated|published)>(.*?)</', en)
        items.append({'title': html.unescape(re.sub(r'<!\[CDATA\[|\]\]>|<[^>]+>', '', tt.group(1))).strip() if tt else '',
                      'link': ln.group(1) if ln else '', 'pub': dt.group(1) if dt else '', 'cats': []})
    return items


def pdate(s):
    try:
        return parsedate_to_datetime(s)
    except Exception:
        try:
            return datetime.fromisoformat(s.replace('Z', '+00:00'))
        except Exception:
            return None


def statements():
    if not os.path.exists(P('data', 'admin_sources.json')):
        raise IOError('no source check yet')
    src = json.load(open(P('data', 'admin_sources.json')))
    by = {h['slug']: h for h in HEADS}
    out = []
    for r in src.get('sources', []):
        h = by.get(r.get('who'))
        if not h or r.get('status') != 'working' or not r.get('feed', '').startswith('https://'):
            continue
        try:
            raw = get(r['feed']).decode('utf-8', 'replace')
        except Exception as e:
            print('statements', h['slug'], 'failed, keeping last good items:', e)
            try:
                old = json.load(open(P('data', 'admin_ticker.json')))['items']
            except Exception:
                old = []
            for i in old:
                if i['id'].startswith('st:') and i.get('who') == [h['slug']] and i['d'] >= z(NOW - timedelta(days=10)):
                    out.append({k: i[k] for k in ('id', 'kind', 'n', 't', 'u', 'd', 'src', 'note', 'side', 'who') if k in i})
            continue
        n = 0
        for it in atom_or_rss(raw):
            it['link'] = re.sub(r'([?&])tmstv=\d+&?', r'\1', it['link']).rstrip('?&')   # ODNI stamps the time on its links; without this the same post looks new on every check
            d = pdate(it['pub'])
            if d and d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            if not d or not it['link'].startswith('https://') or not it['title'] or d < NOW - timedelta(days=10):
                continue
            out.append({'id': 'st:' + it['link'], 'kind': LABELS['statement'], 'n': '', 't': re.sub(r'\s+', ' ', it['title'])[:240],
                        'u': it['link'], 'd': z(d), 'src': h['title'].split(',')[0] + ' (official site)', 'note': '',
                        'side': 'said', 'who': [h['slug']]})
            n += 1
            if n >= 12:
                break
    return out


EVENT_RX = re.compile(r'\b(G-?7|G-?20|NATO|APEC|ASEAN|COP ?\d{2}|BRICS|Quad|United Nations General Assembly|UNGA|[A-Z][\w\-]+(?: [A-Z][\w\-]+){0,3} Summit|Summit of the [A-Z]\w+)\b')


def events_for(title):
    found = []
    for ev in ADMIN.get('events', []):
        if any(m and m.lower() in title.lower() for m in ev.get('match', [])):
            found.append(ev['id'])
    if not found:
        m = EVENT_RX.search(title)
        if m:
            found.append('auto:' + re.sub(r'[^a-z0-9]+', '-', m.group(1).lower()).strip('-'))
    return found


STOP = set('the of and for to in on a an with by from at is are be as its this that united states u.s. secretary statement president trump release press new'.split())


def words(t):
    return {w for w in re.findall(r'[a-z][a-z\-]{3,}', t.lower()) if w not in STOP}


def cross_check(items):
    """Mark items whose subject shows up in at least one OTHER official source within 3 days (title words overlap).
    This is 'Matched in 2 official sources'. It is not a grade and not a fact check of what was said."""
    W = [(i, words(i['t']), datetime.fromisoformat(i['d'].replace('Z', '+00:00'))) for i in items]
    for a, wa, da in W:
        best = []
        for b, wb, db in W:
            if b is a or b['src'] == a['src'] or abs((da - db).total_seconds()) > 3 * 86400:
                continue
            if len(wa & wb) >= 3 and len(wa & wb) >= 0.4 * min(len(wa), len(wb)):
                best.append(b['id'])
        if best:
            a['matched'] = best[:3]


def head_promise_hits(i):
    out = []
    for h in HEADS:
        if h['slug'] not in (i.get('who') or []):
            continue
        tl = i['t'].lower()
        for p in h.get('promises', []):
            if any(k and re.search(r'\b' + re.escape(k.lower()) + r'\b', tl) for k in p.get('keywords', [])):
                out.append('%s:%s' % (h['slug'], p['n']))
    return out


def senate():
    raw = get('https://www.senate.gov/legislative/LIS/nominations/NomCivilianConfirmed.xml').decode('utf-8', 'replace')
    out = []
    for n in re.findall(r'<Nomination>(.*?)</Nomination>', raw, re.S)[:200]:
        def tag(t):
            m = re.search(r'<%s>(.*?)</%s>' % (t, t), n, re.S)
            return html.unescape(m.group(1)).strip() if m else ''
        num, desc, dt = tag('Number'), tag('Description'), tag('ReportingStageDate') or tag('LatestActionDate')
        if not num or not dt:
            continue
        try:
            d = datetime.strptime(dt, '%m/%d/%Y').replace(tzinfo=timezone.utc, hour=12)
        except ValueError:
            continue
        cong = re.sub(r'\D', '', tag('Congress')) or '119'
        out.append({'id': 'sen:' + num, 'kind': LABELS.get('confirmed', 'Confirmed'), 'n': num,
                    't': re.sub(r'\s+', ' ', desc)[:220] or ('Nomination ' + num),
                    'u': 'https://www.congress.gov/nomination/%sth-congress/%s' % (cong, re.sub(r'^PN', '', num)),
                    'd': z(d), 'src': 'U.S. Senate', 'note': ''})
    return out


def youtube(key):
    names = [(r['name'], [r['name']] + r.get('match', [])) for r in ADMIN['roster']]
    out = []
    for ch in ADMIN['clip_channels']:
        pl = 'UU' + ch['id'][2:]
        u = 'https://www.googleapis.com/youtube/v3/playlistItems?' + urllib.parse.urlencode(
            {'part': 'snippet', 'playlistId': pl, 'maxResults': 25, 'key': key})
        try:
            x = json.loads(get(u))
        except Exception as e:
            print('clips', ch['outlet'], 'failed:', e)
            continue
        for it in x.get('items', []):
            s = it['snippet']; t = s.get('title', '')
            who = [n for n, ms in names if any(m and re.search(r'\b' + re.escape(m) + r'\b', t, re.I) for m in ms)]
            if not who:
                continue
            vid = s['resourceId']['videoId']
            out.append({'id': 'yt:' + vid, 'v': vid, 't': t, 'u': 'https://www.youtube.com/watch?v=' + vid,
                        'outlet': ch['outlet'], 'lean': ch['lean'], 'who': who, 'd': s.get('publishedAt', '')})
    return out


# ---------------------------------------------------------------------------------------------------------------
# Interview finder (Will, Dec 14, 2026: every elected official and every current administration official, White
# House staff included, is checked the same way). This only FINDS interviews and puts them in the queue. It never
# grades. Grading is done by the scheduled interview check, with an independent second check, from the outlet's
# own transcript. Feeds are the outlets' own public RSS feeds; no site that disallows automated reads is touched.
INTERVIEW_FEEDS = [
    ('CBS News', 'https://www.cbsnews.com/latest/rss/face-the-nation'),   # a show feed: every item is from the show
    ('CBS News', 'https://www.cbsnews.com/latest/rss/politics'),
    ('ABC News', 'https://abcnews.com/abcnews/politicsheadlines'),
    ('NBC News', 'https://feeds.nbcnews.com/nbcnews/public/politics'),
    ('Fox News', 'https://moxie.foxnews.com/google-publisher/politics.xml'),
    ('The White House', 'https://www.whitehouse.gov/releases/feed/'),
]
SHOW = re.compile(r'sunday show|meet the press|face the nation|this week|state of the union|fox news sunday|'
                  r'sunday morning futures|full interview|interview|transcript|press briefing|says|said|tells|told', re.I)
QUEUE_DAYS = 21


def people():
    """Every official the checks cover: the administration roster (incl. White House staff), Congress, governors,
    mayors. Returns [(name, office, [match strings])]."""
    out = []
    for r in ADMIN['roster'] + ADMIN.get('staff', []):
        out.append((r['name'], r['title'], [r['name']] + r.get('match', [])))
    try:
        for m in json.load(open(P('data', 'app.json')))['members'].values():
            if m.get('n'):
                t = ('Sen. ' if m.get('c') == 'S' else 'Rep. ') + m['n'].split()[-1]
                out.append((m['n'], ('U.S. Senator, ' if m.get('c') == 'S' else 'U.S. Representative, ') + m.get('st', ''), [m['n'], t]))
    except Exception as e:
        print('people: Congress list failed:', e)
    try:
        s = open(P('index.html'), encoding='utf-8').read()
        for st, n in re.findall(r'\{"st":"([^"]+)","name":"([^"]+)","party"', s[s.index('var G='):s.index('var G=') + 400000])[:60]:
            out.append((n, 'Governor of ' + st, [n, 'Gov. ' + n.split()[-1]]))
    except Exception as e:
        print('people: governors failed:', e)
    try:
        for c in json.load(open(P('data', 'local', 'mayors.json')))['cities'].values():
            if c.get('name'):
                out.append((c['name'], 'Mayor of ' + c['city'] + ', ' + c['st'], [c['name'], 'Mayor ' + c['name'].split()[-1]]))
    except Exception as e:
        print('people: mayors failed:', e)
    seen, uniq = set(), []
    for n, o, ms in out:
        if n not in seen:
            seen.add(n); uniq.append((n, o, [m for m in ms if m and len(m) > 3]))
    return uniq


def interview_finder(old_queue):
    who_all = people()
    pats = [(n, o, re.compile(r'\b(' + '|'.join(re.escape(m) for m in ms) + r')\b', re.I)) for n, o, ms in who_all]
    done = {}
    for q in old_queue.get('items', []):
        if q.get('status') and q['status'] != 'to be checked':
            done[q['u']] = q
    found, status = [], {}
    for outlet, url in INTERVIEW_FEEDS:
        try:
            for it in rss_items(get(url).decode('utf-8', 'replace')):
                t, u = it['title'], it['link']
                show_feed = 'face-the-nation' in url
                sunday = 'whitehouse.gov' in url and re.search(r'sunday show|meet the press|face the nation|this week|'
                                                               r'state of the union|fox news sunday', t, re.I)
                if not u.startswith('https://') or not (show_feed or sunday or SHOW.search(t)):
                    continue
                who = [(n, o) for n, o, rx in pats if rx.search(t)]
                if not who and not sunday:     # a White House "Sunday shows" release is kept; it names who went on
                    continue
                try:
                    d = z(parsedate_to_datetime(it['pub']))
                except Exception:
                    d = z(NOW)
                if d < z(NOW - timedelta(days=QUEUE_DAYS)):
                    continue
                found.append({'id': 'iv:' + u, 't': t, 'u': u, 'd': d, 'outlet': outlet,
                              'who': [n for n, _ in who], 'office': [o for _, o in who], 'status': 'to be checked'})
            status[url] = 'ok'
        except Exception as e:
            status[url] = 'failed (%s)' % type(e).__name__
            print('interview feed', url, 'failed:', e)
    items, seen = [], set()
    for q in found + [q for q in old_queue.get('items', []) if q.get('d', '') >= z(NOW - timedelta(days=QUEUE_DAYS))]:
        if q['u'] in seen:
            continue
        seen.add(q['u'])
        if q['u'] in done:
            q = done[q['u']]      # keep the grader's status and note
        q.setdefault('id', 'iv:' + q['u'])
        items.append(q)
    items.sort(key=lambda q: q['d'], reverse=True)
    return items, status, len(who_all)


def validate(items, what):
    ids = set()
    for i in items:
        assert i['id'] not in ids, 'duplicate ' + i['id']; ids.add(i['id'])
        assert i['u'].startswith('https://'), what + ' link not https: ' + i['u']
        assert i['t'] and i['d'], what + ' missing title/date'
        assert not (GRADE_KEYS & set(i)), what + ' item carries a grade field'
        if what == 'ticker':
            assert i['kind'] in LABELS.values(), 'unknown label ' + i['kind']
            assert i.get('side') in ('said', 'done'), 'item not marked said or done: ' + i['id']
            assert not (i['side'] == 'said' and (i.get('related') or i.get('head_related'))), 'a statement can never count as an action'
            assert not LOADED.search(i['kind'] + ' ' + i.get('note', '')), 'loaded word in our wording'



def world():
    """Leaders of other countries speaking at summits the administration attends. Their own government's page only.
    Shown as Said, never graded (Said vs. Done grades US officials only)."""
    out = []
    for w in ADMIN.get('world_said', []):
        host = re.sub(r'^https://([^/]+)/.*$', r'\1', w['u'])
        if not w['u'].startswith('https://') or not any(host == d or host.endswith('.' + d) for d in ADMIN.get('world_domains', [])):
            continue
        i = {k: w[k] for k in ('id', 't', 'u', 'd', 'src', 'kind', 'event', 'country') if w.get(k)}
        i.update({'side': 'said', 'foreign': True, 'note': 'Not a US official: shown, never graded.'})
        try:
            get(w['u']); i['opened'] = True
        except Exception:
            pass
        out.append(i)
    return out


# What leads the ticker (Will, Dec 18, 2026: big actions first, routine notices after). Set by the type of official document
# only, the same for every party; titles, topics and grades play no part. Within a level, newest first.
#   1  presidential documents, signed or vetoed bills, agreements, nominations and confirmations, and rules the
#      Federal Register itself marks "significant" (Executive Order 12866)
#   2  statements   3  every other rule and proposed rule
STATEMENTS = {LABELS.get(k) for k in ('statement', 'remarks', 'briefing', 'readout')} - {None}


def lead(i):
    if i.get('foreign') or i['kind'] in STATEMENTS:
        return 2
    if i['id'].startswith('fra:') and not i.get('significant'):
        return 3
    return 1


def main():
    old_t = {'items': []}
    if os.path.exists(P('data', 'admin_ticker.json')):
        old_t = json.load(open(P('data', 'admin_ticker.json')))
    cut = z(NOW - timedelta(days=KEEP_DAYS))
    got, status, pres = {}, {}, None
    for name, fn in [('Federal Register', fed_register), ('White House actions', white_house),
                     ('Bills, summits and agreements', bills), ('Senate confirmations', senate),
                     ('Department actions', agencies), ('Department statements', statements),
                     ('World leaders at summits', world)]:
        try:
            r = fn()
            if name == 'Federal Register':
                r, pres = r
            got[name] = r; status[name] = 'ok'
        except Exception as e:
            status[name] = 'kept last good items (%s)' % type(e).__name__
            got[name] = [i for i in old_t.get('items', []) if i.get('feed') == name]
            print(name, 'failed:', e)
    items, seen = [], set()
    for name, L in got.items():
        for i in L:
            if i['d'] < cut or i['id'] in seen:
                continue
            # The same order shows in the White House feed (same day) and the Federal Register (days later): keep one.
            key = re.sub(r'\W+', ' ', i['t'].lower()).strip()[:80]
            if key in seen:
                continue
            seen.add(i['id']); seen.add(key)
            i['feed'] = name
            i['lead'] = lead(i)
            i.setdefault('side', 'done')
            h = promise_hits(i['t'])
            if h and pres in (None, ADMIN['president']['slug']) and i['side'] == 'done':
                i['related'] = h
            if not i.get('who'):
                w = head_hits(i['t'])
                if w:
                    i['who'] = w
            hp = head_promise_hits(i) if i['side'] == 'done' else []
            if hp:
                i['head_related'] = hp
            ev = events_for(i['t'])
            if ev:
                i['event'] = ev
            items.append(i)
    items.sort(key=lambda i: i['d'], reverse=True)
    items = items[:MAX_ITEMS]
    cross_check(items)
    validate(items, 'ticker')
    if not items:
        raise SystemExit('ticker would be empty; keeping the old file')
    evs = {}
    for ev in ADMIN.get('events', []):
        evs[ev['id']] = {'id': ev['id'], 'name': ev['name'], 'where': ev.get('where', ''), 'start': ev.get('start', ''), 'end': ev.get('end', '')}
    for i in items:
        for e in i.get('event', []):
            if e not in evs:
                evs[e] = {'id': e, 'name': e[5:].replace('-', ' ').upper() if len(e) < 14 else e[5:].replace('-', ' ').title(), 'where': '', 'start': i['d'][:10], 'end': ''}
            evs[e]['n'] = evs[e].get('n', 0) + 1
            evs[e]['last'] = max(evs[e].get('last', ''), i['d'])
    ticker = {'updated': z(NOW), 'president': pres or ADMIN['president']['slug'], 'feeds': status, 'items': items,
              'events': sorted(evs.values(), key=lambda e: e.get('last', ''), reverse=True)}
    switched = bool(pres and pres != ADMIN['president']['slug'])
    ticker['new_administration'] = switched
    if '--ticker-only' in sys.argv:
        tmp = P('data', 'admin_ticker.json.tmp')
        json.dump(ticker, open(tmp, 'w'), indent=1, ensure_ascii=False)
        os.replace(tmp, P('data', 'admin_ticker.json'))
        print('ticker only', len(items), status, '| newest', items[0]['d'], items[0]['t'][:80])
        return

    key = os.environ.get('YOUTUBE_API_KEY', '')
    old_m = json.load(open(P('data', 'admin_moments.json'))) if os.path.exists(P('data', 'admin_moments.json')) else {'items': []}
    clips = youtube(key) if key else []
    # Stored clip data is refreshed or dropped within 30 days (YouTube API rule).
    keep = [c for c in old_m.get('items', []) if c.get('d', '') >= z(NOW - timedelta(days=30)) and key]
    m, ids = [], set()
    for c in clips + keep:
        if c['id'] not in ids:
            ids.add(c['id']); m.append(c)
    m.sort(key=lambda c: c['d'], reverse=True)
    validate(m, 'moments')
    moments = {'updated': z(NOW), 'source': 'youtube-api' if key else 'none', 'items': m[:60],
               'note': '' if key else 'Clips start when the YouTube key is added. Interviews below come from the outlets\' own pages.'}

    old_q = json.load(open(P('data', 'admin_queue.json'))) if os.path.exists(P('data', 'admin_queue.json')) else {'items': []}
    for q in old_q.get('items', []):          # older queue rows had no id/outlet
        q.setdefault('id', 'iv:' + q['u']); q.setdefault('outlet', 'The White House' if 'whitehouse.gov' in q['u'] else '')
    qi, qs, npeople = interview_finder(old_q)
    for c in m:
        if re.search(r'meet the press|face the nation|this week|state of the union|fox news sunday|interview', c['t'], re.I) \
                and c['u'] not in {q['u'] for q in qi}:
            qi.append({'id': 'iv:' + c['u'], 't': c['t'], 'u': c['u'], 'd': c['d'], 'outlet': c['outlet'], 'who': c['who'], 'status': 'to be checked'})
    for q in qi:
        assert q['u'].startswith('https://'), 'queue link not https: ' + q['u']
        assert not (GRADE_KEYS & set(q)), 'queue row carries a grade field'
    queue = {'updated': z(NOW), 'people': npeople, 'feeds': qs, 'items': qi[:300]}

    # Statement history (paid side, test version): everything the ticker ever showed, kept past the 45-day window.
    # Same fields as the ticker; never a grade field. Said items stay Said; only promises carry a Said vs. Done result.
    hist_p = P('data', 'admin_history.json')
    old_h = json.load(open(hist_p)) if os.path.exists(hist_p) else {'items': []}
    hk = ('id', 't', 'u', 'd', 'kind', 'side', 'src', 'feed', 'who', 'event', 'matched', 'related', 'head_related', 'foreign', 'country')
    seen_h, hist = set(), []
    for i in items + old_h.get('items', []):
        if i['id'] in seen_h or not i.get('u', '').startswith('https://'):
            continue
        seen_h.add(i['id']); hist.append({k: i[k] for k in hk if i.get(k)})
    hist.sort(key=lambda i: i['d'], reverse=True)
    assert not any(GRADE_KEYS & set(i) for i in hist), 'history row carries a grade field'
    history = {'updated': z(NOW), 'since': (hist[-1]['d'] if hist else z(NOW)), 'items': hist[:8000]}

    for f, obj in [('admin_ticker.json', ticker), ('admin_moments.json', moments), ('admin_queue.json', queue), ('admin_history.json', history)]:
        tmp = P('data', f + '.tmp')
        json.dump(obj, open(tmp, 'w'), indent=1, ensure_ascii=False)
        os.replace(tmp, P('data', f))
    print('ticker', len(items), status, '| moments', len(m), '| queue', len(queue['items']), '| president', pres, '| switched', switched)


if __name__ == '__main__':
    main()
