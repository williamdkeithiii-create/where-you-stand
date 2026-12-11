"""Turn the matches into a list of official pages to open and check (status 200, last name, district)."""
import json, re, sys, unicodedata
cands = json.load(open(sys.argv[1]))['found']
states = sys.argv[2].split(',')
out = sys.argv[3]
PR_SEN = {'1': 'san juan', '2': 'bayamon', '3': 'arecibo', '4': 'mayaguez', '5': 'ponce', '6': 'guayama', '7': 'humacao', '8': 'carolina'}

def fold(s):
    return unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()

def lasts(app, off):
    out = []
    a = re.sub(r',?\s+(jr|sr|ii|iii|iv)\.?$', '', app.strip(), flags=re.I).split()
    out.append(a[-1])
    if off:
        o = re.sub(r'\(.*?\)|Hon\.|,?\s+(Jr|Sr|II|III|IV)\.?\b', ' ', off)
        if ',' in o:
            out.append(o.split(',')[0].split()[-1])
        else:
            out.append(o.split()[-1])
    return list(dict.fromkeys(fold(x).strip('.,') for x in out if x))

def dre(key):
    st, d = key[1:3], key[3:6].lstrip('0') or '0'
    if st == '72' and key[0] == 'U':
        return PR_SEN.get(d)
    if st == '02' and key[0] == 'U':
        d = key[5]
    g = r'(district|dist\.?|distrito|hd|sd|no\.)\s*[:\-]?\s*(no\.\s*)?0*' + re.escape(d.lower()) + r'\b'
    if st == '56':
        g += r'|\b[hs]0*' + re.escape(d) + r'\b'
    if st == '72' and key[0] == 'L':
        g = r'\b0*' + d + r'\s*[-–]'
    return g

byurl = {}
for k, v in cands.items():
    key, name = k.split('|', 1)
    if key[1:3] not in states:
        continue
    byurl.setdefault(v['u'], []).append([k, lasts(name, v.get('off')), dre(key)])
    if v['how'].startswith('surname'):
        # the official list has a different given name: the member's own page must also show the given name this site uses
        g = fold(re.sub(r',?\s+(jr|sr|ii|iii|iv)\.?$', '', name.strip(), flags=re.I)).split()[0].strip('.,')
        byurl[v['u']].append([k + '#given', [], r'\b' + re.escape(g) + r'\b'])
SPA = ('legislators.legmt.gov', 'sdlegislature.gov', 'wyoleg.gov', 'www.legis.ga.gov')
ROSTER = ('https://www.house.mi.gov/AllRepresentatives',)  # member lists: names can sit in collapsed rows, so the whole page text is read
T = [dict({'id': 'V%s%04d' % (states[0], i), 'url': u, 'checks': c}, **({'wait': 5000} if any(x in u for x in SPA) else {'fast': 1}), **({'full': 1} if u in ROSTER else {})) for i, (u, c) in enumerate(sorted(byurl.items()))]
json.dump(T, open(out, 'w'), indent=0, ensure_ascii=False)
print(len(T), 'pages', sum(len(t['checks']) for t in T), 'checks')
