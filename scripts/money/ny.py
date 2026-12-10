#!/usr/bin/env python3
"""New York state candidate money from the NYS Board of Elections open data on data.ny.gov.

Datasets (published by the New York State Board of Elections, no app token used):
  - Campaign Finance Filer Data: Beginning 1974          https://data.ny.gov/d/7x2g-h32p
  - Campaign Finance Disclosure Reports Contributions     https://data.ny.gov/d/4j2b-6a2j

Writes data/state_money/NY.json. Python 3 standard library only.
Individual (person) contributor names are never requested, stored or printed: the
contribution queries only ever select the entity-name column for non-individual
contributor types, and aggregate everything else on the server.

Usage: python3 -I scripts/money/ny.py <repo_root>
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

BASE = "https://data.ny.gov/resource/"
FILERS = "7x2g-h32p"
CONTRIB = "4j2b-6a2j"
SRC = "https://data.ny.gov/d/4j2b-6a2j"
CYCLE_FROM = "2025-01-01"
PAGE = 50000

OFFICES = {
    "State Senator": "State Senate",
    "Member of Assembly": "State House",
    "Governor": "Governor",
    "Lt. Governor": "Lieutenant Governor",
    "Attorney General": "Attorney General",
    "State Comptroller": "Comptroller",
}
CAND_COMMITTEE_TYPES = ("Authorized Single Candidate Committee", "Public Campaign Finance Committee")
SCHEDS = ("A", "B", "C", "D", "G")  # monetary A/B/C, in-kind D, transfers-in G (party only)

INDIV_TYPES = {"Individual", "Candidate Family Member"}
SELF_TYPES = {"Candidate/Candidate Spouse"}
ORG_TYPES = {
    "Political Action Committee (PAC)", "Political Committee", "Committee", "Corporation",
    "Professional/Limited Liability Company (PLLC/LLC)", "Partnership including LLPs", "Union",
    "Association", "Sole Proprietorship",
}
NO_NAME_TYPES = INDIV_TYPES | SELF_TYPES | {"Unitemized"}

ORG_WORDS = re.compile(
    r"\b(pac|committee|comm|inc|llc|l\.l\.c|llp|pllc|union|local|association|assn|party|corp|corporation|"
    r"co|company|fund|council|federation|club|league|coalition|society|institute|partners|group|trust|"
    r"foundation|alliance|caucus|democrats|republicans|chapter|brotherhood|guild|holdings|enterprises|"
    r"ltd|lp|pc|na|bank)\b", re.I)
PARTY_RE = re.compile(r"\b(democratic|republican|working families|conservative|libertarian|green)\b.*\b(committee|party)\b|\bparty\b", re.I)


def get(dataset, params, tries=6):
    url = BASE + dataset + ".json?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "where-you-stand-data/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            print(f"  retry {i+1} ({type(e).__name__}: {str(e)[:120]})", flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit("data.ny.gov request failed: " + dataset)


def get_all(dataset, params):
    out, off = [], 0
    while True:
        p = dict(params, **{"$limit": PAGE, "$offset": off})
        rows = get(dataset, p)
        out.extend(rows)
        if len(rows) < PAGE:
            return out
        off += PAGE


ORG_STRONG = re.compile(
    r"\b(pac|political|action|committee|cmte|comm|inc|incorporated|llc|llp|pllc|lp|ltd|pc|corp|corporation|company|co|"
    r"union|local|lcl|association|assn|assoc|party|fund|council|federation|club|league|coalition|society|institute|"
    r"partners|partnership|group|foundation|alliance|caucus|democrats|dems|republicans|gop|chapter|brotherhood|guild|"
    r"holdings|enterprises|bank|friends|citizens|people|victory|cope|afl|cio|ibew|afscme|seiu|ufcw|teamsters|iupat|"
    r"iatse|uaw|cwa|nysut|psea|workers|employees|services|carpenters|laborers|electrical|electricians|engineers|"
    r"realtors|physicians|medical|health|healthcare|hospital|energy|gas|oil|insurance|properties|management|"
    r"consulting|construction|development|capital|investments|associates|solutions|systems|international|"
    r"industries|trades|organization|campaign|elect|leadership|future|progress|progressive|majority|government|"
    r"america|american|national|pennsylvania|york|nys|state|county|city|network|project|for|of|the|benevolent|"
    r"officers|police|firefighters|teachers|nurses|law|attorneys|firm|realty|group|media|design|technologies|"
    r"distributors|automotive|motors|restaurant|inn|farms|agency|advisors|strategies|affairs|pba|dscc|dacc|srcc|"
    r"hdcc|sdcc|actblue|winred|emily|steamfitters|plumbers|pipefitters|ironworkers|bricklayers|sheet|metal)\b", re.I)
PERSON_HINT = re.compile(r"\b(living trust|revocable trust|family trust|trust|estate of|dr|mr|mrs|ms|jr|sr|ii|iii|iv|esq|md)\b\.?", re.I)


def person_like(name):
    """True when a contributor name could be a person's; such names are never published."""
    name = (name or "").strip()
    if PERSON_HINT.search(name):
        return True
    if ORG_STRONG.search(name) or re.search(r"\d", name):
        return False
    toks = re.findall(r"[A-Za-z][A-Za-z.'\-]*", name)
    return len(toks) >= 2


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s.replace("-", " "))
    return " ".join(s.split())


SUFFIX = {"jr", "sr", "ii", "iii", "iv", "v", "esq", "md", "phd", "dr"}


NICK = {
    "patricia": "pat", "thomas": "tom", "robert": "rob bob bobby", "william": "bill will billy", "james": "jim jimmy",
    "joseph": "joe", "michael": "mike", "kathleen": "kathy kath", "katherine": "kathy kate katie", "kathryn": "kathy",
    "christopher": "chris", "daniel": "dan danny", "anthony": "tony", "edward": "ed eddie", "richard": "rich rick dick",
    "steven": "steve", "stephen": "steve", "kenneth": "ken", "matthew": "matt", "andrew": "andy drew",
    "jonathan": "jon", "alexander": "alex", "alexandra": "alex", "samuel": "sam", "nicholas": "nick", "timothy": "tim",
    "gregory": "greg", "ronald": "ron", "donald": "don", "douglas": "doug", "jeffrey": "jeff", "david": "dave",
    "benjamin": "ben", "zachary": "zach", "jacob": "jake", "elizabeth": "liz beth", "margaret": "peggy maggie",
    "deborah": "deb", "jennifer": "jen jenn", "rebecca": "becky", "susan": "sue", "philip": "phil", "phillip": "phil",
    "lawrence": "larry", "charles": "charlie chuck", "frederick": "fred", "gerald": "jerry", "peter": "pete",
    "patrick": "pat", "raymond": "ray", "eugene": "gene", "harold": "harry", "henry": "hank", "abraham": "abe",
    "rajeev": "raj", "jessica": "jess", "vincent": "vince", "joshua": "josh", "nathaniel": "nate", "leonard": "len",
}


REV_NICK = {}
for _full, _nicks in NICK.items():
    for _n in _nicks.split():
        REV_NICK.setdefault(_n, set()).add(_full)

NOT_STATE = re.compile(
    r"\b(supreme|judge|judicial|court|justice|surrogate|council|councilmember|mayor|borough|district attorney|"
    r"sheriff|clerk|town|village|county|legislator|legislature|supervisor|congress|congressional|us senate|for us|"
    r"civil|family court|da)\b")
LEAD_WORDS = {"of", "for", "elect", "reelect", "re", "to", "friends", "committee", "people", "team", "the", "and",
              "citizens", "neighbors", "vote", "re-elect", "support", "with", "keep", "senator", "assemblymember",
              "assemblyman", "assemblywoman", "governor", "comptroller", "general", "attorney", "nys", "ny"}
STATEWIDE = {"Governor", "Lt. Governor", "Attorney General", "State Comptroller"}


def name_parts(full):
    """(given-name tokens incl. nicknames, surname) from 'First M. Last, Jr.'"""
    raw = [t for t in re.split(r"\s+", (full or "").replace(",", " ").strip()) if norm(t) and norm(t) not in SUFFIX]
    if not raw:
        return set(), ""
    last = norm(raw[-1])
    given = set()
    for t in raw[:-1]:
        t = norm(t)
        if len(t) >= 2:
            given.add(t)
            given.update(NICK.get(t, "").split())
            given.update(REV_NICK.get(t, ()))
    return given, last, (norm(raw[0]) if len(raw) > 1 else "")


def has_phrase(hay, needle):
    return bool(needle) and re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", hay) is not None


def has_name(cn, last):
    """surname appears in the normalized committee name (handles O'Mara/OMara, hyphenated names)."""
    if has_phrase(cn, last):
        return True
    compact = last.replace(" ", "")
    if len(compact) >= 3 and compact in cn.split():
        return True
    parts = last.split()
    return len(parts) > 1 and any(len(p) >= 4 and has_phrase(cn, p) for p in parts)


def office_hint(cname):
    n = norm(cname)
    if re.search(r"\b(senate|senator)\b", n):
        return "State Senator"
    if re.search(r"\bassembly\b", n):
        return "Member of Assembly"
    if re.search(r"\bgovernor\b", n) and not re.search(r"\b(lt|lieutenant)\b", n):
        return "Governor"
    if re.search(r"\b(lt|lieutenant)\b", n):
        return "Lt. Governor"
    if re.search(r"\b(attorney general|ag)\b", n):
        return "Attorney General"
    if re.search(r"\bcomptroller\b", n):
        return "State Comptroller"
    return None


def is_party(name):
    return bool(PARTY_RE.search(name or ""))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    today = dt.date.today().isoformat()
    date_where = f"sched_date >= '{CYCLE_FROM}T00:00:00' AND sched_date <= '{today}T23:59:59'"

    # 1) filers: candidates (name/office/district) and state candidate committees
    offs = ",".join("'" + o + "'" for o in OFFICES)
    ctypes = ",".join("'" + c + "'" for c in CAND_COMMITTEE_TYPES)
    filers = get_all(FILERS, {
        "$select": "filer_id,filer_name,filer_type_desc,committee_type_desc,office_desc,district,filer_status,compliance_type_desc",
        "$where": f"filer_type_desc='State' AND (office_desc in({offs}) OR committee_type_desc in({ctypes}))",
        "$order": "filer_id",
    })
    all_cands = [f for f in filers if f.get("office_desc") in OFFICES]
    cands = [f for f in all_cands if f.get("filer_status") == "ACTIVE"]
    comms = {str(f["filer_id"]): f for f in filers if f.get("committee_type_desc") in CAND_COMMITTEE_TYPES}
    print(f"filers: {len(filers)} rows, {len(cands)} active state candidates, {len(comms)} candidate committees", flush=True)

    # 2) server-side totals by filer / contributor type / schedule
    scheds = ",".join("'" + s + "'" for s in SCHEDS)
    base_where = f"{date_where} AND filing_cat_desc='Itemized' AND filing_sched_abbrev in({scheds})"
    agg = get_all(CONTRIB, {
        "$select": "filer_id,cntrbr_type_desc,filing_sched_abbrev,transfer_type_desc,sum(org_amt) as amt,count(*) as n,max(sched_date) as last",
        "$where": base_where,
        "$group": "filer_id,cntrbr_type_desc,filing_sched_abbrev,transfer_type_desc",
        "$order": "filer_id,cntrbr_type_desc,filing_sched_abbrev,transfer_type_desc",
    })
    print(f"aggregate rows: {len(agg)}", flush=True)

    # 3) org names (non-individual types only; entity-name column only)
    excl = ",".join("'" + t + "'" for t in sorted(NO_NAME_TYPES))
    grp = get_all(CONTRIB, {
        "$select": "filer_id,flng_ent_name,cntrbr_type_desc,filing_sched_abbrev,transfer_type_desc,sum(org_amt) as amt",
        "$where": f"{base_where} AND (cntrbr_type_desc IS NULL OR cntrbr_type_desc not in({excl})) AND flng_ent_name IS NOT NULL",
        "$group": "filer_id,flng_ent_name,cntrbr_type_desc,filing_sched_abbrev,transfer_type_desc",
        "$order": "filer_id,flng_ent_name,cntrbr_type_desc,filing_sched_abbrev,transfer_type_desc",
    })
    print(f"organization rows: {len(grp)}", flush=True)

    # link committees -> candidates by surname (and first name / office words to break ties)
    def index(pool):
        idx = {}
        for c in pool:
            given, last, first = name_parts(c.get("filer_name"))
            if last and len(last) >= 2:
                c["_given"], c["_last"], c["_first"] = given, last, first
                idx.setdefault(last, []).append(c)
        return idx

    by_last_all = index(all_cands)
    # non-active records are only used for legislators (old statewide records belong to past races)
    by_last_leg = {k: [c for c in v if c.get("office_desc") in ("State Senator", "Member of Assembly")]
                   for k, v in by_last_all.items()}
    by_last_leg = {k: v for k, v in by_last_leg.items() if v}
    by_last = {k: [c for c in v if c.get("filer_status") == "ACTIVE"] for k, v in by_last_all.items()}
    by_last = {k: v for k, v in by_last.items() if v}
    by_first = {}
    for c in cands:
        if len(c.get("_first", "")) >= 3:
            by_first.setdefault(c["_first"], []).append(c)

    def person(c):
        return (frozenset(c["_given"]), c["_last"])

    def link_one(cn, hint, idx, need_given):
        hits = [c for last, cs in idx.items() if has_name(cn, last) for c in cs]
        if not hits:
            return None, []
        ctoks = set(cn.split())

        def given_hit(c):
            if any(has_phrase(cn, g) for g in c["_given"]):
                return True
            # short forms: Pam / Pamela, Al / Alfred
            return any(len(t) >= 2 and len(g) >= 3 and t[0] == g[0] and (g.startswith(t) or t.startswith(g))
                       for t in ctoks if t not in LEAD_WORDS and t != c["_last"] for g in c["_given"])
        f1 = [c for c in hits if given_hit(c)]
        if f1:
            hits = f1
        elif need_given:
            return None, hits
        else:
            # surname only: reject when another first name stands right before it ("Elect Sandra Lewis")
            def lead_ok(c):
                base = cn.split("  ")[0]  # the name itself, without the digit-split copy
                leads = re.findall(r"(?:^|\s)(\S+)\s+" + re.escape(c["_last"]) + r"(?![a-z0-9])", base)
                return not leads or any(x in LEAD_WORDS or x.isdigit() or any(
                    g.startswith(x) or x.startswith(g) for g in c["_given"] if len(x) >= 2) for x in leads)
            hits = [c for c in hits if lead_ok(c)]
            if not hits:
                return None, []
        if hint:
            f2 = [c for c in hits if c.get("office_desc") == hint]
            if f2:
                hits = f2
        mx = max(len(c["_last"]) for c in hits)  # longest surname match wins (e.g. hyphenated)
        hits = [c for c in hits if len(c["_last"]) == mx]
        people = {person(c) for c in hits}
        if len(people) > 1 and not hint and re.search(r"\bfor (new york|ny)\b", cn):
            # "<Surname> for New York" is the statewide naming style: prefer a statewide candidate
            sw = [c for c in hits if c.get("office_desc") in STATEWIDE]
            if len({person(c) for c in sw}) == 1:
                hits, people = sw, {1}
        if len(people) != 1:
            return None, hits
        return max(hits, key=lambda c: int(c["filer_id"])), hits  # newest registration of that person

    money_by = {}
    for r in agg:
        money_by[str(r["filer_id"])] = money_by.get(str(r["filer_id"]), 0.0) + float(r.get("amt") or 0)
    link, unlinked, ambiguous = {}, [], []
    via_old = 0
    for fid in money_by:
        cm = comms.get(fid)
        if not cm:
            continue
        cn = norm(cm.get("filer_name"))
        split = " ".join(re.sub(r"\d+", " ", cn).split())
        if split != cn:
            cn = cn + "  " + split  # "Kuhl82AD" -> also "kuhl ad" (two spaces mark the copy)
        if NOT_STATE.search(cn):
            continue  # judicial / local / federal committee
        hint = office_hint(cm.get("filer_name"))
        c, hits = link_one(cn, hint, by_last, False)
        if c is None:
            # incumbents whose candidate registration is no longer active: full first + last name required
            c2, hits2 = link_one(cn, hint, by_last_leg, True)
            if c2 is not None:
                c, hits = c2, hits2
                via_old += 1
        if c is None and not hits:
            # first-name committees ("Siela for Senate"): only when one active candidate has that first name
            fh = [x for first, cs in by_first.items() if has_phrase(cn, first) for x in cs]
            if hint:
                fh = [x for x in fh if x.get("office_desc") == hint]
            if len({(x["_first"], x["_last"]) for x in fh}) == 1:
                c = max(fh, key=lambda x: int(x["filer_id"]))
        if c is not None:
            link[fid] = c
        elif hits:
            ambiguous.append((fid, hits))
        else:
            unlinked.append(fid)
    print(f"linked through a non-active candidate record: {via_old}", flush=True)
    print(f"committees with money: {sum(1 for f in money_by if f in comms)}, linked {len(link)}, "
          f"no surname match {len(unlinked)}, ambiguous {len(ambiguous)}", flush=True)
    # committee and candidate names are public filer names (no contributor names here)
    for fid in sorted(unlinked, key=lambda x: -money_by[x])[:40]:
        print(f"  unlinked {fid} {comms[fid].get('filer_name')!r} ${money_by[fid]:,.0f}", flush=True)
    for fid, hs in sorted(ambiguous, key=lambda x: -money_by[x[0]])[:30]:
        opts = sorted({(c.get('filer_name'), c.get('office_desc'), c.get('district'), c.get('filer_status')) for c in hs})[:6]
        print(f"  ambiguous {fid} {comms[fid].get('filer_name')!r} ${money_by[fid]:,.0f} -> {opts}", flush=True)

    # build filer entries
    out = {}
    latest = ""
    for r in agg:
        fid = str(r["filer_id"])
        if fid not in link:
            continue
        sched = r.get("filing_sched_abbrev")
        ttype = r.get("transfer_type_desc") or ""
        ctype = r.get("cntrbr_type_desc")
        amt = float(r.get("amt") or 0)
        n = int(r.get("n") or 0)
        if sched == "G":
            if not ttype.startswith("Type 1"):
                continue  # transfers between the candidate's own committees etc.
            bucket = "party"
        elif ctype in INDIV_TYPES:
            bucket = "individuals"
        elif ctype in SELF_TYPES:
            bucket = "self"
        elif ctype in ORG_TYPES:
            bucket = "pacs_orgs"
        else:
            bucket = "other"  # Unitemized, Other, missing
        e = out.get(fid)
        if e is None:
            cm, c = comms[fid], link[fid]
            d = (c.get("district") or "").strip().lstrip("0") or None
            e = out[fid] = {
                "cand": " ".join((c.get("filer_name") or "").split()), "office": OFFICES[c["office_desc"]],
                "district": d if OFFICES[c["office_desc"]] in ("State Senate", "State House") else None,
                "committee": " ".join((cm.get("filer_name") or "").split()), "committee_id": fid, "party": None,
                "total": 0.0, "n_contrib": 0,
                "by_type": {"individuals": 0.0, "pacs_orgs": 0.0, "party": 0.0, "self": 0.0, "other": 0.0},
                "top_groups": [], "src": None, "_g": {},
            }
        e["total"] += amt
        e["n_contrib"] += n
        e["by_type"][bucket] += amt
        if r.get("last") and r["last"][:10] > latest:
            latest = r["last"][:10]

    # org totals; move party-named org money into the party bucket
    for r in grp:
        fid = str(r["filer_id"])
        e = out.get(fid)
        if e is None:
            continue
        name = html.unescape(r.get("flng_ent_name") or "").strip()
        ctype = r.get("cntrbr_type_desc")
        sched = r.get("filing_sched_abbrev")
        ttype = r.get("transfer_type_desc") or ""
        amt = float(r.get("amt") or 0)
        if not name or amt <= 0:
            continue
        if sched == "G" and not ttype.startswith("Type 1"):
            continue
        if ctype not in ORG_TYPES and sched != "G" and not ORG_WORDS.search(name):
            continue  # "Other"/unknown type that does not look like an organization
        cand_last = link[fid]["_last"]
        nn = norm(name)
        if norm(e["committee"]) == nn or (has_phrase(nn, cand_last) and re.search(r"\b(friends|committee|for|elect|campaign)\b", nn)):
            continue  # the candidate's own committee
        if sched != "G" and ctype in ORG_TYPES and is_party(name):
            e["by_type"]["pacs_orgs"] -= amt
            e["by_type"]["party"] += amt
        if person_like(name):
            continue  # could be a person's name: kept in the totals, never listed
        key = nn
        g = e["_g"].setdefault(key, {"n": name, "amt": 0.0})
        g["amt"] += amt

    filers_out = []
    for e in out.values():
        g = sorted(e.pop("_g").values(), key=lambda x: -x["amt"])[:5]
        e["top_groups"] = [{"n": x["n"], "amt": round(x["amt"], 2)} for x in g]
        e["total"] = round(e["total"], 2)
        e["by_type"] = {k: round(v, 2) for k, v in e["by_type"].items()}
        if e["total"] > 0:
            filers_out.append(e)
    filers_out.sort(key=lambda e: (e["office"], int(e["district"]) if (e["district"] or "").isdigit() else 0, -e["total"]))

    doc = {
        "st": "NY", "source": "New York State Board of Elections (via data.ny.gov)", "src": SRC,
        "through": latest or None, "cycle_from": CYCLE_FROM,
        "notes": ("Itemized-report contributions (Schedules A-D incl. in-kind, plus party/constituted committee transfers) "
                  "received since 2025-01-01 by state candidate committees; 24-hour notices excluded; lump-sum unitemized "
                  "receipts counted under other; committees linked to candidates by name."),
        "filers": filers_out,
    }
    path = os.path.join(root, "data", "state_money", "NY.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    # summary (no individual names)
    from collections import Counter
    oc = Counter(e["office"] for e in filers_out)
    tot = sum(e["total"] for e in filers_out)
    print(f"through {doc['through']}; filers written: {len(filers_out)}; by office: {dict(oc)}; total ${tot:,.0f}")
    bt = Counter()
    for e in filers_out:
        for k, v in e["by_type"].items():
            bt[k] += v
    print("by type:", {k: round(v) for k, v in bt.items()})


if __name__ == "__main__":
    main()
