#!/usr/bin/env python3
"""Privacy gate for data/state_money/<ST>.json: fail (exit 1) if any top_groups name looks like a person.

Flags: personal trusts, one-person professional practices ("<Person> P.A./PC/PLLC/LLC/MD/DDS/CPA/Esq"),
two- or three-word names with no organization keyword, "Last, First" forms, and name-like strings with
initials. Prints only counts and the committee ids involved, never the flagged names.
Usage: python3 -I privacy_check.py data/state_money/XX.json
"""
import json
import re
import sys

ORG = re.compile(
    r"\b(PAC|PACS|POLITICAL|ACTION|COMMITTEE|CMTE|COMM|COMMITTEES|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|COMPANIES|"
    r"LLC|L\.L\.C|LLP|LP|LTD|UNION|UNIONS|LOCAL|ASSOCIATION|ASSN|ASSOC|PARTY|FUND|COUNCIL|FEDERATION|BROTHERHOOD|"
    r"SOCIETY|CLUB|GROUP|PARTNERS|PARTNERSHIP|FOUNDATION|ALLIANCE|COALITION|LEAGUE|INSTITUTE|BANK|BANCORP|CREDIT|"
    r"HOLDINGS|ENTERPRISES|INDUSTRIES|SERVICES|ORGANIZATION|CAUCUS|VICTORY|FRIENDS|CITIZENS|DEMOCRATIC|DEMOCRATS|"
    r"REPUBLICAN|REPUBLICANS|GOP|AFL|CIO|SEIU|IBEW|TEAMSTERS|AFSCME|UFCW|NEA|AFT|ELECT|CAMPAIGN|NATIONAL|AMERICA|"
    r"AMERICAN|AMERICANS|STATE|COUNTY|CITY|CHAMBER|REALTORS|INDUSTRY|PROJECT|NETWORK|HOSPITAL|HEALTH|HEALTHCARE|"
    r"MEDICAL|CLINIC|PHARMACY|INSURANCE|ENERGY|ELECTRIC|POWER|OIL|GAS|MINING|RAILROAD|AIRLINES|TRIBE|TRIBAL|NATION|"
    r"NATIONS|BAND|CORPORATE|SYSTEMS|SOLUTIONS|TECHNOLOGIES|TECHNOLOGY|COMMUNICATIONS|CONSTRUCTION|CONTRACTORS|"
    r"BUILDERS|DEVELOPMENT|PROPERTIES|REALTY|INVESTMENTS|CAPITAL|MANAGEMENT|RESOURCES|FARMS|FARM|RANCH|BUREAU|"
    r"GROWERS|PRODUCERS|DISTRIBUTORS|WHOLESALERS|DEALERS|BEVERAGE|BREWERS|WINE|TOBACCO|TRUCKING|TRANSPORT|"
    r"TRANSPORTATION|DISTRICT|SCHOOL|SCHOOLS|UNIVERSITY|COLLEGE|EDUCATION|TEACHERS|NURSES|PHYSICIANS|DOCTORS|"
    r"DENTAL|LAWYERS|ATTORNEYS|TRIAL|FIREFIGHTERS|POLICE|OFFICERS|TROOPERS|DEPUTIES|EMPLOYEES|WORKERS|LABORERS|"
    r"CARPENTERS|PLUMBERS|PIPEFITTERS|ELECTRICIANS|OPERATING|ENGINEERS|IRONWORKERS|MACHINISTS|STEELWORKERS|"
    r"TRADES|BUILDING|TRUST FUND|PEOPLE|WOMEN|VOTERS|FUTURE|FORWARD|NOW|TOGETHER|LEADERSHIP|MAJORITY|SENATE|HOUSE|"
    r"ASSEMBLY|LEGISLATIVE|CONSERVATIVE|PROGRESSIVE|LIBERTY|FREEDOM|RIGHT|LIFE|PLANNED|PARENTHOOD|SIERRA|"
    r"CONSERVATION|ENVIRONMENTAL|STORE|STORES|MARKET|RESTAURANT|HOTEL|RESORT|CASINO|GAMING|MOTORS|AUTO|"
    r"AUTOMOBILE|DEALERSHIP|LUMBER|TIMBER|FOREST|PRODUCTS|FOODS|FOOD|DAIRY|CATTLE|CATTLEMEN|WOOL|SEED|GRAIN|"
    r"WHEAT|POTATO|SUGAR|BEET|PROFESSIONAL|EMPLOYERS|BUSINESS|BUSINESSES|RETAIL|RETAILERS|MERCHANTS|SAVINGS|"
    r"MUTUAL|COOPERATIVE|COOP|CO-OP|TELEPHONE|WIRELESS|CABLE|BROADBAND|MEDIA|NEWS|PUBLISHING|CHURCH|MINISTRIES|"
    r"OF|FOR|AND THE|THE)\b", re.I)
PRACTICE = re.compile(r"\b(P\.?\s?A\.?|P\.?\s?C\.?|PLLC|LLC|MD|M\.D\.|DDS|D\.D\.S\.|CPA|ESQ|ATTORNEY AT LAW|DMD|DVM|OD)\s*$", re.I)
TRUST = re.compile(r"\b(REVOCABLE|LIVING|FAMILY)\s+TRUST\b|\bTRUST\b.*\b(DATED|DTD|U/?A|TTEE|TRUSTEE)\b|\bTTEE\b|\bTRUSTEE\b", re.I)
STRONG_ORG = re.compile(r"\b(PAC|COMMITTEE|UNION|ASSOCIATION|PARTY|COUNCIL|FEDERATION|CORP|CORPORATION|INC|COMPANY|"
                        r"FUND|CAUCUS|LOCAL|BROTHERHOOD|TRIBE|TRIBAL|NATION|BANK|HOSPITAL|COOPERATIVE|CHAMBER)\b", re.I)


def looks_personal(n):
    s = ' '.join((n or '').split())
    if not s:
        return False
    if TRUST.search(s):
        return True
    words = re.findall(r"[A-Za-z][A-Za-z'.-]*", s)
    if PRACTICE.search(s) and not STRONG_ORG.search(s):
        core = PRACTICE.sub('', s).strip(' ,.')
        cw = re.findall(r"[A-Za-z][A-Za-z'.-]*", core)
        if 1 <= len(cw) <= 3 and not ORG.search(core):
            return True
    if re.match(r"^[A-Za-z'.-]+,\s*[A-Za-z'.-]+(\s+[A-Za-z]\.?)?$", s) and not ORG.search(s):
        return True  # "Last, First" or "Last, First M."
    if len(words) <= 3 and not ORG.search(s) and not re.search(r"\d", s):
        return True
    return False


def main():
    path = sys.argv[1]
    d = json.load(open(path, encoding='utf-8'))
    bad, n = [], 0
    for f in d.get('filers', []):
        for g in f.get('top_groups', []):
            n += 1
            if looks_personal(g.get('n')):
                bad.append(f.get('committee_id'))
    print(f'privacy check: {n} top_groups names checked, {len(bad)} look like a person')
    if bad:
        print('committee ids with a person-like group name:', sorted(set(map(str, bad)))[:50])
        sys.exit(1)


if __name__ == '__main__':
    main()
