"""Where You Stand: recent news about each state's government, and about governors and senators.

data/state.json   docs keyed by state FIPS: {"items": [{"s": "Outlet, Mon D, YYYY", "t": headline, "u": url}], "updated": "Mon D, H:MM AM PT"}
data/official.json docs keyed by slug: {"name": ..., "items": [...], "updated": ...}  (built from the hourly per-official headlines in news/)
Source: Google News search (last 2 days for states). A state item is kept only if its headline names the state and
mentions its legislature, lawmakers, governor or a state agency, so unrelated stories are left out.
Usage: python3 -I scripts/update_state_news.py [ROOT]
"""
import datetime as dt, html, json, os, re, sys, time, urllib.parse, urllib.request
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
UA = {'User-Agent': 'Mozilla/5.0 (WhereYouStand nonpartisan voter guide)'}
PT = ZoneInfo('America/Los_Angeles')
now_pt = dt.datetime.now(PT)
stamp = now_pt.strftime('%b %-d, %-I:%M %p PT')
FIPS = {'01': 'Alabama', '02': 'Alaska', '04': 'Arizona', '05': 'Arkansas', '06': 'California', '08': 'Colorado', '09': 'Connecticut', '10': 'Delaware', '11': 'District of Columbia',
        '12': 'Florida', '13': 'Georgia', '15': 'Hawaii', '16': 'Idaho', '17': 'Illinois', '18': 'Indiana', '19': 'Iowa', '20': 'Kansas', '21': 'Kentucky', '22': 'Louisiana', '23': 'Maine',
        '24': 'Maryland', '25': 'Massachusetts', '26': 'Michigan', '27': 'Minnesota', '28': 'Mississippi', '29': 'Missouri', '30': 'Montana', '31': 'Nebraska', '32': 'Nevada', '33': 'New Hampshire',
        '34': 'New Jersey', '35': 'New Mexico', '36': 'New York', '37': 'North Carolina', '38': 'North Dakota', '39': 'Ohio', '40': 'Oklahoma', '41': 'Oregon', '42': 'Pennsylvania', '44': 'Rhode Island',
        '45': 'South Carolina', '46': 'South Dakota', '47': 'Tennessee', '48': 'Texas', '49': 'Utah', '50': 'Vermont', '51': 'Virginia', '53': 'Washington', '54': 'West Virginia', '55': 'Wisconsin', '56': 'Wyoming'}
RULES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'news_rules.json')))
NOT_NEWS_SRC = re.compile(RULES['not_news_sources'], re.I)
NOT_NEWS_TITLE = re.compile(RULES['not_news_titles'], re.I)
SUBSTACK_OK = [x['name'].lower() for x in RULES.get('substack', {}).get('publications', [])]
RELEASE = re.compile(RULES['press_release_sources'], re.I)
RELEASE_TITLE = re.compile(RULES['press_release_titles'], re.I)
GOV = re.compile(r'legislat|lawmaker|\bgov\.|governor|state senate|state house|assembly|general assembly|\bbill\b|state agency|department of|attorney general|statehouse|capitol|budget|special session', re.I)


def get(u):
    for a in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25).read().decode('utf-8', 'replace')
        except Exception: time.sleep(2 * (a + 1))
    return ''


def tag(x, t):
    m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), x, re.S)
    return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''


def state_items(name):
    q = '"%s" (legislature OR lawmakers OR governor) when:2d' % name
    raw = get('https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=en-US&gl=US&ceid=US:en')
    out, seen = [], set()
    for it in re.findall(r'<item>(.*?)</item>', raw, re.S):
        t, u, src, pub = tag(it, 'title'), tag(it, 'link'), tag(it, 'source'), tag(it, 'pubDate')
        if src and t.endswith(' - ' + src): t = t[:-len(' - ' + src)]
        short = name.replace('District of Columbia', 'D.C.')
        if 'substack' in src.lower() and not any(n in src.lower() for n in SUBSTACK_OK): continue   # only vetted Substack newsletters
        if NOT_NEWS_SRC.search(src) or NOT_NEWS_TITLE.search(t): continue   # profile, stock-tracker, obituary and aggregator sites (news_rules.json)
        if not u.startswith('https://') or (name.lower() not in t.lower() and short.lower() not in t.lower()) or not GOV.search(t): continue
        k = re.sub(r'\W+', '', t.lower())[:60]
        if k in seen: continue
        seen.add(k)
        try: d = parsedate_to_datetime(pub).astimezone(PT); ds = d.strftime('%b %-d, %Y'); sort = d.timestamp(); iso = d.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
        except Exception: ds, sort, iso = '', 0, ''
        rel = 'Press release · ' if (RELEASE.search(src) or RELEASE_TITLE.search(t)) else ''
        out.append((sort, {'s': (rel + src + ', ' + ds).strip(', '), 't': t[:220], 'u': u, 'd': iso}))
    out.sort(key=lambda x: -x[0])
    return [x[1] for x in out[:3]]


S = json.load(open(os.path.join(ROOT, 'data', 'state.json')))
n_state = 0
for f, name in FIPS.items():
    items = state_items(name)
    old = S['docs'].get(f, {}).get('items', [])
    S['docs'][f] = {'items': items, 'updated': stamp}
    n_state += bool(items)
    time.sleep(0.3)
S['exported'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
json.dump(S, open(os.path.join(ROOT, 'data', 'state.json'), 'w'), separators=(',', ':'), ensure_ascii=False)

# Officials (governors, senators): reuse the verified per-person headlines in news/<ST>.json
O = json.load(open(os.path.join(ROOT, 'data', 'official.json')))
heads = {}
for fn in os.listdir(os.path.join(ROOT, 'news')):
    try: heads.update(json.load(open(os.path.join(ROOT, 'news', fn))).get('people', {}))
    except Exception: pass
n_off = 0
for slug, doc in O['docs'].items():
    h = heads.get(doc.get('name', ''))
    if not h:
        if doc.get('items'):   # older headlines that no longer pass the rules come off
            doc['items'] = []; doc['updated'] = now_pt.strftime('%b %-d'); n_off += 1
        continue
    items = []
    for x in h[:2]:
        try: ds = dt.datetime.fromisoformat(x['d'].replace('Z', '+00:00')).astimezone(PT).strftime('%b %-d')
        except Exception: ds = ''
        rel = 'Press release · ' if x.get('k') == 'release' else ''
        items.append({'s': (rel + x.get('s', '') + ', ' + ds).strip(', '), 't': x['t'], 'u': x['u'], 'd': x.get('d', '')})
    if items:
        doc['items'] = items; doc['updated'] = now_pt.strftime('%b %-d'); n_off += 1
O['exported'] = S['exported']
json.dump(O, open(os.path.join(ROOT, 'data', 'official.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps({'states_with_news': n_state, 'officials_updated': n_off}))
