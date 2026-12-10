"""Match state money filers to sitting officials and write compact page files.
usage: python3 -I merge.py <raw_dir> <officials_dir> <out_dir>"""
import json, os, re, sys, unicodedata
raw, offd, outd = sys.argv[1:4]
ORGW = re.compile(r"\b(PAC|PACE|COPE|COMMITTEE|COMM|INC|LLC|UNION|ASSOC\w*|ASSN|PARTY|CORP\w*|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|CAUCUS|DFL|RPM|GOP|DEMOCRAT\w*|REPUBLICAN\w*|CLUB|GROUP|POLITICAL|ACTION|TRUST|BANK|LLP|LP|PC|PA|PLLC|SOCIETY|LEAGUE|ALLIANCE|COALITION|INSTITUTE|FOUNDATION|TEAMSTERS|HOLDINGS|ENTERPRISES|PARTNERS|SERVICES|SOLUTIONS|MEDIA|FIRM|MANAGEMENT|DEVELOPMENT|OPERATORS|NETWORK|CENTER|FRIENDS|CITIZENS|AMERICA\w*|INTERNATIONAL|NATIONAL|STATE|COUNTY|CITY|WARD|DISTRICT|LTD|ENERGY|HEALTH|INDUSTR\w*|SYSTEMS?|TECH\w*|AFL\w*|CIO|SEIU|UAW|IBEW|AFSCME|AFT|NEA|LABORERS|WORKERS|EMPLOYEES|TEACHERS|NURSES|REALTORS|PHYSICIANS|DENTAL|INSURANCE|TRIBE|TRIBAL|NATION|BAND|CASINO|GAMING|ELECTRIC|POWER|GAS|OIL|PHARMA\w*|MEDICAL|HOSPITAL|UNITED|ORG\w*|LIST|ACTBLUE|WINRED|EDISON|AMAZON|MICROSOFT|CHEVRON|LAW|ATTORNEYS|CARPENTERS|STEAMFITTERS|PLUMBERS|FIREFIGHTERS|POLICE|TROOPERS|FARM|BUREAU|CHAMBER|BUILDERS|CONTRACTORS|CONSTRUCTION|EDUCATION|LEADERSHIP|PROPERTIES|RENTAL|INVESTMENTS?|CAPITAL|CONSULTING|STRATEGIES|ADVOCATES|VOTE\w*|ELECT|CAMPAIGN|SENATE|HOUSE|ASSEMBLY|FOR|OF|THE|&)\b", re.I)
def looks_org(n):
    n = n or ''
    if ORGW.search(n) or re.search(r'\d', n): return True
    toks = re.findall(r"[A-Za-z'.-]+", n)
    return len(toks) >= 4      # long names are almost always organizations; 1-3 word names without an org word are dropped
def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\b(jr|sr|ii|iii|iv|dr|mr|mrs|ms|hon|rep|sen)\b\.?', ' ', s)
    if ',' in s:
        a, b = s.split(',', 1); s = b + ' ' + a
    s = re.sub(r'\([^)]*\)', ' ', s)
    return [t for t in re.findall(r"[a-z]+", s) if t]
NICK = {'bill':'william','will':'william','bob':'robert','rob':'robert','jim':'james','mike':'michael','tom':'thomas','dan':'daniel','dave':'david','steve':'stephen','joe':'joseph','chris':'christopher','kate':'katherine','liz':'elizabeth','beth':'elizabeth','sam':'samuel','ben':'benjamin','matt':'matthew','andy':'andrew','tony':'anthony','rick':'richard','dick':'richard','ken':'kenneth','pat':'patrick','greg':'gregory','jeff':'jeffrey','jon':'jonathan','nick':'nicholas','tim':'timothy','ed':'edward','ted':'edward','don':'donald','ron':'ronald','larry':'lawrence','jerry':'gerald','sue':'susan','patty':'patricia','peggy':'margaret','meg':'margaret','abby':'abigail','gwen':'gwendolyn','josh':'joshua','zach':'zachary','alex':'alexander','charlie':'charles','chuck':'charles','vince':'vincent','frank':'francis'}
def same(a, b):
    """a = official name, b = filer candidate name"""
    A, B = norm(a), norm(b)
    if not A or not B: return False
    if ' for ' in ' ' + ' '.join(B) + ' ': pass
    if A[-1] not in B: 
        # hyphenated / two-part last names
        if not any(t in B for t in A[-2:]): return False
    fa = NICK.get(A[0], A[0]); 
    return any(NICK.get(t, t)[0] == fa[0] for t in B[:-1] or B)
LOWER = {'State House', 'State Assembly', 'House of Delegates', 'State Representative'}
def chamber(o): return 'L' if o in LOWER else ('U' if o == 'State Senate' else None)
FIPS = {'IL':'17','CO':'08','TX':'48','NY':'36','PA':'42','VA':'51','MN':'27','CA':'06','WA':'53','MI':'26'}
summary = {}
os.makedirs(outd, exist_ok=True)
for fn in sorted(os.listdir(raw)):
    if not fn.endswith('.json'): continue
    st = fn[:2]; d = json.load(open(os.path.join(raw, fn))); O = json.load(open(os.path.join(offd, 'officials_%s.json' % st)))
    F = d['filers']; by = {}; miss = []; nmem = 0
    for key, names in O['legislators'].items():
        ch, dist = key[0], key[3:].lstrip('0') or '0'
        for nm in names.split(';'):
            nm = nm.strip()
            if not nm or nm.lower() == 'vacant': continue
            nmem += 1
            c = [f for f in F if chamber(f['office']) == ch and same(nm, f['cand'])]
            c2 = [f for f in c if f.get('district') and f['district'].lstrip('0').upper() == dist.upper()]
            if c2: c = c2
            elif any(f.get('district') for f in c): c = [f for f in c if not f.get('district')] or []
            own = [f for f in c if not re.search(r'\b(progressives|conservatives|californians|texans|independent expenditure|IE committee)\b', (f.get('committee') or '') + ' ' + (f.get('cand') or ''), re.I)]
            c = own or []
            if not c: miss.append((key, nm)); continue
            f = max(c, key=lambda x: x.get('total') or 0)
            if (f.get('total') or 0) <= 0: miss.append((key, nm)); continue
            g = [[x['n'], round(x['amt'])] for x in f.get('top_groups', []) if looks_org(x['n']) and x.get('amt', 0) > 0][:5]
            by.setdefault(key, {})[nm] = {'t': round(f['total']), 'n': f.get('n_contrib'), 'c': f['committee'], 'g': g,
                                          'bt': {k: round(v) for k, v in (f.get('by_type') or {}).items() if v}}
    gov = O.get('governor'); gv = None
    if gov:
        c = [f for f in F if f['office'] == 'Governor' and same(gov, f['cand'])]
        if c:
            f = max(c, key=lambda x: x.get('total') or 0)
            if f.get('total'):
                gv = {'name': gov, 't': round(f['total']), 'n': f.get('n_contrib'), 'c': f['committee'],
                      'g': [[x['n'], round(x['amt'])] for x in f.get('top_groups', []) if looks_org(x['n']) and x.get('amt', 0) > 0][:5],
                      'bt': {k: round(v) for k, v in (f.get('by_type') or {}).items() if v}}
    out = {'st': st, 'source': d['source'], 'src': d['src'], 'through': d['through'], 'from': d.get('cycle_from', '2025-01-01'),
           'notes': d.get('notes', ''), 'by': by, 'gov': gv}
    json.dump(out, open(os.path.join(outd, st + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    matched = sum(len(v) for v in by.values())
    summary[st] = {'members': nmem, 'matched': matched, 'gov': bool(gv), 'missing': miss}
    print(st, 'members', nmem, 'matched', matched, 'gov', bool(gv), 'missing', len(miss), miss[:6])
json.dump(summary, open(os.path.join(outd, '_summary.json'), 'w'), indent=1)
