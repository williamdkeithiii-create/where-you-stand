import json, sys, time, re, html, urllib.request, urllib.parse, urllib.error
B = "https://webapi.legistar.com/v1/sfgov"
UA = {"User-Agent": "Mozilla/5.0 (compatible; where-you-stand-votes/1.0)"}
def raw(u):
    time.sleep(2)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
        b = r.read(); print("GET", u, r.status, len(b)); return b.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        print("HTTPERR", u, e.code, e.read()[:400]); return None
    except Exception as e:
        print("ERR", u, repr(e)); return None
def get(p):
    t = raw(B + p)
    return json.loads(t) if t else None
ev = get("/events?$top=3")
print(json.dumps(ev)[:600] if ev else ev)
q = urllib.parse.quote_plus("MatterIntroDate ge datetime'2025-06-01'")
m = get(f"/matters?$filter={q}&$top=3")
print(json.dumps(m)[:1500] if m else m)
if m:
    h = get(f"/matters/{m[0]['MatterId']}/histories")
    print(json.dumps(h)[:3000] if h else h)
    if h:
        for x in h:
            if x.get("MatterHistoryTally") or x.get("MatterHistoryPassedFlag") is not None:
                v = get(f"/eventitems/{x['MatterHistoryId']}/votes"); print(json.dumps(v)[:1200]); break
home = raw("https://sfgov.legistar.com/")
if home:
    links = sorted(set(re.findall(r'href="([^"]+\.aspx[^"]*)"', home)))
    print("home links", links[:40])
    pl = [l for l in links if "People" in l]
    if pl:
        pu = urllib.parse.urljoin("https://sfgov.legistar.com/", html.unescape(pl[0]))
        pp = raw(pu)
        if pp:
            per = sorted(set(re.findall(r'href="(PersonDetail\.aspx[^"]+)"', pp)))
            print("person links", len(per), per[:3])
            if per:
                du = urllib.parse.urljoin(pu, html.unescape(per[0]))
                d = raw(du)
                if d:
                    txt = re.sub(r"<[^>]+>", " ", d); txt = re.sub(r"\s+", " ", txt)
                    i = txt.find("Vot"); print("TEXT:", txt[:300]); print("VOTES AREA:", txt[i-200:i+3000])
                    print("tabs/ids:", sorted(set(re.findall(r'id="(ctl00_ContentPlaceHolder1_[A-Za-z0-9_]+)"', d)))[:80])
                    print("export/links:", sorted(set(re.findall(r'href="([^"]*(?:Vote|vote|Export|History)[^"]*)"', d)))[:30])
