"""San Francisco Board of Supervisors votes per supervisor, from the Board's official Legislative
Research Center (Legistar, sfgov.legistar.com).

For each current supervisor listed on the LRC "Members" page, opens their PersonDetail page, shows the
"Votes" tab (the same view a visitor gets by clicking it) and reads the vote grid page by page,
newest first, until the action dates are older than the start date. Only votes taken by the full
Board of Supervisors are kept (committee votes are skipped). Python 3 stdlib only; one request at a
time, a few seconds apart.

(The Legistar Web API for sfgov returns HTTP 400 on every events query - "'Agenda Draft Status' ...
is not setup in settings" - so it can't be used for this.)

Usage: python3 -I scripts/local_votes/sf.py [out_path] [from YYYY-MM-DD]
"""
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

OUT = sys.argv[1] if len(sys.argv) > 1 else "data/local/votes/sf.json"
FROM = sys.argv[2] if len(sys.argv) > 2 else "2025-01-01"
HOME = "https://sfgov.legistar.com/"
SRC = "https://sf.gov/sfbos-lrc"
UA = {"User-Agent": "Mozilla/5.0 (compatible; where-you-stand-votes/1.0; +https://github.com/williamdkeithiii-create/where-you-stand)"}
PAUSE = 3.0
MAX_REQ = 450
BODY = "Board of Supervisors"

ROSTER = [
    ("Connie Chan", "District 1"), ("Stephen Sherrill", "District 2"), ("Danny Sauter", "District 3"),
    ("Alan Wong", "District 4"), ("Bilal Mahmood", "District 5"), ("Matt Dorsey", "District 6"),
    ("Myrna Melgar", "District 7"), ("Rafael Mandelman", "District 8"), ("Jackie Fielder", "District 9"),
    ("Shamann Walton", "District 10"), ("Chyanne Chen", "District 11"),
]
VOTE_MAP = {"aye": "Y", "yes": "Y", "yea": "Y", "no": "N", "nay": "N", "abstain": "A", "abstained": "A",
            "recused": "A", "excused": "Abs", "absent": "Abs"}

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
nreq = 0


def req(url, data=None):
    global nreq
    if nreq >= MAX_REQ:
        raise RuntimeError("request budget reached")
    nreq += 1
    h = dict(UA)
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
        h["Referer"] = url
    for attempt in range(3):
        time.sleep(PAUSE * (attempt + 1))
        try:
            with opener.open(urllib.request.Request(url, data=body, headers=h), timeout=120) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            print(f"HTTP {e.code} for {url}: {e.read()[:300]!r}", file=sys.stderr)
            if e.code in (401, 403, 429) or attempt == 2:
                raise
        except Exception as e:
            print(f"retry {url}: {e!r}", file=sys.stderr)
            if attempt == 2:
                raise


def text(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def hidden_fields(page):
    f = {}
    for m in re.finditer(r"<input([^>]+)>", page):
        a = m.group(1)
        n = re.search(r'name="([^"]+)"', a)
        t = re.search(r'type="([^"]+)"', a)
        if n and t and t.group(1).lower() == "hidden":
            v = re.search(r'value="([^"]*)"', a)
            f[html.unescape(n.group(1))] = html.unescape(v.group(1)) if v else ""
    return f


def postback(url, page, target, arg=""):
    f = hidden_fields(page)
    f["__EVENTTARGET"] = target
    f["__EVENTARGUMENT"] = arg
    f["ctl00_ContentPlaceHolder1_tabBottom_ClientState"] = '{"selectedIndexes":["3"],"logEntries":[],"scrollState":{}}'
    f["ctl00_ContentPlaceHolder1_MultiPageBottom_ClientState"] = '{"selectedIndex":3,"changeLog":[]}'
    return req(url, f)


def grid(page):
    i = page.find('id="ctl00_ContentPlaceHolder1_gridVoting"')
    if i < 0:
        return None
    j = page.find('id="ctl00_ContentPlaceHolder1_gridVoting_ClientState"', i)
    return page[i:j if j > 0 else None]


def parse_rows(g, base):
    rows = []
    for tr in re.finditer(r'<tr class="rg(?:Alt)?Row[^"]*"[^>]*>(.*?)</tr>', g, re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", tr.group(1), re.S)
        if len(cells) < 7:
            continue
        links = [re.search(r'href="([^"]+)"', c) for c in cells]
        absu = lambda m: urllib.parse.urljoin(base, html.unescape(m.group(1))) if m and not m.group(1).startswith("javascript") else None
        d = text(cells[1])
        try:
            iso = datetime.strptime(d, "%m/%d/%Y").date().isoformat()
        except ValueError:
            iso = None
        hist = absu(links[3])
        hid = None
        if hist:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(hist).query)
            hid = (q.get("ID") or [None])[0]
        rows.append({"file": text(cells[0]), "file_url": absu(links[0]), "date": iso, "title": text(cells[2]),
                     "history_url": hist, "history_id": hid, "meeting_url": absu(links[4]),
                     "vote_raw": text(cells[5]), "body": text(cells[6])})
    return rows


def next_page_target(g, cur):
    """Return the __doPostBack target for page cur+1 from the pager, or None."""
    pager = re.search(r'class="rgPager".*?</table>', g, re.S)
    if not pager:
        return None
    best = None
    for m in re.finditer(r"href=\"javascript:__doPostBack\(&#39;([^&]+)&#39;,&#39;&#39;\)\"[^>]*>(?:<span>)?([^<]*)<", pager.group(0)):
        label = m.group(2).strip()
        if label == str(cur + 1):
            return m.group(1)
        if label == "..." and best is None and "Next" in pager.group(0)[max(0, m.start() - 60):m.start()]:
            best = m.group(1)
    for m in re.finditer(r'title="Next Pages" href="javascript:__doPostBack\(&#39;([^&]+)&#39;', pager.group(0)):
        best = m.group(1)
    return best


def main():
    today = date.today().isoformat()
    home = req(HOME)
    people_href = next((h for h in re.findall(r'href="([^"]+)"', home) if h.split("?")[0].endswith("People.aspx")), None)
    if not people_href:
        sys.exit("no Members link on the LRC home page")
    people_url = urllib.parse.urljoin(HOME, html.unescape(people_href))
    people = req(people_url)
    links = {text(n): urllib.parse.urljoin(people_url, html.unescape(h))
             for h, n in re.findall(r'href="(PersonDetail\.aspx[^"]+)"[^>]*>(.*?)</a>', people, re.S)}
    print("LRC members:", sorted(links), file=sys.stderr)

    per, problems, raw_values = {}, [], {}
    for name, seat in ROSTER:
        url = links.get(name)
        if not url:
            problems.append(f"{name}: not on the LRC Members page")
            continue
        page = req(url)
        page = postback(url, page, "ctl00$ContentPlaceHolder1$tabBottom", '{"type":0,"index":"3"}')
        rows, cur, pages = [], 1, 0
        while True:
            g = grid(page)
            if g is None:
                problems.append(f"{name}: vote grid not found (page {cur})")
                break
            r = parse_rows(g, url)
            pages += 1
            if pages == 1:
                tot = re.search(r'Count="(\d+)"', g)
                print(f"{name}: grid total {tot.group(1) if tot else '?'}; sample {r[:2]}", file=sys.stderr)
            rows.extend(r)
            dated = [x["date"] for x in r if x["date"]]
            if not r or (dated and min(dated) < FROM):
                break
            tgt = next_page_target(g, cur)
            if not tgt:
                break
            page = postback(url, page, tgt)
            cur += 1
        kept = []
        for x in rows:
            raw_values[x["vote_raw"]] = raw_values.get(x["vote_raw"], 0) + 1
            if x["date"] and FROM <= x["date"] <= today and x["body"] == BODY:
                kept.append(x)
        per[name] = {"seat": seat, "url": url, "rows": kept, "pages": pages}
        print(f"{name}: {len(kept)} full-Board votes since {FROM} ({pages} pages)", file=sys.stderr)

    unknown = {k: v for k, v in raw_values.items() if k.lower() not in VOTE_MAP}
    members, rc = {}, {}
    for name, seat in ROSTER:
        if name not in per:
            continue
        c = {"Y": 0, "N": 0, "A": 0, "Abs": 0}
        seen = set()
        for x in per[name]["rows"]:
            v = VOTE_MAP.get(x["vote_raw"].lower())
            k = x["history_id"] or (x["date"], x["file"], x["title"])
            if v is None or k in seen:
                continue
            seen.add(k)
            c[v] += 1
            e = rc.setdefault(k, {"date": x["date"], "item": x["file"], "title": x["title"],
                                  "url": x["file_url"] or x["history_url"], "action_url": x["history_url"], "by": {}})
            e["by"][name] = v
        n = sum(c.values())
        members[name] = {"seat": seat, "votes": n, "yes": c["Y"], "no": c["N"], "abstain": c["A"], "absent": c["Abs"],
                         "missed_pct": round(100.0 * c["Abs"] / n, 1) if n else 0.0, "record": per[name]["url"]}
    rolls = sorted(rc.values(), key=lambda e: (e["date"], int(e["action_url"].split("ID=")[1].split("&")[0]) if e["action_url"] and "ID=" in e["action_url"] else 0), reverse=True)
    for e in rolls:
        y = sum(1 for v in e["by"].values() if v == "Y")
        n = sum(1 for v in e["by"].values() if v == "N")
        e["tally"] = f"{y}-{n}"
        e["result"] = None
        e["by"] = {k: e["by"][k] for k, _ in ROSTER if k in e["by"]}
    through = max((e["date"] for e in rolls), default=None)
    out = {
        "city": "San Francisco", "st": "CA",
        "source": "San Francisco Board of Supervisors Legislative Research Center (Legistar) - each supervisor's Votes tab",
        "src": SRC,
        "from": FROM, "through": through,
        "notes": ("Every recorded vote of the full Board of Supervisors (committee votes skipped) on each current supervisor's LRC "
                  "Votes tab; one roll call per Legistar action; Aye=Y, No=N, Excused/Absent=Abs, Recused/Abstain=A; tally = "
                  "Aye-No among the 11 current supervisors only (votes by former supervisors, e.g. before an appointment, are not "
                  "included); result not shown in the vote grid, so null."),
        "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "requests": nreq,
        "raw_vote_values": raw_values,
        "members": members,
        "roll_calls_total": len(rolls),
        "votes": rolls[:300],
    }
    if unknown:
        out["unmapped_vote_values"] = unknown
    if problems:
        out["problems"] = problems
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps({"through": through, "roll_calls": len(rolls), "requests": nreq, "problems": problems,
                      "raw_vote_values": raw_values,
                      "members": {k: [v["votes"], v["yes"], v["no"], v["abstain"], v["absent"], v["missed_pct"]] for k, v in members.items()}}, indent=1))
    if len(members) < 9:
        sys.exit(1)


if __name__ == "__main__":
    main()
