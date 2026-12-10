#!/usr/bin/env python3
"""Michigan state candidate money from the Department of State's MiTN all-transaction export.

Official page: https://mi-boe.entellitrak.com/etk-mi-boe-prod/page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportdownload
("tab-delimited downloadable files which contain annual data for Contributions, Expenditures, and Receipts").
The page lists its files through its own results call and download links; this script uses the same two calls,
downloads the Contribution files for 2025 and 2026, and keeps candidate committees for state legislative and
statewide executive offices. Writes data/state_money/MI.json. Never writes or prints individual contributor names.
"""
import csv, io, json, os, re, sys, tempfile, time, urllib.parse, urllib.request, zipfile
from collections import Counter, defaultdict
from datetime import date

csv.field_size_limit(10 ** 9)
ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
BASE = 'https://mi-boe.entellitrak.com/etk-mi-boe-prod/'
PAGE = BASE + 'page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportdownload'
UA = {'User-Agent': 'Mozilla/5.0 (where-you-stand data bot)'}
CYCLE = '2025-01-01'
TODAY = date.today().isoformat()
YEARS = ('2025', '2026', '2027')
OFFICES = {'governor': 'Governor', 'lt. governor': 'Lieutenant Governor', 'lieutenant governor': 'Lieutenant Governor',
           'secretary of state': 'Secretary of State', 'attorney general': 'Attorney General',
           'state senator': 'State Senate', 'representative in state legislature': 'State House'}
ORGWORDS = re.compile(r"\b(PAC|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LP|UNION|ASSOCIATION|ASSN|ASSOC|PARTY|CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|TRIBE|TRIBAL|BAND|NATION|GROUP|COALITION|ALLIANCE|SOCIETY|CLUB|FOUNDATION|TRUST|PARTNERS|PARTNERSHIP|HOLDINGS|ENTERPRISES|INDUSTRIES|BANK|INSTITUTE|BROTHERHOOD|GUILD|LEAGUE|CHAMBER|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|PLLC|PC|PLC|LTD|SEIU|AFSCME|IBEW|UAW|AFL|CIO|WORKERS|EMPLOYEES|CARPENTERS|LABORERS|FIREFIGHTERS|TEACHERS|NURSES|OFFICERS|REALTORS|DEALERS|HOSPITALS?|SYSTEMS|TECHNOLOGIES|SERVICES|SOLUTIONS|CONSTRUCTION|PROPERTIES|DEVELOPMENT|ENERGY|HEALTH|INTERNATIONAL|AMERICA|MICHIGAN|CAUCUS|FRIENDS|ELECT|CITIZENS|PEOPLE)\b", re.I)
PARTYWORDS = re.compile(r'\bPARTY\b|\b(COUNTY|DISTRICT|STATE|CONGRESSIONAL)\b.*\b(DEMOCRATS|REPUBLICANS|DEMOCRATIC|REPUBLICAN)\b|\b(DEMOCRATIC|REPUBLICAN)\b.*\b(COUNTY|DISTRICT)\b.*\bCOMMITTEE\b', re.I)
PERSONAND = re.compile(r"^[A-Z][A-Za-z'.-]+\s+([A-Z]\.?\s+)?[A-Z][A-Za-z'.-]+(\s+(JR|SR|II|III|IV)\.?)?\s+(AND|&)\s", re.I)


def log(*a): print(*a, flush=True)


def get(url, dest=None):
    last = None
    for i in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300)
            if dest is None: return r.read()
            with open(dest, 'wb') as f:
                while True:
                    b = r.read(1 << 22)
                    if not b: break
                    f.write(b)
            return dest
        except Exception as e:
            last = e; log('try', i + 1, 'failed for', url[:120], e); time.sleep(20 * (i + 1))
    raise SystemExit('could not fetch %s: %s' % (url, last))


def ymd(s):
    m = re.match(r'\s*(\d{1,2})/(\d{1,2})/(\d{4})', s or '')
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else ''


def num(s):
    try: return float((s or '').replace(',', '').replace('$', '').strip() or 0)
    except ValueError: return None


def norm(s): return re.sub(r'[^A-Z0-9 ]', '', re.sub(r'\s+', ' ', (s or '').upper())).strip()


def org_name(n, strict):
    n = re.sub(r'\s+', ' ', re.sub(r'\([^)]*\)?', ' ', n or '')).strip(' ,;-')
    m = re.search(r'\bD/?B/?A\b\.?\s*(.+)$', n, re.I)
    if m: n = m.group(1).strip()
    if not n or re.search(r'AFFILIAT', n, re.I) or PERSONAND.match(n): return None
    if re.search(r'\b(FAMILY|LIVING|REVOCABLE|IRREVOCABLE|SURVIVORS?|DECEDENTS?)\b.*\bTRUST\b|^\S+\s+TRUST$|\bTRUSTEES?\b|\bTTEE\b|\bESTATE OF\b', n, re.I):
        return None                                           # personal trusts and estates stand for people
    if strict and not ORGWORDS.search(n): return None
    return n


def main():
    get(PAGE)  # the public page itself, so a change in it shows up as an error here
    q = urllib.parse.urlencode({'pageSize': 100, 'pageNumber': 1, 'sortDirection': 'DESC', 'sortBy': 'year', 'type': 'contribution'})
    lst = json.loads(get(BASE + 'page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportresults&' + q))['data']['list']
    files = [it for it in lst if 'contrib' in str(it.get('transactiontype', '')).lower() and str(it.get('year')) in YEARS]
    log('contribution files:', [(it['year'], it['lastupdated']) for it in files])
    if not files: raise SystemExit('no contribution files for %s listed' % (YEARS,))
    tmp = tempfile.mkdtemp(prefix='mi_money_')

    # pass 1: rows for candidate committees for state offices, grouped by statement
    stm = defaultdict(list)          # (com, year, doc type) -> {doc_seq_no: [rows]}
    rows_by_doc = defaultdict(list)
    meta = {}                         # com id -> committee / candidate info (newest statement wins)
    c_ct = Counter(); c_off = Counter(); bad = 0; n = 0
    for it in files:
        p = get(BASE + 'page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportfile&id=' + urllib.parse.quote(str(it['download'])),
                os.path.join(tmp, 'c%s.zip' % it['year']))
        log('downloaded', it['year'], '%.0f MB' % (os.path.getsize(p) / 1e6))
        z = zipfile.ZipFile(p)
        for zi in z.infolist():
            with z.open(zi) as raw:
                f = io.TextIOWrapper(raw, encoding='utf-8-sig', errors='replace', newline='')
                hdr = f.readline().rstrip('\r\n').split('\t')
                ix = {h.strip(): i for i, h in enumerate(hdr)}
                need = ['doc_seq_no', 'contribution_id', 'cont_detail_id', 'doc_stmnt_year', 'doc_type_desc', 'com_legal_name',
                        'cfr_com_id', 'com_type', 'can_first_name', 'can_last_name', 'contribtype', 'contributor_f_name',
                        'contributor_l_name_or_org', 'received_date', 'amount', 'can_political_party', 'can_office_sought', 'can_district_sought']
                miss = [k for k in need if k not in ix]
                if miss: raise SystemExit('%s: missing columns %s (have %s)' % (zi.filename, miss, hdr))
                mx = max(ix[k] for k in need)
                for line in f:
                    r = line.rstrip('\r\n').split('\t'); n += 1
                    if len(r) <= mx: bad += 1; continue
                    g = lambda k: r[ix[k]].strip()
                    c_ct[g('com_type')] += 1
                    if g('com_type') != 'Candidate': continue
                    off = OFFICES.get(g('can_office_sought').lower())
                    c_off[g('can_office_sought') or '(blank)'] += 1
                    if not off: continue
                    com = g('cfr_com_id'); doc = g('doc_seq_no')
                    key = (com, g('doc_stmnt_year'), g('doc_type_desc'))
                    rows_by_doc[(key, doc)].append((g('contribution_id'), g('cont_detail_id'), g('contribtype'), g('contributor_f_name'),
                                                    g('contributor_l_name_or_org'), ymd(g('received_date')), num(g('amount'))))
                    m = meta.get(com)
                    if m is None or (len(doc), doc) > (len(m['doc']), m['doc']):
                        dist = re.sub(r'\D', '', g('can_district_sought')) or None
                        meta[com] = dict(doc=doc, cand=(g('can_first_name') + ' ' + g('can_last_name')).strip(),
                                         namf=g('can_first_name'), naml=g('can_last_name'), office=off,
                                         district=dist if off in ('State Senate', 'State House') else None,
                                         committee=g('com_legal_name'), party=g('can_political_party') or None)
    log('rows read:', n, 'malformed:', bad)
    log('committee types:', dict(c_ct.most_common()))
    log('candidate committee offices:', dict(c_off.most_common()))

    # amendments: within one committee/year/statement type, an earlier statement whose items mostly reappear in a
    # later one is treated as replaced by it (keeps e.g. separate primary and general pre-election statements)
    groups = defaultdict(list)
    for (key, doc), rs in rows_by_doc.items(): groups[key].append(doc)
    superseded = set(); multi = 0
    sig = lambda x: (x[3].upper(), x[4].upper(), x[5], x[6])
    for key, docs in groups.items():
        if len(docs) < 2: continue
        multi += 1
        docs.sort(key=lambda d: (len(d), d))
        later = set()
        for d in reversed(docs):
            s = {sig(x) for x in rows_by_doc[(key, d)]}
            if later and len(s & later) >= 0.5 * len(s): superseded.add((key, d))
            later |= s
    log('statement groups with more than one filing:', multi, 'statements treated as amended away:', len(superseded))

    agg = {com: dict(total=0.0, n=0, by=Counter(), grp=defaultdict(float), gname={}, dates=[]) for com in meta}
    kinds = Counter(); dropped = Counter(); seen = set()
    for (key, doc), rs in rows_by_doc.items():
        if (key, doc) in superseded: dropped['amended statement'] += len(rs); continue
        com = key[0]; k = meta[com]; a = agg[com]
        cl, cf = norm(k['naml']), (norm(k['namf']).split(' ') or [''])[0]
        for cid, det, ctype, fn, ln, d, amt in rs:
            if amt is None: dropped['bad amount'] += 1; continue
            if 'loan' in ctype.lower(): dropped['loan'] += 1; continue
            if not d or d < CYCLE or d > TODAY: dropped['date out of cycle'] += 1; continue
            s = (com, cid, det, d, amt)
            if cid and s in seen: dropped['duplicate'] += 1; continue
            seen.add(s)
            nf, nl = norm(fn), norm(ln)
            toks = nl.split(' ')
            if nf and nl == cl and cf and nf.startswith(cf): t = 'self'
            elif not nf and cl and cl in toks and re.search(r'\b(FOR|FRIENDS|ELECT|COMMITTEE|CMTE)\b', nl) and \
                    not re.search(r'\b(PARTY|CAUCUS|PAC)\b', nl):
                dropped['own committee transfer'] += 1; continue
            elif nf: t = 'individuals'
            elif PARTYWORDS.search(ln): t = 'party'
            elif ORGWORDS.search(ln): t = 'pacs_orgs'
            else: t = 'other'
            kinds[t] += 1
            a['total'] += amt; a['n'] += 1; a['by'][t] += amt; a['dates'].append(d)
            if t in ('individuals', 'self'): continue
            nm = org_name(ln, True)
            if not nm: continue
            g = norm(nm)
            a['grp'][g] += amt; a['gname'].setdefault(g, nm)
    log('contributor buckets (counts):', dict(kinds)); log('dropped:', dict(dropped))

    out = []; alld = []
    for com, k in meta.items():
        a = agg[com]
        if a['n'] == 0: continue
        alld += a['dates']
        top = sorted(a['grp'].items(), key=lambda x: -x[1])[:5]
        out.append({'cand': k['cand'], 'office': k['office'], 'district': k['district'], 'committee': k['committee'],
                    'committee_id': com, 'party': k['party'], 'total': round(a['total'], 2), 'n_contrib': a['n'],
                    'by_type': {t: round(a['by'].get(t, 0.0), 2) for t in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
                    'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top], 'src': None})
    out.sort(key=lambda x: (x['office'], int(x['district'] or 0), -x['total']))
    doc = {'st': 'MI', 'source': 'Michigan Department of State, MiTN campaign finance all-transaction export', 'src': PAGE,
           'through': max(alld) if alld else None, 'cycle_from': CYCLE,
           'notes': 'Itemized direct contributions from the MiTN annual Contribution files (2025-2026); loans and transfers from the candidate\'s own committees excluded; amended statements replace originals. The export has no contributor-type field: a contributor with a first name counts as an individual, otherwise as an organization or party by name, else other.',
           'filers': out}
    os.makedirs(os.path.join(ROOT, 'data', 'state_money'), exist_ok=True)
    p = os.path.join(ROOT, 'data', 'state_money', 'MI.json')
    with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    log('wrote %s: %d filers, through %s, total $%.0f' % (p, len(out), doc['through'], sum(x['total'] for x in out)))
    log('filers by office:', dict(Counter(x['office'] for x in out)))
    log('money by type:', {t: round(sum(x['by_type'][t] for x in out)) for t in ('individuals', 'pacs_orgs', 'party', 'self', 'other')})


if __name__ == '__main__':
    main()
