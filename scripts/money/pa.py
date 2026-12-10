#!/usr/bin/env python3
"""Pennsylvania state candidate money from the Department of State campaign finance full export.

Official page: https://www.pa.gov/agencies/dos/resources/voting-and-elections-resources/campaign-finance-data
Read Me (file layouts): .../campaign-finance-data/readme-cf-data.txt
Report form (section meanings): DSEB-502 - Schedule I Part A/C = from political committees,
Part B/D = all other contributions, Schedule II Part F/G = in-kind; Part E (other receipts:
refunds, interest) is a separate receipt file and is not counted.

Writes data/state_money/PA.json. Python 3 standard library only. Contributor names are only
kept for organizations / committees; individual (person) names are never stored or printed.

Usage: python3 -I scripts/money/pa.py <repo_root>
"""
import csv
import datetime as dt
import html
import io
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.request
import zipfile
from collections import Counter, defaultdict

PAGE = "https://www.pa.gov/agencies/dos/resources/voting-and-elections-resources/campaign-finance-data"
ZIP = "https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/campaign-finance/campaign-finance-data/{y}.zip"
CYCLE_FROM = dt.date(2025, 1, 1)

FILER_COLS = "CampaignfinanceID,FILERID,EYEAR,SubmittedDate,CYCLE,AMMEND,TERMINATE,FILERTYPE,FILERNAME,OFFICE,DISTRICT,PARTY,ADDRESS1,ADDRESS2,CITY,STATE,ZIPCODE,COUNTY,PHONE,BEGINNING,MONETARY,INKIND".split(",")
CONTRIB_COLS = "CampaignFinanceID,FilerID,EYEAR,SubmittedDate,CYCLE,Section,CONTRIBUTOR,ADDRESS1,ADDRESS2,CITY,STATE,ZIPCODE,OCCUPATION,ENAME,EADDRESS1,EADDRESS2,ECITY,ESTATE,EZIPCODE,CONTDATE1,CONTAMT1,CONTDATE2,CONTAMT2,CONTDATE3,CONTAMT3,CONTDESC".split(",")

OFFICES = {"GOV": "Governor", "LTG": "Lieutenant Governor", "ATT": "Attorney General",
           "AUD": "Auditor General", "TRE": "Treasurer", "STS": "State Senate", "STH": "State House"}
COMMITTEE_SECTIONS = {"IA", "IC"}
OTHER_SECTIONS = {"IB", "ID"}
INKIND_SECTIONS = {"IIF", "IIG"}

ORG_WORDS = re.compile(
    r"\b(pac|political action|committee|comm|cmte|inc|llc|llp|pllc|union|local|association|assn|assoc|party|"
    r"corp|corporation|co|company|fund|council|federation|club|league|coalition|society|institute|partners|"
    r"group|trust|foundation|alliance|caucus|democrats|republicans|chapter|brotherhood|guild|holdings|"
    r"enterprises|ltd|lp|pc|bank|friends of|citizens for|people for|victory|ibew|afscme|seiu|ufcw|teamsters)\b", re.I)
PARTY_RE = re.compile(r"\bparty\b|\b(democratic|republican)\b.*\bcommittee\b|\bcommittee\b.*\b(democratic|republican)\b", re.I)
CAND_COMM_RE = re.compile(
    r"\b(friends of|friends for|for pa|for pennsylvania|for rep|for state|for senate|for house|for governor|for lt|"
    r"for lieutenant|committee to (re )?elect|citizens for|people for|elect|campaign|supporters of|for philly|"
    r"for philadelphia|4pa|4 pa|for pa\d+|for \d+)\b")
NON_CAND_RE = re.compile(
    r"\b(pac|political action|party|cope|union|assn|association|inc|federation|council|committee|blue|red|caucus|"
    r"fund|chamber|coalition|alliance|league)\b")
OWN_RE = re.compile(r"\b(friends|committee|for|elect|campaign|citizens|people)\b")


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


SUFFIX = {"jr", "sr", "ii", "iii", "iv", "esq", "hon", "honorable", "dr", "mr", "mrs", "ms"}


def surname(full):
    """Candidate surname from 'First M Last' or 'Last, First'."""
    full = (full or "").strip()
    if "," in full:
        head = full.split(",")[0]
        toks = [t for t in norm(head).split() if t not in SUFFIX]
        if toks:
            return " ".join(toks)
    toks = [t for t in norm(full).split() if t not in SUFFIX]
    return toks[-1] if toks else ""


def has_phrase(hay, needle):
    return bool(needle) and re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", hay) is not None


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    if len(s) >= 8 and s[:8].isdigit():
        try:
            return dt.datetime.strptime(s[:8], "%Y%m%d").date()
        except ValueError:
            pass
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p", "%Y-%m-%d %H:%M:%S", "%m/%d/%y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return dt.date(int(m[3]), int(m[1]), int(m[2]))
    return None


def money(s):
    s = (s or "").replace("$", "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def download(url, dest, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (where-you-stand-data)"})
            with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            return True
        except Exception as e:  # noqa: BLE001
            print(f"  retry {i+1} {url.rsplit('/', 1)[-1]} ({type(e).__name__}: {str(e)[:120]})", flush=True)
            time.sleep(10 * (i + 1))
    return False


def read_table(zf, member, cols):
    raw = zf.read(member)
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    first = text.split("\n", 1)[0]
    delim = max([",", "\t", "|"], key=first.count)
    rdr = csv.reader(io.StringIO(text), delimiter=delim)
    rows = list(rdr)
    if not rows:
        return [], delim, False
    header = [h.strip().lower() for h in rows[0]]
    has_header = any(h in ("filerid", "campaignfinanceid", "contributor", "filername") for h in header)
    if has_header:
        names = header
        rows = rows[1:]
    else:
        names = [c.lower() for c in cols]
    out = []
    for r in rows:
        if not r or all(not x.strip() for x in r):
            continue
        out.append({names[i]: (r[i].strip() if i < len(r) else "") for i in range(len(names))})
    return out, delim, has_header


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    today = dt.date.today()
    years = list(range(CYCLE_FROM.year, today.year + 1))
    tmp = tempfile.mkdtemp(prefix="pa_money_")

    filers, contribs, older_filers = [], [], []
    report_zip = {}  # CampaignFinanceID -> zip year whose contribution rows are used (no double counting)
    for y in range(CYCLE_FROM.year - 3, today.year + 1):
        dest = os.path.join(tmp, f"{y}.zip")
        if not download(ZIP.format(y=y), dest):
            print(f"{y}.zip: download failed", flush=True)
            if y in years:
                raise SystemExit(f"could not download {y}.zip")
            continue
        zf = zipfile.ZipFile(dest)
        members = [m for m in zf.namelist() if not m.endswith("/")]
        print(f"{y}.zip: {os.path.getsize(dest):,} bytes; members: {members}", flush=True)
        for m in members:
            low = m.lower().rsplit("/", 1)[-1]
            if "filer" in low:
                rows, delim, hh = read_table(zf, m, FILER_COLS)
                print(f"  {m}: {len(rows)} rows, delim={delim!r}, header={hh}", flush=True)
                if y in years:
                    filers += rows
                else:
                    older_filers += rows  # only used to find each committee's office and district
            elif "contrib" in low and y in years:
                rows, delim, hh = read_table(zf, m, CONTRIB_COLS)
                print(f"  {m}: {len(rows)} rows, delim={delim!r}, header={hh}", flush=True)
                for r in rows:
                    rid = r.get("campaignfinanceid", "")
                    if report_zip.setdefault(rid, y) == y:
                        contribs.append(r)
        os.remove(dest)
    if not filers or not contribs:
        raise SystemExit("missing filer or contribution file")

    def g(r, *keys):
        for k in keys:
            if k in r and r[k] != "":
                return r[k]
        return ""

    # diagnostics without names
    print("FILERTYPE:", Counter(g(r, "filertype") for r in filers).most_common(), flush=True)
    print("OFFICE:", Counter(g(r, "office") for r in filers).most_common(25), flush=True)
    print("Section:", Counter(g(r, "section") for r in contribs).most_common(), flush=True)
    print("CYCLE:", Counter(g(r, "cycle") for r in contribs).most_common(), flush=True)
    print("date samples:", [g(r, "contdate1") for r in contribs[:3]], [g(r, "submitteddate") for r in filers[:2]], flush=True)

    # latest filing per filer / election year / cycle (amendments replace earlier versions)
    best = {}
    finfo = {}
    for r in filers:
        rid = g(r, "campaignfinanceid")
        fid = g(r, "filerid")
        key = (fid, g(r, "eyear"), g(r, "cycle"))
        sd = parse_date(g(r, "submitteddate")) or dt.date(1900, 1, 1)
        rank = (sd, rid.zfill(12))
        if key not in best or rank > best[key][0]:
            best[key] = (rank, rid)
        prev = finfo.get(fid)
        if prev is None or rank > prev["_rank"]:
            finfo[fid] = {"_rank": rank, "type": g(r, "filertype"), "name": g(r, "filername"),
                          "office": "", "district": "", "party": g(r, "party")}
    # office / district: latest filing that states one (current years first, then the three before)
    seen_office = {}
    for r in filers + older_filers:
        fid, off = g(r, "filerid"), g(r, "office").upper()
        if fid not in finfo or not off:
            continue
        sd = parse_date(g(r, "submitteddate")) or dt.date(1900, 1, 1)
        if fid not in seen_office or sd > seen_office[fid][0]:
            seen_office[fid] = (sd, off, g(r, "district"), g(r, "party"))
    for fid, (_, off, dist, party) in seen_office.items():
        finfo[fid]["office"], finfo[fid]["district"] = off, dist
        finfo[fid]["party"] = finfo[fid]["party"] or party
    print(f"filers with an office from current-year filings: "
          f"{len({g(r, 'filerid') for r in filers if g(r, 'office')})}; from any year: {len(seen_office)}", flush=True)
    keep_reports = {v[1] for v in best.values()}
    targets = {fid: f for fid, f in finfo.items() if f["office"] in OFFICES}
    print(f"filers: {len(finfo)} distinct; reports kept {len(keep_reports)} of {len(filers)}; "
          f"state-office filers {len(targets)} by type {Counter(f['type'] for f in targets.values())}", flush=True)

    # names of all filers per office/district: used to drop transfers between a candidate's own committees
    seat_comms = defaultdict(set)   # committee (non-candidate) filer names per seat
    seat_cands = defaultdict(set)   # candidate filer names per seat
    for f in targets.values():
        (seat_cands if f["type"] == "1" else seat_comms)[(f["office"], f["district"].lstrip("0"))].add(norm(f["name"]))

    # a committee's candidate: the candidate filer for the same seat whose surname (else first name) is in its name
    def first_name(full):
        full = (full or "").strip()
        toks = [t for t in norm(full.split(",", 1)[1] if "," in full else full).split() if t not in SUFFIX]
        return toks[0] if toks else ""

    cand_of = {}
    for fid, f in list(targets.items()):
        if f["type"] == "1":
            cand_of[fid] = f["name"]
            continue
        cn = norm(f["name"])
        seat = (f["office"], f["district"].lstrip("0"))
        same = [c for c in targets.values() if c["type"] == "1" and (c["office"], c["district"].lstrip("0")) == seat]
        opts = {c["name"] for c in same if surname(c["name"]) and has_phrase(cn, surname(c["name"]))}
        if not opts:
            compact = cn.replace(" ", "")
            opts = {c["name"] for c in same if len(first_name(c["name"])) >= 4 and
                    (has_phrase(cn, first_name(c["name"])) or compact.startswith(first_name(c["name"])))}
        cand_of[fid] = opts.pop() if len(opts) == 1 else None
        if cand_of[fid] is None and NON_CAND_RE.search(cn) and not CAND_COMM_RE.search(cn):
            del targets[fid]  # a PAC / party / group committee that lists an office, not a candidate committee
    print(f"candidate committees after dropping group committees: {len(targets)}", flush=True)

    out = {}
    nooff = Counter()
    latest = None
    dropped_reports = dropped_own = 0
    for r in contribs:
        fid = g(r, "filerid")
        f = targets.get(fid)
        if f is None:
            fi = finfo.get(fid)
            if fi and not fi["office"] and fi["type"] == "2" and g(r, "campaignfinanceid") in keep_reports:
                nooff[fid] += sum(money(g(r, k)) for k in ("contamt1", "contamt2", "contamt3"))
            continue
        if g(r, "campaignfinanceid") not in keep_reports:
            dropped_reports += 1
            continue
        sec = g(r, "section").upper().replace(" ", "")
        name = html.unescape(g(r, "contributor"))
        nn = norm(name)
        seat = (f["office"], f["district"].lstrip("0"))
        last = surname(f["name"])
        own = nn in seat_comms[seat] or nn == norm(f["name"])
        is_org = bool(ORG_WORDS.search(name))
        is_self = (not is_org) and (nn in seat_cands[seat] or (
            bool(last) and has_phrase(nn, last) and set(norm(f["name"]).split()[:1]) <= set(nn.split())))
        if own and nn in seat_cands[seat]:
            own = False  # the candidate's own money to their committee
        for d_k, a_k in (("contdate1", "contamt1"), ("contdate2", "contamt2"), ("contdate3", "contamt3")):
            amt = money(g(r, a_k))
            if amt <= 0:
                continue
            d = parse_date(g(r, d_k))
            if d is None or d < CYCLE_FROM or d > today:
                continue
            if own:
                dropped_own += 1
                continue
            if sec in COMMITTEE_SECTIONS:
                bucket = "party" if PARTY_RE.search(name) else "pacs_orgs"
            elif sec in OTHER_SECTIONS or sec in INKIND_SECTIONS:
                if is_self:
                    bucket = "self"
                elif is_org:
                    bucket = "party" if PARTY_RE.search(name) else "pacs_orgs"
                else:
                    bucket = "individuals"
            else:
                bucket = "other"
            e = out.get(fid)
            if e is None:
                dist = f["district"].lstrip("0") or None
                e = out[fid] = {
                    "cand": cand_of.get(fid) or f["name"], "office": OFFICES[f["office"]],
                    "district": dist if f["office"] in ("STS", "STH") else None,
                    "committee": f["name"], "committee_id": fid, "party": f["party"] or None,
                    "total": 0.0, "n_contrib": 0,
                    "by_type": {"individuals": 0.0, "pacs_orgs": 0.0, "party": 0.0, "self": 0.0, "other": 0.0},
                    "top_groups": [], "src": None, "_g": {}, "_type": f["type"],
                }
            e["total"] += amt
            e["n_contrib"] += 1
            e["by_type"][bucket] += amt
            if bucket in ("pacs_orgs", "party") and (sec in COMMITTEE_SECTIONS or is_org):
                if not (has_phrase(nn, last) and OWN_RE.search(nn)) and not person_like(name):
                    gg = e["_g"].setdefault(nn, {"n": name.strip(), "amt": 0.0})
                    gg["amt"] += amt
            if latest is None or d > latest:
                latest = d
    print(f"rows from superseded reports skipped: {dropped_reports}; own-committee transfers skipped: {dropped_own}", flush=True)

    # committees that never state an office cannot be placed on a seat; list the biggest (committee names only)
    cc = [(fid, a) for fid, a in nooff.most_common() if CAND_COMM_RE.search(norm(finfo[fid]["name"]))]
    print(f"candidate-style committees with no office on any filing: {len(cc)}, ${sum(a for _, a in cc):,.0f}", flush=True)
    for fid, a in cc[:40]:
        print(f"  no office: {fid} {finfo[fid]['name']!r} ${a:,.0f}", flush=True)

    filers_out = []
    for e in out.values():
        top = sorted(e.pop("_g").values(), key=lambda x: -x["amt"])[:5]
        e["top_groups"] = [{"n": x["n"], "amt": round(x["amt"], 2)} for x in top]
        ftype = e.pop("_type")
        if ftype == "1":
            e["committee"] = None
        e["total"] = round(e["total"], 2)
        e["by_type"] = {k: round(v, 2) for k, v in e["by_type"].items()}
        if e["total"] > 0:
            filers_out.append(e)
    filers_out.sort(key=lambda e: (e["office"], int(e["district"]) if (e["district"] or "").isdigit() else 0, -e["total"]))

    doc = {
        "st": "PA", "source": "Pennsylvania Department of State", "src": PAGE,
        "through": latest.isoformat() if latest else None, "cycle_from": CYCLE_FROM.isoformat(),
        "notes": ("Itemized contributions only (over $50; Schedule I Parts A-D and in-kind Parts F-G) received since "
                  "2025-01-01 on the latest version of each report; other receipts (refunds, interest) and transfers "
                  "between a candidate's own committees excluded."),
        "filers": filers_out,
    }
    path = os.path.join(root, "data", "state_money", "PA.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    oc = Counter(e["office"] for e in filers_out)
    print(f"through {doc['through']}; filers written {len(filers_out)}; by office {dict(oc)}; "
          f"total ${sum(e['total'] for e in filers_out):,.0f}", flush=True)
    bt = Counter()
    for e in filers_out:
        for k, v in e["by_type"].items():
            bt[k] += v
    print("by type:", {k: round(v) for k, v in bt.items()})


if __name__ == "__main__":
    main()
