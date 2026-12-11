#!/usr/bin/env python3
"""Delaware state campaign money, from the Department of Elections' Campaign Finance Reporting System (CFRS).

Delaware posts no bulk contribution file. The public "View Contributions / Loans" search
(https://cfrs.elections.delaware.gov/Public/ViewReceiptsMain, no login) has an "Export to CSV" link that exports
all matching receipts. This script runs that search the way the page does (one request at a time, a few seconds
apart): receipts dated 2025-01-01 to today. Only candidate committees whose filings name a state office
(Governor, Lieutenant Governor, Attorney General, Treasurer, Auditor, Insurance Commissioner, State Senate,
State House) are kept. The export has no candidate-name column: a legislative committee is matched to the
sitting member for its district when that member's last name is in the committee name (this site's roster);
otherwise the candidate name is read from the committee name.

Writes data/state_money/DE.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/de.py <repo root>
"""
import csv
import datetime as dt
import html
import http.cookiejar
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

BASE = 'https://cfrs.elections.delaware.gov'
PAGE = BASE + '/Public/ViewReceiptsMain'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 3.0
STATEWIDE = {'GOVERNOR': 'Governor', 'LIEUTENANT GOVERNOR': 'Lieutenant Governor', 'ATTORNEY GENERAL': 'Attorney General',
             'STATE TREASURER': 'Treasurer', 'AUDITOR OF ACCOUNTS': 'Auditor', 'INSURANCE COMMISSIONER': 'Insurance Commissioner'}
ORDER = ['Governor', 'Lieutenant Governor', 'Attorney General', 'Treasurer', 'Auditor', 'Insurance Commissioner',
         'State Senate', 'State House']
EXCLUDE_CONT = {'CANDIDATE LOAN', 'NON CANDIDATE LOAN', 'REFUND/REBATE', 'EXPENSE REIMBURSEMENT', 'FORGIVEN',
                'OTHER INCOME', 'CANDIDATE LOAN PAYMENT'}
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|DEM|REP)\b")

# ---- privacy gate (same rules as scripts/money/privacy_check.py) ----
STRONG = re.compile(
    r"\b(PAC|PACS|POLITICAL|COMMITTEE|COMMITTEES|CMTE|COMM|CAUCUS|PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|"
    r"GOP|UNION|UNIONS|LOCAL|ASSOCIATION|ASSN|ASSOC|FEDERATION|COUNCIL|FUND|FOUNDATION|CORP|CORPORATION|"
    r"INCORPORATED|COMPANY|COMPANIES|GROUP|BROTHERHOOD|SOCIETY|CLUB|LEAGUE|ALLIANCE|COALITION|INSTITUTE|BANK|"
    r"HOLDINGS|ENTERPRISES|SERVICES|PARTNERS|PARTNERSHIP|ORGANIZATION|CHAMBER|REALTORS|AFL|CIO|SEIU|IBEW|UAW|"
    r"AFSCME|TEAMSTERS|LABORERS|CARPENTERS|PLUMBERS|ELECTRICAL|WORKERS|EMPLOYEES|NURSES|TEACHERS|EDUCATION|"
    r"FRIENDS|CITIZENS|VICTORY|ACTION|NETWORK|PROJECT|INDUSTRY|INDUSTRIES|SYSTEMS|SOLUTIONS|TECHNOLOGIES|"
    r"HEALTH|HOSPITAL|MEDICAL|PHARMACEUTICAL|INSURANCE|ENERGY|POWER|ELECTRIC|GAS|OIL|COAL|UTILITY|UTILITIES|"
    r"BUILDERS|CONTRACTORS|CONSTRUCTION|DEVELOPMENT|PROPERTIES|REALTY|MANAGEMENT|CONSULTING|INVESTMENTS|"
    r"CAPITAL|FINANCIAL|SECURITIES|COMMUNICATIONS|TELECOM|WIRELESS|MEDIA|RESTAURANT|RESTAURANTS|HOTEL|"
    r"CASINO|GAMING|TRIBE|TRIBAL|NATION|CENTER|UNIVERSITY|COLLEGE|SCHOOL|CHURCH|MINISTRIES|AUTHORITY|"
    r"FOR|ELECT|PEOPLE|AMERICA|AMERICAN|AMERICANS|NATIONAL|STATE|COUNTY|CITY|TOWN|SENATE|HOUSE|ASSEMBLY)\b")
WEAK = re.compile(r"\b(LLC|L L C|LLP|PLLC|PC|P C|PA|P A|LTD|INC|CO|LP|ESQ|MD|DDS|CPA|DMD|DO|JD|PHD)\b")
PERSONAL = re.compile(r"\b(TRUST|TRUSTEE|TRUSTEES|REVOCABLE|IRREVOCABLE|LIVING TRUST|ESTATE OF|ESTATE|FAMILY)\b")
TRUST_OK = re.compile(r"\b(BANK|COMPANY|FUND|PAC|UNION|LOCAL|CORP|CORPORATION|INC|NATIONAL|ASSOCIATION|COUNCIL|PENSION)\b")
NOT_ORG = re.compile(r"\b(UNITEMIZED|ANONYMOUS|AGGREGATE|AGGREGATED|NON ITEMIZED|NONITEMIZED|VARIOUS|MISC)\b")


def pnorm(s):
    s = (s or '').upper().replace('&', ' & ')
    s = re.sub(r"(?<=\b[A-Z])\.(?=[A-Z]\b)", '', s)
    return ' '.join(re.sub(r"[^A-Z0-9& ]", ' ', s).split())


def looks_like_person(name):
    n = pnorm(name)
    if not n or NOT_ORG.search(n):
        return True
    if PERSONAL.search(n) and not TRUST_OK.search(n.replace('TRUST', '')):
        return True
    if PERSONAL.search(n) and re.search(r"\b(REVOCABLE|IRREVOCABLE|LIVING|ESTATE)\b", n):
        return True
    if STRONG.search(n):
        return False
    if '&' in n or re.search(r"\d", n):
        return False if WEAK.search(n) or len(n.split()) >= 3 else True
    if WEAK.search(n):
        return 2 <= len(WEAK.sub(' ', n).split()) <= 3
    return True
# --------------------------------------------------------------------

csv.field_size_limit(1 << 30)
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_nreq = 0


def req(url, data=None, tries=4):
    global _nreq
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _nreq += 1
        try:
            r = _op.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA}), timeout=900)
            return r.geturl(), r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url.split("?")[0]}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url.split("?")[0]}: {last}')


def export_receipts(today_us):
    req(PAGE)
    _, b = req(BASE + '/Public/ViewReceipts')
    h0 = b.decode('utf-8', 'replace')
    fs = h0[h0.find('<form'):h0.find('</form>')]
    want = {'dtStartDate': '01/01/2025', 'dtEndDate': today_us, 'ddlOffice': 'SO', 'hdnddlOffice': 'SO',
            'btnSearch': 'Search'}
    data, seen = [], set()
    for m in re.finditer(r'<(input|select|textarea)\b([^>]*)>', fs, re.I):
        n = re.search(r"name\s*=\s*['\"]([^'\"]+)", m.group(2))
        t = re.search(r"type\s*=\s*['\"]([^'\"]+)", m.group(2))
        t = (t.group(1) if t else m.group(1)).lower()
        if not n or n.group(1) in seen or t in ('checkbox', 'button', 'image', 'radio') or (t == 'submit' and n.group(1) != 'btnSearch'):
            continue
        seen.add(n.group(1))
        data.append((n.group(1), want.get(n.group(1), '')))
    for k, v in want.items():
        if k not in seen:
            data.append((k, v))
    url, b = req(BASE + '/Public/ViewReceipts?theme=vista', data)
    h = b.decode('utf-8', 'replace')
    m = re.search(r'href="(/Public/ExportCSVNew\?[^"]+)"', h)
    if not m:
        raise SystemExit('search returned no export link: ' + h[:100])
    _, f = req(BASE + html.unescape(m.group(1)))
    t = f.decode('utf-8-sig', 'replace')
    rd = csv.reader(io.StringIO(t))
    hdr = [x.strip() for x in next(rd)]
    for need in ('Contribution Date', 'Contributor Type', 'Contribution Type', 'Contribution Amount', 'Receiving Committee', 'Office'):
        if need not in hdr:
            raise SystemExit('export header changed: ' + ','.join(hdr))
    rows = [dict(zip(hdr, r)) for r in rd]
    print('receipts exported:', len(rows), flush=True)
    return rows


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def pdate(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', (s or '').strip())
    return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def money(s):
    s = (s or '').replace(',', '').replace('$', '').strip()
    neg = s.startswith('(') and s.endswith(')')
    try:
        v = float(s.strip('()') or 0)
    except ValueError:
        return None
    return -v if neg else v


def parse_office(o):
    o = ' '.join((o or '').upper().split())
    m = re.match(r'DISTRICT (\d+) \(STATE (REPRESENTATIVE|SENATOR)\)', o)
    if m:
        return ('State House' if m.group(2) == 'REPRESENTATIVE' else 'State Senate'), str(int(m.group(1)))
    m = re.match(r'\((.+)\)$', o)
    if m and m.group(1) in STATEWIDE:
        return STATEWIDE[m.group(1)], None
    return None, None


def name_from_committee(c):
    n = ' '.join((c or '').split())
    n = re.sub(r'^(the\s+)?(friends|people|citizens|committee|cmte)\s+(of|for|to elect|to re-?elect)\s+', '', n, flags=re.I)
    n = re.sub(r'^(elect|re-?elect)\s+', '', n, flags=re.I)
    n = re.sub(r'\s+(for|4)\s+.*$', '', n, flags=re.I)
    n = re.sub(r'\s+(committee|campaign|cmte|inc\.?|20\d\d)$', '', n, flags=re.I)
    return n.strip(' ,-') or None


def load_roster(root):
    out = defaultdict(list)
    try:
        s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
        m = re.search(r"const LEGN=JSON\.parse\('(.*?)'\);", s)
        raw = re.sub(r"\\(.)", lambda x: x.group(1) if x.group(1) in "\\'\"" else '\\' + x.group(1), m.group(1))
        d = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        print('site roster not readable:', type(e).__name__, e)
        return out
    for k, v in d.items():
        if k[1:3] != '10' or not v or v == 'Vacant':
            continue
        off = 'State Senate' if k[0] == 'U' else 'State House'
        for nm in v.split(';'):
            out[(off, str(int(k[3:])))].append(nm.strip())
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today()
    rows = export_receipts(today.strftime('%m/%d/%Y'))
    roster = load_roster(root)
    # Office of each committee: the most common state office named on its receipts.
    offs = defaultdict(Counter)
    for r in rows:
        o = parse_office(r.get('Office'))
        if o[0]:
            offs[norm(r.get('Receiving Committee'))][o] += 1
    agg, stats, ctypes, conts = {}, Counter(), Counter(), Counter()
    through = None
    for r in rows:
        ck = norm(r.get('Receiving Committee'))
        if ck not in offs:
            stats['rows for committees with no state office'] += 1
            continue
        office, dist = offs[ck].most_common(1)[0][0]
        d = pdate(r.get('Contribution Date'))
        amt = money(r.get('Contribution Amount'))
        if not d or d < CYCLE_FROM or d > today.isoformat() or amt is None:
            stats['rows outside cycle or unreadable'] += 1
            continue
        ctype = ' '.join((r.get('Contributor Type') or '').upper().split())
        cont = ' '.join((r.get('Contribution Type') or '').upper().split())
        ctypes[ctype] += 1
        conts[cont] += 1
        a = agg.get(ck)
        if a is None:
            a = agg[ck] = {'committee': ' '.join((r.get('Receiving Committee') or '').split()), 'office': office,
                           'district': dist, 'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float),
                           'gname': {}, 'ids': Counter()}
        if r.get('CF_ID'):
            a['ids'][r['CF_ID'].strip()] += 1
        if cont in EXCLUDE_CONT or 'EXPENDITURE' in ctype:
            stats['loans, refunds, reimbursements, other income excluded'] += 1
            continue
        if amt <= 0:
            continue
        who = ' '.join((r.get('Contributor Name') or '').split())
        group = None
        if ctype.startswith('INDIVIDUAL') or ctype.startswith('TOTAL OF CONTRIBUTIONS'):
            bt = 'individuals'
        elif ctype.startswith('SELF'):
            bt = 'self'
        else:
            if norm(who) == ck:
                stats['transfers from own committee skipped'] += 1
                continue
            if 'NATIONAL SUB' in ctype or (ctype == 'POLITICAL COMMITTEE' and PARTY_RE.search(pnorm(who))):
                bt = 'party'
            elif ctype:
                bt = 'pacs_orgs'
            else:
                bt = 'other'
            group = who or None
        if group is not None and looks_like_person(group):
            stats['org rows kept out of top groups by privacy rule'] += 1
            group = None
        a['total'] += amt
        a['n'] += 1
        a['by'][bt] += amt
        if group:
            g = norm(group)
            a['groups'][g] += amt
            a['gname'].setdefault(g, group)
        if through is None or d > through:
            through = d
    print('contributor types:', ctypes.most_common())
    print('contribution types:', conts.most_common())
    print('stats:', dict(stats))
    filers, rmatch = [], 0
    for ck, a in agg.items():
        if a['n'] == 0:
            continue
        cand = None
        if a['office'] in ('State Senate', 'State House'):
            for nm in roster.get((a['office'], a['district']), []):
                last = norm(nm).split()[-1] if norm(nm) else ''
                if last and last in ck.split():
                    cand = nm
                    rmatch += 1
        cand = cand or name_from_committee(a['committee'])
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': cand, 'office': a['office'], 'district': a['district'], 'committee': a['committee'],
            'committee_id': a['ids'].most_common(1)[0][0] if a['ids'] else None, 'party': None,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    print('legislative committees matched to a sitting member:', rmatch)
    filers.sort(key=lambda f: (ORDER.index(f['office']), int(f['district'] or 0), -f['total']))
    out = {
        'st': 'DE', 'source': 'Delaware Department of Elections, Campaign Finance Reporting System', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Receipts dated on or after 2025-01-01 to committees whose filings name a state office, from the CFRS '
                  '"View Contributions" CSV export (as filed; contributions of $100 or less may be reported as one total). '
                  'Excludes loans, refunds, reimbursements and other income. The export has no candidate column: sitting '
                  'legislators are matched by district and last name in the committee name, other names are read from '
                  'the committee name. Committees whose receipts never name an office (for example, annual reports only) '
                  'are not included. Party is not in the export.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'DE.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(filers), 'through': through, 'requests': _nreq,
                      'by_office': Counter(f['office'] for f in filers),
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
