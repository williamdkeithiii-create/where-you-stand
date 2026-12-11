"""Portland City Council votes per councilor, from Portland.gov's official voting records.

Reads each councilor's official "voting record" page on www.portland.gov (found by following the
"/votes" link on the councilor's official profile page), page by page, newest first, and stops once
the meetings are older than the start date. Python 3 stdlib only; one request at a time, a few
seconds apart.

Usage: python3 -I scripts/local_votes/portland.py [out_path] [from YYYY-MM-DD]
"""
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

OUT = sys.argv[1] if len(sys.argv) > 1 else "data/local/votes/portland.json"
FROM = sys.argv[2] if len(sys.argv) > 2 else "2025-01-01"
SRC = "https://www.portland.gov/council/votes"
UA = {"User-Agent": "Mozilla/5.0 (compatible; where-you-stand-votes/1.0; +https://github.com/williamdkeithiii-create/where-you-stand)"}
PAUSE = 3.0
MAX_REQ = 400

# Roster (Where You Stand roster file, Dec 10, 2026): name, seat, official profile page.
ROSTER = [
    ("Candace Avalos", "District 1", "https://www.portland.gov/council/districts/1/candace-avalos"),
    ("Jamie Dunphy", "District 1", "https://www.portland.gov/council/districts/1/jamie-dunphy"),
    ("Loretta Smith", "District 1", "https://www.portland.gov/council/districts/1/loretta-smith"),
    ("Dan Ryan", "District 2", "https://www.portland.gov/council/districts/2/dan-ryan"),
    ("Elana Pirtle-Guiney", "District 2", "https://www.portland.gov/council/districts/2/elana-pirtle-guiney"),
    ("Sameer Kanal", "District 2", "https://www.portland.gov/council/districts/2/sameer-kanal"),
    ("Angelita Morillo", "District 3", "https://www.portland.gov/council/districts/3/angelita-morillo"),
    ("Steve Novick", "District 3", "https://www.portland.gov/council/districts/3/steve-novick"),
    ("Tiffany Koyama Lane", "District 3", "https://www.portland.gov/council/districts/3/tiffany-koyama-lane"),
    ("Eric Zimmerman", "District 4", "https://www.portland.gov/council/districts/4/eric-zimmerman"),
    ("Mitch Green", "District 4", "https://www.portland.gov/council/districts/4/mitch-green"),
    ("Olivia Clark", "District 4", "https://www.portland.gov/council/districts/4/olivia-clark"),
]

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RE = re.compile(r"(" + MONTHS + r")\s+(\d{1,2}),\s+(\d{4})")
VOTE_MAP = {"yea": "Y", "aye": "Y", "yes": "Y", "nay": "N", "no": "N", "abstain": "A", "absent": "Abs"}
nreq = 0


def fetch(url):
    global nreq
    if nreq >= MAX_REQ:
        raise RuntimeError("request budget reached")
    time.sleep(PAUSE)
    nreq += 1
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            body = e.read()[:300]
            if e.code in (403, 401, 429) or attempt == 2:
                print(f"HTTP {e.code} for {url}: {body!r}", file=sys.stderr)
                raise
        except Exception as e:  # network hiccup
            if attempt == 2:
                raise
            print(f"retry {url}: {e!r}", file=sys.stderr)
        time.sleep(PAUSE * (attempt + 2))


def text(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_date(s):
    m = DATE_RE.search(s)
    if not m:
        return None
    return datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%B %d %Y").date().isoformat()


def parse_page(page_html, base):
    """Return (rows, next_url). rows: dicts with date, doc, title, url, vote."""
    main = page_html
    m = re.search(r"<main\b.*?</main>", page_html, re.S | re.I)
    if m:
        main = m.group(0)
    rows = []
    pos = 0
    cur_date = None
    for t in re.finditer(r"<table\b.*?</table>", main, re.S | re.I):
        before = main[pos:t.start()]
        cap = re.search(r"<caption\b.*?</caption>", t.group(0), re.S | re.I)
        d = parse_date(text(cap.group(0))) if cap else None
        if not d:
            ds = [parse_date(x.group(0)) for x in DATE_RE.finditer(text(before))]
            ds = [x for x in ds if x]
            if ds:
                d = ds[-1]
        if d:
            cur_date = d
        pos = t.end()
        for tr in re.finditer(r"<tr\b.*?</tr>", t.group(0), re.S | re.I):
            # Portland.gov opens the doc-number cell as <th> and closes it with </td>, so accept either tag
            cells = re.findall(r"<t[hd]\b[^>]*>.*?</t[hd]>", tr.group(0), re.S | re.I)
            if len(cells) < 3:
                continue
            vote = text(cells[-1])
            if vote.lower() not in VOTE_MAP:
                continue
            a = re.search(r'<a\b[^>]*href="([^"]+)"', cells[1], re.I)
            url = urllib.parse.urljoin(base, html.unescape(a.group(1))) if a else None
            rows.append({"date": cur_date, "doc": text(cells[0]), "title": text(cells[1]).lstrip("*").strip(),
                         "emergency_mark": text(cells[1]).startswith("*"), "url": url, "vote": VOTE_MAP[vote.lower()]})
    nxt = None
    for a in re.finditer(r"<a\b([^>]*)>(.*?)</a>", page_html, re.S | re.I):
        attrs, label = a.group(1), text(a.group(2))
        if 'rel="next"' in attrs or label.lower().startswith("next page") or label.lower() == "next ›":
            h = re.search(r'href="([^"]+)"', attrs)
            if h:
                nxt = urllib.parse.urljoin(base, html.unescape(h.group(1)))
                break
    return rows, nxt


def votes_link(profile_html, base):
    for h in re.findall(r'href="([^"]+)"', profile_html):
        u = urllib.parse.urljoin(base, html.unescape(h))
        if urllib.parse.urlparse(u).path.rstrip("/").endswith("/votes") and "/council/" in u and "/km/" not in u:
            if u.rstrip("/") != SRC:
                return u
    return None


def main():
    today = date.today().isoformat()
    per = {}
    problems = []
    for name, seat, prof in ROSTER:
        try:
            ph = fetch(prof)
        except Exception as e:
            problems.append(f"{name}: profile page failed ({e})")
            continue
        vu = votes_link(ph, prof)
        if not vu:
            problems.append(f"{name}: no voting-record link on profile page")
            continue
        rows, url, seen, pages = [], vu, set(), 0
        while url and url not in seen:
            seen.add(url)
            pg = fetch(url)
            pages += 1
            r, nxt = parse_page(pg, url)
            if not r and pages == 1:
                snippet = re.sub(r"\s+", " ", pg)
                i = snippet.find("Displaying")
                print(f"DEBUG {name}: no rows parsed; snippet: {snippet[max(0, i - 200):i + 3000]}", file=sys.stderr)
            rows.extend(r)
            dated = [x["date"] for x in r if x["date"]]
            if dated and max(dated) < FROM:
                break
            url = nxt
        undated = sum(1 for x in rows if not x["date"])
        if undated:
            problems.append(f"{name}: {undated} rows without a meeting date skipped")
        rows = [x for x in rows if x["date"] and FROM <= x["date"] <= today]
        per[name] = {"seat": seat, "profile": prof, "votes_page": vu, "pages": pages, "rows": rows}
        print(f"{name}: {len(rows)} votes from {pages} pages ({vu})", file=sys.stderr)

    # members
    members = {}
    for name, seat, _ in ROSTER:
        if name not in per:
            continue
        rows = per[name]["rows"]
        c = {"Y": 0, "N": 0, "A": 0, "Abs": 0}
        seen = set()
        for x in rows:
            k = (x["date"], x["doc"], x["title"])
            if k in seen:
                continue
            seen.add(k)
            c[x["vote"]] += 1
        n = sum(c.values())
        members[name] = {"seat": seat, "votes": n, "yes": c["Y"], "no": c["N"], "abstain": c["A"], "absent": c["Abs"],
                         "missed_pct": round(100.0 * c["Abs"] / n, 1) if n else 0.0, "record": per[name]["votes_page"]}

    # roll calls
    rc = {}
    for name in per:
        for x in per[name]["rows"]:
            k = (x["date"], x["doc"], x["title"])
            e = rc.setdefault(k, {"date": x["date"], "item": x["doc"], "title": x["title"], "url": x["url"], "by": {}})
            if not e["url"] and x["url"]:
                e["url"] = x["url"]
            e["by"][name] = x["vote"]
    rolls = sorted(rc.values(), key=lambda e: (e["date"], e["item"]), reverse=True)
    for e in rolls:
        y = sum(1 for v in e["by"].values() if v == "Y")
        n = sum(1 for v in e["by"].values() if v == "N")
        e["tally"] = f"{y}-{n}"
        seg = None
        if e["url"]:
            parts = urllib.parse.urlparse(e["url"]).path.strip("/").split("/")
            for p in parts:
                if p in ("passed", "adopted", "accepted", "failed", "defeated", "not-adopted", "amended", "substituted"):
                    seg = p.replace("-", " ")
        e["result"] = seg
        e["by"] = {k: e["by"][k] for k in [r[0] for r in ROSTER] if k in e["by"]}
    through = max((e["date"] for e in rolls), default=None)
    out = {
        "city": "Portland", "st": "OR",
        "source": "Portland.gov City Council voting records (each councilor's official voting record page)",
        "src": SRC,
        "from": FROM, "through": through,
        "notes": ("Every council document vote listed on Portland.gov (ordinances, resolutions, reports) since the 12-member council "
                  "took office; one row per document per meeting; Yea/Nay/Abstain/Absent as recorded by the Council Clerk; "
                  "'absent' = recorded Absent on that vote; result = status shown in the document's official URL when present, else null; "
                  "tally = Yea-Nay among the 12 councilors."),
        "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "requests": nreq,
        "members": members,
        "roll_calls_total": len(rolls),
        "votes": rolls[:300],
    }
    if problems:
        out["problems"] = problems
    import os
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({"through": through, "roll_calls": len(rolls), "requests": nreq, "problems": problems,
                      "members": {k: [v["votes"], v["yes"], v["no"], v["abstain"], v["absent"], v["missed_pct"]] for k, v in members.items()}}, indent=1))
    if len(members) < 10:
        sys.exit(1)


if __name__ == "__main__":
    main()
