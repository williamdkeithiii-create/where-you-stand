#!/usr/bin/env python3
"""Privacy guard for data/state_money/<ST>.json: top_groups must hold organizations only, never people.

person_like(name) is True for names that may be a person: "Last, First", two- or three-word names with no
organization word, personal or family trusts, and one-person practices ("<Person> P.A./PC/PLLC/LLC/MD/DDS").
Fetchers drop such names from top_groups; this check fails (exit 1) if any remain.
Run: python3 -I scripts/money/privacy.py data/state_money/<ST>.json
Prints only counts and the filer committee ids it flags, never the flagged names.
"""
import json
import os
import re
import sys

ORG_WORDS = set('''
PAC PACS COMMITTEE COMMITTEES CMTE COMM CORPORATION COMPANY COMPANIES
ASSOCIATION ASSOCIATIONS ASSOC ASSN UNION UNIONS LOCAL PARTY FUND FUNDS COUNCIL FEDERATION BROTHERHOOD SOCIETY
CLUB GROUP PARTNERS PARTNERSHIP HOLDINGS ENTERPRISES SERVICES SERVICE FOUNDATION ALLIANCE COALITION LEAGUE
INSTITUTE BANK BANCORP BANCSHARES CREDIT ORGANIZATION CAUCUS VICTORY FRIENDS CITIZENS DEMOCRATIC DEMOCRATS
REPUBLICAN REPUBLICANS GOP AFL CIO SEIU IBEW UAW TEAMSTERS ACTION ELECT FOR COUNTY STATE NATIONAL AMERICAN
AMERICA AMERICANS CHAMBER REALTORS REALTY INDUSTRY INDUSTRIES PROJECT NETWORK FIRM HEALTH HOSPITAL HOSPITALS
MEDICAL CARE CENTER SYSTEMS SYSTEM ENERGY OIL GAS ELECTRIC POWER COOPERATIVE COOP FARM FARMS FARMERS RANCH
RANCHES CATTLE INSURANCE MUTUAL TRUSTEES EMPLOYEES WORKERS TEACHERS EDUCATORS EDUCATION NURSES PHYSICIANS
DENTAL PHARMACY PHARMACISTS LAWYERS TRIAL ATTORNEYS BAR CONTRACTORS BUILDERS HOME HOMES CONSTRUCTION
PROPERTIES PROPERTY DEVELOPMENT INVESTMENTS INVESTMENT CAPITAL FINANCIAL MANAGEMENT CONSULTING SOLUTIONS
TECHNOLOGIES TECHNOLOGY COMMUNICATIONS TELEPHONE WIRELESS BROADBAND MEDIA RESTAURANT RESTAURANTS HOTEL
MOTORS AUTO DEALERS EQUIPMENT SUPPLY TRUCKING TRANSPORT TRANSPORTATION RAILROAD RAILWAY AIRLINES PIPELINE
WASTE WATER RESOURCES CHURCH MINISTRIES TRIBE TRIBAL NATION INDIANS CASINO GAMING RACING WINE SPIRITS BEER
BEVERAGE DISTRIBUTORS DISTRIBUTING TOBACCO VAPOR CANNABIS PEACE OFFICERS POLICE FIREFIGHTERS FIRE TROOPERS
SHERIFFS DEPUTIES LABORERS CARPENTERS PLUMBERS PIPEFITTERS OPERATING ENGINEERS ELECTRICAL IRONWORKERS
MACHINISTS STEELWORKERS COMMUNITY CONSERVATIVE CONSERVATIVES PROGRESSIVE LIBERTY FREEDOM FUTURE LEADERSHIP
WOMEN VOTERS VOTE PEOPLE MAJORITY SENATE HOUSE ASSEMBLY LEGISLATIVE TRUST BUSINESS BUSINESSES RETAIL GROCERS
AGRICULTURE AGRICULTURAL AG BANKERS CPAS ACCOUNTANTS NEBRASKA KANSAS OKLAHOMA IOWA MISSOURI ARKANSAS
NEBRASKANS KANSANS OKLAHOMANS IOWANS MISSOURIANS ARKANSANS OMAHA LINCOLN WICHITA TULSA DES MOINES KANSAS CITY
LOUIS LITTLE ROCK CORPORATE TRADE MANUFACTURERS PRODUCERS GROWERS LIVESTOCK DAIRY PORK CORN SOYBEAN ETHANOL
FOODS FOOD GAMING ADVOCATES PARENTHOOD ORDER LODGE AFSCME IAFF NEA AFT DBA AFFILIATES
'''.split())
PRACTICE = {'PA', 'PC', 'PLLC', 'LLC', 'INC', 'INCORPORATED', 'CORP', 'CO', 'LTD', 'LP', 'LLP', 'MD', 'DDS', 'DMD', 'DO', 'CPA', 'ESQ', 'JD', 'OD', 'DVM', 'PHD', 'RN',
            'CHTD', 'CHARTERED', 'PROF', 'PROFESSIONAL', 'LAW', 'OFFICE', 'OFFICES', 'OF', 'ATTORNEY', 'AT', 'THE'}
TRUST_PERSONAL = re.compile(r'\b(REVOCABLE|IRREVOCABLE|LIVING|FAMILY|TRUSTEE|TTEE|ESTATE OF|DECLARATION)\b')
SUFFIX = {'JR', 'SR', 'II', 'III', 'IV'}


def _toks(name):
    s = re.sub(r"[^A-Z0-9& ]", ' ', (name or '').upper().replace('.', ''))
    return [t for t in s.split() if t]


DBA = re.compile(r'\s+(?:D\.?\s?B\.?\s?A\.?|D/B/A|DOING BUSINESS AS)\s+', re.I)


def clean_org(name):
    """'<owner> DBA <business>' -> '<business>' (the owner may be a person)."""
    parts = DBA.split(name or '', maxsplit=1)
    return parts[1].strip() if len(parts) == 2 and parts[1].strip() else (name or '').strip()


def person_like(name):
    """True if the name may be a person (so it must not be listed)."""
    raw = (name or '').strip()
    if not raw:
        return True
    parts = DBA.split(raw, maxsplit=1)
    if len(parts) == 2:
        return person_like(parts[0]) or person_like(parts[1])
    up = raw.upper()
    m = re.match(r"^[A-Za-z'\-]+,\s*([A-Za-z]+)", raw)
    if m and m.group(1).upper() not in PRACTICE and not set(_toks(raw)) & (ORG_WORDS - {'TRUST'}):
        return True                                   # "Last, First"
    t = _toks(raw)
    if TRUST_PERSONAL.search(up) or re.search(r'\bTRU\b|\bTR\b|\bTRST\b|\bU/A\b|\bU/T/A\b|\bUTA\b|\bUTD\b', up):
        return True                                   # personal / family trusts, trustees, estates
    if 'TRUST' in t or 'TRUSTS' in t:
        rest = [x for x in t if x not in ('TRUST', 'TRUSTS', 'THE', 'AND', '&') and not x.isdigit()]
        if len(rest) <= 3 and not set(rest) & (ORG_WORDS - {'TRUST'}):
            return True                               # "<Person> Trust"
        return False
    core = [x for x in t if x not in PRACTICE and x not in SUFFIX and x != '&' and x != 'AND']
    if set(core) & ORG_WORDS:
        return False
    sfx = [x for x in t if x in PRACTICE]
    personal_sfx = [x for x in sfx if x not in ('LLC', 'INC', 'INCORPORATED', 'CORP', 'CO', 'LP', 'LLP', 'THE', 'OF')]
    if sfx and 2 <= len(core) <= 3 or personal_sfx and len(core) == 1:
        return True                                   # one-person practice: "<Person> P.A./LLC/MD"
    if 2 <= len(core) <= 3 and all(x.isalpha() for x in core):
        return True                                   # two- or three-word name, no organization word
    if len(core) == 4 and len(core[1]) == 1:
        return True                                   # "First M Last Jr"-style
    return False


def check(path):
    d = json.load(open(path, encoding='utf-8'))
    bad, n = [], 0
    for f in d.get('filers', []):
        for g in f.get('top_groups', []):
            n += 1
            if person_like(g.get('n')):
                bad.append(f.get('committee_id'))
    print(f'privacy check {path}: {n} top_groups entries, {len(bad)} likely person names')
    if os.environ.get('MONEY_DRY') == '1':   # review aid on dry runs: org names lacking a strong organization word
        strong = re.compile(r'\b(PAC|COMMITTEE|INC|LLC|CORP|CORPORATION|COMPANY|ASSOCIATION|UNION|PARTY|FUND|COUNCIL|'
                            r'FEDERATION|BANK|GROUP|FRIENDS|FOR|LLP|CO|ASSN|TRIBE|NATION|LOCAL)\b', re.I)
        weak = sorted({g['n'] for f in d.get('filers', []) for g in f.get('top_groups', [])
                       if not strong.search(g['n']) and not person_like(g['n'])})
        print('dry-run review, top_groups names without a strong organization word:', weak)
    if bad:
        print('flagged in filer committee ids:', sorted(set(map(str, bad)))[:50])
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(max(check(p) for p in sys.argv[1:]) if sys.argv[1:] else 2)
