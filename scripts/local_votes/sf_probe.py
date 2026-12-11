import json, sys, time, re, html, urllib.request, urllib.parse, urllib.error, http.cookiejar
UA = {"User-Agent": "Mozilla/5.0 (compatible; where-you-stand-votes/1.0)"}
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(u, data=None):
    time.sleep(3)
    h = dict(UA)
    if data is not None:
        data = urllib.parse.urlencode(data).encode(); h["Content-Type"] = "application/x-www-form-urlencoded"; h["Referer"] = u
    r = op.open(urllib.request.Request(u, data=data, headers=h), timeout=120)
    b = r.read(); print("REQ", "POST" if data else "GET", u, r.status, len(b)); return b.decode("utf-8", "replace")
def fields(d):
    f = {}
    for m in re.finditer(r'<input([^>]+)>', d):
        a = m.group(1); n = re.search(r'name="([^"]+)"', a)
        if not n: continue
        t = re.search(r'type="([^"]+)"', a); t = t.group(1).lower() if t else "text"
        if t in ("hidden",):
            v = re.search(r'value="([^"]*)"', a); f[html.unescape(n.group(1))] = html.unescape(v.group(1)) if v else ""
    return f
u = "https://sfgov.legistar.com/PersonDetail.aspx?ID=312509&GUID=E3B8DE58-BF55-4447-97DA-CF4011367654&Search="
d = req(u)
m = re.search(r'\$create\(Telerik\.Web\.UI\.RadTabStrip, (\{"_autoPostBack":true[^\n]*?tabBottom.*?)\}, null', d)
print("TABBOTTOM:", m.group(1)[:1500] if m else None)
f = fields(d)
f["__EVENTTARGET"] = "ctl00$ContentPlaceHolder1$tabBottom"
f["__EVENTARGUMENT"] = '{"type":0,"index":"3"}'
f["ctl00_ContentPlaceHolder1_tabBottom_ClientState"] = '{"selectedIndexes":["3"],"logEntries":[],"scrollState":{}}'
f["ctl00_ContentPlaceHolder1_MultiPageBottom_ClientState"] = '{"selectedIndex":3,"changeLog":[]}'
d2 = req(u, f)
i = d2.find('id="ctl00_ContentPlaceHolder1_gridVoting"')
seg = d2[i:i+200000]
print("GRID start:", re.sub(r"\s+", " ", seg[:6000]))
rows = re.findall(r'<tr class="rg(?:Alt)?Row"', seg)
print("rows on page:", len(rows))
pg = re.search(r'class="rgPager".{0,3000}', seg, re.S)
print("PAGER:", re.sub(r"\s+"," ", pg.group(0))[:2500] if pg else None)
mv = d2.find('id="ctl00_ContentPlaceHolder1_menuVoting"')
print("MENUVOTING:", re.sub(r"\s+"," ", d2[mv:mv+3500]))
cm = re.search(r'\$create\(Telerik\.Web\.UI\.RadMenu, (\{[^\n]*?menuVoting.*?)\}, null', d2)
print("MENUVOTING create:", cm.group(1)[:2500] if cm else None)
open("/tmp/d2.html","w").write(d2)
