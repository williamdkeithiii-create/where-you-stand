#!/usr/bin/env python3
"""California state candidate money from the Secretary of State's CAL-ACCESS raw data export.

Source page: https://www.sos.ca.gov/campaign-lobbying/cal-access-resources/raw-data-campaign-finance-and-lobbying-activity
Bulk file:   https://campaignfinance.cdn.sos.ca.gov/dbwebexport.zip (tab-delimited, updated daily)

Reads three tables straight out of the ZIP (no full extract):
  CVR_CAMPAIGN_DISCLOSURE_CD  cover pages (who filed, candidate, office, district, period)
  RCPT_CD                     Form 460 Schedule A (monetary) and C (non-monetary) contributions
  S497_CD                     Form 497 late contribution reports (only for days after a filer's latest 460)
Writes data/state_money/CA.json. Never writes or prints individual contributor names.
Usage: python3 -I scripts/money/ca.py <repo root> [<already downloaded zip>]
"""
import io, json, os, re, sys, tempfile, time, urllib.request, zipfile
from collections import Counter, defaultdict
from datetime import date

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
PAGE = 'https://www.sos.ca.gov/campaign-lobbying/cal-access-resources/raw-data-campaign-finance-and-lobbying-activity'
ZIPURL = 'https://campaignfinance.cdn.sos.ca.gov/dbwebexport.zip'
CYCLE = '2025-01-01'
TODAY = date.today().isoformat()

OFFICES = {  # CAL-ACCESS office codes for state offices
    'GOV': 'Governor', 'LTG': 'Lieutenant Governor', 'SOS': 'Secretary of State', 'CON': 'Controller',
    'TRE': 'Treasurer', 'ATT': 'Attorney General', 'INS': 'Insurance Commissioner',
    'SPI': 'Superintendent of Public Instruction', 'SUP': 'Superintendent of Public Instruction',
    'BOE': 'Board of Equalization', 'SEN': 'State Senate', 'ASM': 'State Assembly',
}
DSCR = [  # fallback on the free-text office description
    (r'LIEUT', 'Lieutenant Governor'), (r'GOVERNOR', 'Governor'), (r'SECRETARY OF STATE', 'Secretary of State'),
    (r'CONTROLLER', 'Controller'), (r'TREASURER', 'Treasurer'), (r'ATTORNEY GENERAL', 'Attorney General'),
    (r'INSURANCE COMM', 'Insurance Commissioner'), (r'SUPERINTENDENT OF PUBLIC', 'Superintendent of Public Instruction'),
    (r'EQUALIZATION', 'Board of Equalization'), (r'STATE SENATE|^SENATE|SENATOR', 'State Senate'),
    (r'ASSEMBLY', 'State Assembly'),
]
ORGWORDS = re.compile(r"\b(PAC|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LP|UNION|ASSOCIATION|ASSN|ASSOC|PARTY|CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|TRIBE|TRIBAL|BAND|NATION|GROUP|COALITION|ALLIANCE|SOCIETY|CLUB|FOUNDATION|TRUST|PARTNERS|PARTNERSHIP|HOLDINGS|ENTERPRISES|INDUSTRIES|BANK|INSTITUTE|BROTHERHOOD|GUILD|LEAGUE|CHAMBER|DEMOCRATIC|REPUBLICAN|PLLC|PC|LTD|SEIU|AFSCME|IBEW|WORKERS|EMPLOYEES|PROFESSIONALS|CARPENTERS|ELECTRICAL|LABORERS|FIREFIGHTERS|TEACHERS|NURSES|OFFICERS|DEPUTIES|REALTORS|DEALERS|GROWERS|HOSPITALS?|SYSTEMS|TECHNOLOGIES|SERVICES|SOLUTIONS|CONSTRUCTION|PROPERTIES|DEVELOPMENT|ENERGY|HEALTH|INTERNATIONAL|AMERICA|CALIFORNIA)\b", re.I)


def log(*a):
    print(*a, flush=True)


def download(dest):
    last = None
    for i in range(4):
        try:
            req = urllib.request.Request(ZIPURL, headers={'User-Agent': 'Mozilla/5.0 (where-you-stand data bot)'})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, 'wb') as f:
                n = 0; t = time.time()
                while True:
                    b = r.read(1 << 22)
                    if not b: break
                    f.write(b); n += len(b)
                log('downloaded %.0f MB in %.0f s' % (n / 1e6, time.time() - t))
                return
        except Exception as e:
            last = e; log('download try', i + 1, 'failed:', e); time.sleep(30 * (i + 1))
    raise SystemExit('could not download %s: %s' % (ZIPURL, last))


def ymd(s):
    """'1/23/2025 12:00:00 AM' or '2025-01-23...' -> '2025-01-23' (or '')."""
    s = (s or '').strip()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m: return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    return m.group(0) if m else ''


def rows(z, table):
    names = [n for n in z.namelist() if n.upper().rsplit('/', 1)[-1] == table + '.TSV']
    if not names: raise SystemExit('table %s not in zip' % table)
    log('reading', names[0], '(%.0f MB)' % (z.getinfo(names[0]).file_size / 1e6))
    with z.open(names[0]) as raw:
        f = io.TextIOWrapper(raw, encoding='latin-1', newline='')
        hdr = f.readline().rstrip('\r\n').split('\t')
        col = {h.strip().upper(): i for i, h in enumerate(hdr)}
        yield col
        for line in f:
            yield line.rstrip('\r\n').split('\t')


def num(s):
    try: return float((s or '').replace(',', '').replace('$', '') or 0)
    except ValueError: return None


def office_of(cd, dscr, juris):
    cd = (cd or '').strip().upper(); dscr = (dscr or '').strip().upper(); juris = (juris or '').strip().upper()
    if cd in OFFICES: return OFFICES[cd]
    if juris in ('CIT', 'CTY', 'LOC', 'OTH'): return None
    for pat, name in DSCR:
        if re.search(pat, dscr):
            if 'COUNTY' in dscr or 'CITY' in dscr or 'DISTRICT ATTORNEY' in dscr: return None
            return name
    return None


PERSONAND = re.compile(r"^[A-Z][A-Za-z'.-]+\s+([A-Z]\.?\s+)?[A-Z][A-Za-z'.-]+(\s+(JR|SR|II|III|IV)\.?)?\s+(AND|&)\s", re.I)


def org_name(naml, strict):
    """Display name for a non-individual contributor, or None when it may name a person."""
    n = re.sub(r'\s+', ' ', re.sub(r'\([^)]*\)?', ' ', naml or '')).strip(' ,;-')
    m = re.search(r'\bD/?B/?A\b\.?\s*(.+)$', n, re.I)
    if m: n = m.group(1).strip()
    if not n: return None
    if re.search(r'AFFILIAT', n, re.I): return None          # "<person> and affiliated entities"
    if PERSONAND.match(n): return None                        # "<first last> and <company>"
    if re.search(r'\b(FAMILY|LIVING|REVOCABLE|IRREVOCABLE|SURVIVORS?|DECEDENTS?)\b.*\bTRUST\b|^\S+\s+TRUST$|\bTRUSTEES?\b|\bTTEE\b|\bESTATE OF\b', n, re.I):
        return None                                           # personal trusts and estates stand for people
    if strict and not ORGWORDS.search(n): return None
    return n


def norm(s):
    return re.sub(r'[^A-Z0-9 ]', '', re.sub(r'\s+', ' ', (s or '').upper())).strip()


def main():
    tmp = tempfile.mkdtemp(prefix='ca_money_')
    zpath = sys.argv[2] if len(sys.argv) > 2 else os.path.join(tmp, 'dbwebexport.zip')
    if not os.path.exists(zpath): download(zpath)
    z = zipfile.ZipFile(zpath)

    # ---- 1. cover pages: latest amendment of each 460 / 497 filing in the cycle
    it = rows(z, 'CVR_CAMPAIGN_DISCLOSURE_CD'); c = next(it)
    need = ['FILING_ID', 'AMEND_ID', 'FORM_TYPE', 'FILER_ID', 'FILER_NAML', 'CAND_NAML', 'CAND_NAMF', 'OFFICE_CD',
            'OFFIC_DSCR', 'JURIS_CD', 'DIST_NO', 'ENTITY_CD', 'THRU_DATE', 'FROM_DATE', 'RPT_DATE', 'BAL_NAME', 'CMTTE_TYPE']
    miss = [k for k in need if k not in c]
    if miss: raise SystemExit('CVR columns missing: %s (have %s)' % (miss, sorted(c)))
    I = {k: c[k] for k in need}; mx = max(I.values())
    cov = {}; bad = 0; ftypes = Counter()
    for r in it:
        if len(r) <= mx: bad += 1; continue
        ft = r[I['FORM_TYPE']].strip().upper(); ftypes[ft] += 1
        if ft not in ('F460', 'F497'): continue
        rd = ymd(r[I['RPT_DATE']]); th = ymd(r[I['THRU_DATE']])
        if max(rd, th) < CYCLE: continue
        try: fid, am = int(r[I['FILING_ID']]), int(r[I['AMEND_ID']] or 0)
        except ValueError: bad += 1; continue
        if fid in cov and cov[fid]['am'] >= am: continue
        cov[fid] = dict(am=am, ft=ft, filer=r[I['FILER_ID']].strip(), cname=r[I['FILER_NAML']].strip(),
                        naml=r[I['CAND_NAML']].strip(), namf=r[I['CAND_NAMF']].strip(),
                        ocd=r[I['OFFICE_CD']], odscr=r[I['OFFIC_DSCR']], juris=r[I['JURIS_CD']],
                        dist=r[I['DIST_NO']].strip(), ent=r[I['ENTITY_CD']].strip().upper(), thru=th, rpt=rd,
                        bal=r[I['BAL_NAME']].strip(), ctype=r[I['CMTTE_TYPE']].strip().upper())
    log('cover rows by form (all years):', dict(ftypes.most_common(8)), 'malformed:', bad)
    log('cycle 460/497 filings:', len(cov))

    # per committee: newest cover page decides candidate/office; latest 460 thru date for the 497 cut-off
    filers = {}
    diag = Counter()
    for fid, v in cov.items():
        f = filers.setdefault(v['filer'], dict(best=None, last460=''))
        if v['ft'] == 'F460' and v['thru'] > f['last460']: f['last460'] = v['thru']
        key = (v['ft'] == 'F460', v['rpt'], fid)
        if f['best'] is None or key > f['best'][0]: f['best'] = (key, v)
    keep = {}
    for fl, f in filers.items():
        v = f['best'][1]
        off = office_of(v['ocd'], v['odscr'], v['juris'])
        diag[(v['ent'], v['ctype'], (v['ocd'] or '').upper()[:4], (v['juris'] or '').upper()[:4], bool(v['naml']))] += 1
        cn = v['cname'].upper()
        m = re.match(r"^(.+?)\s+FOR\s+(STATE\s+)?(ASSEMBLY|SENATE)\b", cn)
        if m and (re.search(r' - |SUPPORT|OPPOS|INDEPENDENT|CALIFORNIANS|COALITION|ALLIANCE|\bPAC\b|COMMITTEE|CAUCUS|PARTY|FRIENDS|\bIE\b', m.group(1))
                  or len(m.group(1).split()) > 4 or ORGWORDS.search(m.group(1))):
            m = None                                          # not "<candidate> for Assembly/Senate"
        if not off and m and v['ent'] in ('CTL', 'CAO', 'RCP', '') and (v['juris'] or '').upper() not in ('CIT', 'CTY', 'LOC'):
            off = 'State Assembly' if m.group(3) == 'ASSEMBLY' else 'State Senate'; diag['office from committee name'] += 1
        if off and not v['naml'] and m and not re.search(r'\b(PAC|COMMITTEE|CAUCUS|PARTY|FRIENDS)\b', m.group(1)):
            parts = v['cname'][:len(m.group(1))].strip().split(' ')
            v['namf'], v['naml'] = ' '.join(parts[:-1]), parts[-1]; diag['candidate from committee name'] += 1
        if not off:
            if re.search(r'\b(ASSEMBLY|STATE SENATE|FOR SENATE)\b', cn): diag['skipped: legislative-sounding name, no state office'] += 1
            continue
        if not v['naml']: diag['skipped: no candidate name'] += 1; continue   # candidate committees only
        if v['bal'] or re.search(r'\b(YES ON|NO ON|PROP(OSITION)?\b|BALLOT MEASURE|RECALL)', v['cname'].upper()): continue
        if v['ent'] not in ('CTL', 'CAO', 'RCP', ''): continue
        dist = re.sub(r'\D', '', v['dist']).lstrip('0') or None
        if off not in ('State Senate', 'State Assembly', 'Board of Equalization'): dist = None
        keep[fl] = dict(cand=(v['namf'] + ' ' + v['naml']).strip(), naml=v['naml'], namf=v['namf'], office=off,
                        district=dist, committee=v['cname'], committee_id=fl, last460=f['last460'])
    log('cover-page code mix (entity, cmte type, office, juris, has cand) top 25:')
    for k, n in diag.most_common(40): log('  ', k, n)
    log('state candidate committees with cycle filings:', len(keep), Counter(k['office'] for k in keep.values()))

    # own-committee map: committees of the same candidate (same first+last name)
    by_cand = defaultdict(set)
    for fl, k in keep.items(): by_cand[(norm(k['namf']).split(' ')[0] if k['namf'] else '', norm(k['naml']))].add(fl)
    own = {fl: by_cand[(norm(k['namf']).split(' ')[0] if k['namf'] else '', norm(k['naml']))] for fl, k in keep.items()}
    want = {fid: v for fid, v in cov.items() if v['filer'] in keep}

    agg = {fl: dict(total=0.0, n=0, by=Counter(), grp=defaultdict(float), grpname={}, dates=[]) for fl in keep}
    seen = set(); kinds = Counter(); dropped = Counter()

    def add(fl, ent, naml, namf, amt, d, cmte, tran):
        k = keep[fl]; a = agg[fl]
        sig = (fl, tran, d, round(amt, 2)) if tran else None
        if sig and sig in seen: dropped['dup'] += 1; return
        if sig: seen.add(sig)
        nn, nf = norm(naml), norm(namf)
        cn_l, cn_f = norm(k['naml']), (norm(k['namf']).split(' ') or [''])[0]
        is_self = ent in ('IND', 'CAO') and nn == cn_l and cn_f and nf.startswith(cn_f)
        toks = nn.split(' ')
        is_own = bool(cmte and cmte.strip() and cmte.strip() in own[fl]) or \
                 (ent in ('COM', 'CTL', 'CAO', 'RCP', 'OTH', '') and cn_l in toks and not nf and
                  ((cn_f and cn_f in toks) or re.search(r'\bFOR\b|FRIENDS|ELECT|OFFICEHOLDER|LEGAL DEFENSE|\b(19|20)\d\d\b', nn)))
        if is_own and not is_self: dropped['own committee transfer'] += 1; return
        if is_self: t = 'self'
        elif ent == 'IND': t = 'individuals'
        elif ent == 'PTY': t = 'party'
        elif ent in ('COM', 'SCC', 'OTH', 'CTL', 'RCP', 'BMC', 'MDI'): t = 'pacs_orgs'
        else: t = 'other'
        kinds[(ent, t)] += 1
        a['total'] += amt; a['n'] += 1; a['by'][t] += amt; a['dates'].append(d)
        if t in ('individuals', 'self'): return
        name = org_name(naml, t == 'other' or bool(namf.strip()) or ent == 'OTH')
        if not name: return
        key = norm(name)
        if not key: return
        a['grp'][key] += amt; a['grpname'].setdefault(key, name)

    # ---- 2. Form 460 Schedules A and C
    it = rows(z, 'RCPT_CD'); c = next(it)
    need = ['FILING_ID', 'AMEND_ID', 'FORM_TYPE', 'ENTITY_CD', 'CTRIB_NAML', 'CTRIB_NAMF', 'AMOUNT', 'RCPT_DATE',
            'CMTE_ID', 'TRAN_TYPE', 'MEMO_CODE', 'TRAN_ID']
    miss = [k for k in need if k not in c]
    if miss: raise SystemExit('RCPT columns missing: %s' % miss)
    I = {k: c[k] for k in need}; mx = max(I.values()); bad = 0; nr = 0; fts = Counter()
    for r in it:
        nr += 1
        if len(r) <= mx: bad += 1; continue
        try: fid, am = int(r[I['FILING_ID']]), int(r[I['AMEND_ID']] or 0)
        except ValueError: bad += 1; continue
        v = want.get(fid)
        if not v or v['am'] != am or v['ft'] != 'F460': continue
        ft = r[I['FORM_TYPE']].strip().upper(); fts[ft] += 1
        if ft not in ('A', 'C'): continue
        if r[I['MEMO_CODE']].strip().upper() == 'X': dropped['memo'] += 1; continue
        tt = r[I['TRAN_TYPE']].strip().upper()
        if tt == 'R': dropped['returned'] += 1; continue
        d = ymd(r[I['RCPT_DATE']])
        if not d or d < CYCLE or d > TODAY: dropped['date out of cycle'] += 1; continue
        amt = num(r[I['AMOUNT']])
        if amt is None: bad += 1; continue
        add(v['filer'], r[I['ENTITY_CD']].strip().upper(), r[I['CTRIB_NAML']], r[I['CTRIB_NAMF']], amt, d,
            r[I['CMTE_ID']], 'A:' + r[I['TRAN_ID']].strip())
    log('RCPT rows read:', nr, 'malformed:', bad, 'schedule mix in kept filings:', dict(fts.most_common(10)))

    # ---- 3. Form 497 late contributions received, only after the committee's latest 460 period
    it = rows(z, 'S497_CD'); c = next(it)
    nl = next((k for k in ('ENTY_NAML', 'ENTTY_NAML', 'CTRIB_NAML') if k in c), None)
    nf = next((k for k in ('ENTY_NAMF', 'ENTTY_NAMF', 'CTRIB_NAMF') if k in c), None)
    need = ['FILING_ID', 'AMEND_ID', 'FORM_TYPE', 'ENTITY_CD', 'AMOUNT', 'CTRIB_DATE', 'CMTE_ID', 'MEMO_CODE', 'TRAN_ID']
    miss = [k for k in need if k not in c] + ([] if nl and nf else ['contributor name columns'])
    if miss: log('S497 columns missing, skipping late reports:', miss, 'have:', sorted(c))
    else:
        I = {k: c[k] for k in need}; I['ENTTY_NAML'] = c[nl]; I['ENTTY_NAMF'] = c[nf]; mx = max(I.values()); n497 = 0
        for r in it:
            if len(r) <= mx: continue
            try: fid, am = int(r[I['FILING_ID']]), int(r[I['AMEND_ID']] or 0)
            except ValueError: continue
            v = want.get(fid)
            if not v or v['am'] != am or v['ft'] != 'F497': continue
            if r[I['FORM_TYPE']].strip().upper() != 'F497P1': continue
            if r[I['MEMO_CODE']].strip().upper() == 'X': continue
            d = ymd(r[I['CTRIB_DATE']])
            if not d or d < CYCLE or d > TODAY or d <= keep[v['filer']]['last460']: continue
            amt = num(r[I['AMOUNT']])
            if amt is None: continue
            n497 += 1
            add(v['filer'], r[I['ENTITY_CD']].strip().upper(), r[I['ENTTY_NAML']], r[I['ENTTY_NAMF']], amt, d,
                r[I['CMTE_ID']], '497:' + r[I['TRAN_ID']].strip())
        log('late (497) contributions added after latest 460 period:', n497)

    log('contributor type mix (entity code -> bucket):', dict(kinds.most_common(20)))
    log('dropped:', dict(dropped))

    out = []; alld = []
    for fl, k in keep.items():
        a = agg[fl]
        if a['n'] == 0: continue
        alld += a['dates']
        top = sorted(a['grp'].items(), key=lambda x: -x[1])[:5]
        out.append({'cand': k['cand'], 'office': k['office'], 'district': k['district'], 'committee': k['committee'],
                    'committee_id': k['committee_id'], 'party': None, 'total': round(a['total'], 2), 'n_contrib': a['n'],
                    'by_type': {t: round(a['by'].get(t, 0.0), 2) for t in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
                    'top_groups': [{'n': a['grpname'][g], 'amt': round(v, 2)} for g, v in top],
                    'src': None})
    out.sort(key=lambda x: (x['office'], int(x['district'] or 0), -x['total']))
    doc = {'st': 'CA', 'source': 'California Secretary of State, CAL-ACCESS raw data export', 'src': PAGE,
           'through': max(alld) if alld else None, 'cycle_from': CYCLE,
           'notes': 'Itemized contributions only (Form 460 Schedules A and C, generally $100 or more; plus Form 497 late contributions after each committee\'s latest 460 period); latest amendment of each filing; loans, returned contributions and transfers between the candidate\'s own committees excluded; one row per candidate-controlled committee.',
           'filers': out}
    os.makedirs(os.path.join(ROOT, 'data', 'state_money'), exist_ok=True)
    p = os.path.join(ROOT, 'data', 'state_money', 'CA.json')
    with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    tot = sum(x['total'] for x in out)
    log('wrote %s: %d filers, through %s, total $%.0f' % (p, len(out), doc['through'], tot))
    log('filers by office:', dict(Counter(x['office'] for x in out)))
    log('money by type:', {t: round(sum(x['by_type'][t] for x in out)) for t in ('individuals', 'pacs_orgs', 'party', 'self', 'other')})


if __name__ == '__main__':
    main()
