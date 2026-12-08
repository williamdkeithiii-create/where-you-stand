"""Where You Stand: refresh recent headlines for every official.

Usage: python3 -I refresh.py PEOPLE_JSON PREV_DIR OUT_DIR HOUR
  PEOPLE_JSON  list of {k,name,st,state,role,tier}
  PREV_DIR     folder of previous news/<ST>.json docs (may be empty)
  OUT_DIR      where to write news/<ST>.json docs
  HOUR         0-23; state legislators in one of 8 state groups (HOUR % 8) are refreshed this run
Tier 1 (Congress, governors) is refreshed every run -> news/<ST>.json; legislators -> newsleg/<ST>.json.
Headlines: Google News RSS search for the exact name plus the state, last 7 days,
kept only if the headline or source text names the person's last name.
"""
import json, os, re, sys, time, html, urllib.request, urllib.parse
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

people_path, prev_dir, out_dir, hour = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
people = json.load(open(people_path))
if isinstance(people, dict): people = people.get('rows', people.get('data', {}).get('rows'))
people = [p if isinstance(p, dict) else dict(zip(['k','name','st','state','tier'], p)) for p in people]
os.makedirs(out_dir, exist_ok=True)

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
    raw = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'replace')
    last = person['name'].replace(' Jr.', '').replace(' Sr.', '').split()[-1].lower()
    out = []
    for item in re.findall(r'<item>(.*?)</item>', raw, re.S):
        def tag(t):
            m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), item, re.S)
            return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''
        title, link, src, pub = tag('title'), tag('link'), tag('source'), tag('pubDate')
        if not link.startswith('https://') or last not in title.lower():
            continue
        if src and title.endswith(' - ' + src):
            title = title[: -len(' - ' + src)]
        try:
            iso = parsedate_to_datetime(pub).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
        except Exception:
            iso = ''
        out.append({'t': title[:220], 'u': link, 's': src[:80], 'd': iso})
    out.sort(key=lambda x: x['d'], reverse=True)
    return out[:3]

now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
# tier 1 -> collection "news" (every run, all states); tier 2 -> collection "newsleg" (one group of states per run, 8 groups)
states = sorted({p['st'] for p in people})
group = states if hour < 0 else [st for i, st in enumerate(states) if i % 8 == hour % 8]
due = ([] if hour < 0 else [p for p in people if p['tier'] == 1]) + [p for p in people if p['tier'] != 1 and p['st'] in group]
prev1 = {st: load_prev('news/' + st) for st in states}
prev2 = {st: load_prev('newsleg/' + st) for st in group}
ok = fail = 0
for p in due:
    try:
        items = fetch(p)[:2]
        (prev1 if p['tier'] == 1 else prev2)[p['st']][p['name']] = items
        ok += 1
    except Exception:
        fail += 1
    time.sleep(0.15)
for sub, data in ((('newsleg', prev2),) if hour < 0 else (('news', prev1), ('newsleg', prev2))):
    os.makedirs(os.path.join(out_dir, sub), exist_ok=True)
    for st, ppl in data.items():
        json.dump({'updated': now, 'people': ppl}, open(os.path.join(out_dir, sub, st + '.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps({'refreshed': ok, 'failed': fail, 'due': len(due), 'leg_states': group, 'at': now}))
