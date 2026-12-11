"""Where You Stand: refresh recent headlines for every official.

Usage: python3 -I refresh.py PEOPLE_JSON PREV_DIR OUT_DIR HOUR
  PEOPLE_JSON  list of {k,name,st,state,role,tier}
  PREV_DIR     folder of previous news/<ST>.json docs (may be empty)
  OUT_DIR      where to write news/<ST>.json docs
  HOUR         0-23; state legislators in one of 8 state groups (HOUR % 8) are refreshed this run
Tier 1 (Congress, governors) is refreshed every run -> news/<ST>.json; legislators -> newsleg/<ST>.json.
Headlines: Google News RSS search for the exact name plus the state, last 7 days.
A headline is kept only if:
  - it names the person: Congress and governors by last name; state legislators by first name,
    or by a title such as "Rep." or "Sen." right before the last name (common names otherwise pull in
    other people, e.g. athletes or obituaries);
  - its outlet is a news outlet, not a profile, stock-tracker, net-worth or obituary site (scripts/news_rules.json);
  - it is no more than 7 days old.
Officials' own releases and party-caucus releases are kept but marked "k": "release" so the page labels them.
"""
import json, os, re, socket, sys, time, html, urllib.request, urllib.parse
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

people_path, prev_dir, out_dir, hour = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
people = json.load(open(people_path))
if isinstance(people, dict): people = people.get('rows', people.get('data', {}).get('rows'))
people = [p if isinstance(p, dict) else dict(zip(['k','name','st','state','tier'], p)) for p in people]
os.makedirs(out_dir, exist_ok=True)
STATE_NAMES = {p['name']: p.get('state', '') for p in people}
RULES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'news_rules.json')))
NOT_NEWS_SRC = re.compile(RULES['not_news_sources'], re.I)
NOT_NEWS_TITLE = re.compile(RULES['not_news_titles'], re.I)
RELEASE = re.compile(RULES['press_release_sources'], re.I)
RELEASE_TITLE = re.compile(RULES['press_release_titles'], re.I)
CONTEXT = re.compile(RULES['legislative_context'], re.I)
SPORTS = re.compile(RULES['sports_entertainment_sources'], re.I)
TITLES = RULES['legislator_titles']
SUBSTACK_OK = [x['name'].lower() for x in RULES.get('substack', {}).get('publications', [])]


def substack_status(src):
    """None if not Substack; True if a vetted Substack publication; False if an unvetted one."""
    s = src.lower()
    if 'substack' not in s and not any(n == s.strip() for n in SUBSTACK_OK):
        return None
    return any(n in s for n in SUBSTACK_OK)
NOW = datetime.now(timezone.utc)


def name_parts(name):
    parts = re.sub(r'\b(Jr|Sr|II|III|IV)\.?$', '', name.replace('"', ' ')).replace(',', ' ').split()
    parts = [x for x in parts if not re.fullmatch(r'[A-Z]\.?', x)] or parts
    return parts[0].lower(), parts[-1].lower()


def is_release(item):
    return bool(RELEASE.search(item.get('s', '')) or RELEASE_TITLE.search(item.get('t', '')))


def names_person(name, item, tier):
    _, last = name_parts(name)
    t = item.get('t', '').lower()
    if not re.search(r'\b' + re.escape(last) + r'\b', t):
        return False
    if tier == 1:
        return True
    if SPORTS.search(item.get('s', '')):
        return False
    if re.search(r'\b(' + TITLES + r')\.?\s+' + re.escape(last) + r'\b', t):
        return True
    state = STATE_NAMES.get(name, '')
    if CONTEXT.search(t) or (state and state.lower() in t):
        return True
    return is_release(item)


def keep(item, name, tier):
    if not item.get('u', '').startswith('https://'):
        return False
    if NOT_NEWS_SRC.search(item.get('s', '')) or NOT_NEWS_TITLE.search(item.get('t', '')):
        return False
    sub = substack_status(item.get('s', ''))
    if sub is False:   # Substack newsletters only from the vetted list (news_rules.json "substack")
        return False
    if not names_person(name, item, tier):
        return False
    try:
        if (NOW - datetime.fromisoformat(item['d'].replace('Z', '+00:00'))).days > 7:
            return False
    except Exception:
        return False
    if is_release(item) or re.search(r'\b' + re.escape(name_parts(name)[1]) + r'\b', item.get('s', '').lower()):
        item['k'] = 'release'
    elif sub:
        item['k'] = 'newsletter'
    else:
        item.pop('k', None)
    return True

def load_prev(st):
    p = os.path.join(prev_dir, st + '.json')
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    d = d.get('data', d)
    return d.get('people', {}) or {}

def fetch(person):
    q = '"%s" %s when:7d' % (person['name'], person['state'])
    url = 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=en-US&gl=US&ceid=US:en'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    raw = urllib.request.urlopen(req, timeout=10).read().decode('utf-8', 'replace')
    out = []
    for item in re.findall(r'<item>(.*?)</item>', raw, re.S):
        def tag(t):
            m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), item, re.S)
            return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''
        title, link, src, pub = tag('title'), tag('link'), tag('source'), tag('pubDate')
        if not link.startswith('https://'):
            continue
        if src and title.endswith(' - ' + src):
            title = title[: -len(' - ' + src)]
        try:
            iso = parsedate_to_datetime(pub).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
        except Exception:
            iso = ''
        item = {'t': title[:220], 'u': link, 's': src[:80], 'd': iso}
        if keep(item, person['name'], person['tier']):
            out.append(item)
    out.sort(key=lambda x: x['d'], reverse=True)
    return out[:3]

now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
# tier 1 -> collection "news" (every run, all states); tier 2 -> collection "newsleg" (one group of states per run, 8 groups)
states = sorted({p['st'] for p in people})
group = states if hour < 0 else [st for i, st in enumerate(states) if i % 8 == hour % 8]
due = ([] if hour < 0 else [p for p in people if p['tier'] == 1]) + [p for p in people if p['tier'] != 1 and p['st'] in group]
prev1 = {st: load_prev('news/' + st) for st in states}
prev2 = {st: load_prev('newsleg/' + st) for st in group}
ok = fail = streak = skipped = 0
START = time.time()
BUDGET = 12 * 60   # stop starting new searches after 12 minutes so the update always finishes and saves
socket.setdefaulttimeout(12)   # no single search can hang the run
import threading
from concurrent.futures import ThreadPoolExecutor
LOCK = threading.Lock()

def one(p):
    global ok, fail, streak, skipped
    with LOCK:
        if time.time() - START > BUDGET or streak >= 30:   # out of time, or Google News is refusing us for now
            skipped += 1
            return
    try:
        items = fetch(p)[:2]
        with LOCK:
            (prev1 if p['tier'] == 1 else prev2)[p['st']][p['name']] = items
            ok += 1
            streak = 0
    except Exception:
        with LOCK:
            fail += 1
            streak += 1
    time.sleep(0.2)

# 6 searches at a time: about 6x faster than one by one, still gentle on Google News
with ThreadPoolExecutor(max_workers=6) as pool:
    list(pool.map(one, due))
# re-check every saved headline (including ones from earlier runs) against the same rules
for data, tier in ((prev1, 1), (prev2, 2)):
    for st, ppl in data.items():
        for name in list(ppl):
            ppl[name] = [x for x in ppl[name] if keep(x, name, tier)][:2]
            if not ppl[name]:
                del ppl[name]
for sub, data in ((('newsleg', prev2),) if hour < 0 else (('news', prev1), ('newsleg', prev2))):
    os.makedirs(os.path.join(out_dir, sub), exist_ok=True)
    for st, ppl in data.items():
        json.dump({'updated': now, 'people': ppl}, open(os.path.join(out_dir, sub, st + '.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps({'refreshed': ok, 'failed': fail, 'skipped': skipped, 'minutes': round((time.time() - START) / 60, 1), 'due': len(due), 'leg_states': group, 'at': now}))
