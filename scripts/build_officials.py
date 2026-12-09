"""Where You Stand: state and local officials roster (layer 1 of state + local coverage).

Reads the Open States people data (github.com/openstates/people, public domain / CC0) and writes:
  data/officials/<ST>.json   every state legislator serving today, statewide executives
                             (governor, lieutenant governor, attorney general, secretary of state, ...)
                             and the mayors Open States tracks for that state
  data/officials/index.json  counts per state and chamber, plus differences from the roster
                             the live site uses today (scripts/people.json), so gaps are visible

Only roles that are in effect today are kept: a role that has ended, or starts in the future
(for example members elected in November who are sworn in next year), is left out until it applies.
Each record keeps the official source pages Open States lists, so every name can be checked.

Safety: if a state's legislator count falls by more than 10 percent from the saved file, the saved
file is kept and the state is flagged in index.json (an upstream glitch must not wipe a state).

Usage: python3 -I scripts/build_officials.py OPENSTATES_PEOPLE_DIR REPO_ROOT [YYYY-MM-DD]
"""
import glob, json, os, sys
from datetime import date

import yaml

SRC, ROOT = sys.argv[1], sys.argv[2]
TODAY = sys.argv[3] if len(sys.argv) > 3 else date.today().isoformat()
OUT = os.path.join(ROOT, 'data', 'officials')
os.makedirs(OUT, exist_ok=True)

STATE_NAMES = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado',
    'CT': 'Connecticut', 'DE': 'Delaware', 'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia',
    'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa', 'KS': 'Kansas',
    'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland', 'MA': 'Massachusetts',
    'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana',
    'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey', 'NM': 'New Mexico',
    'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma',
    'OR': 'Oregon', 'PA': 'Pennsylvania', 'PR': 'Puerto Rico', 'RI': 'Rhode Island', 'SC': 'South Carolina',
    'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont', 'VA': 'Virginia',
    'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming'}
EXEC_LABEL = {'governor': 'Governor', 'lt_governor': 'Lieutenant Governor', 'attorney general': 'Attorney General',
              'secretary of state': 'Secretary of State', 'treasurer': 'Treasurer', 'auditor': 'Auditor',
              'chief election officer': 'Chief Election Officer', 'comptroller': 'Comptroller',
              'controller': 'Controller', 'superintendent of public instruction': 'Superintendent of Public Instruction'}


def s(v):
    return str(v) if v is not None else ''


def active(role):
    start, end = s(role.get('start_date')), s(role.get('end_date'))
    return (not start or start <= TODAY) and (not end or end >= TODAY)


def party(p):
    cur = [x for x in p.get('party', []) if not x.get('end_date') or s(x['end_date']) >= TODAY]
    return (cur or p.get('party') or [{'name': ''}])[-1]['name']


def phone(p):
    offices = p.get('offices') or p.get('contact_details') or []
    for want in ('capitol', 'primary', 'district', None):
        for o in offices:
            if (want is None or o.get('classification') == want or want in s(o.get('note')).lower()) and o.get('voice'):
                return o['voice']
    return ''


def url(p):
    links = [l['url'] for l in p.get('links', []) if s(l.get('url')).startswith('https://')]
    gov = [u for u in links if '.gov' in u or '.us/' in u or 'legislature' in u or 'senate' in u or 'house' in u]
    return (gov or links or [''])[0]


def sources(p):
    out = [x['url'] for x in p.get('sources', []) if s(x.get('url')).startswith('https://')]
    return out[:4]


def social(p):
    ids = p.get('ids') or {}
    base = {'twitter': 'https://x.com/', 'facebook': 'https://www.facebook.com/',
            'instagram': 'https://www.instagram.com/', 'youtube': 'https://www.youtube.com/'}
    return {k: base[k] + s(v) for k, v in ids.items() if k in base and v}


def since(p, role):
    """First day of the unbroken run of roles in this chamber and district (when Open States has dates)."""
    same = [r for r in p.get('roles', []) if r.get('type') == role.get('type')]
    starts = sorted(s(r.get('start_date')) for r in same if r.get('start_date'))
    return starts[0] if starts else ''


def person(p, role, kind):
    rec = {'id': p['id'].split('/')[-1], 'n': p['name'], 'p': party(p)}
    if kind == 'leg':
        rec.update({'ch': role['type'], 'd': s(role.get('district'))})
    elif kind == 'exec':
        rec.update({'role': EXEC_LABEL.get(role['type'], role['type'].title()), 'until': s(role.get('end_date'))})
    else:
        rec.update({'role': 'Mayor', 'until': s(role.get('end_date'))})
    for k, v in (('since', since(p, role)), ('e', s(p.get('email'))), ('ph', phone(p)), ('u', url(p)),
                 ('img', s(p.get('image')) if s(p.get('image')).startswith('https://') else ''),
                 ('soc', social(p)), ('src', sources(p))):
        if v:
            rec[k] = v
    return rec


def load_live_roster():
    path = os.path.join(ROOT, 'scripts', 'people.json')
    out = {}
    if not os.path.exists(path):
        return out
    rows = json.load(open(path, encoding='utf-8'))['rows']
    for r in rows:
        r = r if isinstance(r, dict) else dict(zip(['k', 'name', 'st', 'state', 'tier'], r))
        if r['tier'] != 1:
            out.setdefault(r['st'], set()).add(r['name'])
    return out


live = load_live_roster()
index = {'checked': TODAY, 'source': 'Open States (Plural Policy) people data, public domain (CC0)',
         'source_url': 'https://github.com/openstates/people', 'states': {}, 'totals': {}, 'held': []}
cities = {}
for st_dir in sorted(glob.glob(os.path.join(SRC, 'data', '*'))):
    st = os.path.basename(st_dir).upper()
    if st not in STATE_NAMES:
        continue
    for row in yaml.safe_load(open(os.path.join(st_dir, 'municipalities.yml'))) if os.path.exists(os.path.join(st_dir, 'municipalities.yml')) else []:
        cities[row['id']] = row['name']
    doc = {'st': st, 'state': STATE_NAMES[st], 'checked': TODAY, 'source': index['source'],
           'source_url': index['source_url'], 'legislators': [], 'executive': [], 'mayors': []}
    for kind, folder in (('leg', 'legislature'), ('exec', 'executive'), ('mayor', 'municipalities')):
        for f in sorted(glob.glob(os.path.join(st_dir, folder, '*.yml'))):
            p = yaml.safe_load(open(f, encoding='utf-8'))
            for role in p.get('roles', []):
                if not active(role):
                    continue
                if kind == 'leg' and role.get('type') not in ('upper', 'lower', 'legislature'):
                    continue
                rec = person(p, role, kind)
                if kind == 'mayor':
                    rec['city'] = cities.get(role.get('jurisdiction'), s(role.get('jurisdiction')).split('place:')[-1].split('/')[0].replace('_', ' ').title())
                    doc['mayors'].append(rec)
                elif kind == 'exec':
                    doc['executive'].append(rec)
                else:
                    doc['legislators'].append(rec)
    doc['legislators'].sort(key=lambda r: (r['ch'], r['d'].zfill(6), r['n']))
    order = list(EXEC_LABEL.values())
    doc['executive'].sort(key=lambda r: (order.index(r['role']) if r['role'] in order else 99, r['n']))
    doc['mayors'].sort(key=lambda r: r['city'])

    path = os.path.join(OUT, st + '.json')
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None
    if old and len(doc['legislators']) < 0.9 * len(old.get('legislators', [])):
        index['held'].append({'st': st, 'old': len(old['legislators']), 'new': len(doc['legislators'])})
        doc = old
    else:
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(doc, fh, ensure_ascii=False, separators=(',', ':'))

    chambers = {}
    for r in doc['legislators']:
        chambers[r['ch']] = chambers.get(r['ch'], 0) + 1
    names = {r['n'] for r in doc['legislators']}
    have = live.get(st, set())
    index['states'][st] = {
        'name': STATE_NAMES[st], 'legislators': len(doc['legislators']), 'chambers': chambers,
        'executive': len(doc['executive']), 'executive_roles': sorted({r['role'] for r in doc['executive']}),
        'mayors': len(doc['mayors']),
        'live_site_legislators': len(have),
        'not_on_live_site': len(names - have),
        'on_live_site_only': sorted(have - names)[:40]}

t = index['totals']
for k in ('legislators', 'executive', 'mayors', 'live_site_legislators', 'not_on_live_site'):
    t[k] = sum(v[k] for v in index['states'].values())
with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as fh:
    json.dump(index, fh, ensure_ascii=False, indent=1)
print(json.dumps(t), 'held:', index['held'])
