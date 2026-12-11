"""Match the page's state lawmakers to the official member lists opened by fetch_pages.js.
Reads data/leg_links_raw/*.json (what each official list showed) and data/app.json (the roster),
writes /tmp/leg_cands.json: {key|name: {u, src, offname, offdist, how}} and a list of who did not match.
A match needs the same chamber, the same district, and a compatible name on the official list."""
import json, os, re, sys, unicodedata, collections
ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
RAW = os.environ.get('LEGRAW') or os.path.join(ROOT, 'data', 'leg_links_raw')

def raw(f):
    p = os.path.join(RAW, f + '.json')
    return json.load(open(p)) if os.path.exists(p) else None

def norm(s):
    s = re.sub(r'[\u200b\u00a0\ufeff]', ' ', s)
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\b(rep|sen|hon|dr|delegate|senator|representative|speaker|president|majority|minority|leader|whip|pro|tempore|assistant|new|member|legislative|management|elect|mr|mrs|ms)\b\.?', ' ', s)
    s = re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', ' ', s)
    s = re.sub(r"[^a-z' -]", ' ', s).replace("'", '')
    return re.sub(r'\s+', ' ', s.replace('-', ' ')).strip()

NICK = [('william', 'bill', 'will', 'billy', 'willie', 'liam'), ('robert', 'bob', 'rob', 'bobby', 'robbie'), ('james', 'jim', 'jimmy', 'jamie'),
        ('richard', 'dick', 'rick', 'rich', 'ricky'), ('charles', 'chuck', 'charlie', 'chip'), ('edward', 'ed', 'ted', 'eddie', 'ned'), ('john', 'jack', 'johnny', 'jon'),
        ('elizabeth', 'betsy', 'liz', 'beth', 'betty', 'lisa', 'eliza'), ('margaret', 'peggy', 'maggie', 'meg'), ('henry', 'hank'), ('anthony', 'tony'),
        ('alexander', 'alex', 'xander'), ('albert', 'al'), ('alan', 'al'), ('allen', 'al'), ('joseph', 'joe', 'joey'), ('susan', 'sue', 'suzanne'), ('katherine', 'kathy', 'kate', 'katie', 'kathleen'),
        ('catherine', 'cathy', 'kate', 'katie', 'cathi'), ('cynthia', 'cindy'), ('lawrence', 'larry'), ('gerald', 'jerry'), ('jerome', 'jerry'), ('deborah', 'debbie', 'deb'),
        ('rebecca', 'becky', 'becca'), ('patricia', 'patty', 'pat', 'trish'), ('patrick', 'pat'), ('wesley', 'wes'), ('nathan', 'nate'), ('nathaniel', 'nate'), ('david', 'dave'),
        ('joshua', 'josh'), ('zachary', 'zach', 'zack'), ('thomas', 'tom', 'tommy'), ('michael', 'mike', 'mick', 'mickey'), ('matthew', 'matt'), ('christopher', 'chris'),
        ('stephen', 'steve'), ('steven', 'steve'), ('daniel', 'dan', 'danny'), ('donald', 'don', 'donnie'), ('ronald', 'ron', 'ronnie'), ('kenneth', 'ken', 'kenny'),
        ('gregory', 'greg'), ('timothy', 'tim'), ('jeffrey', 'jeff'), ('jeffery', 'jeff'), ('samuel', 'sam'), ('benjamin', 'ben'), ('andrew', 'andy', 'drew'),
        ('nicholas', 'nick', 'nic'), ('frederick', 'fred'), ('alfred', 'fred', 'al'), ('raymond', 'ray'), ('douglas', 'doug'), ('phillip', 'phil'), ('philip', 'phil'),
        ('gary',), ('terrence', 'terry'), ('theresa', 'terry', 'teresa'), ('vincent', 'vince'), ('walter', 'walt'), ('victoria', 'vicki', 'vicky', 'tori'),
        ('jennifer', 'jen', 'jenny'), ('pamela', 'pam'), ('sandra', 'sandy'), ('barbara', 'barb'), ('dorothy', 'dot'), ('mitchell', 'mitch'), ('leonard', 'len', 'lenny'),
        ('gabriel', 'gabe'), ('jacob', 'jake'), ('judith', 'judy'), ('cameron', 'cam'), ('emmanuel', 'manny'), ('manuel', 'manny'), ('frank', 'francis'),
        ('randall', 'randy'), ('kimberly', 'kim'), ('rodney', 'rod'), ('roderick', 'rod'), ('bradley', 'brad'), ('clifford', 'cliff'), ('edwin', 'ed'), ('stanley', 'stan'),
        ('harold', 'hal'), ('russell', 'russ'), ('louis', 'lou'), ('gwendolyn', 'gwen'), ('valerie', 'val'), ('herbert', 'herb'), ('jonathan', 'jon'), ('melvin', 'mel'),
        ('sylvester', 'sly'), ('abraham', 'abe'), ('leslie', 'les'), ('dennis', 'denny'), ('suzanne', 'sue'), ('christine', 'chris'), ('kristopher', 'kris'), ('kristin', 'kris'), ('rafael', 'rafy', 'rafa'), ('martha', 'marti', 'marty'), ('nicholas', 'nicky', 'nicki'), ('jacquelyn', 'jackie', 'jacqueline'), ('angela', 'angie'), ('anissa', 'nissa'), ('emerson', 'em'), ('wanda', 'wandy'), ('gabriel', 'gaby', 'gabe'), ('debra', 'debbie', 'deb')]
NK = collections.defaultdict(set)
for g in NICK:
    for a in g:
        NK[a] |= set(g)

def first_ok(a, b):
    """a, b: lists of given-name tokens (first, middle, quoted nickname)."""
    for x in a:
        for y in b:
            if x == y or (len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x))) or y in NK.get(x, ()):
                return True
            if (len(x) == 1 and y[0] == x) or (len(y) == 1 and x[0] == y):
                return True
    return False

def split_name(s):
    """Official name to (given tokens, last tokens). Handles 'Last, First M.' and quoted nicknames."""
    nick = re.findall(r'[\"“”‘’\'(«]([A-Za-z.]+)[\"“”‘’\')»]', s)
    s2 = re.sub(r'\(.*?\)|[\"“”].*?[\"“”]|‘.*?’|«.*?»', ' ', s)
    s2 = re.sub(r',\s*(jr|sr|ii|iii|iv)\.?\b', ' ', s2, flags=re.I)
    if ',' in s2:
        last, first = s2.split(',', 1)
        s2 = first + ' ' + last
        lastt = norm(last).split()
    else:
        lastt = None
    t = norm(s2).split()
    if not t:
        return [], []
    if lastt is None:
        lastt = t[-1:]
    given = [x for x in t if x not in lastt] + [norm(n) for n in nick if norm(n)]
    return given, t

def name_ok(app, off):
    """Last name of the app's name must be on the official name; given names compatible."""
    ag, at = split_name(app)
    og, ot = split_name(off)
    if not at or not ot:
        return False
    alast = at[-1]
    # hyphen/compound: any of the app's surname tokens after the first given name
    if alast not in ot:
        # app may use a single surname where the official list has two (Puerto Rico, compound names)
        if not any(x in ot for x in at[1:]):
            return False
    ag2 = [x for x in at[:-1] if x not in ot[1:]] or at[:1]
    return first_ok([x for x in at[:1]] + ag2, [x for x in og] + ot[:1])

def ndist(d):
    d = str(d).upper().strip().lstrip('0')
    return d or '0'

def links(f, pat):
    r = raw(f)
    return [l for l in (r or {}).get('links', []) if re.search(pat, l[0])] if r else []

def rows_from_ctx(f, ch, pat, dre, name_from='text', strip=None, src=None):
    out = []
    for u, t, c in links(f, pat):
        m = re.search(dre, c) if c else None
        nm = t if name_from == 'text' else c
        if strip:
            nm = re.sub(strip, ' ', nm)
        if m and re.search('[A-Za-z]{2}', nm):
            out.append((ch, m.group(1), nm.strip(), u, src or f))
    return out

def ex_WV():
    out = []
    for f, ch in (('WV_H', 'L'), ('WV_S', 'U')):
        r = raw(f)
        byname = {}
        for u, t, c in r['links']:
            if 'lawmaker.cfm?member=' in u and t:
                byname.setdefault(t.strip(), u)
        for line in r['text'].split('\n'):
            m = re.match(r'^(.+?)\t(Republican|Democrat\w*|Independent)\t(\d+)\s*$', line) or re.match(r'^(.+?)\t(Republican|Democrat\w*|Independent)\t(\d+)\t', line)
            if m and m.group(1).strip() in byname:
                out.append((ch, m.group(3), m.group(1).strip(), byname[m.group(1).strip()], f))
    return out

def ex_ND():
    out = []
    for f in ['ND_H70'] + ['ND_H70p%d' % i for i in range(1, 7)] + ['ND_S70', 'ND_S70p1', 'ND_S70p2', 'ND_H69'] + ['ND_H69p%d' % i for i in range(1, 7)] + ['ND_S69', 'ND_S69p1', 'ND_S69p2']:
        ch = 'L' if '_H' in f else 'U'
        for u, t, c in links(f, r'/biography/'):
            m = re.search(r'(Representative|Senator) (.+?) District (\d+[AB]?)\b', c)
            if m and m.group(1) == ('Representative' if ch == 'L' else 'Senator'):
                out.append((ch, m.group(3), m.group(2), u, f))
    return out

def ex_RI():
    return rows_from_ctx('RI_S', 'U', r'/senators/[^/]+/Pages/Biography', r'District:\s*(\d+)') + \
           rows_from_ctx('RI_H', 'L', r'/representatives/[^/]+/Pages/Biography', r'District:\s*(\d+)')

def ex_SD():
    out = []
    for f in ('SD_173', 'SD_L'):
        for u, t, c in links(f, r'/Legislators/Profile/\d+$'):
            m = re.search(r'(House|Senate)\s+(\d+[AB]?)', c)
            if m:
                out.append(('L' if m.group(1) == 'House' else 'U', m.group(2), t, u, f))
    return out

def ex_NM():
    out = []
    for f in ('NM_H', 'NM_S'):
        for u, t, c in links(f, r'SponCode='):
            m = re.match(r'(.+?) - \(\w+\) District: (\d+)', t)
            if m:
                out.append(('L' if 'SponCode=H' in u else 'U', m.group(2), m.group(1), u, f))
    return out

def ex_UT():
    out = []
    for f, ch, p in (('UT_H', 'L', r'house\.utleg\.gov/rep/'), ('UT_S', 'U', r'senate\.utah\.gov/sen/')):
        for u, t, c in links(f, p):
            m = re.match(r'(\d+)', c)
            if m and t and ',' in t:
                out.append((ch, m.group(1), t, u, f))
    return out

def ex_OR():
    out = []
    for f, ch, title in (('OR_H', 'L', 'Representative'), ('OR_S', 'U', 'Senator')):
        r = raw(f)
        txt = r['text'].replace('​', '')
        byname = {}
        for u, t, c in r['links']:
            m = re.match(title + r'\s+(.+)$', t.replace('​', ''))
            if m and re.match(r'https://www\.oregonlegislature\.gov/[A-Za-z\-]+/?$', u):
                byname[m.group(1).strip()] = u
        for m in re.finditer(r'(?:' + title + r'|Speaker|President|Senate President|House Speaker)\s+([^\n]+?)\s*\n\s*Party:[^\n]*\n\s*District:\s*(\d+)', txt):
            nm = m.group(1).replace('\u200b', '').strip()
            if nm in byname:
                out.append((ch, m.group(2), nm, byname[nm], f))
    return out

def ex_NY():
    return [(ch, d, n, u, s) for ch, d, n, u, s in rows_from_ctx('NY_A', 'L', r'/mem/[A-Za-z]', r'District (\d+)', name_from='ctx', strip=r'District \d+.*$')]

def ex_WY():
    out = []
    for f in ('WY_H', 'WY_S', 'WY_H27', 'WY_S27'):
        for u, t, c in links(f, r'/Legislators/\d{4}/[HS]/\d+'):
            m = re.search(r'\b([HS])(\d{2})\b', c)
            if m and t:
                out.append(('L' if m.group(1) == 'H' else 'U', m.group(2), t, u, f))
    return out

def ex_AK():
    out = []
    for f, ch in (('AK_H', 'L'), ('AK_S', 'U')):
        r = raw(f)
        # names come in the page text in the same order as the "View More" links
        names = re.findall(r'\n([^\n|]+?)\s*\nCity:', r['text'])
        ls = [l for l in r['links'] if 'legislator.php?id=' in l[0] and l[0].startswith('https://')]
        for u, t, c in ls:
            m = re.search(r'District:\s*([0-9A-Z]+)', c)
            if m:
                out.append((ch, m.group(1), None, u, f))
    return out

def ex_NE():
    out = []
    for u, t, c in links('NE', r'landing-pages/index\.php\?District=\d+'):
        m = re.match(r'(.+?)\s+(\d+)$', t)
        if m:
            out.append(('U', m.group(2), m.group(1), u.replace('http://', 'https://'), 'NE'))
    return out

def ex_NV():
    out = []
    for f, ch in (('NV_A', 'L'), ('NV_S', 'U')):
        for u, t, c in links(f, r'/Current/\d+$'):
            m = re.match(r'(.+?)\s+(?:Majority|Minority|Assistant|Speaker|President|Co-|Democratic|Republican)', c)
            d = re.search(r'No\. (\d+)', c)
            if m and d and t and t not in ('Democratic', 'Republican'):
                out.append((ch, d.group(1), m.group(1), u, f))
    return out

def ex_MD():
    out = []
    for f, ch in (('MD_H', 'L'), ('MD_S', 'U')):
        for u, t, c in links(f, r'/Members/Details/'):
            m = re.search(r'District (\d+[A-C]?)', c)
            if m and t and 'District' not in t:
                out.append((ch, m.group(1), t, u, f))
    return out

def ex_KS():
    out = []
    for f, ch in (('KS_H', 'L'), ('KS_S', 'U')):
        for u, t, c in links(f, r'/legislators/(rep|sen)_[a-z_]+_\d/$'):
            m = re.search(r'District (\d+)', t)
            s = re.search(r'/(?:rep|sen)_([a-z]+(?:_[a-z]+)*)_([a-z]+)_\d/$', u)
            if m and s:
                out.append((ch, m.group(1), s.group(2) + ' ' + s.group(1).replace('_', ' '), u, f))
    return out

def ex_LA():
    return rows_from_ctx('LA_H', 'L', r'members\.aspx\?ID=\d+', r'District (\d+)') + \
           [r for r in rows_from_ctx('LA_S', 'U', r'^https://senate\.la\.gov/smembers\.aspx\?ID=\d+$', r'District (\d+)') if r[2]]

def ex_MS():
    """Mississippi House member list (billstatus.ls.state.ms.us, Legislative Services): names and each member's own page, no districts."""
    return [('L', None, t, u, 'MS_HX') for u, t, c in links('MS_HX', r'^https://billstatus\.ls\.state\.ms\.us/members/house/[A-Za-z]+\.xml$') if t]

def ex_AR():
    out = []
    for u, t, c in links('AR', r'/Legislators/Detail\?member='):
        m = re.search(r'Chamber: (House|Senate) .*?District: (\d+)', c)
        if m and t:
            out.append(('L' if m.group(1) == 'House' else 'U', m.group(2), t, u, 'AR'))
    return out

def ex_IL():
    out = []
    for f, ch in (('IL_H', 'L'), ('IL_S', 'U')):
        for u, t, c in links(f, r'/Members/Details/\d+'):
            m = re.search(re.escape(t) + r'\s+(\d+)\s', c + ' ') if t else None
            if m:
                out.append((ch, m.group(1), t, u, f))
    return out

def ex_CO():
    out = []
    for u, t, c in links('CO', r'leg\.colorado\.gov/legislators/[a-z\-]+$'):
        m = re.search(r'(Representative|Senator)\s+.+?\s(\d+)\s', c)
        if m and t:
            out.append(('L' if m.group(1) == 'Representative' else 'U', m.group(2), t, u, 'CO'))
    return out

def ex_GA():
    out = []
    for u, t, c in links('GA_H', r'/members/house/\d+'):
        m = re.search(r'(?:Democrat|Republican|Independent)\s+(\d+)\s', c + ' ')
        nm = t or re.split(r' \(| Democrat| Republican| Independent', c)[0]
        if m and nm:
            out.append(('L', m.group(1), nm, u, 'GA_H'))
    return out

def ex_MT():
    """Montana's Legislator Explorer (2025 session): each row opened once to get the member's own page address."""
    r = raw('MT_clickall') or {}; out = []
    for row, u, shown in r.get('clicks', []):
        m = re.match(r'\s*(\S.*?)\s+(\S+)\s+(?:\(\d{3}\) [\d-]+\s+)?.*?\b(House|Senate)\s+(HD|SD)\s+(\d+)', row)
        if m and re.match(r'https://legislators\.legmt\.gov/#/legislator/\d+$', u):
            out.append(('L' if m.group(4) == 'HD' else 'U', m.group(5), m.group(2) + ' ' + m.group(1), u, 'MT_clickall'))
    return out

def ex_DE():
    out = []
    for f, ch, ab in (('DE_H', 'L', 'RD'), ('DE_S', 'U', 'SD')):
        r = raw(f); byd = {}
        for u, t, c in r['links']:
            m = re.search(r'https://(?:housedems|housegop|senatedems|senategop)\.delaware\.gov/members/(?:house|senate)-district-(\d+)$', u)
            if m:
                byd.setdefault(m.group(1), u)
        for m in re.finditer(r'\t([^\t\n]+?)\t\((\w)\)\t' + ab + r' (\d+)', r['text']):
            if m.group(3) in byd:
                out.append((ch, m.group(3), m.group(1), byd[m.group(3)], f))
    return out

def ex_PR():
    out = ex_PRH()
    h = (raw('PR_S') or {}).get('html', '')
    from urllib.parse import quote
    for m in re.finditer(r'<a [^>]*href="(/[^"/]+)"[^>]*>\s*<div[^>]*>\s*<img[^>]*alt="foto de ([^"]+)"', h):
        out.append(('U', None, m.group(2), 'https://senado.pr.gov' + quote(m.group(1)), 'PR_S'))
    return out

def ex_AL():
    out = []
    for f in ('AL_S', 'AL_HM'):
        h = (raw(f) or {}).get('html', '')
        for m in re.finditer(r'aria-label="View profile for ([^"]+)"[^>]*href="(/(senate|house)/leaders-and-members/[a-z0-9\-]+)"', h):
            seg = re.sub(r'<[^>]+>', ' ', h[m.end():m.end() + 6000])
            d = re.search(r'(Senate|House) District (\d+)', seg)
            if d:
                out.append(('U' if m.group(3) == 'senate' else 'L', d.group(2), m.group(1), 'https://alaleg.gov' + m.group(2), f))
    return out

def ex_PRH():
    """Puerto Rico House: each representative's own page (camara.pr.gov/team/...) with the district shown beside it."""
    out = []
    for u, t, c in links('PR_H', r'^https://www\.camara\.pr\.gov/team/[a-z0-9\-]+/$'):
        m = re.match(r'(.+?)\s+(?:Presidente|Presidenta|Vice-Presidente|Vice-Presidenta|Portavoz\S*|Secretari\S*)?\s*Distrito:\s*(\d+)\s*[\u2013-]', t)
        if m:
            out.append(('L', m.group(2), m.group(1).title(), u, 'PR_H'))
    return out
def ex_MI():
    """Michigan House: the official list (house.mi.gov/AllRepresentatives). A member it shows without a page of their own gets the list itself."""
    out = []
    h = (raw('MI_H') or {}).get('html', '')
    for m in re.finditer(r'<div class="page-search-target">\s*([^<]+?),\s*Rep\.\s*([^<]+?)\s+District-(\d+)\s*</div>', h):
        out.append(('L', m.group(3), m.group(2) + ' ' + m.group(1), 'https://www.house.mi.gov/AllRepresentatives', 'MI_H'))
    return out

EX = {'28': ex_MS, '26': ex_MI, '01': ex_AL, '30': ex_MT, '10': ex_DE, '72': ex_PR, '54': ex_WV, '38': ex_ND, '44': ex_RI, '46': ex_SD, '35': ex_NM, '49': ex_UT, '41': ex_OR, '36': ex_NY, '56': ex_WY, '02': ex_AK,
      '31': ex_NE, '32': ex_NV, '24': ex_MD, '20': ex_KS, '22': ex_LA, '05': ex_AR, '17': ex_IL, '08': ex_CO, '13': ex_GA}

def run(states=None):
    app = json.load(open(os.path.join(ROOT, 'data', 'app.json')))['leg']
    miss = collections.defaultdict(list)
    for k, rows in app.items():
        for r in rows:
            if not (len(r) > 2 and r[2]) and r[0] != 'Vacant':
                miss[k[1:3]].append((k, r[0]))
    found, notes = {}, {}
    for st, fn in EX.items():
        if states and st not in states:
            continue
        rows = fn()
        idx = collections.defaultdict(list)
        for ch, d, n, u, src in rows:
            idx[(ch, ndist(d) if d is not None else None)].append((n, u, src))
        for k, nm in miss.get(st, []):
            ch, d = k[0], ndist(k[3:])
            if st == '02' and ch == 'U':
                d = k[5]
            cands = idx.get((ch, d), [])
            nodist = idx.get((ch, None), [])
            how = 'name+district'
            if not cands and nodist:
                cands, how = nodist, 'name only (official list shows no district)'
            named = [c for c in cands if c[0] and name_ok(nm, c[0])]
            urls = list(dict.fromkeys(c[1] for c in named))
            persons = set(norm(c[0]) for c in named)
            if named and (len(urls) == 1 or len(persons) == 1):
                c = named[0]
                found[k + '|' + nm] = {'u': c[1], 'off': c[0], 'src': c[2], 'how': how}
                continue
            if not named and cands and all(c[0] is None for c in cands) and len(set(c[1] for c in cands)) == 1:
                found[k + '|' + nm] = {'u': cands[0][1], 'off': None, 'src': cands[0][2], 'how': 'district only; page must show the name'}
                continue
            if not named and how == 'name+district':
                last = norm(nm).split()[-1]
                sur = [c for c in cands if c[0] and last in split_name(c[0])[1]]
                if len(set(norm(c[0]) for c in sur)) == 1:
                    c = sur[0]
                    found[k + '|' + nm] = {'u': c[1], 'off': c[0], 'src': c[2], 'how': 'surname+district; given name differs on the official list'}
                    continue
            if not named and how != 'name+district':
                last = norm(nm).split()[-1]
                sur = [c for c in cands if c[0] and last in split_name(c[0])[1]]
                if len(set(norm(c[0]) for c in sur)) == 1 and len(set(c[1] for c in sur)) == 1:
                    c = sur[0]
                    found[k + '|' + nm] = {'u': c[1], 'off': c[0], 'src': c[2], 'how': 'surname only; given name differs and the list shows no district, so the page must show the district'}
                    continue
            notes[k + '|' + nm] = {'cands': sorted(set((c[0] or '?') for c in cands))[:6], 'n_named': len(named)}
    return found, notes, {s: len(v) for s, v in miss.items()}

if __name__ == '__main__':
    found, notes, nmiss = run(sys.argv[2].split(',') if len(sys.argv) > 2 else None)
    json.dump({'found': found, 'notes': notes}, open('/tmp/leg_cands.json', 'w'), indent=0, ensure_ascii=False)
    c = collections.Counter(k[1:3] for k in found)
    for st in sorted(EX):
        print(st, 'missing', nmiss.get(st, 0), 'matched', c.get(st, 0))
    print('total matched', len(found))
