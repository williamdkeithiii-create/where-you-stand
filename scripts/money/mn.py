#!/usr/bin/env python3
"""MN probe 7: what the public viewers' search lists return (candidates/offices; no donor data)."""
import json, re, urllib.request, urllib.parse, http.cookiejar
BASE = "https://cfb.mn.gov"
UA = {"User-Agent": "where-you-stand-data/1.0"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u, data=None):
    req = urllib.request.Request(u, data=data, headers=dict(UA, **({"Content-Type": "application/x-www-form-urlencoded"} if data else {})))
    return op.open(req, timeout=120).read().decode("utf-8", "replace")
get(BASE + "/reports-and-data/viewers/campaign-finance/districts-constitutional-offices/")
for api in ["districts_constitutional_offices", "candidate"]:
    body = urllib.parse.urlencode({"action": "searchbox", "data[action]": api}).encode()
    t = get(BASE + "/reports/api/", body)
    print("=====", api, len(t)); print(t[:1500])
    try:
        d = json.loads(t); print(type(d), (list(d.keys())[:10] if isinstance(d, dict) else len(d)))
    except Exception as e: print("not json", e)
# one tab call on the office viewer
for extra in [{"office": "0", "district": "", "year": ""}]:
    body = urllib.parse.urlencode({"data_name": "specialtab", **{"extra_data[%s]" % k: v for k, v in extra.items()}}).encode()
    try:
        t = get(BASE + "/reports-and-data/viewers/campaign-finance/districts-constitutional-offices/api", body)
        print("===== tab", len(t)); print(re.sub(r"\s+", " ", t)[:3000])
    except Exception as e: print("tab err", e)
