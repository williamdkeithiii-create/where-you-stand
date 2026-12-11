#!/usr/bin/env python3
"""Independent check of the Florida money file against the official Florida Division of Elections
contributions search (https://dos.elections.myflorida.com/campaign-finance/contributions/).

For each target official it asks the public search form for that candidate's own contributions
(candidate last-name search, one election, one office, 01/01/2025 to 10/29/2026, tab-delimited text),
keeps only rows for that one campaign account, and adds them up with its own code.

Prints only: official names (public officials), dollar sums and counts, contribution type codes,
and organization names that are already published in our file. Never prints a contributor who is
a person, an address, or an occupation string.

Standard library only. Run: python3 -I fl_check.py <targets.json> <out.json>
"""
import csv, json, re, sys, time, urllib.parse, urllib.request
from collections import Counter, defaultdict

BASE = 'https://dos.elections.myflorida.com'
FORM = BASE + '/campaign-finance/contributions/'
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions; verification run)'
DFROM, DTO = '01/01/2025', '10/29/2026'
EXCL = {'LOA', 'REF', 'INT', 'X', 'DIS', 'RFD'}
PUBLIC = re.compile(r"^(THE )?STATE OF FLORIDA|DEPARTMENT OF (STATE|FINANCIAL SERVICES)|ELECTION CAMPAIGN FINANCING", re.I)
OWNC = re.compile(r"FRIENDS|COMMITTEE|CAMPAIGN|\bFOR\b|\bPC\b|PAC", re.I)
STRONG_ORG = re.compile(r"\b(INC|LLC|PAC|PC|COMMITTEE|ASSOCIATION|UNION|CORPORATION|CORP|PARTY|COMPANY|FUND|COUNCIL|POLITICAL|FEDERATION|LLP|PLLC)\b", re.I)
PERSON_OCC = re.compile(r"\b(RETIRED|HOMEMAKER|ATTORNEY|LAWYER|PHYSICIAN|DOCTOR|NURSE|TEACHER|ENGINEER|STUDENT|SELF[- ]?EMPLOYED|"
                        r"OWNER|PRESIDENT|CEO|EXECUTIVE|MANAGER|CONSULTANT|DENTIST|REALTOR|ACCOUNTANT|CPA|SALES|FARMER|"
                        r"CONTRACTOR|LOBBYIST|NOT EMPLOYED|UNEMPLOYED|DIRECTOR|PROFESSOR|PASTOR|VP|VICE PRESIDENT)\b", re.I)
ORG_OCC = re.compile(r"POLITICAL|COMMITTEE|\bPAC\b|\bPC\b|CORPORATION|BUSINESS|ORGANI[SZ]ATION|COMPANY|ASSOCIATION|UNION|"
                     r"NON-?PROFIT|LAW FIRM|\bN/?A\b|PARTY|ENTITY|\bINC\b|\bLLC\b", re.I)


def norm(s):
    return ' '.join(re.sub(r"[^A-Z0-9 ]", ' ', (s or '').upper().replace('&', ' AND ')).split())


def money(s):
    try:
        return float((s or '').replace('$', '').replace(',', '').strip() or 0)
    except ValueError:
        return 0.0


_last = [0.0]


def post(data):
    wait = 6.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    body = urllib.parse.urlencode(data).encode()
    for attempt in range(3):
        try:
            rq = urllib.request.Request(BASE + '/cgi-bin/contrib.exe', data=body, headers={
                'User-Agent': UA, 'Content-Type': 'application/x-www-form-urlencoded', 'Referer': FORM})
            with urllib.request.urlopen(rq, timeout=900) as f:
                t = f.read().decode('latin-1')
            _last[0] = time.time()
            return t
        except Exception as e:  # noqa: BLE001
            print('  request failed (%s), attempt %d' % (type(e).__name__ + ': ' + str(e)[:120], attempt + 1), flush=True)
            _last[0] = time.time()
            if 'HTTP Error 403' in str(e) or 'HTTP Error 429' in str(e):
                raise SystemExit('STOP: the state host refused the runner (%s); not routing around it' % e)
            time.sleep(20 * (attempt + 1))
    raise SystemExit('STOP: state host unreachable')


def query(t, srch, office):
    return {'election': t['election'], 'search_on': '1', 'CanFName': '', 'CanLName': t['last'], 'CanNameSrch': srch,
            'office': office, 'cdistrict': '', 'cgroup': '', 'party': 'All', 'ComName': '', 'ComNameSrch': '2',
            'committee': 'All', 'cfname': '', 'clname': '', 'namesearch': '2', 'ccity': '', 'cstate': '',
            'czipcode': '', 'coccupation': '', 'cdollar_minimum': '', 'cdollar_maximum': '', 'rowlimit': '',
            'csort1': 'DAT', 'csort2': 'CAN', 'cdatefrom': DFROM, 'cdateto': DTO, 'queryformat': '2', 'Submit': 'Submit'}


CAN_RE = re.compile(r'^(.*?)\s*\(([A-Z0-9]{2,4})\)\s*\(([A-Z]{3})\)\s*$')


def rows_for(t):
    tried = []
    for srch in ('2', '1', '3'):
        for office in (t['off'], 'All'):
            txt = post(query(t, srch, office))
            lines = txt.splitlines()
            ok = bool(lines) and lines[0].startswith('Candidate/Committee')
            hdr = [h.strip() for h in lines[0].split('\t')] if ok else []
            out, accounts = [], Counter()
            if ok:
                for c in csv.reader(lines[1:], delimiter='\t', quoting=csv.QUOTE_NONE):
                    if len(c) < len(hdr) - 1:
                        continue
                    r = dict(zip(hdr, [x.strip() for x in c]))
                    m = CAN_RE.match(r.get('Candidate/Committee', ''))
                    if not m:
                        continue
                    last, _, first = m.group(1).partition(',')
                    accounts[(norm(last), norm(first)[:3], m.group(3))] += 1
                    if norm(last) == norm(t['last']) and norm(first).startswith(norm(t['first'])[:3]) and m.group(3) == t['off']:
                        out.append(r)
            tried.append({'CanNameSrch': srch, 'office': office, 'header_ok': ok, 'bytes': len(txt),
                          'rows_this_account': len(out), 'accounts_returned': len(accounts)})
            if out:
                return out, hdr, tried
    return [], [], tried


def main():
    T = json.load(open(sys.argv[1]))
    res = []
    for t in T:
        print('==', t['name'], '|', t['office'], '|', t['election'], '| account', t['acct'], flush=True)
        rows, hdr, tried = rows_for(t)
        print('  queries:', tried, flush=True)
        if not rows:
            res.append({'name': t['name'], 'error': 'no rows returned', 'tried': tried})
            continue
        typ = defaultdict(lambda: [0, 0.0])
        neg = [0, 0.0]
        pub = [0, 0.0]
        ownc = [0, 0.0]
        comp_total, comp_n, all_total = 0.0, 0, 0.0
        dates = []
        by_name = defaultdict(float)
        occ_kind = defaultdict(Counter)
        lt = set(norm(t['last']).split())
        for r in rows:
            a = money(r.get('Amount'))
            ty = (r.get('Typ') or '').upper()
            who = r.get('Contributor Name', '')
            all_total += a
            typ[ty][0] += 1
            typ[ty][1] += a
            d = r.get('Date', '')
            if re.match(r'\d\d/\d\d/\d{4}$', d):
                dates.append(d[6:] + '-' + d[:2] + '-' + d[3:5])
            if a <= 0:
                neg[0] += 1
                neg[1] += a
                continue
            if ty in EXCL:
                continue
            if PUBLIC.search(who):
                pub[0] += 1
                pub[1] += a
                comp_total += a
                comp_n += 1
                continue
            if lt and lt <= set(norm(who).split()) and OWNC.search(who) and STRONG_ORG.search(who) or (
                    lt and lt <= set(norm(who).split()) and re.search(r'FRIENDS OF', who, re.I)):
                ownc[0] += 1
                ownc[1] += a
                continue
            comp_total += a
            comp_n += 1
            k = norm(who)
            by_name[k] += a
            occ = r.get('Occupation', '')
            occ_kind[k]['org-like' if ORG_OCC.search(occ) else ('person-like' if PERSON_OCC.search(occ) else ('blank' if not occ.strip() else 'other'))] += 1
        ours = t['ours_total']
        diff = ours - comp_total
        pct = 100.0 * diff / comp_total if comp_total else None
        # top groups
        ranked = sorted(by_name.items(), key=lambda x: -x[1])
        rank = {k: i + 1 for i, (k, v) in enumerate(ranked)}
        gchk = []
        for gname, gamt in t['groups']:
            k = norm(gname)
            off = by_name.get(k, 0.0)
            gchk.append({'group': gname, 'ours': gamt, 'official': round(off, 2), 'match': abs(off - gamt) <= 1.0,
                         'official_rank_all_contributors': rank.get(k), 'occupation_field': dict(occ_kind.get(k, {}))})
        floor = min([g[1] for g in t['groups']] or [0])
        listed = {norm(g[0]) for g in t['groups']}
        bigger_orgs = [(k, round(v, 2)) for k, v in ranked if v > floor + 1 and k not in listed and STRONG_ORG.search(k)
                       and not (lt <= set(k.split()))][:8]
        bigger_unlisted_any = sum(1 for k, v in ranked if v > floor + 1 and k not in listed)
        rec = {'name': t['name'], 'office': t['office'], 'party': t['party'], 'election': t['election'], 'account': t['acct'],
               'official_rows_in_range': len(rows), 'official_dates': [min(dates), max(dates)] if dates else None,
               'official_sum_all_rows': round(all_total, 2),
               'official_by_type': {k: [v[0], round(v[1], 2)] for k, v in sorted(typ.items())},
               'official_refunds_or_negative_rows': [neg[0], round(neg[1], 2)],
               'official_state_matching_funds': [pub[0], round(pub[1], 2)],
               'official_from_own_committee_excluded': [ownc[0], round(ownc[1], 2)],
               'official_comparable_total': round(comp_total, 2), 'official_comparable_n': comp_n,
               'ours_total': ours, 'ours_n': t['ours_n'], 'page_total': t['page_total'],
               'diff': round(diff, 2), 'diff_pct': None if pct is None else round(pct, 3),
               'within_1pct': pct is not None and abs(pct) <= 1.0,
               'groups': gchk, 'groups_all_match': all(g['match'] for g in gchk),
               'larger_org_named_contributors_not_listed': bigger_orgs,
               'larger_unlisted_contributors_any_kind_count': bigger_unlisted_any}
        res.append(rec)
        print('  ours %.2f (%d)  official comparable %.2f (%d)  diff %.2f (%s%%)  all-rows %.2f  dates %s' % (
            ours, t['ours_n'], comp_total, comp_n, diff, rec['diff_pct'], all_total, rec['official_dates']), flush=True)
        print('  types', rec['official_by_type'], ' negative', rec['official_refunds_or_negative_rows'],
              ' matching funds', rec['official_state_matching_funds'], ' own committee', rec['official_from_own_committee_excluded'], flush=True)
        for g in gchk:
            print('   group %-62s ours %10.2f official %10.2f %s rank %s occupation field %s' % (
                g['group'][:62], g['ours'], g['official'], 'OK' if g['match'] else 'DIFF', g['official_rank_all_contributors'],
                g['occupation_field']), flush=True)
        print('  larger org-named contributors not in our list:', bigger_orgs, '| larger unlisted (any kind) count:', bigger_unlisted_any, flush=True)
    json.dump(res, open(sys.argv[2], 'w'), indent=1)
    ok = [r for r in res if 'error' not in r]
    print('\nSUMMARY: %d of %d officials checked; %d within 1%%; group amounts all match for %d' % (
        len(ok), len(res), sum(r['within_1pct'] for r in ok), sum(r['groups_all_match'] for r in ok)))


if __name__ == '__main__':
    main()
