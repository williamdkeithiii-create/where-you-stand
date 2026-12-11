#!/usr/bin/env python3
"""Rebuild lobby.json for the Where You Stand app ("Who funds them").

Usage:  python3 build_lobby.py WORKDIR OUT.json [--no-earmarks] [--lda-year 2025]

Sources (all public, no keys):
  FEC bulk files  https://www.fec.gov/files/bulk-downloads/<cycle>/
    pas2 (PAC gifts to candidates), cm/cn (committees, candidates),
    independent_expenditure_<cycle>.csv (super PAC for/against, incl. 24/48-hour reports),
    indiv (individual gifts; used only for money earmarked through a group, e.g. AIPAC PAC)
  Lobbying (LDA)  https://lda.gov/api/v1/filings/
  FARA            https://efile.fara.gov/api/v1/Registrants/json/Active
  Member IDs      unitedstates/congress-legislators (GitHub)
"""
import csv, io, json, os, re, sys, time, zipfile, collections, urllib.request, urllib.parse

CYCLE = 2026
GROUPS = [  # id, name, kind (F foreign policy / T top spender), cause, site, LDA client query, LDA client regex, PAC ids, earmark memo regex
 ('aipac','AIPAC','F','Pro-Israel; works for strong U.S.–Israel ties','https://www.aipac.org','American Israel Public Affairs',r'american israel public affairs',['C00797670','C00799031'],r'AIPAC|AMERICAN ISRAEL PUBLIC AFFAIRS'),
 ('jstreet','J Street','F','Pro-Israel, pro-peace; backs a two-state solution','https://jstreet.org','J Street',r'^j street',['C00441949','C00815753'],r'J ?STREET'),
 ('dmfi','Democratic Majority for Israel','F','Pro-Israel voice inside the Democratic Party','https://demmajorityforisrael.org','Democratic Majority for Israel',r'democratic majority for israel',['C00710848','C90022864'],r'DMFI|DEMOCRATIC MAJORITY FOR ISRAEL'),
 ('rjc','Republican Jewish Coalition','F','Pro-Israel; Jewish Republicans','https://www.rjchq.org','Republican Jewish Coalition',r'republican jewish coalition',['C00345132'],r'REPUBLICAN JEWISH COALITION|RJC'),
 ('norpac','NORPAC','F','Pro-Israel PAC; supports U.S.–Israel ties','https://www.norpac.net',None,None,['C00247403'],r'NORPAC'),
 ('pia','Pro-Israel America','F','Pro-Israel; steers donors to candidates','https://proisraelamerica.org',None,None,['C90019431'],r'PRO-?ISRAEL AMERICA'),
 ('usipac','U.S. Israel PAC','F','Pro-Israel PAC','https://www.usipac.org',None,None,['C00127811'],None),
 ('cufi','Christians United for Israel','F','Christian pro-Israel group','https://cufi.org','Christians United for Israel',r'christians united for israel',['C90020926'],None),
 ('zoa','Zionist Organization of America','F','Pro-Israel; opposes a Palestinian state','https://zoa.org','Zionist Organization of America',r'zionist organization of america',[],None),
 ('adl','Anti-Defamation League','F','Fights antisemitism and hate','https://www.adl.org','Anti-Defamation League',r'anti.?defamation',[],None),
 ('anca','Armenian National Committee of America','F','Armenian-American; U.S. policy on Armenia','https://anca.org','Armenian National Committee',r'armenian national committee',[],None),
 ('aaa','Armenian Assembly of America','F','Armenian-American; U.S. policy on Armenia','https://armenian-assembly.org','Armenian Assembly',r'armenian assembly',[],None),
 ('emgage','Emgage Action','F','Muslim-American civic group','https://emgageaction.org',None,None,['C00453704'],None),
 ('iapac','Iranian American PAC','F','Iranian-American civic PAC','https://iapac.org',None,None,['C00382028'],None),
 ('hapac','Hindu American PAC','F','Hindu-American PAC','https://www.hinduamericanpac.org',None,None,['C00536615'],None),
 ('ukraine','American Ukraine PAC','F','Supports U.S. aid to Ukraine','',None,None,['C00872325'],None),
 ('palestine','Palestine American League PAC','F','Palestinian-American PAC','',None,None,['C00949958'],None),
 ('chamber','U.S. Chamber of Commerce','T','Business lobby, all industries','https://www.uschamber.com','Chamber of Commerce of the U',r'^chamber of commerce of the u',['C00082040'],None),
 ('nar','National Association of Realtors','T','Real estate','https://www.nar.realtor','National Association of Realtors',r'national association of realtors',['C00030718'],None),
 ('phrma','PhRMA','T','Drug makers','https://phrma.org','Pharmaceutical Research',r'pharmaceutical research',[],None),
 ('brt','Business Roundtable','T','CEOs of big U.S. companies','https://www.businessroundtable.org','Business Roundtable',r'^(the )?business roundtable',[],None),
 ('meta','Meta','T','Tech (Facebook, Instagram)','https://about.meta.com','Meta Platforms',r'^meta platforms',['C00502906'],None),
 ('aha','American Hospital Association','T','Hospitals','https://www.aha.org','American Hospital Association',r'^american hospital association',['C00106146'],None),
 ('ama','American Medical Association','T','Doctors','https://www.ama-assn.org','American Medical Association',r'^american medical association',['C00000422'],None),
 ('aarp','AARP','T','People 50 and over','https://www.aarp.org','AARP',r'^aarp',[],None),
 ('gm','General Motors','T','Cars','https://www.gm.com','General Motors',r'^general motors',['C00076810'],None),
 ('acc','American Chemistry Council','T','Chemical makers','https://www.americanchemistry.com','American Chemistry Council',r'^american chemistry council',['C00252338','C90011578'],None),
 ('ctia','CTIA','T','Wireless industry','https://www.ctia.org','CTIA',r'^ctia',['C00262295'],None),
 ('amazon','Amazon','T','Retail and cloud tech','https://www.aboutamazon.com','Amazon',r'^amazon',['C00360354'],None),
 ('ahip','AHIP','T','Health insurers','https://www.ahip.org',"America's Health Insurance Plans",r'health insurance plans',['C00106740'],None),
 ('lmt','Lockheed Martin','T','Defense contractor','https://www.lockheedmartin.com','Lockheed Martin',r'^lockheed martin',['C00303024'],None),
 ('rtx','RTX (Raytheon)','T','Defense contractor','https://www.rtx.com','RTX',r'^rtx',['C00097568'],None),
 ('pcma','PCMA','T','Pharmacy benefit managers','https://www.pcmanet.org','Pharmaceutical Care Management',r'pharmaceutical care management',['C00388819'],None),
 ('ncta','NCTA','T','Cable and internet providers','https://www.ncta.com','NCTA',r'^ncta',['C00010082'],None),
 ('gd','General Dynamics','T','Defense contractor','https://www.gd.com','General Dynamics',r'^general dynamics',['C00078451'],None),
 ('amgen','Amgen','T','Biotech drugs','https://www.amgen.com','Amgen',r'^amgen',['C00251876'],None),
 ('google','Google','T','Tech','https://about.google','Google',r'^google',['C00428623'],None),
 ('comcast','Comcast','T','Cable, internet, NBC','https://corporate.comcast.com','Comcast',r'^comcast',['C00248716'],None),
 ('fedex','FedEx','T','Shipping','https://www.fedex.com','FedEx',r'^fedex',['C00068692'],None),
 ('pfizer','Pfizer','T','Drug maker','https://www.pfizer.com','Pfizer',r'^pfizer',['C00016683'],None),
 ('altria','Altria','T','Tobacco','https://www.altria.com','Altria',r'^altria',['C00089136'],None),
 ('verizon','Verizon','T','Telecom','https://www.verizon.com','Verizon',r'^verizon',['C00186288'],None),
 ('unh','UnitedHealth Group','T','Health insurer','https://www.unitedhealthgroup.com','UnitedHealth',r'^unitedhealth',['C00274431'],None),
]
UA = {'User-Agent': 'WhereYouStand-lobby-refresh/1.0'}


def old_void(amt, text, cycle):
    """A negative gift line that voids or refunds a gift from an earlier cycle (e.g. "VOID - 10/30/2024 GENERAL
    CONTRIBUTION") doesn't take money off this cycle's gifts."""
    if amt >= 0 or not re.search(r'VOID|REFUND|REISSU|RETURN', (text or '').upper()): return False
    ys = [int(m.group(3)) for m in re.finditer(r'(\d{1,2})/(\d{1,2})/(\d{2,4})', text)] + [int(y) for y in re.findall(r'\b(20\d\d)\b', text)]
    ys = [y + 2000 if y < 100 else y for y in ys]
    return bool(ys) and max(ys) < cycle - 1

def fetch(url, path=None, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=900) as r:
                if path:
                    with open(path, 'wb') as f:
                        while True:
                            b = r.read(1 << 20)
                            if not b: break
                            f.write(b)
                    return path
                return r.read()
        except Exception as e:
            print('retry', url, e, file=sys.stderr); time.sleep(15 * (i + 1))
    raise SystemExit('download failed: ' + url)

def bulk(work, name):
    p = os.path.join(work, name)
    if not os.path.exists(p): fetch(f'https://www.fec.gov/files/bulk-downloads/{CYCLE}/{name}', p)
    return p

def zlines(path):
    with zipfile.ZipFile(path) as z:
        with z.open(z.namelist()[0]) as f:
            for line in io.TextIOWrapper(f, encoding='latin-1'):
                yield line.rstrip('\n').split('|')

def lda_total(q, rx, year):
    url = 'https://lda.gov/api/v1/filings/?' + urllib.parse.urlencode({'client_name': q, 'filing_year': year, 'page_size': 25}); F = []
    while url:
        d = json.loads(fetch(url)); F += d['results']; url = d.get('next'); time.sleep(0.7)
    best = {}
    for f in F:
        if not re.search(rx, f['client']['name'], re.I): continue
        if f['filing_period'] not in ('first_quarter', 'second_quarter', 'third_quarter', 'fourth_quarter'): continue
        k = (f['registrant']['id'], f['client']['id'], f['filing_period'])
        if k not in best or f['dt_posted'] > best[k]['dt_posted']: best[k] = f
    amt = lambda f: float(f['expenses'] if f['expenses'] is not None else (f['income'] or 0))
    norm = lambda s: re.sub(r'[^a-z]', '', s.lower())
    own = [f for f in best.values() if f['client'].get('client_self_select') or norm(f['registrant']['name'])[:10] == norm(f['client']['name'])[:10]]
    use = own or list(best.values())
    codes = sorted({a.get('general_issue_code') for f in use for a in (f.get('lobbying_activities') or []) if a.get('general_issue_code')})
    return sum(amt(f) for f in use), (use[0]['filing_document_url'] if use else None), codes

def main():
    work, out = sys.argv[1], sys.argv[2]; os.makedirs(work, exist_ok=True)
    earmarks = '--no-earmarks' not in sys.argv
    year = int(sys.argv[sys.argv.index('--lda-year') + 1]) if '--lda-year' in sys.argv else time.gmtime().tm_year - 1
    # members: FEC id -> bioguide
    leg = __import__('yaml').safe_load(fetch('https://raw.githubusercontent.com/unitedstates/congress-legislators/main/legislators-current.yaml'))
    f2b = {f: m['id']['bioguide'] for m in leg for f in (m['id'].get('fec') or [])}
    #    The site also knows campaign ids the list hasn't caught up with yet (a House member's new Senate run),
    #    so add the id each member's money line uses.
    try:
        html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'index.html'), encoding='utf-8').read()
        mm = re.search(r"const CONG = JSON\.parse\('(.*?)'\);", html, re.S)
        for c in json.loads(mm.group(1).encode().decode('unicode_escape').encode('latin1').decode('utf-8')):
            f = c.get('f') or []
            if len(f) > 2 and f[2] and c.get('b'): f2b.setdefault(f[2], c['b'])
    except Exception as e:
        print('page ids not read:', e, file=sys.stderr)
    # candidates and committees
    cn, pcc = {}, {}
    for r in zlines(bulk(work, f'cn{str(CYCLE)[2:]}.zip')):
        cn[r[0]] = {'D': 'D', 'DEM': 'D', 'R': 'R', 'REP': 'R'}.get(r[2]);
        if r[9]: pcc[r[9]] = r[0]
    dsg = {}
    for r in zlines(bulk(work, f'cm{str(CYCLE)[2:]}.zip')):
        if len(r) > 8: dsg[r[0]] = r[8]
        if len(r) > 14 and r[14] and r[0] not in pcc: pcc[r[0]] = r[14]
    gid_of = {p: g[0] for g in GROUPS for p in g[7]}
    T = {g[0]: collections.Counter() for g in GROUPS}
    per = {g[0]: collections.defaultdict(lambda: [0, 0, 0, 0]) for g in GROUPS}   # c, f, a, e
    def add(gid, cand, k, amt):
        p = cn.get(cand)
        if p: T[gid][k + p] += amt
        b = f2b.get(cand)
        if b: per[gid][b]['cfae'.index(k)] += amt
    # 1) PAC gifts (pas2, 24K/24Z)
    #    Amended reports repeat a gift with the same transaction id, so keep one row per (PAC, transaction id), from the latest filing.
    P = {}
    for r in zlines(bulk(work, f'pas2{str(CYCLE)[2:]}.zip')):
        g = gid_of.get(r[0])
        if not (g and r[5] in ('24K', '24Z')): continue
        k = (r[0], r[17]) if len(r) > 18 and r[17] else (r[0], r[4], r[14], r[13], r[16])
        if k not in P or int(r[18] or 0) > int(P[k][18] or 0): P[k] = r
    #    Some reports tag a gift with the wrong candidate id (a gift to one campaign filed under another member),
    #    so go by the receiving committee's own candidate when FEC links one.
    for r in P.values():
        if old_void(float(r[14] or 0), r[20] if len(r) > 20 else '', CYCLE): continue
        add(gid_of[r[0]], pcc.get(r[15]) or r[16], 'c', float(r[14] or 0))
    # 1b) The bulk file runs weeks behind the FEC's live records, so add live gift rows it doesn't have yet
    #     (same transaction id = same gift). Memo lines count only when they pass the group's money on
    #     through a joint fundraising committee. Only gifts to a candidate's own campaign committees count.
    key = os.environ.get('FEC_API_KEY')
    if key:
        have = {(r[0], r[17]) for r in P.values() if len(r) > 17 and r[17]}
        last = collections.defaultdict(str)
        for r in P.values():
            d = r[13][4:] + r[13][:4] if len(r[13]) == 8 else ''
            if d > last[r[0]]: last[r[0]] = d
        added = 0
        for pac in sorted(x for x in gid_of if x.startswith('C00')):
            d = last.get(pac) or f'{CYCLE - 1}0101'
            since = time.strftime('%Y-%m-%d', time.gmtime(time.mktime(time.strptime(d, '%Y%m%d')) - 90 * 86400))
            extra = {}
            try:
                while True:
                    q = urllib.parse.urlencode(dict({'api_key': key, 'committee_id': pac, 'two_year_transaction_period': CYCLE,
                                                     'disbursement_purpose_category': 'CONTRIBUTIONS', 'min_date': since, 'per_page': 100}, **extra))
                    res = json.loads(fetch('https://api.open.fec.gov/v1/schedules/schedule_b/?' + q))
                    rows = res.get('results') or []
                    for x in rows:
                        rc, t = x.get('recipient_committee_id'), x.get('transaction_id')
                        if not rc or not t or (pac, t) in have or dsg.get(rc) not in ('P', 'A') or not pcc.get(rc): continue
                        if (x.get('memo_code') or '') == 'X' and not re.search(r'JFC|JOINT|ALLOCAT', (x.get('disbursement_description') or '').upper()): continue
                        have.add((pac, t))
                        if old_void(float(x.get('disbursement_amount') or 0), ' '.join(filter(None, [x.get('disbursement_description'), x.get('memo_text')])), CYCLE): continue
                        added += 1
                        add(gid_of[pac], pcc[rc], 'c', float(x.get('disbursement_amount') or 0))
                    li = (res.get('pagination') or {}).get('last_indexes')
                    if len(rows) < 100 or not li: break
                    extra = {k: v for k, v in li.items() if v is not None}
            except SystemExit as e:
                print('live gifts not read for', pac, e, file=sys.stderr)
        print('live gift rows added:', added, file=sys.stderr)
    # 2) outside spending. The FEC's live records first: the latest version of each processed report, plus the newest
    #    24/48-hour filings it hasn't processed yet (same candidate, amount and side = already counted). The bulk file
    #    runs weeks behind, so it is used only for a committee whose live records can't be read.
    key = os.environ.get('FEC_API_KEY')
    def live(path, params):
        out, extra = [], {}
        while True:
            q = urllib.parse.urlencode(dict(params, api_key=key, per_page=100, **extra))
            res = json.loads(fetch('https://api.open.fec.gov/v1/' + path + '?' + q))
            rows = res.get('results') or []; out += rows
            li = (res.get('pagination') or {}).get('last_indexes')
            if len(rows) < 100 or not li: return out
            extra = {k: v for k, v in li.items() if v is not None}
    done = set()
    if key:
        for spe in sorted(gid_of):
            try:
                proc = live('schedules/schedule_e/', {'committee_id': spe, 'cycle': CYCLE, 'most_recent': 'true'})
                raw = live('schedules/schedule_e/efile/', {'committee_id': spe, 'min_date': f'{CYCLE - 1}-01-01'})
            except SystemExit as e:
                print('live outside spending not read for', spe, e, file=sys.stderr); continue
            seen, base = set(), set()
            for src, rows in (('p', proc), ('e', raw)):
                for x in rows:
                    if (x.get('memo_code') or '') == 'X' or not x.get('candidate_id'): continue
                    amt = round(float(x.get('expenditure_amount') or 0), 2)
                    k0 = (x.get('candidate_id'), amt, x.get('support_oppose_indicator'))
                    if src == 'e' and k0 in base: continue
                    k = k0 + (str(x.get('dissemination_date') or x.get('expenditure_date') or '')[:10],)
                    if k in seen: continue
                    seen.add(k)
                    if src == 'p': base.add(k0)
                    add(gid_of[spe], x['candidate_id'], 'f' if x.get('support_oppose_indicator') == 'S' else 'a', amt)
            done.add(spe)
        print('outside spending read live for', len(done), 'of', len(gid_of), 'committees', file=sys.stderr)
    seen = set()
    p = bulk(work, f'independent_expenditure_{CYCLE}.csv')
    for r in csv.DictReader(open(p, encoding='latin-1')):
        g = gid_of.get(r['spe_id'])
        if not g or r['spe_id'] in done: continue
        k = (r['spe_id'], r['cand_id'], r['exp_amo'], r['dissem_dt'] or r['exp_date'], r['sup_opp'])
        if k in seen: continue
        seen.add(k)
        add(g, r['cand_id'], 'f' if r['sup_opp'] == 'S' else 'a', float(r['exp_amo'] or 0))
    # 3) money earmarked (bundled) through a group: the group's own pass-through records (FEC type 24T),
    #    one row per member gift it forwarded to a campaign. Amended reports repeat rows, so keep one per transaction id.
    conduits = {p for g in GROUPS for p in g[7] if p.startswith('C00') or p.startswith('C9')}
    if earmarks:
        E = {}
        for r in zlines(bulk(work, f'indiv{str(CYCLE)[2:]}.zip')):
            if len(r) > 17 and r[0] in conduits and r[5] == '24T':
                k = (r[0], r[16])
                if k not in E or r[17] > E[k][17]: E[k] = r
        for r in E.values():
            cand = pcc.get(r[15])
            if cand: add(gid_of[r[0]], cand, 'e', float(r[14] or 0))
    # 4) lobbying + FARA
    fara = json.loads(fetch('https://efile.fara.gov/api/v1/Registrants/json/Active'))['REGISTRANTS_ACTIVE']['ROW']
    fara = [x['Name'].lower() for x in (fara if isinstance(fara, list) else [fara])]
    G = []; M = collections.defaultdict(list)
    for gid, n, k, c, w, q, rx, pacs, er in GROUPS:
        lob, ls, codes = lda_total(q, rx, year) if q else (0, None, [])
        t = T[gid]
        G.append({'id': gid, 'n': n, 'k': k, 'c': c, 'w': w, 'lob': round(lob), 'ls': ls, 'pac': [x for x in pacs if x.startswith('C00')],
                  'cD': round(t['cD']), 'cR': round(t['cR']), 'fD': round(t['fD']), 'fR': round(t['fR']), 'aD': round(t['aD']), 'aR': round(t['aR']),
                  'eD': round(t['eD']), 'eR': round(t['eR']), 'ic': codes, 'fara': any(n.lower().split(' (')[0] in x for x in fara)})
        for b, (cc, ff, aa, ee) in per[gid].items():
            row = [gid, max(0, round(cc + ee)), max(0, round(ff)), max(0, round(aa))]   # refunds can net below zero
            if row[1] + row[2] + row[3] > 0: M[b].append(row)
        print(f'{n[:30]:30} lob {lob/1e6:6.2f}M  gifts D{t["cD"]/1e3:6.0f}K R{t["cR"]/1e3:6.0f}K  earmarked D{t["eD"]/1e3:7.0f}K R{t["eR"]/1e3:7.0f}K  for D{t["fD"]/1e3:6.0f}K R{t["fR"]/1e3:6.0f}K  against D{t["aD"]/1e3:6.0f}K R{t["aR"]/1e3:6.0f}K', file=sys.stderr)
    for b in M: M[b].sort(key=lambda r: -(r[1] + r[2] + r[3]))
    today = time.strftime('%Y-%m-%d')
    json.dump({'g': G, 'm': M, 'asof': {'lda': f'{year} (all four quarters)', 'lda_year': year, 'fec': today, 'fara': today, 'earmarks': earmarks}},
              open(out, 'w'), separators=(',', ':'))
    print('wrote', out, os.path.getsize(out), 'bytes;', len(M), 'members', file=sys.stderr)

if __name__ == '__main__':
    main()
