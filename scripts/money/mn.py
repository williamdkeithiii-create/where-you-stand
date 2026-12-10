#!/usr/bin/env python3
"""Minnesota state campaign money from the Campaign Finance Board's official data downloads.

Source page: https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance
File: "Itemized contributions received of over $200" -> "Candidates" (2015 to present). The
download link is read from the page itself. Candidate office comes from the Board's public
candidate list (the list behind its candidate viewer). Individual (person) contributor names are
never written or printed: only organization contributors can appear in top_groups.

Usage: python3 -I scripts/money/mn.py <repo_root>
"""
import csv, json, os, re, sys, tempfile, time, urllib.parse, urllib.request, http.cookiejar
from collections import Counter

BASE = "https://cfb.mn.gov"
PAGE = BASE + "/reports-and-data/self-help/data-downloads/campaign-finance"
CYCLE_FROM = "2025-01-01"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def fetch(url, data=None, timeout=600):
    h = dict(UA)
    if data: h["Content-Type"] = "application/x-www-form-urlencoded"
    for attempt in range(4):
        try:
            return op.open(urllib.request.Request(url, data=data, headers=h), timeout=timeout)
        except Exception as e:
            print("  retry", attempt + 1, type(e).__name__, str(e)[:120])
            if attempt == 3: raise
            time.sleep(15 * (attempt + 1))

def viewer_list(action):
    body = urllib.parse.urlencode({"action": "searchbox", "data[action]": action}).encode()
    return json.loads(fetch(BASE + "/reports/api/", body, 120).read().decode("utf-8", "replace"))["data"]

OFFICE_RX = [  # order matters
    (r"\bLt\.?\s*Gov|Lieutenant", "Lieutenant Governor"),
    (r"\bGov(ernor)?\b", "Governor"),
    (r"\bAtty\.?\s*Gen|Attorney General|\bAG\b", "Attorney General"),
    (r"\bSec(retary)?\.?\s*(of\s*)?State|\bSOS\b", "Secretary of State"),
    (r"\bAud(itor)?\b", "Auditor"),
    (r"\bSenate\b", "State Senate"),
    (r"\bHouse\b", "State House"),
]
NON_STATE = re.compile(r"Dist(rict)?\.? Court|Sup(reme)?\.? Court|App(eals?|ellate)?\.? Court|Supreme|Appeal|Judge|Justice|Affidavit Only", re.I)

def office_of(label):
    if NON_STATE.search(label): return None
    for rx, off in OFFICE_RX:
        if re.search(rx, label, re.I): return off
    return None

def person_key(name):
    """'Abeler, Jim J Senate Committee - 17868' -> ('ABELER', 'J')"""
    name = re.sub(r"\s+-\s+\d+.*$", "", name)
    if "," in name:
        last, rest = name.split(",", 1)
        last = re.sub(r"\b(JR|SR|II|III|IV)\b\.?", "", last, flags=re.I).strip()
        first = (rest.strip().split() or [""])[0]
        return (last.upper().split()[-1] if last else "", first[:1].upper())
    return ("", "")

ORG_WORDS = re.compile(r"\b(PAC|COMMITTEE|CMTE|INC|LLC|UNION|ASSOCIATION|ASSN|PARTY|CORP|CORPORATION|CO\.|COMPANY|FUND|COUNCIL|FEDERATION|CAUCUS|LOCAL|TRIBE|TRIBAL|NATION|BAND|COALITION|ALLIANCE|LEAGUE|SOCIETY|GROUP|LLP|PLLC|FOUNDATION|INSTITUTE|BROTHERHOOD|CHAMBER|ORGANIZATION|DFL|GOP|REPUBLICAN|DEMOCRATIC|WORKERS|TEAMSTERS|EMPLOYEES|NURSES|EDUCATORS|BANK|CLUB|CENTER|POLITICAL|ACTION|SEIU|AFSCME|AFL-CIO|MN|MINNESOTA)\b", re.I)
BUCKET = {"Individual": "individuals", "Lobbyist": "individuals", "Political Committee/Fund": "pacs_orgs",
          "Party Unit": "party", "Self": "self", "Candidate Committee": "other", "Other": "other", "": "other"}
GROUP_TYPES = {"Political Committee/Fund", "Party Unit", "Candidate Committee"}   # always organizations
MAYBE_TYPES = {"Other", "", "Registered with Hennepin County"}                  # only when clearly an org

def num(s):
    try: return float(s)
    except Exception: return 0.0

def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    html = fetch(PAGE, timeout=120).read().decode("utf-8", "replace")
    sec = html[html.find("Itemized contributions received"):]
    sec = sec[:sec.find("</table>")]
    m = re.search(r"<td>\s*Candidates\s*</td>.*?href=\"([^\"]+)\"", sec, re.S)
    if not m: sys.exit("candidates contributions link not found on the data page")
    link = urllib.parse.urljoin(PAGE, m.group(1).replace("&amp;", "&"))

    cands = {str(r[0]): r[1] for r in viewer_list("candidate")}
    print("candidate list entries:", len(cands))

    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "contrib.csv")
    r = fetch(link)
    with open(path, "wb") as fh:
        while True:
            b = r.read(1 << 20)
            if not b: break
            fh.write(b)
    print("downloaded bytes:", os.path.getsize(path))

    F = {}
    groups = {}
    through = ""
    skipped = Counter(); excl_own = 0.0
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        for row in csv.DictReader(fh):
            d = (row.get("Receipt date") or "")[:10]
            if not (CYCLE_FROM <= d <= today): continue
            if (row.get("Receipt type") or "").strip() != "Contribution":
                skipped[row.get("Receipt type") or "?"] += 1; continue
            rid = (row.get("Recipient reg num") or "").strip()
            label = cands.get(rid, row.get("Recipient") or "")
            office = office_of(label)
            if not office:
                skipped["not legislative/statewide"] += 1; continue
            amt = num(row.get("Amount"))
            ctype = (row.get("Contrib type") or "").strip()
            cname = (row.get("Contributor") or "").strip()
            creg = (row.get("Contrib Reg Num") or "").strip()
            f = F.get(rid)
            if f is None:
                nm = re.sub(r"\s+-\s+\d+.*$", "", row.get("Recipient") or label).strip()
                f = F[rid] = {"cand": re.sub(r"\s+(House|Senate|Gov\w*|Lt\.?\s*Gov\w*|Atty\.?\s*Gen\w*|AG|Sec\w*\s+of\s+State|SOS|State\s+Aud\w*|Aud\w*)\b.*$", "", nm, flags=re.I).strip(),
                              "office": office, "district": None, "committee": nm, "committee_id": rid, "party": None,
                              "total": 0.0, "n_contrib": 0,
                              "by_type": {"individuals": 0.0, "pacs_orgs": 0.0, "party": 0.0, "self": 0.0, "other": 0.0},
                              "top_groups": [], "src": None, "_label": label}
            # transfers from the same person's other candidate committees
            if ctype == "Candidate Committee" and creg and person_key(cands.get(creg, cname)) == person_key(label) and person_key(label)[0]:
                excl_own += amt; continue
            f["total"] += amt; f["n_contrib"] += 1
            f["by_type"][BUCKET.get(ctype, "other")] += amt
            through = max(through, d)
            if ctype in GROUP_TYPES or (ctype in MAYBE_TYPES and ORG_WORDS.search(cname)):
                if cname and amt > 0:
                    g = groups.setdefault(rid, {})
                    g[cname] = g.get(cname, 0.0) + amt

    # district from the Board's office/district viewer list when it can be read; else left null
    out = []
    for rid, f in F.items():
        g = groups.get(rid, {})
        f["top_groups"] = [{"n": n, "amt": round(a, 2)} for n, a in sorted(g.items(), key=lambda x: -x[1])[:5]]
        f["total"] = round(f["total"], 2)
        f["by_type"] = {k: round(v, 2) for k, v in f["by_type"].items()}
        f.pop("_label", None)
        if f["total"] > 0: out.append(f)
    out.sort(key=lambda f: (f["office"], f["cand"]))
    doc = {"st": "MN", "source": "Minnesota Campaign Finance and Public Disclosure Board", "src": PAGE,
           "through": through, "cycle_from": CYCLE_FROM,
           "notes": "Itemized contributions over $200 only (Board bulk file); principal campaign committees of legislative and constitutional-office candidates; loans and miscellaneous income excluded; district not in the file",
           "filers": out}
    os.makedirs(os.path.join(root, "data", "state_money"), exist_ok=True)
    with open(os.path.join(root, "data", "state_money", "MN.json"), "w") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    print("MN filers:", len(out), "through", through, "own-committee transfers excluded:", round(excl_own, 2))
    print("by office:", dict(Counter(f["office"] for f in out)))
    print("total raised:", round(sum(f["total"] for f in out), 2))
    print("by type:", {k: round(sum(f["by_type"][k] for f in out), 2) for k in ("individuals", "pacs_orgs", "party", "self", "other")})
    print("skipped rows:", dict(skipped))
    # candidate committee labels (public candidate names) whose office was not recognised, for tuning
    unk = Counter()
    for rid, label in cands.items():
        if office_of(label) is None and not NON_STATE.search(label): unk[re.sub(r"^[^,]*,\s*\S+\s*", "", re.sub(r"\s+-\s+\d+.*$", "", label))] += 1
    print("unrecognised label tails:", unk.most_common(25))

if __name__ == "__main__":
    main()
