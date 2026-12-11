#!/usr/bin/env python3
"""Privacy gate for data/state_money/<ST>.json: fail (exit 1) if any top_groups entry looks like a person.

A top_groups name passes only when it carries a clear organization keyword (PAC, committee, union, party,
association, corporation, fund, council, ...). Personal trusts, estates, and "<First> <Last> LLC/PC/PA/PLLC"
style one-person practices fail. Prints only counts and, for failures, the filer's committee id (never the name).
Run: python3 -I scripts/money/privacy_check.py data/state_money/XX.json
"""
import json
import re
import sys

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


def norm(s):
    s = (s or '').upper().replace('&', ' & ')
    s = re.sub(r"(?<=\b[A-Z])\.(?=[A-Z]\b)", '', s)        # P.A. -> PA, L.L.C. -> LLC
    return ' '.join(re.sub(r"[^A-Z0-9& ]", ' ', s).split())


def looks_like_person(name):
    """True when a contributor name is likely a person (or a person's trust or one-person practice)."""
    n = norm(name)
    if not n or NOT_ORG.search(n):
        return True
    if PERSONAL.search(n) and not TRUST_OK.search(n.replace('TRUST', '')):
        return True
    if PERSONAL.search(n) and re.search(r"\b(REVOCABLE|IRREVOCABLE|LIVING|ESTATE)\b", n):
        return True
    if STRONG.search(n):
        return False
    if '&' in n or re.search(r"\d", n):
        # "Smith & Jones LLP", "123 Main Street LLC": firms or property companies, not one person
        return False if WEAK.search(n) or len(n.split()) >= 3 else True
    if WEAK.search(n):
        rest = [t for t in WEAK.sub(' ', n).split()]
        return 2 <= len(rest) <= 3  # "John A Smith LLC" / "Smith Jones PC": treat as a person or one-person practice
    return True                    # no organization keyword at all


def main():
    path = sys.argv[1]
    d = json.load(open(path))
    bad, n = [], 0
    for f in d.get('filers', []):
        for g in f.get('top_groups', []):
            n += 1
            if looks_like_person(g.get('n', '')):
                bad.append(f.get('committee_id'))
    print(f'privacy check: {n} top_groups entries, {len(bad)} look like a person')
    if bad:
        print('filers with a person-like top_groups entry (committee ids):', sorted(set(map(str, bad)))[:50])
        sys.exit(1)


if __name__ == '__main__':
    main()
