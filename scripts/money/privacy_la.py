#!/usr/bin/env python3
"""Privacy check for data/state_money/LA.json: top_groups must hold organizations only, never person names.

likely_person() is also used by the fetcher to drop such names before writing. Run as a script, it fails
(exit 1) if any top_groups entry still looks like a person, a personal trust or a one-person practice.
It prints only the committee id and the count, never the flagged name.
Run: python3 -I scripts/money/privacy_la.py data/state_money/LA.json
"""
import json
import re
import sys

ORG_WORDS = set("""
PAC PACS POLITICAL ACTION COMMITTEE CMTE COMM INC INCORPORATED CORP CORPORATION CO COMPANY COMPANIES LTD LP LLP
UNION UNIONS ASSOCIATION ASSOCIATIONS ASSOC ASSN ASSOCIATES PARTY FUND FUNDS COUNCIL FEDERATION LOCAL BROTHERHOOD
SOCIETY CLUB GROUP GROUPS PARTNERS PARTNERSHIP FOUNDATION ALLIANCE COALITION LEAGUE INSTITUTE BANK BANKS BANCORP
BANCSHARES HOLDINGS ENTERPRISES ENTERPRISE SERVICES SERVICE ORGANIZATION CAUCUS VICTORY FRIENDS CITIZENS DEMOCRATIC
DEMOCRATS DEMOCRAT REPUBLICAN REPUBLICANS GOP AFL CIO SEIU IBEW TEAMSTERS UAW AFSCME ELECT ELECTION AMERICA AMERICAN
AMERICANS NATIONAL INTERNATIONAL INDUSTRIES INDUSTRY CHAMBER COMMERCE REALTORS REALTY BUILDERS CONTRACTORS
CONSTRUCTION ENGINEERING ENERGY OIL GAS PETROLEUM CHEMICAL CHEMICALS REFINING PIPELINE ELECTRIC POWER UTILITIES
UTILITY WATER HEALTH HEALTHCARE HOSPITAL HOSPITALS MEDICAL CLINIC PHARMACY PHARMACISTS PHYSICIANS NURSES DENTAL
INSURANCE INSURERS MUTUAL FINANCIAL FINANCE CAPITAL INVESTMENTS INVESTMENT MANAGEMENT CONSULTING CONSULTANTS
SOLUTIONS SYSTEMS TECHNOLOGIES TECHNOLOGY COMMUNICATIONS TELECOM WIRELESS BROADBAND CABLE MEDIA NEWS PROPERTIES
PROPERTY DEVELOPMENT DEVELOPERS LAND FARMS FARM FARMERS AGRICULTURE CATTLEMEN TIMBER FORESTRY LUMBER MOTORS AUTO
AUTOMOBILE DEALERS TITLE CASINO CASINOS GAMING RACING RACETRACK MARINE MARITIME SHIPPING TRANSPORT TRANSPORTATION
TRUCKING LOGISTICS RAILROAD AIRLINES RESTAURANT RESTAURANTS HOSPITALITY HOTEL HOTELS LODGING BEVERAGE BEVERAGES
DISTRIBUTORS DISTRIBUTING WHOLESALE RETAIL RETAILERS STORES MARKET MARKETS GROCERS FIRM LAW ATTORNEYS LAWYERS
TRIAL BAR SHERIFFS POLICE FIREFIGHTERS FIRE TEACHERS EDUCATORS EDUCATION SCHOOL SCHOOLS UNIVERSITY COLLEGE BOARD
DISTRICT CITY PARISH COUNTY STATE GOVERNMENT AUTHORITY CHURCH MINISTRIES NETWORK PROJECT PEOPLE WOMEN MEN
EMPLOYEES WORKERS LABORERS OPERATING ENGINEERS PLUMBERS PIPEFITTERS CARPENTERS ELECTRICAL MACHINISTS STEELWORKERS
NURSING HOME HOMES CARE CENTER CENTERS LABS LABORATORIES MANUFACTURING MANUFACTURERS PRODUCTS SUPPLY EQUIPMENT
RENTAL RENTALS STEEL CEMENT CONCRETE PAVING ASPHALT AGGREGATES SAND GRAVEL ENVIRONMENTAL WASTE RECYCLING
DRILLING EXPLORATION PRODUCTION OFFSHORE SECURITY ALARM SOLAR WIND NUCLEAR RESOURCES MINERALS TOBACCO VAPOR
CREDIT LENDERS LENDING MORTGAGE LOAN BROKERS AGENCY AGENTS AGENTS ADVISORS VENTURES ENTERTAINMENT SPORTS
LOUISIANA MISSISSIPPI ALABAMA TENNESSEE KENTUCKY INDIANA TEXAS GEORGIA FLORIDA ARKANSAS OHIO ILLINOIS GULF SOUTH
SOUTHERN NORTHERN EASTERN WESTERN NORTH EAST WEST CENTRAL ACADIANA CAPITOL CAJUN DELTA BAYOU RIVER COAST COASTAL
US USA U S UNITED FEDERAL PUBLIC PROGRESS FUTURE FREEDOM LIBERTY CONSERVATIVE CONSERVATIVES PROGRESSIVE LEADERSHIP
MAJORITY CAMPAIGN COMMITTEES TRUSTEES CPAS CPA ACCOUNTANTS
""".split())
# Endings that mark a professional practice, which may be one person's (e.g. "Jane Doe PLLC").
SUFFIX = re.compile(r"(?:\s+(?:LLC|L L C|PLLC|P L L C|PC|P C|PA|P A|APLC|A P L C|APC|A P C|LTD|CHTD|CHARTERED|"
                    r"PLC|P L C|MD|M D|DDS|D D S|DMD|OD|DC|CPA|ESQ|ESQUIRE|JD|INC|DBA|ATTORNEY AT LAW|"
                    r"ATTORNEYS AT LAW|LAW OFFICE|LAW OFFICES|LAW FIRM))+$")
PREFIX = re.compile(r"^(?:THE\s+)?(?:LAW OFFICES? OF|OFFICES? OF|DR|DOCTOR|ATTORNEY|JUDGE|HON|HONORABLE|MR|MRS|MS)\s+")
PERSON_TRUST = re.compile(r"\b(TRUST|TRUSTEE|TRUSTEES|ESTATE|REVOCABLE|IRREVOCABLE|LIVING TRUST|FAMILY TRUST)\b")
TRUST_ORG = re.compile(r"\b(BANK|BANCORP|COMPANY|CORP|FUND|PAC|COMMITTEE|ASSOCIATION|UNION|N A)\b")
NAME_SUFFIX = {'JR', 'SR', 'II', 'III', 'IV', 'V'}


def _norm(s):
    s = (s or '').upper().replace('&', ' & ')
    s = re.sub(r"[^A-Z0-9&' ]", ' ', s).replace("'", '')
    return ' '.join(s.split())


def likely_person(name):
    """True when a contributor name looks like a person, a personal trust or a one-person practice."""
    n = _norm(name)
    if not n:
        return True
    if PERSON_TRUST.search(n) and not TRUST_ORG.search(n):
        return True
    core = PREFIX.sub('', n)
    had_affix = core != n
    core2 = SUFFIX.sub('', core).strip()
    had_affix = had_affix or core2 != core
    toks = [t for t in core2.split() if t not in NAME_SUFFIX]
    if '&' in toks or 'AND' in toks:
        return False                      # partners / firms ("Smith & Jones")
    if any(t in ORG_WORDS for t in toks):
        return False
    if any(any(c.isdigit() for c in t) for t in toks):
        return False                      # "Local 130", "21st Century ..."
    if len(toks) == 1:
        return not had_affix and len(toks[0]) <= 2
    if 2 <= len(toks) <= 4:
        return True                       # two to four plain words, no organization keyword: treat as a person
    return False


def main():
    path = sys.argv[1]
    d = json.load(open(path, encoding='utf-8'))
    bad = []
    for f in d.get('filers', []):
        for g in f.get('top_groups', []):
            if likely_person(g.get('n', '')):
                bad.append(f.get('committee_id'))
    if bad:
        print(f'PRIVACY CHECK FAILED: {len(bad)} top_groups entries look like person names; committee ids: '
              f'{sorted(set(map(str, bad)))[:50]}')
        sys.exit(1)
    n = sum(len(f.get('top_groups', [])) for f in d.get('filers', []))
    print(f'privacy check passed: {len(d.get("filers", []))} filers, {n} top_groups entries, no likely person names')


if __name__ == '__main__':
    main()
