import json, sys, time, urllib.request, urllib.parse, urllib.error
B = "https://webapi.legistar.com/v1/sfgov"
def get(p):
    time.sleep(2)
    u = B + p
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "where-you-stand-votes/1.0", "Accept": "application/json"}), timeout=60)
    except urllib.error.HTTPError as e:
        print("HTTPERR", u, e.code, e.read()[:600]); raise
    print("GET", u, r.status)
    return json.loads(r.read().decode("utf-8"))
try:
    bodies = get("/bodies")
except Exception as e:
    print("ERR bodies", repr(e), getattr(e, "read", lambda: b"")()[:500]); sys.exit(0)
for b in bodies:
    if "Supervisor" in (b.get("BodyName") or "") or b.get("BodyTypeName","").startswith("Primary"):
        print(b["BodyId"], b["BodyName"], b.get("BodyTypeName"))
bid = [b["BodyId"] for b in bodies if b.get("BodyName") == "Board of Supervisors"][0]
q = urllib.parse.quote_plus(f"EventBodyId eq {bid} and EventDate ge datetime'2025-01-01'")
ev = get(f"/events?$filter={q}")
ev.sort(key=lambda e: e["EventDate"])
print("events", len(ev))
for e in ev[:3] + ev[-3:]:
    print({k: e.get(k) for k in ("EventId","EventDate","EventTime","EventAgendaStatusName","EventMinutesStatusName","EventInSiteURL","EventComment")})
# pick a past event with minutes
past = [e for e in ev if e["EventDate"] < "2026-11-01"]
e = past[-1]
items = get(f"/events/{e['EventId']}/eventitems?AgendaNote=1&MinutesNote=1&Attachments=0")
print("items", len(items))
keys = set()
for it in items: keys |= set(it)
print(sorted(keys))
n = 0
for it in items:
    if it.get("EventItemMatterId") or it.get("EventItemTally") or it.get("EventItemRollCallFlag"):
        print(json.dumps({k: it.get(k) for k in ("EventItemId","EventItemAgendaNumber","EventItemActionName","EventItemPassedFlag","EventItemPassedFlagName","EventItemRollCallFlag","EventItemTally","EventItemMatterFile","EventItemMatterType","EventItemConsent","EventItemTitle","EventItemMinutesNote","EventItemMover","EventItemSeconder")})[:700])
        n += 1
        if n > 12: break
cand = [it for it in items if it.get("EventItemPassedFlag") is not None]
print("passedflag items", len(cand), "rollcall flag", sum(1 for it in items if it.get("EventItemRollCallFlag")), "tally", sum(1 for it in items if it.get("EventItemTally")))
for it in cand[:2]:
    v = get(f"/eventitems/{it['EventItemId']}/votes")
    print(json.dumps(v)[:1500])
    rc = get(f"/eventitems/{it['EventItemId']}/rollcalls")
    print(json.dumps(rc)[:800])
pp = get("/persons?$filter=" + urllib.parse.quote_plus("PersonActiveFlag eq 1"))
print("active persons", len(pp))
