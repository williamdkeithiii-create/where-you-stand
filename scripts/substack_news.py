"""Where You Stand: add headlines from vetted Substack newsletters.

Usage: python3 -I substack_news.py PEOPLE_JSON ROOT [FEED_DIR]
  PEOPLE_JSON  list of {k,name,st,state,role,tier}
  ROOT         repo folder holding news/<ST>.json (Congress, governors) and newsleg/<ST>.json (legislators)
  FEED_DIR     optional: read <publication>.xml files from here instead of the web (for testing)

Only the publications listed under "substack" in scripts/news_rules.json are read, and only when
"read_feeds" is true there. A post is added for an official only if:
  - its title or summary names the official's full name (first and last), and for state legislators
    the publication covers their state (national ones, "st": "US", cover Congress and governors only);
  - its title isn't opinion or housekeeping (not_news_titles, substack.skip_titles);
  - it is no more than 7 days old and its link is https.
Each official gets at most substack.max_per_person newsletter headlines, and never more than 2 headlines
in total, so a newsletter never pushes out regular news. Newsletter headlines carry "k": "newsletter",
which the page labels.
"""
import json, os, re, sys, html, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

people_path, root = sys.argv[1], sys.argv[2]
feed_dir = sys.argv[3] if len(sys.argv) > 3 else None
RULES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'news_rules.json')))
CFG = RULES.get('substack', {})
if not CFG.get('read_feeds'):
    print(json.dumps({'substack': 'off'}))
    sys.exit(0)
NOT_TITLE = re.compile(RULES['not_news_titles'], re.I)
SKIP = re.compile(CFG.get('skip_titles') or r'(?!x)x', re.I)
MAX = int(CFG.get('max_per_person', 1))
NOW = datetime.now(timezone.utc)

people = json.load(open(people_path))
if isinstance(people, dict): people = people.get('rows', people.get('data', {}).get('rows'))
people = [p if isinstance(p, dict) else dict(zip(['k', 'name', 'st', 'state', 'tier'], p)) for p in people]


def full_name_rx(name):
    parts = re.sub(r'\b(Jr|Sr|II|III|IV)\.?$', '', name.replace('"', ' ')).replace(',', ' ').split()
    parts = [x for x in parts if not re.fullmatch(r'[A-Z]\.?', x)] or parts
    if len(parts) < 2:
        return None
    return re.compile(r'\b' + re.escape(parts[0]) + r'\b(\s+\S+){0,2}?\s+' + re.escape(parts[-1]) + r'\b', re.I)


def text(el, tag):
    x = el.find(tag)
    return (x.text or '').strip() if x is not None and x.text else ''


def read_feed(pub):
    if feed_dir:
        slug = re.sub(r'\W+', '-', pub['name'].lower()).strip('-')
        path = os.path.join(feed_dir, slug + '.xml')
        if not os.path.exists(path):
            return []
        raw = open(path, 'rb').read()
    else:
        req = urllib.request.Request(pub['feed'], headers={'User-Agent': 'WhereYouStand/1.0 (headline links)'})
        raw = urllib.request.urlopen(req, timeout=20).read()
    out = []
    for it in ET.fromstring(raw).iter('item'):
        t = html.unescape(text(it, 'title'))
        u = text(it, 'link')
        desc = re.sub(r'<[^>]+>', ' ', html.unescape(text(it, 'description')))
        try:
            d = parsedate_to_datetime(text(it, 'pubDate')).astimezone(timezone.utc)
        except Exception:
            continue
        if not t or not u.startswith('https://') or (NOW - d).days > 7:
            continue
        if NOT_TITLE.search(t) or SKIP.search(t):
            continue
        out.append({'t': t, 'u': u, 'desc': desc, 'd': d.strftime('%Y-%m-%dT%H:%M:%SZ')})
    return out


def load(sub, st):
    p = os.path.join(root, sub, st + '.json')
    if not os.path.exists(p):
        return None, p
    return json.load(open(p)), p


posts = []
errors = []
for pub in CFG.get('publications', []):
    try:
        for x in read_feed(pub):
            x['s'] = pub['name']
            x['pub_st'] = pub.get('st', 'US')
            posts.append(x)
    except Exception as e:
        errors.append(pub['name'] + ': ' + type(e).__name__)

added = 0
changed = {}
for p in people:
    rx = full_name_rx(p.get('name', ''))
    if not rx:
        continue
    tier = int(p.get('tier') or 2)
    st = p.get('st', '')
    for x in posts:
        if x['pub_st'] == 'US' and tier != 1:
            continue
        if x['pub_st'] != 'US' and x['pub_st'] != st:
            continue
        if not (rx.search(x['t']) or rx.search(x['desc'])):
            continue
        sub = 'news' if tier == 1 else 'newsleg'
        key = (sub, st)
        if key not in changed:
            doc, path = load(sub, st)
            if doc is None:
                doc = {'updated': NOW.strftime('%Y-%m-%dT%H:%M:%SZ'), 'people': {}}
            changed[key] = (doc, path)
        doc = changed[key][0]
        ppl = doc.setdefault('people', {})
        items = ppl.setdefault(p['name'], [])
        if any(i.get('u') == x['u'] for i in items):
            continue
        if sum(1 for i in items if i.get('k') == 'newsletter') >= MAX or len(items) >= 2:
            continue
        items.append({'t': x['t'], 'u': x['u'], 's': x['s'], 'd': x['d'], 'k': 'newsletter'})
        added += 1

for (sub, st), (doc, path) in changed.items():
    if not doc['people']:
        continue
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(doc, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps({'substack_posts': len(posts), 'added': added, 'errors': errors}))
