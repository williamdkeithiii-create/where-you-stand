"""Where You Stand: switch the member roster to a new Congress, from the official lists.

Runs every hour (in update.yml) but only does something when a new Congress has started
(Jan 3 of every odd year, e.g. the 120th Congress on Jan 3, 2027) and the page still shows the old one.

Sources (official only):
  House:  https://clerk.house.gov/xml/lists/MemberData.xml   (must already say the new Congress number)
  Senate: https://www.senate.gov/general/contact_information/senators_cfm.xml
What it changes:
  index.html          the embedded roster (CONG), the Congress number marker, the resigned-members list (GONE),
                      and a photo list for new members (NEWPH, public-domain photos from unitedstates/images)
  data/congress.json  party for every member; attendance restarts for the new Congress
  scripts/people.json the names the headline search uses
Returning members keep their voting record. New members start with no record ("no key votes yet"),
which fills in from their first roll calls. Nothing is written unless every check passes:
at least 425 House members and 98 senators, no state with more than 2 senators, every seat has a valid state.

Usage: python3 -I scripts/build_roster.py [ROOT] [--simulate]
  --simulate   run against today's lists even if no new Congress has started (writes nothing; prints the diff)
"""
import datetime as dt, html, json, os, re, sys, urllib.request

ROOT = next((a for a in sys.argv[1:] if not a.startswith('--')), '.')
SIM = '--simulate' in sys.argv
FORCE = '--force-test' in sys.argv   # testing only: write even though no new Congress has started
UA = {'User-Agent': 'WhereYouStand/1.0 (nonpartisan voter guide)'}
FIPS = {'AL': '01', 'AK': '02', 'AZ': '04', 'AR': '05', 'CA': '06', 'CO': '08', 'CT': '09', 'DE': '10', 'DC': '11', 'FL': '12', 'GA': '13', 'HI': '15',
        'ID': '16', 'IL': '17', 'IN': '18', 'IA': '19', 'KS': '20', 'KY': '21', 'LA': '22', 'ME': '23', 'MD': '24', 'MA': '25', 'MI': '26', 'MN': '27',
        'MS': '28', 'MO': '29', 'MT': '30', 'NE': '31', 'NV': '32', 'NH': '33', 'NJ': '34', 'NM': '35', 'NY': '36', 'NC': '37', 'ND': '38', 'OH': '39',
        'OK': '40', 'OR': '41', 'PA': '42', 'RI': '44', 'SC': '45', 'SD': '46', 'TN': '47', 'TX': '48', 'UT': '49', 'VT': '50', 'VA': '51', 'WA': '53',
        'WV': '54', 'WI': '55', 'WY': '56', 'AS': '60', 'GU': '66', 'MP': '69', 'PR': '72', 'VI': '78'}
TERR = {'DC', 'PR', 'GU', 'VI', 'AS', 'MP'}
STN = {'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado', 'CT': 'Connecticut', 'DE': 'Delaware',
       'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia', 'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa',
       'KS': 'Kansas', 'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland', 'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota',
       'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey',
       'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma', 'OR': 'Oregon',
       'PA': 'Pennsylvania', 'RI': 'Rhode Island', 'SC': 'South Carolina', 'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah',
       'VT': 'Vermont', 'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming', 'AS': 'American Samoa',
       'GU': 'Guam', 'MP': 'Northern Mariana Islands', 'PR': 'Puerto Rico', 'VI': 'U.S. Virgin Islands'}


def congress_on(d):
    c = 1 + (d.year - 1789) // 2
    if d.year % 2 == 1 and d < dt.date(d.year, 1, 3):
        c -= 1
    return c


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read().decode('utf-8', 'replace')


def tag(x, t):
    m = re.search(r'<%s(?:\s[^>]*)?>(.*?)</%s>' % (t, t), x, re.S)
    return html.unescape(m.group(1)).strip() if m else ''


def done(msg):
    print(json.dumps({'roster': msg})); sys.exit(0)


HTML = os.path.join(ROOT, 'index.html')
page = open(HTML, encoding='utf-8').read()
mk = re.search(r'/\*CONG-NUM:(\d+)\*/', page)
have = int(mk.group(1)) if mk else 119
want = congress_on(dt.date.today())
if FORCE: want = have + 1
if want <= have and not SIM and not FORCE:
    done('up to date (%dth Congress)' % have)

# ---- official lists ----
hx = get('https://clerk.house.gov/xml/lists/MemberData.xml')
hnum = int(re.sub(r'\D', '', tag(hx, 'congress-num')) or 0)
if hnum < want and not SIM and not FORCE:
    done('House list still shows the %dth Congress; will try again next hour' % hnum)
house = []
for m in re.findall(r'<member>(.*?)</member>', hx, re.S):
    sd = tag(m, 'statedistrict'); b = tag(m, 'bioguideID')
    if not b:
        continue  # vacant seat
    st = {'AQ': 'AS'}.get(sd[:2], sd[:2]); d = sd[2:]   # the Clerk writes American Samoa as AQ
    name = tag(m, 'official-name') or (tag(m, 'firstname') + ' ' + tag(m, 'lastname'))
    house.append({'b': b, 'n': name, 'st': st, 'd': d, 'party': tag(m, 'party'),
                  'sworn': (re.search(r'<sworn-date date="(\d+)"', m) or [None, ''])[1]})
sx = get('https://www.senate.gov/general/contact_information/senators_cfm.xml')
senate = []
for m in re.findall(r'<member>(.*?)</member>', sx, re.S):
    b = tag(m, 'bioguide_id')
    if b:
        senate.append({'b': b, 'n': (tag(m, 'first_name') + ' ' + tag(m, 'last_name')).strip(), 'st': tag(m, 'state'), 'party': tag(m, 'party')})

# ---- checks ----
probs = []
if len(house) < 425: probs.append('only %d House members listed' % len(house))
if len(senate) < 98: probs.append('only %d senators listed' % len(senate))
cnt = {}
for s in senate: cnt[s['st']] = cnt.get(s['st'], 0) + 1
probs += ['%s has %d senators' % (k, v) for k, v in cnt.items() if v > 2]
probs += ['unknown state %s' % x['st'] for x in house + senate if x['st'] not in FIPS]
if probs:
    done('stopped, nothing written: ' + '; '.join(probs))

# ---- roster ----
m = re.search(r"(const CONG = JSON\.parse\(')(.*?)('\);\n)", page, re.S)
old = json.loads(m.group(2).replace("\\'", "'").replace('\\\\', '\\'))
byb = {r['b']: r for r in old}
new, added, kept = [], [], 0
for s in senate:
    r = dict(byb.get(s['b']) or {'b': s['b'], 'n': s['n'], 'p': {}, 'r': {}, 'new': 1})
    if s['b'] not in byb or byb[s['b']].get('c') != 'S':
        r.update({'p': {}, 'r': {}, 'new': 1}); r.pop('f', None); added.append(r)
    else:
        kept += 1
    r.update({'c': 'S', 'st': s['st'], 'g': None}); new.append(r)
for h in sorted(house, key=lambda x: (x['st'], x['d'])):
    g = None if h['st'] in TERR else FIPS[h['st']] + ('00' if h['d'] in ('00', 'AL', '') else h['d'].zfill(2))
    r = dict(byb.get(h['b']) or {'b': h['b'], 'n': h['n'], 'p': {}, 'r': {}, 'new': 1})
    if h['b'] not in byb or byb[h['b']].get('c') != 'H':
        r.update({'p': {}, 'r': {}, 'new': 1}); r.pop('f', None); added.append(r)
    else:
        kept += 1
    r.update({'c': 'H', 'st': h['st'], 'g': g}); new.append(r)
gone = [r for r in old if r['b'] not in {x['b'] for x in new}]
summary = {'congress': want, 'members': len(new), 'returning': kept, 'new': [r['n'] + ' (' + r['c'] + '-' + r['st'] + ')' for r in added],
           'leaving': [r['n'] + ' (' + r['c'] + '-' + r['st'] + ')' for r in gone]}
if SIM:
    print(json.dumps({'simulate': summary}, indent=1)); sys.exit(0)

enc = json.dumps(new, ensure_ascii=False, separators=(',', ':')).replace('\\', '\\\\').replace("'", "\\'")
page = page[:m.start(2)] + enc + page[m.end(2):]
page = re.sub(r'const GONE=\{.*?\};', 'const GONE={};', page, count=1, flags=re.S)
newph = {r['b']: 'https://unitedstates.github.io/images/congress/225x275/%s.jpg' % r['b'] for r in added}
if 'const NEWPH=' in page:
    page = re.sub(r'const NEWPH=\{.*?\};', 'const NEWPH=' + json.dumps(newph) + ';', page, count=1)
page = re.sub(r'/\*CONG-NUM:\d+\*/', '/*CONG-NUM:%d*/' % want, page) if mk else page.replace('const CONG = JSON.parse(', '/*CONG-NUM:%d*/const CONG = JSON.parse(' % want, 1)
open(HTML, 'w', encoding='utf-8').write(page)

# party for every member, attendance restarts for the new Congress
CF = os.path.join(ROOT, 'data', 'congress.json')
C = json.load(open(CF)); docs = C['docs']
now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
docs['party'] = {'data': {x['b']: x['party'] for x in house + senate}, 'updated': now}
start = '%d-01-03' % dt.date.today().year
for k in ('att_H', 'att_S'):
    docs[k] = {'data': {'from': start, 'to': start, 'm': {}, 'n': 0, 'rolls': [], 'cong': want, 'yr': dt.date.today().year}, 'updated': now}
C['exported'] = now
json.dump(C, open(CF, 'w'), separators=(',', ':'), ensure_ascii=False)

# headline search names
PF = os.path.join(ROOT, 'scripts', 'people.json')
P = json.load(open(PF)); rows = P['rows']
drop = {r['st'] + '|' + r['n'] for r in gone}
rows = [x for x in rows if not (x[4] == 1 and x[0] in drop)]
have_keys = {x[0] for x in rows}
for r in added:
    k = r['st'] + '|' + r['n']
    if k not in have_keys: rows.append([k, r['n'], r['st'], STN[r['st']], 1])
P['rows'] = rows
json.dump(P, open(PF, 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps({'switched': summary}))
