#!/usr/bin/env python3
"""Washington state campaign money from the Public Disclosure Commission's open data.

Source: "Contributions to Candidates and Political Committees" on data.wa.gov
(dataset kv7h-kjye), queried anonymously (no app token) with server-side SoQL
aggregation. Contributor names are requested ONLY for organization-type codes,
so no individual (person) donor name is ever downloaded, stored or printed.
The PDC states the list "may not be used for commercial purposes"
(RCW 42.56.070(9)); this output holds no individual names.

Usage: python3 -I scripts/money/wa.py <repo_root> [--probe]
"""
import json, os, re, sys, time, urllib.parse, urllib.request

DS = "kv7h-kjye"
API = "https://data.wa.gov/resource/%s.json" % DS
SRC_PAGE = "https://data.wa.gov/d/kv7h-kjye"
CYCLE_FROM = "2025-01-01"
UA = {"User-Agent": "where-you-stand-data/1.0", "Accept": "application/json"}

def q(soql):
    out, off, page = [], 0, 50000
    while True:
        url = API + "?" + urllib.parse.urlencode({"$query": "%s LIMIT %d OFFSET %d" % (soql, page, off)})
        for attempt in range(6):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
                    rows = json.load(r)
                break
            except Exception as e:
                body = ""
                if hasattr(e, "read"):
                    try: body = e.read()[:400].decode("utf-8", "replace")
                    except Exception: pass
                print("  retry", attempt + 1, type(e).__name__, str(e)[:120], body)
                if attempt == 5: raise
                time.sleep(10 * (attempt + 1))
        out.extend(rows)
        if len(rows) < page: return out
        off += page

OFFICE_MAP = [  # (substring in PDC office value, display office)
    ("LT GOVERNOR", "Lieutenant Governor"), ("LIEUTENANT GOVERNOR", "Lieutenant Governor"),
    ("GOVERNOR", "Governor"), ("ATTORNEY GENERAL", "Attorney General"),
    ("SECRETARY OF STATE", "Secretary of State"), ("STATE TREASURER", "Treasurer"),
    ("STATE AUDITOR", "Auditor"), ("COMMISSIONER OF PUBLIC LANDS", "Commissioner of Public Lands"),
    ("SUPERINTENDENT OF PUBLIC INSTRUCTION", "Superintendent of Public Instruction"),
    ("INSURANCE COMMISSIONER", "Insurance Commissioner"), ("PUBLIC LANDS COMMISSIONER", "Commissioner of Public Lands"),
    ("STATE SENATOR", "State Senate"), ("STATE REPRESENTATIVE", "State House"),
]
def map_office(o):
    u = (o or "").upper().strip()
    for k, v in OFFICE_MAP:
        if u == k or u.startswith(k): return v
    return None

# PDC 'code' (contributing entity type, as published in words) -> bucket
BUCKET = {"INDIVIDUAL": "individuals", "BUSINESS": "pacs_orgs", "POLITICAL ACTION COMMITTEE": "pacs_orgs",
          "UNION": "pacs_orgs", "PARTY": "party", "BONA FIDE PARTY": "party", "MINOR PARTY": "party",
          "CAUCUS": "party", "SELF": "self", "ANONYMOUS": "other", "OTHER": "other", "LOW-COST FUNDRAISER": "other"}
def bucket(code):
    return BUCKET.get((code or "").upper().strip(), "other")
# contributor names are requested only for these organization codes (never Individual/Self/Anonymous)
ORG_CODES = ("Business", "Political Action Committee", "Union", "Party", "Bona Fide Party", "Minor Party", "Caucus", "Other")
PLACEHOLDER = re.compile(r"^(MISC|MISCELLANEOUS|ANONYMOUS|UNITEMIZED|SMALL CONTRIB|VARIOUS|NONE|N/?A|UNKNOWN|CASH)\b", re.I)
PERSONISH = re.compile(r"^[A-Z][A-Z.'-]*(,)?( [A-Z][A-Z.'-]*){1,2}$", re.I)
ORG_WORDS = re.compile(r"\b(PAC|COMMITTEE|CMTE|INC|LLC|L\.L\.C|UNION|ASSOCIATION|ASSN|ASS'N|PARTY|CORP|CORPORATION|CO\.|COMPANY|FUND|COUNCIL|FEDERATION|CAUCUS|LOCAL|TRIBE|TRIBAL|NATION|INDIANS|COALITION|ALLIANCE|LEAGUE|SOCIETY|GROUP|PARTNERS|LLP|LP|PLLC|PS|FOUNDATION|INSTITUTE|BROTHERHOOD|GUILD|CHAMBER|ORGANIZATION|DEMOCRATS|REPUBLICANS|DISTRICT|WORKERS|TEAMSTERS|EMPLOYEES|NURSES|TEACHERS|BANK|CREDIT UNION|ENTERPRISES|HOLDINGS|SERVICES|CLUB|CENTER|CORP\.|INC\.)\b", re.I)

def surname(filed):
    m = re.search(r"\(([^)]*)\)", filed)
    words = re.sub(r"\b(JR|SR|II|III|IV)\b\.?", "", (m.group(1) if m else filed), flags=re.I).replace(",", " ").split()
    return words[-1].upper() if words else ""

def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    probe = "--probe" in sys.argv
    today = time.strftime("%Y-%m-%d", time.gmtime())
    base = ("type = 'Candidate' AND receipt_date >= '%sT00:00:00' AND receipt_date <= '%sT23:59:59'" % (CYCLE_FROM, today))

    # what offices / types exist in the cycle (no personal data)
    offs = q("SELECT office, jurisdiction_type, count(*) AS n, sum(amount) AS amt WHERE %s GROUP BY office, jurisdiction_type ORDER BY n DESC" % base)
    print("offices in cycle (candidate committees):")
    for r in offs[:60]: print("  ", r.get("office"), "|", r.get("jurisdiction_type"), r.get("n"), r.get("amt"))
    for r in q("SELECT type, count(*) AS n WHERE receipt_date >= '%sT00:00:00' GROUP BY type" % CYCLE_FROM): print("  type:", r)
    for r in q("SELECT origin, cash_or_in_kind, code, count(*) AS n, sum(amount) AS amt WHERE %s GROUP BY origin, cash_or_in_kind, code ORDER BY n DESC" % base)[:60]:
        print("  origin/kind/code:", r.get("origin"), r.get("cash_or_in_kind"), r.get("code"), r.get("n"), r.get("amt"))
    for r in q("SELECT origin, code, count(*) AS n, sum(amount) AS amt WHERE %s AND upper(description) like '%%LOAN%%' GROUP BY origin, code" % base):
        print("  loan-described:", r)

    wanted = sorted({r["office"] for r in offs if r.get("office") and map_office(r["office"])})
    print("offices kept:", wanted)
    if not wanted: sys.exit("no matching offices")
    inlist = ", ".join("'%s'" % o.replace("'", "''") for o in wanted)
    # loans (reported as contributions while unpaid) are excluded by their description
    W = base + " AND office in (%s) AND (description IS NULL OR upper(description) NOT LIKE '%%LOAN%%')" % inlist
    if probe: return

    filers = q("SELECT committee_id, filer_id, filer_name, office, legislative_district, party, election_year, "
               "sum(amount) AS total, count(*) AS n, max(receipt_date) AS last WHERE %s "
               "GROUP BY committee_id, filer_id, filer_name, office, legislative_district, party, election_year" % W)
    bycode = q("SELECT committee_id, code, sum(amount) AS amt, count(*) AS n WHERE %s GROUP BY committee_id, code" % W)
    codes = ", ".join("'%s'" % c.replace("'", "''") for c in ORG_CODES)
    orgs = q("SELECT committee_id, contributor_name, code, sum(amount) AS amt WHERE %s AND code in (%s) "
             "AND contributor_category = 'Organization' GROUP BY committee_id, contributor_name, code" % (W, codes))
    print("rows: filers", len(filers), "committee/code", len(bycode), "org donor groups", len(orgs))

    F = {}
    through = ""
    for r in filers:
        cid = r["committee_id"]
        f = F.get(cid)
        if f is None:
            f = F[cid] = {"cand": r.get("filer_name", "").strip(), "office": map_office(r.get("office")),
                          "district": (r.get("legislative_district") or None), "committee": r.get("filer_name", "").strip(),
                          "committee_id": cid, "party": r.get("party") or None, "election_year": r.get("election_year"),
                          "filer_id": r.get("filer_id"),
                          "total": 0.0, "n_contrib": 0,
                          "by_type": {"individuals": 0.0, "pacs_orgs": 0.0, "party": 0.0, "self": 0.0, "other": 0.0},
                          "top_groups": [], "src": None}
        f["total"] += float(r.get("total") or 0); f["n_contrib"] += int(r.get("n") or 0)
        through = max(through, (r.get("last") or "")[:10])
    for r in bycode:
        f = F.get(r["committee_id"])
        if f: f["by_type"][bucket(r.get("code"))] += float(r.get("amt") or 0)

    # own-committee transfers: org-coded rows whose name carries the candidate's surname + a campaign word
    groups = {}
    excluded = 0.0
    for r in orgs:
        f = F.get(r["committee_id"])
        if not f: continue
        name = (r.get("contributor_name") or "").strip()
        amt = float(r.get("amt") or 0)
        code = (r.get("code") or "").upper().strip()
        sur = surname(f["cand"])
        if sur and len(sur) > 2 and sur in name.upper() and re.search(r"FRIENDS|ELECT|CAMPAIGN|COMMITTEE|FOR |SURPLUS", name.upper()):
            f["total"] -= amt; f["by_type"][bucket(code)] -= amt; excluded += amt
            continue
        if code == "OTHER" and not ORG_WORDS.search(name): continue   # 'Other' only when clearly an organization
        if code == "BUSINESS" and not ORG_WORDS.search(name) and PERSONISH.match(name): continue  # looks like a person
        if not name or amt <= 0 or PLACEHOLDER.search(name): continue
        groups.setdefault(r["committee_id"], {}).setdefault(name, 0.0)
        groups[r["committee_id"]][name] += amt
    for cid, g in groups.items():
        F[cid]["top_groups"] = [{"n": n, "amt": round(a, 2)} for n, a in sorted(g.items(), key=lambda x: -x[1])[:5]]

    out = []
    for f in F.values():
        f["total"] = round(f["total"], 2)
        if f["total"] <= 0: continue   # net-zero/negative (corrections only) in the cycle
        f["by_type"] = {k: round(v, 2) for k, v in f["by_type"].items()}
        if f["district"]: f["district"] = str(int(f["district"])) if str(f["district"]).isdigit() else f["district"]
        out.append(f)
    out.sort(key=lambda f: (f["office"] or "", int(f["district"]) if (f["district"] or "").isdigit() else 0, -f["total"]))
    doc = {"st": "WA", "source": "Washington Public Disclosure Commission", "src": SRC_PAGE,
           "through": through, "cycle_from": CYCLE_FROM,
           "notes": "All reported cash and in-kind contributions incl. small unitemized receipts (PDC open data; loans excluded, corrections netted); "
                    "candidate committees for legislature and statewide office; PDC: data may not be used for commercial purposes (RCW 42.56.070(9)); no individual donor names included",
           "filers": out}
    os.makedirs(os.path.join(root, "data", "state_money"), exist_ok=True)
    with open(os.path.join(root, "data", "state_money", "WA.json"), "w") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    from collections import Counter
    print("WA filers:", len(out), "through", through, "own-committee transfers excluded:", round(excluded, 2))
    print("by office:", dict(Counter(f["office"] for f in out)))
    print("total raised:", round(sum(f["total"] for f in out), 2))
    tt = {k: round(sum(f["by_type"][k] for f in out), 2) for k in out[0]["by_type"]} if out else {}
    print("by type:", tt)

if __name__ == "__main__":
    main()
