#!/usr/bin/env python3
"""Virginia state campaign money (Virginia Department of Elections CSV files).

Reads the Department of Elections campaign finance CSV directory, downloads the
monthly Report and Schedule A/B files from 2025 on, keeps candidate campaign
committees for statewide and General Assembly offices, and sums the itemized
contributions they received on or after 2025-01-01 (latest amendment of each
report only).

Writes data/state_money/VA.json. Prints only counts, totals, column names and
code tallies: never an individual contributor's name.

Usage: python3 -I scripts/money/va.py <repo_root>
"""
import csv, io, json, os, re, sys, tempfile, time, unicodedata, urllib.parse, urllib.request
from collections import Counter, defaultdict
from html.parser import HTMLParser

PAGE = "https://www.elections.virginia.gov/candidatepac-info/reporting/"
BASE = "https://apps.elections.virginia.gov/SBE_CSV/CF/"
CYCLE_FROM = "2025-01-01"
UA = "where-you-stand-data/1.0 (public campaign finance aggregation)"
csv.field_size_limit(1 << 26)

ORG_WORDS = re.compile(r"\b(PAC|POLITICAL|COMMITTEE|INC|LLC|LLP|PLLC|LP|UNION|ASSN|ASSOCIATION|PARTY|CORP|"
                       r"CORPORATION|CO|COMPANY|FUND|COUNCIL|FEDERATION|CAUCUS|CLUB|COALITION|ALLIANCE|LEAGUE|"
                       r"SOCIETY|INSTITUTE|FOUNDATION|GROUP|PARTNERS|TRUST|BANK|LOCAL|BROTHERHOOD|CHAPTER|"
                       r"ORGANIZATION|ENTERPRISES|HOLDINGS|LTD|FRIENDS|VICTORY|LEADERSHIP|PROJECT|ACTION)\b")
PARTY_RE = re.compile(r"\b(DEMOCRATIC|REPUBLICAN|LIBERTARIAN|GREEN)\b.*\b(PARTY|COMMITTEE|CAUCUS)\b|\bPARTY\b|\bCAUCUS\b")


def log(*a):
    print(*a, flush=True)


def fetch(url, dest=None):
    last = None
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                if dest is None:
                    return r.read().decode("utf-8", "replace")
                with open(dest, "wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                return dest
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last = e
            if i == 0:
                body = e.read()[:400].decode("utf-8", "replace")
                log(f"  HTTP {e.code} server={e.headers.get('Server')} body={' '.join(body.split())[:300]}")
        except Exception as e:  # noqa
            last = e
        log(f"  fetch try {i+1} failed for {url}: {last}")
        time.sleep(5 * (i + 1))
    raise SystemExit(f"fetch failed: {url}: {last}")


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v:
                    self.links.append(v)


def listing(url):
    html = fetch(url)
    if html is None:
        return []
    p = Links(); p.feed(html)
    out = []
    for h in p.links:
        full = urllib.parse.urljoin(url, h)
        if full.startswith(BASE) and full != url and len(full) > len(url):
            out.append(full)
    return sorted(set(out))


def pick(cols, *cands, contains=None):
    low = {c.lower().strip(): c for c in cols}
    for c in cands:
        if c.lower() in low:
            return low[c.lower()]
    if contains:
        for c in cols:
            if all(s in c.lower() for s in contains):
                return c
    return None


def iso(d):
    d = (d or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d)
    if m:
        return m.group(0)
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    if re.fullmatch(r"\d{8}", d):
        return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    return ""


def money(x):
    try:
        return float((x or "0").replace(",", "").replace("$", ""))
    except ValueError:
        return 0.0


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]+", " ", s).split()


def truthy(x):
    return (x or "").strip().lower() in ("true", "1", "y", "yes", "t")


def read_csv(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        rd = csv.DictReader(fh)
        cols = rd.fieldnames or []
        return cols, list(rd)


def office_of(sought, sw, ga):
    s = (sought or "").lower()
    if "house of delegates" in s or "senate of virginia" in s or "member senate" in s:
        ga = True
    if "governor" in s and "lieutenant" in s:
        return "Lieutenant Governor"
    if "governor" in s:
        return "Governor"
    if "attorney general" in s:
        return "Attorney General"
    if "senate" in s and ga:
        return "State Senate"
    if ("house of delegates" in s or "delegate" in s) and ga:
        return "State House"
    if ga:
        return "State Senate" if "senat" in s else "State House"
    if sw:
        return sought.strip() or "Statewide"
    return None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    tmp = tempfile.mkdtemp(prefix="vaelect_")
    top = listing(BASE)
    log("top listing entries:", len(top), [u[len(BASE):] for u in top][-30:])
    folders = []
    for u in top:
        name = u[len(BASE):].strip("/")
        m = re.match(r"(\d{4})[_-]?(\d{2})?", name)
        if m and int(m.group(1)) >= 2025:
            folders.append(u if u.endswith("/") else u + "/")
    log("folders 2025+:", [f[len(BASE):] for f in folders])
    if not folders:
        raise SystemExit("no 2025+ folders found in listing")

    reports = {}          # ReportId -> report row
    sched = []            # (kind, row)
    rep_cols = a_cols = None
    for fu in folders:
        files = listing(fu)
        names = {u.rsplit("/", 1)[-1].lower(): u for u in files}
        want = [n for n in names if n in ("report.csv", "schedulea.csv", "scheduleb.csv")]
        if not want:
            log(f"  {fu[len(BASE):]}: files {sorted(names)[:15]}")
        for n in want:
            p = os.path.join(tmp, fu[len(BASE):].strip("/").replace("/", "_") + "_" + n)
            if fetch(names[n], p) is None:
                continue
            cols, rws = read_csv(p)
            os.remove(p)
            if n == "report.csv":
                if rep_cols is None:
                    rep_cols = cols; log("Report columns:", cols)
                rid = pick(cols, "ReportId")
                for r in rws:
                    reports[r[rid].strip()] = r
            else:
                if a_cols is None and n == "schedulea.csv":
                    a_cols = cols; log("ScheduleA columns:", cols)
                if n == "scheduleb.csv" and not any(k == "B" for k, _ in sched[:1]):
                    pass
                for r in rws:
                    sched.append(("A" if n == "schedulea.csv" else "B", r))
        log(f"  {fu[len(BASE):]}: reports so far {len(reports)}, schedule rows so far {len(sched)}")

    rc = rep_cols
    R_id = pick(rc, "ReportId"); R_code = pick(rc, "CommitteeCode"); R_cname = pick(rc, "CommitteeName")
    R_ctype = pick(rc, "CommitteeType"); R_cand = pick(rc, "CandidateName"); R_sw = pick(rc, "IsStateWide")
    R_ga = pick(rc, "IsGeneralAssembly"); R_off = pick(rc, "OfficeSought"); R_dist = pick(rc, "District")
    R_party = pick(rc, "PoliticalParty"); R_start = pick(rc, "StartDate"); R_end = pick(rc, "EndDate")
    R_amc = pick(rc, "AmendmentCount"); R_fil = pick(rc, "FilingDate", "SubmittedDate")
    ctype_ct = Counter(r.get(R_ctype, "") for r in reports.values())
    log("committee types:", dict(ctype_ct.most_common()))

    # keep the latest amendment for each committee + period
    best = {}
    for rid, r in reports.items():
        key = (r.get(R_code, "").strip(), iso(r.get(R_start)), iso(r.get(R_end)))
        val = (int(re.sub(r"\D", "", r.get(R_amc) or "") or 0) if R_amc else 0, r.get(R_fil, "") if R_fil else "",
               int(re.sub(r"\D", "", rid) or 0))
        if key not in best or val > best[key][0]:
            best[key] = (val, rid)
    keep = {v[1] for v in best.values()}
    log(f"reports total {len(reports)}, latest versions kept {len(keep)}")

    comm = {}  # committee code -> info
    off_ct = Counter()
    for rid in keep:
        r = reports[rid]
        if "candidate" not in (r.get(R_ctype) or "").lower():
            continue
        off = office_of(r.get(R_off), truthy(r.get(R_sw)), truthy(r.get(R_ga)))
        off_ct[(r.get(R_off) or "").strip()] += 1
        if not off:
            continue
        code = r.get(R_code, "").strip()
        dist = (r.get(R_dist) or "").strip() if R_dist else ""
        dm = re.search(r"\d+", dist)
        c = comm.setdefault(code, {})
        prev = c.get("_end", "")
        if iso(r.get(R_end)) >= prev:
            c.update({"cand": (r.get(R_cand) or "").strip(), "committee": (r.get(R_cname) or "").strip(),
                      "office": off, "district": str(int(dm.group(0))) if (dm and off in ("State Senate", "State House")) else None,
                      "party": (r.get(R_party) or "").strip() or None, "_end": iso(r.get(R_end))})
    log("office sought (candidate committees):", dict(off_ct.most_common(25)))
    log("target candidate committees:", len(comm))
    own_names = defaultdict(set)
    for code, c in comm.items():
        own_names[" ".join(norm(c["cand"]))].add(" ".join(norm(c["committee"])))

    ac = a_cols
    A_rid = pick(ac, "ReportId"); A_first = pick(ac, "FirstName"); A_last = pick(ac, "LastOrCompanyName")
    A_ind = pick(ac, "IsIndividual"); A_dt = pick(ac, "TransactionDate"); A_amt = pick(ac, "Amount")
    if not all([A_rid, A_last, A_dt, A_amt]):
        raise SystemExit("ScheduleA columns not as expected")
    agg = defaultdict(lambda: {"total": 0.0, "n": 0, "by": Counter(), "groups": defaultdict(float), "gname": {}})
    latest, skipped, kinds, ind_ct = "", Counter(), Counter(), Counter()
    today = time.strftime("%Y-%m-%d")
    for kind, r in sched:
        rid = (r.get(A_rid) or "").strip()
        if rid not in keep:
            skipped["not_latest_or_unknown_report"] += 1; continue
        rep = reports[rid]
        code = rep.get(R_code, "").strip()
        if code not in comm:
            continue
        d = iso(r.get(A_dt))
        if not d or d < CYCLE_FROM:
            continue
        amt = money(r.get(A_amt))
        kinds[kind] += 1
        c = comm[code]
        ind_raw = (r.get(A_ind) or "").strip() if A_ind else ""
        ind_ct[ind_raw] += 1
        last = (r.get(A_last) or "").strip()
        first = (r.get(A_first) or "").strip() if A_first else ""
        is_ind = truthy(ind_raw) if ind_raw else None
        cand_n = norm(c["cand"])
        if is_ind:
            if norm(last) and cand_n and norm(last)[-1:] == cand_n[-1:] and norm(first)[:1] == cand_n[:1]:
                cat = "self"
            else:
                cat = "individuals"
            gname = None
        else:
            nm = last if not first else f"{first} {last}"
            nn = " ".join(norm(nm))
            if nn in own_names.get(" ".join(cand_n), set()) or nn == " ".join(cand_n):
                cat, gname = "self", None
            elif is_ind is False:
                cat = "party" if PARTY_RE.search(nn) else "pacs_orgs"; gname = nm
            else:
                cat = "other"; gname = nm if ORG_WORDS.search(nn) else None
        if d > latest and d <= today:
            latest = d
        a = agg[code]
        a["total"] += amt; a["n"] += 1; a["by"][cat] += amt
        if gname:
            gk = " ".join(norm(gname))
            a["groups"][gk] += amt
            a["gname"].setdefault(gk, gname)
    log("schedule kinds:", dict(kinds), "IsIndividual values:", dict(ind_ct), "skipped:", dict(skipped))

    out = []
    for code, a in agg.items():
        c = comm[code]
        tops = sorted(a["groups"].items(), key=lambda kv: -kv[1])[:5]
        out.append({"cand": c["cand"], "office": c["office"], "district": c["district"], "committee": c["committee"],
                    "committee_id": code, "party": c["party"], "total": round(a["total"], 2), "n_contrib": a["n"],
                    "by_type": {k: round(a["by"].get(k, 0.0), 2) for k in ("individuals", "pacs_orgs", "party", "self", "other")},
                    "top_groups": [{"n": a["gname"][k], "amt": round(v, 2)} for k, v in tops if v > 0],
                    "src": None})
    out.sort(key=lambda x: (x["office"], int(x["district"]) if (x["district"] or "").isdigit() else 0, -x["total"]))
    doc = {"st": "VA", "source": "Virginia Department of Elections", "src": PAGE, "through": latest,
           "cycle_from": CYCLE_FROM,
           "notes": "Itemized contributions (Schedule A over $100, Schedule B in-kind) on the latest version of each report; unitemized small gifts and loans excluded.",
           "filers": out}
    od = os.path.join(root, "data", "state_money"); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "VA.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    log(f"SUMMARY filers={len(out)} through={latest} total=${sum(x['total'] for x in out):,.0f} contribs={sum(x['n_contrib'] for x in out)}")
    log("by office:", dict(Counter(x["office"] for x in out)))


if __name__ == "__main__":
    main()
