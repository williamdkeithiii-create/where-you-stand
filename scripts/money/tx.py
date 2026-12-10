#!/usr/bin/env python3
"""Texas state campaign money (Texas Ethics Commission downloadable database).

Downloads the TEC's nightly bulk CSV zip, keeps candidate/officeholder (COH)
filers for statewide executive and legislative offices, and sums the itemized
contributions they received on or after 2025-01-01.

Writes data/state_money/TX.json. Prints only counts, totals, column names and
code tallies: never an individual contributor's name.

Usage: python3 -I scripts/money/tx.py <repo_root>
"""
import csv, io, json, os, re, sys, tempfile, time, unicodedata, urllib.request, zipfile
from collections import Counter, defaultdict

PAGE = "https://www.ethics.texas.gov/data-reports/campaign-finance/downloadable-database/"
ZIP_URL = "https://prd.tecprd.ethicsefile.com/public/cf/public/TEC_CF_CSV.zip"
CYCLE_FROM = "2025-01-01"
UA = "where-you-stand-data/1.0 (public campaign finance aggregation)"

OFFICES = {
    "GOVERNOR": "Governor", "LTGOVERNOR": "Lieutenant Governor",
    "ATTYGEN": "Attorney General", "COMPTROLLER": "Comptroller",
    "LANDCOMM": "Land Commissioner", "AGRICOMM": "Agriculture Commissioner", "AGRICULTUR": "Agriculture Commissioner",
    "RRCOMM": "Railroad Commissioner", "SECSTATE": "Secretary of State",
    "SOS": "Secretary of State",
    "STATESEN": "State Senate", "STATEREP": "State House",
}
ORG_WORDS = re.compile(r"\b(PAC|POLITICAL|COMMITTEE|INC|INC\.|LLC|L\.L\.C|LLP|PLLC|LP|UNION|ASS'?N|ASSOCIATION|"
                       r"PARTY|CORP|CORPORATION|CO\.|COMPANY|FUND|COUNCIL|FEDERATION|CAUCUS|CLUB|"
                       r"COALITION|ALLIANCE|LEAGUE|SOCIETY|INSTITUTE|FOUNDATION|GROUP|PARTNERS|TRUST|"
                       r"BANK|LOCAL|BROTHERHOOD|DISTRICT|CHAPTER|ORGANIZATION|ENTERPRISES|HOLDINGS|LTD)\b")
PARTY_RE = re.compile(r"\b(DEMOCRATIC|REPUBLICAN|LIBERTARIAN|GREEN)\b.*\b(PARTY|COMMITTEE|CLUB|CAUCUS|WOMEN)\b|\bPARTY\b|\bCAUCUS\b")


def log(*a):
    print(*a, flush=True)


def download(url, dest):
    last = None
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
                n = 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b); n += len(b)
            log(f"downloaded {n/1e6:.1f} MB")
            return
        except Exception as e:  # noqa
            last = e
            log(f"download try {i+1} failed: {e}")
            time.sleep(10 * (i + 1))
    raise SystemExit(f"download failed: {last}")


def rows(zf, name):
    with zf.open(name) as raw:
        txt = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
        rd = csv.DictReader(txt)
        for r in rd:
            yield r


def header(zf, name):
    with zf.open(name) as raw:
        txt = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
        return next(csv.reader(txt))


def pick(cols, *cands, contains=None):
    low = {c.lower(): c for c in cols}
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
    if re.fullmatch(r"\d{8}", d):
        return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d)
    if m:
        return m.group(0)
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return ""


def money(x):
    try:
        return float((x or "0").replace(",", "").replace("$", ""))
    except ValueError:
        return 0.0


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]+", " ", s).split()


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    tmp = tempfile.mkdtemp(prefix="tec_")
    zpath = os.path.join(tmp, "TEC_CF_CSV.zip")
    download(ZIP_URL, zpath)
    zf = zipfile.ZipFile(zpath)
    names = zf.namelist()
    log("zip files:", ", ".join(f"{n}({zf.getinfo(n).file_size//1_000_000}MB)" for n in names))

    if os.environ.get("TX_DIAG"):
        for n in names:
            if os.path.basename(n).lower() == "cfs-readme.txt":
                with zf.open(n) as fh:
                    for line in fh.read().decode("utf-8", "replace").splitlines():
                        if line.strip():
                            log("README", line.rstrip()[:220])
    # ---------- filers ----------
    fname = next((n for n in names if os.path.basename(n).lower() == "filers.csv"), None)
    if not fname:
        raise SystemExit("filers.csv not found")
    fcols = header(zf, fname)
    log("filers.csv columns:", fcols)
    c_id = pick(fcols, "filerIdent")
    c_type = pick(fcols, "filerTypeCd")
    c_name = pick(fcols, "filerName")
    c_last = pick(fcols, "filerNameLast")
    c_first = pick(fcols, "filerNameFirst")
    c_hold = pick(fcols, "filerHoldOfficeCd")
    c_hold_d = pick(fcols, "filerHoldOfficeDistrict")
    seek_pairs = [(pick(fcols, a), pick(fcols, b)) for a, b in (
        ("filerSeekOfficeCd", "filerSeekOfficeDistrict"),
        ("contestSeekOfficeCd", "contestSeekOfficeDistrict"),
        ("ctaSeekOfficeCd", "ctaSeekOfficeDistrict"))]
    seek_pairs = [(a, b) for a, b in seek_pairs if a]
    c_party = [c for c in fcols if "party" in c.lower()]
    type_ct, office_ct = Counter(), Counter()
    filers = {}
    for r in rows(zf, fname):
        t = (r.get(c_type) or "").strip()
        type_ct[t] += 1
        if t != "COH":
            continue
        hold = (r.get(c_hold) or "").strip() if c_hold else ""
        seek, seek_d = "", ""
        for a, b in seek_pairs:
            v = (r.get(a) or "").strip()
            if v in OFFICES:
                seek, seek_d = v, (r.get(b) or "").strip() if b else ""
                break
        office_ct[hold or "-"] += 1
        if hold in OFFICES:
            off, dist = hold, (r.get(c_hold_d) or "").strip() if c_hold_d else ""
        elif seek in OFFICES:
            off, dist = seek, seek_d
        else:
            continue
        party = ""
        for c in c_party:
            if (r.get(c) or "").strip():
                party = r[c].strip(); break
        nm = (r.get(c_name) or "").strip()
        first = (r.get(c_first) or "").strip() if c_first else ""
        last = (r.get(c_last) or "").strip() if c_last else ""
        disp = f"{first} {last}".strip() or nm
        fid = (r.get(c_id) or "").strip()
        filers[fid] = {"cand": disp, "filed_name": nm, "last": last, "first": first,
                       "office": OFFICES[off], "district": (str(int(dist)) if dist.isdigit() else (dist or None))
                       if OFFICES[off] in ("State Senate", "State House") else None,
                       "committee": nm, "committee_id": fid, "party": party,
                       "hold": hold, "seek": seek,
                       "current": (r.get("filerFilerpersStatusCd") or "").strip() == "CURRENT_OFFICEHOLDER"}
    diag = [x.strip().upper() for x in os.environ.get("TX_DIAG", "").split(",") if x.strip()]
    diag_ids = set()
    if diag:
        for r in rows(zf, fname):
            if (r.get(c_last) or "").strip().upper() in diag and (r.get(c_type) or "") in ("COH", "SPAC", "GPAC"):
                diag_ids.add(r[c_id].strip())
                log("DIAG filer", r[c_id], r[c_type], "|", r[c_name], "| hold", r.get(c_hold), r.get(c_hold_d),
                    "| contest", r.get("contestSeekOfficeCd"), r.get("contestSeekOfficeDistrict"),
                    "| cta", r.get("ctaSeekOfficeCd"), r.get("ctaSeekOfficeDistrict"),
                    "| status", r.get("filerFilerpersStatusCd"), r.get("committeeStatusCd"), r.get("filerEffStopDt"))
    log("filer types:", dict(type_ct.most_common(20)))
    log("COH hold-office codes:", dict(office_ct.most_common(40)))
    log("target COH filers:", len(filers))

    # ---------- covers: drop superseded duplicates if any ----------
    keep_reports = None
    cover_tot = defaultdict(Counter)
    blank_reports = Counter()
    diag_reps = {}
    diag_ct = Counter()
    info_rows = defaultdict(Counter)
    cname = next((n for n in names if os.path.basename(n).lower() == "cover.csv"), None)
    if cname:
        ccols = header(zf, cname)
        log("cover.csv columns:", ccols)
        k_rep = pick(ccols, "reportInfoIdent"); k_fil = pick(ccols, "filerIdent")
        k_form = pick(ccols, "formTypeCd"); k_ps = pick(ccols, "periodStartDt"); k_pe = pick(ccols, "periodEndDt")
        k_rcv = pick(ccols, "receivedDt")
        if all([k_rep, k_fil, k_form, k_ps, k_pe, k_rcv]):
            best = {}
            total_reps = 0
            k_info_c = pick(ccols, "infoOnlyFlag"); k_tot = pick(ccols, "totalContribAmount")
            for r in rows(zf, cname):
                if diag_ids and (r.get(k_fil) or "").strip() in diag_ids and iso(r.get(k_pe)) >= CYCLE_FROM:
                    diag_reps[r[k_rep].strip()] = r[k_fil].strip()
                    log("DIAG cover", r[k_rep], r[k_fil], r[k_form], r.get("filerTypeCd"), iso(r.get(k_ps)), iso(r.get(k_pe)),
                        "tot", r.get(k_tot), "unitem", r.get("unitemizedContribAmount"), "info", r.get(k_info_c),
                        "hold", r.get("filerHoldOfficeCd"), r.get("filerHoldOfficeDistrict"))
                if (r.get(k_fil) or "").strip() not in filers:
                    continue
                total_reps += 1
                if (iso(r.get(k_ps)) >= CYCLE_FROM and k_tot and not (r.get(k_tot) or "").strip()
                        and (r.get(k_info_c) or "").strip() != "Y" and (r.get("noActivityFlag") or "").strip() != "Y"):
                    blank_reports[r[k_fil].strip()] += 1
                if iso(r.get(k_ps)) >= CYCLE_FROM and k_tot:
                    fl = (r.get(k_info_c) or "N").strip() or "N"
                    cover_tot[r[k_fil].strip()][fl] += money(r.get(k_tot))
                key = (r[k_fil].strip(), r[k_form].strip(), r[k_ps].strip(), r[k_pe].strip())
                val = (r[k_rcv].strip(), int(re.sub(r"\D", "", r[k_rep]) or 0), r[k_rep].strip())
                if key not in best or val > best[key]:
                    best[key] = val
            keep_reports = {v[2] for v in best.values()}
            log(f"reports for target filers: {total_reps}, kept latest per period/form: {len(keep_reports)}")

    # ---------- contributions ----------
    cfiles = sorted(n for n in names if re.match(r"contribs_\d+\.csv$", os.path.basename(n).lower()))
    if not cfiles:
        raise SystemExit("no contribs_##.csv files")
    ccols = header(zf, cfiles[0])
    log("contribs columns:", ccols)
    k_fil = pick(ccols, "filerIdent"); k_dt = pick(ccols, "contributionDt"); k_amt = pick(ccols, "contributionAmount")
    k_ptype = pick(ccols, "contributorPersentTypeCd"); k_org = pick(ccols, "contributorNameOrganization")
    k_last = pick(ccols, "contributorNameLast"); k_first = pick(ccols, "contributorNameFirst")
    k_info = pick(ccols, "infoOnlyFlag"); k_rep = pick(ccols, "reportInfoIdent")
    k_sched = pick(ccols, "schedFormTypeCd"); k_cid = pick(ccols, "contributionInfoId")
    if not all([k_fil, k_dt, k_amt, k_ptype]):
        raise SystemExit("contribs columns not as expected")

    agg = defaultdict(lambda: {"total": 0.0, "n": 0, "by": Counter(), "groups": defaultdict(float), "gname": {}})
    sched_ct, ptype_ct, skipped = Counter(), Counter(), Counter()
    seen = set()
    latest = ""
    for fn in cfiles:
        for r in rows(zf, fn):
            fid = (r.get(k_fil) or "").strip()
            if diag_reps:
                rp = (r.get(k_rep) or "").strip()
                if rp in diag_reps:
                    diag_ct[(rp, diag_reps[rp], fid, (r.get(k_info) or "")[:1], (r.get(k_dt) or "")[:4])] += 1
                elif fid in diag_reps.values():
                    diag_ct[("other-report", fid, (r.get(k_info) or "")[:1], (r.get(k_dt) or "")[:4])] += 1
            if fid not in filers:
                continue
            d = iso(r.get(k_dt))
            if not d or d < CYCLE_FROM:
                continue
            if k_info and (r.get(k_info) or "").strip().upper() == "Y":
                skipped["info_only"] += 1
                info_rows[fid]["n"] += 1; info_rows[fid]["amt"] += money(r.get(k_amt))
                continue
            if keep_reports is not None and k_rep and (r.get(k_rep) or "").strip() not in keep_reports:
                skipped["superseded_report"] += 1; continue
            if k_cid:
                key = (fid, r.get(k_rep, ""), r[k_cid])
                if key in seen:
                    skipped["dup"] += 1; continue
                seen.add(key)
            amt = money(r.get(k_amt))
            sched = (r.get(k_sched) or "").strip() if k_sched else ""
            sched_ct[sched] += 1
            pt = (r.get(k_ptype) or "").strip().upper()
            ptype_ct[pt] += 1
            f = filers[fid]
            org = (r.get(k_org) or "").strip() if k_org else ""
            if pt == "INDIVIDUAL":
                ln = norm(r.get(k_last) if k_last else "")
                fn_ = norm(r.get(k_first) if k_first else "")
                if ln and ln == norm(f["last"]) and fn_[:1] == norm(f["first"])[:1]:
                    cat = "self"
                else:
                    cat = "individuals"
                gname = None
            else:
                nm = org or " ".join(x for x in [(r.get(k_first) or "") if k_first else "", (r.get(k_last) or "") if k_last else ""] if x).strip()
                nn = " ".join(norm(nm))
                own = nn and (nn == " ".join(norm(f["filed_name"])) or nn == " ".join(norm(f["cand"])))
                if own:
                    cat = "self"; gname = None
                elif pt == "ENTITY":
                    cat = "party" if PARTY_RE.search(nn) else "pacs_orgs"; gname = nm
                else:
                    cat = "other"
                    gname = nm if ORG_WORDS.search(nn) else None
            if d > latest and d <= time.strftime("%Y-%m-%d"):
                latest = d
            a = agg[fid]
            a["total"] += amt; a["n"] += 1; a["by"][cat] += amt
            if gname:
                gk = " ".join(norm(gname))
                a["groups"][gk] += amt
                a["gname"].setdefault(gk, gname)
    if diag_reps:
        dfil = set(diag_reps.values())
        for extra in ("cont_ss.csv", "cont_t.csv"):
            en = next((n for n in names if os.path.basename(n).lower() == extra), None)
            if not en:
                continue
            log(f"DIAG {extra} columns:", header(zf, en))
            ec = Counter()
            for r in rows(zf, en):
                f_ = (r.get("filerIdent") or "").strip()
                d_ = iso(r.get("contributionDt"))
                if d_ >= CYCLE_FROM:
                    ec["cycle_rows"] += 1
                    if f_ in filers:
                        ec["cycle_rows_target"] += 1
                if f_ in dfil:
                    ec[(f_, d_[:4], (r.get("infoOnlyFlag") or "")[:1])] += 1
            for k, v in sorted(ec.items(), key=str):
                log(f"DIAG {extra}", k, v)
    for k, v in sorted(diag_ct.items()):
        log("DIAG contribs", k, v)
    log("schedule form codes:", dict(sched_ct.most_common()))
    log("contributor type codes:", dict(ptype_ct.most_common()))
    log("skipped:", dict(skipped))

    # QA: compare itemized sums with cover-sheet totals (reports whose period starts in the cycle)
    log("QA filer | office | itemized | cover total (N) | cover total (infoOnly Y) | info-only rows/amt")
    for fid, f in filers.items():
        a = agg.get(fid, {"total": 0.0, "n": 0})
        cv = cover_tot.get(fid, Counter())
        big = cv.get("N", 0) > 100000 or a["total"] > 100000
        if f["office"] not in ("State House", "State Senate") or (big and a["total"] < 0.6 * cv.get("N", 0)):
            ir = info_rows.get(fid, Counter())
            log(f"QA {f['cand']} | {f['office']} {f['district'] or ''} | {a['total']:,.0f} ({a['n']}) | {cv.get('N',0):,.0f} | {cv.get('Y',0):,.0f} | {ir.get('n',0)}/{ir.get('amt',0):,.0f}")

    log(f"filers with cycle reports that carry no totals or itemized rows in the bulk file: {len(blank_reports)}")
    for fid in blank_reports:
        if filers[fid]["current"] and fid not in agg:
            agg[fid]["n"] += 0
    out = []
    for fid, a in agg.items():
        f = filers[fid]
        if a["n"] == 0 and not (fid in blank_reports and f["current"]):
            continue
        tops = sorted(a["groups"].items(), key=lambda kv: -kv[1])[:5]
        out.append({
            "cand": f["cand"], "office": f["office"], "district": f["district"],
            "committee": f["committee"], "committee_id": fid, "party": f["party"] or None,
            "total": round(a["total"], 2), "n_contrib": a["n"],
            "by_type": {k: round(a["by"].get(k, 0.0), 2) for k in ("individuals", "pacs_orgs", "party", "self", "other")},
            "top_groups": [{"n": a["gname"][k], "amt": round(v, 2)} for k, v in tops if v > 0],
            "src": None,
            **({"incomplete": True} if fid in blank_reports else {}),
        })
    out.sort(key=lambda x: (x["office"], int(x["district"]) if (x["district"] or "").isdigit() else 0, -x["total"]))
    doc = {"st": "TX", "source": "Texas Ethics Commission", "src": PAGE, "through": latest,
           "cycle_from": CYCLE_FROM,
           "notes": "Itemized contributions on TEC Schedule A reports by candidate/officeholder filers; unitemized gifts, loans and superseded rows excluded. incomplete=true: some of this filer's 2025-26 reports have no totals or itemized rows in the TEC bulk file, so the figure undercounts.",
           "filers": out}
    od = os.path.join(root, "data", "state_money"); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "TX.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    by_off = Counter(x["office"] for x in out)
    log(f"SUMMARY filers={len(out)} through={latest} total=${sum(x['total'] for x in out):,.0f} contribs={sum(x['n_contrib'] for x in out)}")
    log("by office:", dict(by_off))


if __name__ == "__main__":
    main()
