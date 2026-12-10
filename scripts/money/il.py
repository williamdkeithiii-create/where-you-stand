#!/usr/bin/env python3
"""Illinois state campaign money, from the State Board of Elections bulk data files.

Source: the data files listed in the Board's data dictionary,
https://elections.il.gov/campaigndisclosuredatafiles/CampaignDisclosureDataDictionary.txt
("Data Dictionary for files found at https://elections.il.gov/campaigndisclosuredatafiles").

Writes data/state_money/IL.json: per candidate committee for state legislative and
statewide executive offices, the cycle total and the top organization / PAC donors.
Individual (person) donor names are never written or printed.

Standard library only. Run: python3 -I scripts/money/il.py <repo root>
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
import urllib.request
from collections import Counter, defaultdict

BASE = 'https://elections.il.gov/campaigndisclosuredatafiles'
DICT_URL = BASE + '/CampaignDisclosureDataDictionary.txt'
CYCLE_FROM = '2025-01-01'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'

csv.field_size_limit(1 << 30)

# Column order from the Board's data dictionary, used only if a file has no header row.
COLS = {
    'Candidates': ['ID', 'LastName', 'FirstName', 'Address1', 'Address2', 'City', 'State', 'Zip',
                   'Office', 'DistrictType', 'District', 'ResidenceCounty', 'PartyAffiliation',
                   'RedactionRequested'],
    'CmteCandidateLinks': ['ID', 'CommitteeID', 'CandidateID'],
    'CanElections': ['ID', 'CandidateID', 'ElectionType', 'ElectionYear', 'IncChallOpen', 'WonLost',
                     'FairCampaign', 'LimitsOff', 'LimitsOffReason'],
    'Committees': ['ID', 'TypeOfCommittee', 'StateCommittee', 'StateID', 'LocalCommittee', 'LocalID',
                   'ReferName', 'Name', 'Address1', 'Address2', 'Address3', 'City', 'State', 'Zip',
                   'Status', 'StatusDate', 'CreationDate', 'CreationAmount', 'DispFundsReturn',
                   'DispFundsPolComm', 'DispFundsCharity', 'DispFunds95', 'DispFundsDescrip',
                   'CanSuppOpp', 'PolicySuppOpp', 'PartyAffiliation', 'Purpose'],
    'Receipts': ['ID', 'CommitteeID', 'FiledDocID', 'ETransID', 'LastOnlyName', 'FirstName',
                 'RcvDate', 'Amount', 'AggregateAmount', 'LoanAmount', 'Occupation', 'Employer',
                 'Address1', 'Address2', 'City', 'State', 'Zip', 'D2Part', 'Description',
                 'VendorLastOnlyName', 'VendorFirstName', 'VendorAddress1', 'VendorAddress2',
                 'VendorCity', 'VendorState', 'VendorZip', 'Archived', 'Country', 'RedactionRequested'],
}

ORG_RE = re.compile(
    r"\b(PAC|P\.A\.C\.|COMMITTEE|CMTE|INC|INCORPORATED|LLC|L\.L\.C\.|LLP|LTD|LP|L\.P\.|PLLC|PC|P\.C\.|"
    r"UNION|ASSOCIATION|ASSN|ASSOC|PARTY|CORP|CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|"
    r"LOCAL|BROTHERHOOD|SOCIETY|CLUB|GROUP|PARTNERS|PARTNERSHIP|TRUST|FOUNDATION|ALLIANCE|"
    r"COALITION|LEAGUE|INSTITUTE|BANK|HOLDINGS|ENTERPRISES|SERVICES|ORGANIZATION|CAUCUS|"
    r"VICTORY|FRIENDS|CITIZENS|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|AFL-CIO|SEIU|IBEW|"
    r"TEAMSTERS|LABORERS|CARPENTERS|ENGINEERS|BUILDERS|CONTRACTORS|REALTORS|INDUSTRIES|"
    r"MANAGEMENT|INTERNATIONAL|NATIONAL|AMERICA|AMERICAN|ILLINOIS|CHICAGO|DEVELOPMENT|"
    r"CONSULTING|SOLUTIONS|GOVERNMENT|POLITICAL|ACTION|TOWNSHIP|COUNTY|WARD|ORG)\b",
    re.I)
PARTY_RE = re.compile(r"\b(PARTY|DEMOCRATIC|DEMOCRATS|REPUBLICAN|REPUBLICANS|GOP|LIBERTARIAN|"
                      r"HOUSE DEMOCRATIC|SENATE DEMOCRATIC|HOUSE REPUBLICAN|SENATE REPUBLICAN)\b", re.I)

EXEC_EXCLUDE = re.compile(r"county|township|city|village|municipal|ward|school|precinct|town\b|"
                          r"district|board|college|park|library|sanitary|forest|water|judge|"
                          r"justice|court|clerk|assessor|sheriff|alderm|mayor|trustee|commission|"
                          r"collector|recorder|coroner|congress|u\.?s\.?|united states|federal|"
                          r"president|central committee|committeeman|committeeperson|regional",
                          re.I)


def classify_office(office, dtype):
    o = (office or '').strip().lower()
    d = (dtype or '').strip().lower()
    if not o:
        return None
    if re.search(r"congress|united states|u\.\s?s\.|\bus\b|federal", o):
        return None
    if 'senat' in o and ('state' in o or 'senate' in d or d in ('state senate', 'legislative')):
        if not re.search(r"county|city|student", o):
            return 'State Senate'
    if (('representative' in o or 'rep.' in o or re.search(r"\brep\b", o)) and
            ('state' in o or 'general assembly' in o or 'representative' in d)):
        if not re.search(r"county|city|student|committee", o):
            return 'State House'
    if 'general assembly' in o and 'senat' not in o:
        return 'State House'
    if EXEC_EXCLUDE.search(o):
        return None
    if 'lieutenant governor' in o or 'lt. governor' in o or 'lt governor' in o:
        return 'Lieutenant Governor'
    if 'governor' in o:
        return 'Governor'
    if 'attorney general' in o:
        return 'Attorney General'
    if 'secretary of state' in o:
        return 'Secretary of State'
    if 'comptroller' in o:
        return 'Comptroller'
    if 'treasurer' in o and ('state' in o or o == 'treasurer' and ('state' in d or d == '')):
        return 'Treasurer'
    return None


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def fetch(url, dest, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, 'wb') as f:
                n = 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    n += len(b)
            print(f'downloaded {url.rsplit("/", 1)[-1]}: {n/1e6:.1f} MB', flush=True)
            return dest
        except Exception as e:  # noqa: BLE001
            last = e
            print(f'  retry {i+1} for {url}: {type(e).__name__}: {e}', flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit(f'could not download {url}: {last}')


def listing():
    """Read the official directory listing, if the server shows one; returns {lowername: url}."""
    try:
        req = urllib.request.Request(BASE + '/', headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            html = r.read().decode('utf-8', 'replace')
    except Exception as e:  # noqa: BLE001
        print(f'directory listing not available ({type(e).__name__}); using dictionary file names')
        return {}
    out = {}
    for href in re.findall(r'href="([^"]+)"', html, re.I):
        name = href.rstrip('/').rsplit('/', 1)[-1]
        if '.' in name:
            out[name.lower()] = urllib.request.urljoin(BASE + '/', href)
    print('directory listing:', sorted(out))
    return out


def open_text(path):
    with open(path, 'rb') as f:
        head = f.read(4)
    if head[:2] in (b'\xff\xfe', b'\xfe\xff'):
        enc = 'utf-16'
    elif head[:3] == b'\xef\xbb\xbf':
        enc = 'utf-8-sig'
    else:
        enc = 'cp1252'
    return open(path, 'r', encoding=enc, errors='replace', newline='')


def rows(path, kind):
    """Yield dict rows from a tab-delimited Board file; header row if present, else dictionary order."""
    bad = 0
    with open_text(path) as f:
        rdr = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        first = next(rdr, None)
        if first is None:
            return
        if first and first[0].strip().lstrip('﻿').upper() == 'ID':
            cols = [c.strip().lstrip('﻿') for c in first]
            pending = []
        else:
            cols = COLS[kind]
            pending = [first]
        n = len(cols)
        for r in pending:
            if len(r) >= n - 2:
                yield dict(zip(cols, r))
        for r in rdr:
            if len(r) < n - 2:
                bad += 1
                continue
            yield dict(zip(cols, r))
    if bad:
        print(f'  {kind}: skipped {bad} malformed rows')


def pdate(s):
    s = (s or '').strip()
    if not s:
        return None
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return '%s-%s-%s' % m.groups()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(1)), int(m.group(2)))
    return None


def money(s):
    try:
        return float((s or '0').replace(',', '').replace('$', '').strip() or 0)
    except ValueError:
        return 0.0


def truthy(s):
    return (s or '').strip().lower() in ('true', '1', 'y', 'yes', 't')


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    tmp = tempfile.mkdtemp(prefix='il_money_')
    lst = listing()

    def get(name):
        url = lst.get(name.lower()) or f'{BASE}/{name}'
        return fetch(url, os.path.join(tmp, name))

    cands_p = get('Candidates.txt')
    links_p = get('CmteCandidateLinks.txt')
    cmtes_p = get('Committees.txt')
    elect_p = get('CanElections.txt')

    # Latest election year on file for each candidate record.
    last_year = defaultdict(int)
    for r in rows(elect_p, 'CanElections'):
        try:
            y = int((r.get('ElectionYear') or '0').strip() or 0)
        except ValueError:
            continue
        k = (r.get('CandidateID') or '').strip()
        last_year[k] = max(last_year[k], y)

    # Candidates for state legislative / statewide executive offices.
    cands = {}
    office_seen = Counter()
    all_cands = {}
    for r in rows(cands_p, 'Candidates'):
        off = classify_office(r.get('Office'), r.get('DistrictType'))
        all_cands[r['ID'].strip()] = ((r.get('Office') or '').strip(), (r.get('FirstName') or '').strip(),
                                      (r.get('LastName') or '').strip(), (r.get('District') or '').strip())
        if off:
            office_seen[(r.get('Office', '').strip(), off)] += 1
            cands[r['ID'].strip()] = {
                'first': (r.get('FirstName') or '').strip(), 'last': (r.get('LastName') or '').strip(),
                'office': off, 'district': r.get('District'), 'party': (r.get('PartyAffiliation') or '').strip()}
    print('candidate office labels kept:', office_seen.most_common(40))
    print('candidates kept:', len(cands))

    committees = {}
    types = Counter()
    for r in rows(cmtes_p, 'Committees'):
        cid = r['ID'].strip()
        committees[cid] = {'name': (r.get('Name') or '').strip(), 'type': (r.get('TypeOfCommittee') or '').strip(),
                           'party': (r.get('PartyAffiliation') or '').strip(), 'status': (r.get('Status') or '').strip()}
        types[committees[cid]['type']] += 1
    print('committee types:', types.most_common(15))

    links = defaultdict(set)      # committee -> candidate ids
    cand_cmtes = defaultdict(set)  # candidate -> committee ids
    for r in rows(links_p, 'CmteCandidateLinks'):
        c, k = r.get('CommitteeID', '').strip(), r.get('CandidateID', '').strip()
        links[c].add(k)
        cand_cmtes[k].add(c)

    # Person key: same first+last name across candidate records = same person (for own-committee transfers).
    def pkey(c):
        f = norm(c['first']).split()
        return (f[0] if f else '', norm(c['last']))

    person_cmte_names = defaultdict(set)
    for k, c in cands.items():
        for cm in cand_cmtes.get(k, ()):
            if cm in committees:
                person_cmte_names[pkey(c)].add(norm(committees[cm]['name']))

    target = {}
    dropped = Counter()
    for cm, ks in links.items():
        info = committees.get(cm)
        if not info or not ('candidate' in info['type'].lower() or info['type'] == ''):
            continue
        # The committee's current purpose = its candidate record with the latest election on file.
        ks = sorted(ks, key=lambda x: (last_year.get(x, 0), int(x) if x.isdigit() else 0))
        k = ks[-1] if ks else None
        if k in cands:
            target[cm] = k
        elif any(x in cands for x in ks):
            dropped[all_cands.get(k, ('?',))[0]] += 1
    print('target candidate committees:', len(target))
    print('committees whose latest candidacy is another office (left out):', dropped.most_common(15))
    for k, c in all_cands.items():   # diagnostics for a few sitting members (public officials only)
        if c[2] in ('Villivalam', 'Du Buclet', 'DuBuclet', 'Biss'):
            print('  diag', k, c, last_year.get(k), k in target.values(),
                  [(cm, committees.get(cm, {}).get('name'), committees.get(cm, {}).get('type'))
                   for cm in cand_cmtes.get(k, ())])

    rec_p = get('Receipts.txt')
    today = dt.date.today().isoformat()
    agg = {cm: {'total': 0.0, 'n': 0, 'by': Counter(), 'groups': defaultdict(float), 'gname': {}}
           for cm in target}
    through = None
    parts = Counter()
    n_rows = n_cycle = 0
    for r in rows(rec_p, 'Receipts'):
        n_rows += 1
        cm = (r.get('CommitteeID') or '').strip()
        if cm not in agg:
            continue
        d = pdate(r.get('RcvDate'))
        if not d or d < CYCLE_FROM or d > today:
            continue
        if truthy(r.get('Archived')):
            continue
        part = (r.get('D2Part') or '').strip()
        parts[part] += 1
        part = part[:1]   # '1A' individual contributions, '2A' transfers in, '3A' loans, '4A' other, '5A' in-kind
        if part not in ('1', '2', '5'):   # 3 = loans received, 4 = other receipts (interest, refunds, ...)
            continue
        amt = money(r.get('Amount'))
        if amt <= 0:
            continue
        cand = cands[target[cm]]
        last = (r.get('LastOnlyName') or '').strip()
        first = (r.get('FirstName') or '').strip()
        nm = norm(last if not first else first + ' ' + last)
        own = person_cmte_names.get(pkey(cand), set())
        if part == '2':
            if norm(last) in own or norm(last) == norm(committees[cm]['name']):
                continue   # transfer between the candidate's own committees
            kind = 'party' if PARTY_RE.search(last) else 'pacs_orgs'
            group = last
        else:
            cf = norm(cand['first']).split()[:1]
            if first and cf and norm(first).split()[:1] == cf and norm(last) == norm(cand['last']):
                kind, group = 'self', None
            elif first:
                kind, group = 'individuals', None
            elif ORG_RE.search(last):
                if norm(last) in own:
                    continue
                kind = 'party' if PARTY_RE.search(last) else 'pacs_orgs'
                group = last
            else:
                kind, group = 'other', None
        if group and len(group.split()) == 1 and not group.isupper() and not ORG_RE.search(group):
            group = None   # a bare one-word name could be a person's surname: count it, don't list it
        a = agg[cm]
        a['total'] += amt
        a['n'] += 1
        a['by'][kind] += amt
        n_cycle += 1
        if group:
            g = norm(group)
            a['groups'][g] += amt
            a['gname'].setdefault(g, group)
        if through is None or d > through:
            through = d
    print(f'receipts rows read: {n_rows}; cycle contributions counted: {n_cycle}; D2Part mix in cycle: {dict(parts)}')

    filers = []
    for cm, a in agg.items():
        if a['n'] == 0:
            continue
        c = cands[target[cm]]
        info = committees[cm]
        dist = None
        if c['office'] in ('State Senate', 'State House'):
            m = re.search(r'\d+', c['district'] or '')
            dist = str(int(m.group())) if m else None
        top = sorted(a['groups'].items(), key=lambda x: -x[1])[:5]
        filers.append({
            'cand': ' '.join(x for x in (c['first'], c['last']) if x),
            'office': c['office'], 'district': dist, 'committee': info['name'], 'committee_id': cm,
            'party': c['party'] or info['party'] or None,
            'total': round(a['total'], 2), 'n_contrib': a['n'],
            'by_type': {k: round(a['by'].get(k, 0.0), 2) for k in ('individuals', 'pacs_orgs', 'party', 'self', 'other')},
            'top_groups': [{'n': a['gname'][g], 'amt': round(v, 2)} for g, v in top],
            'src': None,
        })
    filers.sort(key=lambda f: (f['office'], int(f['district'] or 0), -f['total']))
    out = {
        'st': 'IL', 'source': 'Illinois State Board of Elections', 'src': DICT_URL,
        'through': through, 'cycle_from': CYCLE_FROM,
        'notes': ('Itemized receipts only, from the Board\'s bulk data files; counts individual contributions, transfers in from other committees and in-kind; '
                  'excludes loans, other receipts (interest, refunds), amended (archived) records and '
                  'transfers between a candidate\'s own committees.'),
        'filers': filers,
    }
    os.makedirs(os.path.join(root, 'data', 'state_money'), exist_ok=True)
    with open(os.path.join(root, 'data', 'state_money', 'IL.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    by_off = Counter(f['office'] for f in filers)
    print(json.dumps({'filers': len(filers), 'through': through, 'by_office': by_off,
                      'total_raised': round(sum(f['total'] for f in filers), 2)}))


if __name__ == '__main__':
    main()
