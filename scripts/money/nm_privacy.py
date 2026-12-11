#!/usr/bin/env python3
"""Privacy check for data/state_money/<ST>.json: fails (exit 1) if any top_groups entry looks like a person's name.

Flags: personal/family trusts; one-person practices ("<Name> P.A./PC/PLLC/LLC/MD", "Law Office of <Name>");
two- or three-word names without an organization keyword. Prints only counts and positions, never the names.
Run: python3 -I scripts/money/nm_privacy.py data/state_money/NM.json
"""
import json, re, sys

STRONG = set('''PAC PACS POLITICAL COMMITTEE COMMITTEES CMTE COMM UNION UNIONS LOCAL ASSOCIATION ASSOCIATIONS ASSN ASSOC PARTY
COUNCIL FEDERATION FUND FUNDS CORPORATION CORP INC INCORPORATED COMPANY COMPANIES CO LTD GROUP GROUPS PARTNERS PARTNERSHIP
HOLDINGS ENTERPRISES SERVICES SERVICE BANK BANCORP FOUNDATION ALLIANCE COALITION LEAGUE INSTITUTE SOCIETY CLUB CAUCUS CHAMBER
REALTORS BROTHERHOOD TEAMSTERS AFL CIO SEIU IBEW AFSCME NEA AFT UFCW CWA DEMOCRATIC DEMOCRATS REPUBLICAN REPUBLICANS GOP
LIBERTARIAN FRIENDS CITIZENS ELECT REELECT VICTORY NATION NATIONS TRIBE TRIBES TRIBAL PUEBLO BAND INDIANS COUNTY CITY STATE
ENERGY OIL GAS ELECTRIC POWER PETROLEUM RESOURCES MINING HEALTH HEALTHCARE HOSPITAL HOSPITALS MEDICAL SYSTEMS SOLUTIONS
CONSULTING MANAGEMENT INDUSTRIES INDUSTRY INTERNATIONAL AMERICA AMERICAN AMERICANS NATIONAL CAPITAL INSURANCE PHARMA
PHARMACEUTICALS PHARMACEUTICAL TELECOM COMMUNICATIONS WIRELESS MOTORS RAILWAY RAILROAD AIRLINES CASINO CASINOS RESORT GAMING
TOBACCO BEVERAGE BEVERAGES DISTRIBUTORS DISTRIBUTING CONSTRUCTION CONTRACTORS ENGINEERING REALTY PROPERTIES PROPERTY
DEVELOPMENT INVESTMENTS INVESTMENT VENTURES PRODUCTION PRODUCTIONS MEDIA STRATEGIES ADVOCATES ADVOCACY CENTER UNIVERSITY
COLLEGE SCHOOL SCHOOLS CHURCH NETWORK PROJECT ACTION PEOPLE WOMEN WORKERS EMPLOYEES EMPLOYEE TEACHERS NURSES FIREFIGHTERS
POLICE SHERIFFS LABOR TRADES CARPENTERS PLUMBERS STEAMFITTERS PIPEFITTERS ELECTRICAL LABORERS OPERATING ENGINEERS BUILDERS
HOMEBUILDERS HOMES FARM FARMS FARMERS RANCH RANCHERS DAIRY CATTLE GROWERS CANNABIS DISPENSARY USA PUBLIC AFFAIRS TRUSTEES
COOPERATIVE COOP UTILITY UTILITIES WATER TECHNOLOGIES TECHNOLOGY TECH SOFTWARE DATA LABS LABORATORIES CLINIC DENTAL
ASSOCIATES ORGANIZATION ORGANIZATIONS AGENCY BOARD DEPARTMENT RETAIL RETAILERS STORES MARKET MARKETS FOODS FOOD RESTAURANT
RESTAURANTS HOTEL HOTELS LODGING TRANSPORT TRANSPORTATION TRUCKING LOGISTICS AUTO AUTOMOTIVE DEALERS DEALERSHIP MOTOR
ATTORNEYS LAWYERS TRIAL JUSTICE ACCOUNTABILITY FUTURE FORWARD PROGRESS CONSERVATIVE PROGRESSIVE LIBERTY FREEDOM VOTERS VOTE
LEADERSHIP MAJORITY LEGISLATIVE SENATE HOUSE ASSEMBLY CONGRESS FOR'''.split())
WEAK = set('LLC LLP PLLC PA PC MD DDS DMD DO CPA ESQ LAW OFFICE OFFICES FIRM'.split())
CONNECT = set('OF THE AND A AN AT IN ON'.split())
TRUSTY = set('FAMILY REVOCABLE IRREVOCABLE LIVING ESTATE GRANTOR'.split())


def toks(name):
    s = (name or '').upper().replace('&', ' AND ')
    s = re.sub(r'\b([A-Z])\.(?=[A-Z]\.)', r'\1', s)          # P.A. -> PA
    s = re.sub(r'\b([A-Z])\.([A-Z])\.?', r'\1\2', s)
    return [t for t in re.split(r'[^A-Z0-9]+', s) if t]


def looks_personal(name):
    parts = [x for x in re.split(r'/|\bC/O\b|\bATTN:?', name or '', flags=re.I) if x.strip()]
    if len(parts) > 1:
        return any(_looks_personal(x) for x in parts)
    return _looks_personal(name)


def _looks_personal(name):
    t = toks(name)
    if not t:
        return True
    ts = set(t)
    if 'TRUST' in ts or 'TRUSTS' in ts:
        if ts & TRUSTY or len(t) <= 4:
            return True
    if ts & STRONG:
        return False
    if ts & {'ACCOUNT', 'ACCT'}:  # e.g. a person's 'business account' or 'rental account'
        rest = [x for x in t if x not in WEAK and x not in CONNECT
                and x not in ('ACCOUNT', 'ACCT', 'BUSINESS', 'RENTAL', 'PERSONAL', 'CHECKING', 'SAVINGS') and len(x) > 1]
        if len(rest) <= 4:
            return True
    core = [x for x in t if x not in WEAK and x not in CONNECT and x not in ('TRUST', 'TRUSTS')]
    if not core:
        return True
    if ts & WEAK:
        return len(core) <= 3
    if any(x.isdigit() for x in core):
        return False
    return 2 <= len(core) <= 3


def main():
    bad = 0
    for p in sys.argv[1:]:
        d = json.load(open(p, encoding='utf-8'))
        n = 0
        for i, f in enumerate(d.get('filers', [])):
            for j, g in enumerate(f.get('top_groups', [])):
                n += 1
                if looks_personal(g.get('n', '')):
                    bad += 1
                    print(f'PRIVACY: filer #{i} top_groups[{j}] looks like a person name (name not printed)')
        print(f'privacy check {p}: {n} group names checked, {bad} flagged')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
