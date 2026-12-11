#!/usr/bin/env python3
"""Privacy gate for data/state_money/MA.json: fail (exit 1) if any top_groups name looks like a person,
a personal trust or a one-person practice. Prints only counts and, for failures, a masked hint."""
import json, re, sys
ORG = re.compile(r"\b(PAC|PACS|COMMITTEE|CMTE|INC|INCORPORATED|LLC|LLP|LTD|PLLC|CORP|CORPORATION|COMPANY|CO|UNION|"
                 r"ASSOCIATION|ASSN|PARTY|FUND|COUNCIL|FEDERATION|LOCAL|FOUNDATION|LEAGUE|COALITION|ALLIANCE|CAUCUS|"
                 r"BANK|HOSPITAL|NETWORK|AFL-CIO|SEIU|IBEW|NEA|AFT|INSTITUTE|SOCIETY|CHAMBER|COOPERATIVE|CO-OP|"
                 r"REALTORS|INDUSTRIES|ENTERPRISES|HOLDINGS|SERVICES|GROUP|PARTNERS|PARTNERSHIP|DEMOCRATS|"
                 r"REPUBLICANS|DEMOCRATIC|REPUBLICAN|PROGRESSIVE|GOP|MASSACHUSETTS|COMMONWEALTH|NATIONAL|AMERICAN|AMERICA|"
                 r"FARM|FARMS|ENERGY|POWER|INSURANCE|HEALTH|SYSTEMS|CONSULTING|MANAGEMENT|SOLUTIONS|UTILITIES|"
                 r"CAPITAL|PROJECT|ACTION|CLUB|VICTORY|ORGANIZATION|BROTHERHOOD|TEAMSTERS|CONTRACTORS|BUILDERS|FIRM)\b",
                 re.I)
WEAK = re.compile(r"\b(LLC|PLLC|PC|PA|LLP|INC|LTD|CO|FIRM)\b\.?", re.I)
TRUST = re.compile(r"\b(TRUST|REVOCABLE|IRREVOCABLE|LIVING|FAMILY|ESTATE|TRUSTEE)\b", re.I)
HONOR = re.compile(r"\b(MR|MRS|MS|DR|JR|SR|II|III|IV|ESQ|MD|DDS|CPA)\b\.?", re.I)


def bad(name):
    n = ' '.join((name or '').replace('&', ' and ').split())
    if not n or not ORG.search(n):
        return 'no organization word'
    strong = ORG.search(WEAK.sub(' ', TRUST.sub(' ', n)))
    if TRUST.search(n) and not strong:
        return 'personal trust'
    if not strong:
        core = [w for w in re.split(r"[\s,.]+", WEAK.sub(' ', n)) if w]
        if len(core) <= 3:
            return 'one-person practice'
    if HONOR.search(n) and not strong:
        return 'title or suffix'
    if re.fullmatch(r"[A-Za-z'-]+,\s*[A-Za-z'.-]+(\s+[A-Za-z]\.?)?", n):
        return 'Last, First pattern'
    return None


def main(path):
    d = json.load(open(path))
    n, fails = 0, []
    for f in d.get('filers', []):
        for g in f.get('top_groups', []):
            n += 1
            why = bad(g.get('n'))
            if why:
                nm = g.get('n') or ''
                fails.append((why, (nm[:1] + '*' * max(0, len(nm) - 1))[:12]))
    print(f'privacy check: {n} top_groups names checked, {len(fails)} flagged')
    for why, masked in fails[:50]:
        print('  flagged:', why, masked)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/state_money/MA.json')
