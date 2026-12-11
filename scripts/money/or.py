#!/usr/bin/env python3
"""Oregon state campaign money, from ORESTAR (Oregon Secretary of State, Elections Division).

ORESTAR has no bulk file. Its public "Campaign Finance Transactions" search
(https://secure.sos.state.or.us/orestar/gotoPublicTransactionSearch.do) returns up to 5,000 records per search and
offers "Export To Excel Format" (no login). This script runs that search the way the page does (one request at a
time, a few seconds apart, with the page's own CSRF token): contributions (transaction type C) dated on or after
2025-01-01, split into date windows small enough to export in full. A second pass repeats the search with the
"Contributor/Payee Type" filter for each non-individual type, which tells which receipts came from businesses,
unions, committees and parties. Candidate committees, offices, districts and parties come from ORESTAR's public
"Committees/Filers by Election" search (https://secure.sos.state.or.us/orestar/GotoSearchByElection.do).

Writes data/state_money/OR.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/or.py <repo root>
"""
import datetime as dt
import http.cookiejar
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_check import looks_personal  # noqa: E402

B = 'https://secure.sos.state.or.us'
TX_PAGE = B + '/orestar/gotoPublicTransactionSearch.do'
EL_PAGE = B + '/orestar/GotoSearchByElection.do'
CYCLE_FROM = dt.date(2025, 1, 1)
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 5.0
CAP = 5000
MAX_REQ = 450

# ORESTAR office codes (Committees/Filers by Election, "Office Group") for state legislative and statewide offices.
OFFICES = {'GOV': 'Governor', 'SOS': 'Secretary of State', 'AG': 'Attorney General', 'TR': 'Treasurer',
           'BOLI': 'Commissioner of Labor and Industries', 'SS': 'State Senate', 'SR': 'State House'}
YEARS = ['2024', '2026', '2028']
# Contributor/Payee Type codes on the transaction search form (I = Individual is the remainder).
TYPES = {'B': 'pacs_orgs', 'L': 'pacs_orgs', 'O': 'pacs_orgs', 'U': 'pacs_orgs', 'C': 'pacs_orgs',
         'P': 'party', 'F': 'self'}
PARTY = {'Democrat': 'Democratic', 'Republican': 'Republican', 'Independent': 'Independent',
         'Libertarian': 'Libertarian', 'Working Families': 'Working Families', 'Progressive': 'Progressive',
         'Pacific Green': 'Pacific Green', 'Constitution': 'Constitution', 'Nonaffiliated': 'Nonaffiliated'}
EXCLUDE_SUB = re.compile(r'pledge|loan|refund|forgiv', re.I)

_cj = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cj))
_tok = {}
_nreq = 0
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def req(path, data=None, ref=TX_PAGE, tries=4):
    global _nreq
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    last = None
    for i in range(tries):
        if _nreq >= MAX_REQ:
            raise SystemExit(f'request budget of {MAX_REQ} reached')
        time.sleep(PAUSE)
        _nreq += 1
        try:
            h = {'User-Agent': UA, 'Referer': ref}
            h.update(_tok)
            r = _op.open(urllib.request.Request(B + path, data=body, headers=h), timeout=300)
            return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            code = getattr(e, 'code', None)
            print(f'  retry {i+1} {path.split("?")[0]}: {type(e).__name__}: {e}', flush=True)
            if code == 403:
                raise SystemExit(f'HTTP 403 from {path.split("?")[0]} after {_nreq} requests: '
                                 'the host refused this runner; stopping (no workaround)')
            time.sleep(15 * (i + 1))
    raise SystemExit(f'could not fetch {path}: {last}')


def fetch_token(ref):
    """The CSRF token the page's own script fetches (OWASP CSRFGuard)."""
    global _tok, _nreq
    time.sleep(PAUSE)
    _nreq += 1
    rq = urllib.request.Request(B + '/orestar/JavaScriptServlet', data=b'', headers={
        'User-Agent': UA, 'FETCH-CSRF-TOKEN': '1', 'X-Requested-With': 'XMLHttpRequest', 'Referer': ref})
    tn, tv = _op.open(rq, timeout=60).read().decode().strip().split(':', 1)
    _tok = {tn: tv}


def xlsx_rows(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    ss = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(NS + 'si'):
            ss.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    sheet = sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet'))[0]
    hdr = None
    for row in ET.fromstring(z.read(sheet)).iter(NS + 'row'):
        out = {}
        for c in row.iter(NS + 'c'):
            col = re.match(r'[A-Z]+', c.get('r') or 'A').group(0)
            v, t = c.find(NS + 'v'), c.get('t')
            if t == 's':
                val = ss[int(v.text)]
            elif t == 'inlineStr':
                val = ''.join(x.text or '' for x in c.iter(NS + 't'))
            else:
                val = v.text if v is not None else ''
            out[col] = val or ''
        if hdr is None:
            hdr = out
            continue
        yield {hdr[k]: v for k, v in out.items() if k in hdr}


def fmt(d):
    return d.strftime('%m/%d/%Y')


_action = None


def search(start, end, ctype='', amt=None):
    """Run the transaction search; return the record count (search state stays in the session for export)."""
    global _action
    if _action is None:
        h = req('/orestar/gotoPublicTransactionSearch.do').decode('utf-8', 'replace')
        _action = re.search(r'action="([^";]*gotoPublicTransactionSearchResults[^";]*)', h).group(1)
        fetch_token(TX_PAGE)
    form = {'cneSearchButtonName': 'search', 'cneSearchPageIdx': '0', 'cneSearchFilerCommitteeTxtSearchType': 'C',
            'cneSearchTranStartDate': fmt(start), 'cneSearchTranEndDate': fmt(end), 'cneSearchTranType': 'C',
            'cneSearchContributorTxtSearchType': 'C', 'cneSearchContributorType': ctype}
    if amt:
        form['cneSearchTranAmountFrom'], form['cneSearchTranAmountTo'] = amt
    form.update(_tok)
    h = req(_action, form).decode('utf-8', 'replace')
    t = ' '.join(re.sub(r'<[^>]+>', ' ', h).replace('&nbsp;', ' ').split())
    m = re.search(r'([\d,]+) records? found', t, re.I)
    if m:
        n = int(m.group(1).replace(',', ''))
        print(f'  search {start}..{end} type={ctype or "all"} amt={amt}: {n} ({_nreq} requests)', flush=True)
        return n
    if re.search(r'\bno (?:records|transactions|results)\b', t, re.I):
        return 0
    if 'csrfInvalid' in h or 'orestarStart' in h:
        print('  token refused; fetching a new one', flush=True)
        fetch_token(TX_PAGE)
        return search(start, end, ctype, amt)
    print('  no record count; page text near "found":', [x[:160] for x in re.findall(r'.{0,80}(?:found|no ).{0,80}', t, re.I)][:4])
    raise SystemExit('search returned no record count')


def export():
    tn, tv = next(iter(_tok.items()))
    b = req('/orestar/XcelCNESearch?' + urllib.parse.urlencode({tn: tv}),
            ref=B + '/orestar/gotoPublicTransactionSearchResults.do')
    if not b.startswith(b'PK'):
        raise SystemExit('export did not return an xlsx file')
    return list(xlsx_rows(b))


def pull(start, end, ctype='', label='all', monthly=True):
    """All contribution rows in [start, end] (optionally one contributor type), split to stay under the cap."""
    out = []
    stack, a = [], start
    while monthly and a <= end:  # month windows, newest first on the stack
        z = min((a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1), end)
        stack.append((a, z, None))
        a = z + dt.timedelta(days=1)
    stack.reverse()
    if not stack:
        stack = [(start, end, None)]
    while stack:
        a, z, amt = stack.pop()
        n = search(a, z, ctype, amt)
        if n == 0:
            continue
        if n <= CAP:
            rows = export()
            if len(rows) != n:
                print(f'  note: {label} {a}..{z} {amt}: search said {n}, export had {len(rows)}', flush=True)
            out.extend(rows)
            continue
        if a < z:
            mid = a + (z - a) // 2
            stack += [(mid + dt.timedelta(days=1), z, None), (a, mid, None)]
        else:  # one day over the cap: split by amount
            if amt is None:
                stack += [(a, a, ('0', '99.99')), (a, a, ('100', '249.99')), (a, a, ('250', '999.99')),
                          (a, a, ('1000', '99999999'))]
            else:
                print(f'  WARNING: {label} {a} amount band {amt} still over cap ({n}); taking first {CAP}', flush=True)
                out.extend(export())
    print(f'{label}: {len(out)} rows ({_nreq} requests so far)', flush=True)
    return out


def committees():
    """Candidate committees for the offices above: id -> dict(cand, committee, office, district, party)."""
    out = {}
    h = req('/orestar/GotoSearchByElection.do', ref=EL_PAGE).decode('utf-8', 'replace')
    act = re.search(r'action="([^";]*CommitteeSearchSecondPage[^";]*)', h).group(1)
    fetch_token(EL_PAGE)
    for code, office in OFFICES.items():
        for yr in YEARS:
            f = {'yearActive': yr, 'election': '', 'filerType': 'CANDALL', 'committeeOffice': code,
                 'locationLevel': '', 'partyAffiliation': '', 'controlledCommCanLastName': '', 'search': 'Submit',
                 'discontinuedSOO': 'false', 'approvedSOO': 'false', 'pendingApprovalSOO': 'false',
                 'insufficientSOO': 'false', 'resolvedSOO': 'false', 'rejectedSOO': 'false',
                 'buttonName': 'electionSearch'}
            f.update(_tok)
            h = req(act, f, ref=EL_PAGE).decode('utf-8', 'replace')
            m = re.search(r'(\d+) found for the above search', h)
            n = 0
            for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', h, re.S | re.I):
                tds = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S | re.I)
                if len(tds) < 3:
                    continue
                cid = ' '.join(re.sub('<[^>]+>', ' ', tds[1]).split())
                if not cid.isdigit():
                    continue
                parts = [' '.join(x.split()) for x in re.split(r'<[^>]+>', tds[0]) if x.strip()]
                parts = [p.replace('&amp;', '&').replace('&#39;', "'").replace('&nbsp;', ' ').strip() for p in parts]
                parts = [p for p in parts if p]
                cand = parts[0] if parts else ''
                if ',' in cand:
                    last, first = cand.split(',', 1)
                    cand = f'{first.strip()} {last.strip()}'
                cname = ' '.join(parts[1:]) if len(parts) > 1 else ''
                desc = ' '.join(re.sub('<[^>]+>', ' ', tds[2]).replace('&nbsp;', ' ').split())
                dm = re.search(r'(\d+)(?:st|nd|rd|th) District', desc)
                party = next((v for k, v in PARTY.items() if k in desc), None)
                n += 1
                rec = {'cand': cand, 'committee': cname, 'office': office,
                       'district': str(int(dm.group(1))) if dm and office in ('State Senate', 'State House') else None,
                       'party': party, 'year': yr}
                if cid not in out or yr >= out[cid]['year']:
                    out[cid] = rec
            print(f'committees {code} {yr}: found {m.group(1) if m else "?"}, parsed {n}', flush=True)
    return out


def cid(s):
    s = (s or '').strip()
    return s[:-2] if re.fullmatch(r'\d+\.0', s) else s


def norm(s):
    return ' '.join(re.sub(r'[^A-Z0-9 ]', ' ', (s or '').upper().replace('&', ' AND ')).split())


def money(s):
    try:
        return float(str(s).replace(',', '').replace('$', '') or 0)
    except ValueError:
        return 0.0


def pdate(s):
    s = (s or '').strip()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    try:  # Excel serial date
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(s)))
    except ValueError:
        return None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today()
    h = req('/orestar/gotoPublicTransactionSearch.do').decode('utf-8', 'replace')
    sel = re.search(r'name="cneSearchContributorType".*?</select>', h, re.S)
    if sel:
        print('contributor types on the form:', [(v, ' '.join(re.sub('<[^>]+>', '', t).split())) for v, t in
              re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', sel.group(0), re.S)])
    cmtes = committees()
    print('candidate committees found:', len(cmtes), Counter(c['office'] for c in cmtes.values()))
    by_cand = defaultdict(set)
    for k, c in cmtes.items():
        by_cand[norm(c['cand'])].add(k)

    rows = pull(CYCLE_FROM, today, '', 'all contributions')
    typed = {}
    for code, kind in TYPES.items():
        for r in pull(CYCLE_FROM, today, code, f'type {code}', monthly=False):
            typed[cid(r.get('Tran Id'))] = kind

    subs = Counter()
    agg = {}
    through = None
    seen = set()
    stats = Counter()
    for r in rows:
        fid = cid(r.get('Filer Id'))
        if fid not in cmtes:
            continue
        tid = cid(r.get('Tran Id'))
        if tid in seen:
            stats['duplicate rows'] += 1
            continue
        seen.add(tid)
        d = pdate(r.get('Tran Date'))
        if not d or d < CYCLE_FROM or d > today:
            continue
        sub = r.get('Sub Type') or ''
        subs[sub] += 1
        if EXCLUDE_SUB.search(sub):
            stats['excluded (pledge/loan/refund)'] += 1
            continue
        amt = money(r.get('Amount'))
        if amt <= 0:
            continue
        c = cmtes[fid]
        payer_cid = cid(r.get('Contributor/Payee Committee ID'))
        if payer_cid and payer_cid in by_cand.get(norm(c['cand']), set()):
            stats['transfers from own committees skipped'] += 1
            continue
        kind = typed.get(tid, 'individuals')
        a = agg.setdefault(fid, {'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}})
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        if kind in ('pacs_orgs', 'party'):
            who = ' '.join((r.get('Contributor/Payee') or '').split())
            if who and not looks_personal(who):
                g = norm(who)
                a['groups'][g] += amt
                a['gname'].setdefault(g, who)
            else:
                stats['org-type names held back as possibly personal'] += 1
        if through is None or d > through:
            through = d
    print('sub types (candidate committees):', subs.most_common(20))
    print('stats:', dict(stats))
    print('typed rows:', Counter(typed.values()))

    order = list(OFFICES.values())
    filers = []
    for fid, a in agg.items():
        c = cmtes[fid]
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': c['cand'] or None, 'office': c['office'], 'district': c['district'],
            'committee': c['committee'], 'committee_id': fid, 'party': c['party'],
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': f'{B}/orestar/committeeSearchSOOHistory.do?committeeId={fid}&searchResult=Y',
        })
    filers.sort(key=lambda f: (order.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'OR', 'source': 'Oregon Secretary of State, Elections Division (ORESTAR)', 'src': TX_PAGE,
        'through': through.isoformat() if through else None, 'cycle_from': CYCLE_FROM.isoformat(),
        'notes': ('Contributions (cash and in-kind) reported in ORESTAR to candidate committees for state legislative '
                  'and statewide offices, from the public transaction search export. Oregon lets committees report '
                  'cash contributions of $100 or less from one source in a calendar year as one aggregated line, '
                  'counted here under individuals. Contributor type from ORESTAR\'s contributor type filter; anything '
                  'not filed as a business, union, committee, party or the candidate is counted as individuals. '
                  'Excludes pledges, loans and transfers from the candidate\'s own committees.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'OR.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': out['through'], 'requests': _nreq,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
