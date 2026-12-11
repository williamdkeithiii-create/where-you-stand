#!/usr/bin/env python3
"""Alabama state campaign money, from the Secretary of State's FCPA Reporting System public data downloads.

Source page: https://fcpa.alabamavotes.gov/page.request.do?page=page.acfPublicDownloadData ("Download Data":
annual CSV files of Cash Contributions and In-Kind Contributions, no login). Office, district and party of each
recipient committee come from the same site's public Principal Campaign Committee search, read one office at a
time (https://fcpa.alabamavotes.gov/page.request.do?page=page.acfPublicPrincipalCampaignCommitteeSearch).

Writes data/state_money/AL.json. Individual (person) donor names are never written or printed.
Standard library only. Run: python3 -I scripts/money/al.py <repo root>
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from privacy_al import likely_person  # noqa: E402

BASE = 'https://fcpa.alabamavotes.gov/'
PAGE = BASE + 'page.request.do?page=page.acfPublicDownloadData'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAUSE = 2.0
# Office codes exactly as the committee search's Office list gives them.
OFFICES = {
    '23': 'Governor', '26': 'Lieutenant Governor', '3': 'Attorney General', '36': 'Secretary of State',
    '42': 'Treasurer', '38': 'Auditor', '10': 'Commissioner of Agriculture and Industries',
    '32': 'President of the Public Service Commission', '31': 'Public Service Commissioner',
    '41': 'State Senate', '40': 'State House',
}
ORDER = list(OFFICES.values())

ORG_RE = re.compile(
    r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|UNION|ASSOCIATION|ASSOC|ASSN|PARTY|CORP|"
    r"CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|PARTNERS|FOUNDATION|"
    r"ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|SERVICES|ORGANIZATION|CAUCUS|DEMOCRATIC|"
    r"REPUBLICAN|GOP|AFL-CIO|SEIU|IBEW|TEAMSTERS|CHAMBER|REALTORS|INDUSTRIES|FIRM)\b", re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN)\b", re.I)
SUFFIX = ('JR', 'SR', 'II', 'III', 'IV', 'V')

csv.field_size_limit(1 << 30)
_n = 0


def get(url, raw=False, tries=4):
    global _n
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        _n += 1
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=600)
            b = r.read()
            return b if raw else b.decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not fetch {url[:100]}: {last}')


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ').replace("'", '')).split())


def toks(n):
    return [x for x in norm(n).split() if x not in SUFFIX]


def pdate(s):
    s = (s or '').strip()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    return m.group(0) if m else None


def money(s):
    try:
        return float(re.sub(r'[,$ ]', '', s or '') or 0)
    except ValueError:
        return 0.0


def committees():
    """committeeId -> dict(cand, office, district, party, committee) for the offices above."""
    out = {}
    for code, label in OFFICES.items():
        page = 1
        while True:
            crit = [{'field_key': 'office', 'comparison_type': 'equalTo', 'comparison_value_1': code},
                    {'field_key': 'committeeType', 'comparison_type': 'equalTo', 'comparison_value_1': '1'}]
            j = json.loads(get(BASE + 'page.request.do?page=com.acf.common.page.committeesearchresults&' +
                               urllib.parse.urlencode({'pageNumber': page, 'pageSize': 50, 'sortDirection': 'ASC',
                                                       'sortBy': 'candidateLastName', 'criteria': json.dumps(crit)})))
            items = j['data']['list']
            for it in items:
                cid = str(it.get('committeeId') or '').strip()
                if not cid:
                    continue
                m = re.search(r'DISTRICT\s+(\d+)', it.get('jurisdiction') or '', re.I)
                name = ' '.join(x for x in (it.get('candidateFirstName'), it.get('candidateLastName')) if x)
                out[cid] = {'cand': ' '.join(name.split()).title(), 'office': label,
                            'district': str(int(m.group(1))) if m and label in ('State Senate', 'State House') else None,
                            'party': it.get('party') or None, 'committee': (it.get('committeeName') or '').strip(),
                            'status': it.get('committeeStatus'), 'id': it.get('id')}
            total = j['data'].get('totalRecords') or 0
            if page * 50 >= total or not items:
                break
            page += 1
        print(f'committees for {label}: {sum(1 for v in out.values() if v["office"] == label)}', flush=True)
    return out


def files():
    j = json.loads(get(BASE + 'page.request.do?page=com.acf.common.page.transactiondatadownloadsresults&' +
                       urllib.parse.urlencode({'pageSize': 100, 'pageNumber': 1, 'sortDirection': 'ASC',
                                               'sortBy': 'state'})))
    want = []
    for it in j['data']['list']:
        dtp, yr = it.get('DATATYPE', ''), int(it.get('YEAR') or 0)
        if dtp in ('Cash Contribution', 'In-Kind Contribution') and yr >= 2025:
            want.append((dtp, yr, it['DOWNLOAD'], it.get('LASTUPDATED')))
    print('data files:', want)
    return want


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    today = dt.date.today().isoformat()
    cm = committees()
    agg = {}
    cat = defaultdict(Counter)
    stats = Counter()
    through = None
    for dtp, yr, fid, upd in files():
        b = get(BASE + 'page.request.do?page=getTransactionData&id=%s' % fid, raw=True)
        z = zipfile.ZipFile(io.BytesIO(b))
        for info in z.infolist():
            if not info.filename.lower().endswith('.csv'):
                continue
            text = z.read(info).decode('utf-8-sig', 'replace')
            rd = csv.reader(io.StringIO(text))
            hdr = [re.sub(r'[^a-z0-9]', '', h.lower()) for h in next(rd)]
            print(dtp, yr, info.filename, 'columns:', hdr, flush=True)
            for r in rd:
                d = dict(zip(hdr, r))
                for c in ('contributiontype', 'contributortype', 'committeetype', 'amended'):
                    cat[c][(d.get(c) or '').strip()] += 1
                cid = (d.get('committeeid') or '').strip()
                c = cm.get(cid)
                if not c:
                    continue
                dd = pdate(d.get('contributiondate'))
                if not dd or dd < CYCLE_FROM or dd > today:
                    continue
                amt = money(d.get('contributionamount'))
                if amt <= 0:
                    stats['zero or negative'] += 1
                    continue
                ctt = (d.get('contributiontype') or '').upper()
                if re.search(r'LOAN|REFUND|TRANSFER|INTEREST', ctt):
                    stats['excluded contribution type'] += 1
                    continue
                last, first = (d.get('lastname') or '').strip(), (d.get('firstname') or '').strip()
                who = ' '.join((first + ' ' + last).split()) if first else ' '.join(last.split())
                ctype = (d.get('contributortype') or '').strip().upper()
                a = agg.get(cid)
                if a is None:
                    a = agg[cid] = dict(c, total=0.0, n=0, by=Counter(), groups=defaultdict(float), gname={})
                ct = toks(c['cand'])
                is_self = bool(first) and ct and toks(last)[-1:] == ct[-1:] and toks(first)[:1] == ct[:1]
                own = bool(norm(who)) and (norm(who) == norm(c['committee']) or norm(who) == norm(c['cand']))
                group = None
                if 'RETURNED' in ctype:
                    stats['returned contributions skipped'] += 1
                    continue
                if 'NON-ITEMIZED' in ctt or not norm(who):
                    kind = 'other'       # non-itemized (unnamed) contributions
                elif is_self or 'SELF' in ctype:
                    kind = 'self'
                elif first or 'INDIVIDUAL' in ctype:
                    kind = 'individuals'
                elif own:
                    stats['transfers from own committee skipped'] += 1
                    continue
                elif 'PARTY' in ctype or PARTY_RE.search(who):
                    kind = 'party'
                    group = who
                elif re.search(r'PAC|POLITICAL|COMMITTEE|BUSINESS|ORGANIZATION|CORPORAT|UNION|ASSOCIATION|LLC|FIRM',
                               ctype):
                    kind = 'pacs_orgs'
                    group = who
                else:
                    kind = 'other'
                    group = who if ORG_RE.search(who) else None
                    if group:
                        kind = 'pacs_orgs'
                if group and likely_person(group):
                    stats['names dropped from top_groups as possible persons'] += 1
                    group = None
                a['total'] += amt
                a['n'] += 1
                a['by'][kind] += amt
                if group:
                    g = norm(group)
                    a['groups'][g] += amt
                    a['gname'].setdefault(g, group)
                if through is None or dd > through:
                    through = dd
    for c, v in cat.items():
        print('values of', c, v.most_common(25))
    print('stats:', dict(stats))
    out_f = []
    for cid, a in agg.items():
        if a['n'] == 0:
            continue
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        out_f.append({
            'cand': a['cand'], 'office': a['office'], 'district': a['district'],
            'committee': a['committee'] or ('Committee of ' + a['cand']), 'committee_id': cid, 'party': a['party'],
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    out_f.sort(key=lambda x: (ORDER.index(x['office']), int(x['district'] or 0), -x['total']))
    out = {
        'st': 'AL', 'source': 'Alabama Secretary of State, FCPA Reporting System', 'src': PAGE,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Cash and in-kind contributions to principal campaign committees for state legislative and statewide '
                  'executive offices, from the FCPA "Download Data" annual files (as filed; non-itemized contributions counted under "other"; other receipts such as '
                  'loans and interest not included; refunds and transfers from the candidate\'s own committee excluded). '
                  'Office, district and party from the FCPA committee search.'),
        'filers': out_f,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'AL.json'), 'w', encoding='utf-8') as fo:
        json.dump(out, fo, indent=1, ensure_ascii=False)
    print(json.dumps({'filers': len(out_f), 'through': through, 'requests': _n,
                      'by_office': Counter(x['office'] for x in out_f),
                      'total_raised': round(sum(x['total'] for x in out_f), 2)}))


if __name__ == '__main__':
    main()
