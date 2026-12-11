import json, sys, time, re, html, urllib.request, urllib.parse, urllib.error
UA = {"User-Agent": "Mozilla/5.0 (compatible; where-you-stand-votes/1.0)"}
def raw(u):
    time.sleep(2)
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
    b = r.read(); print("GET", u, r.status, len(b)); return b.decode("utf-8", "replace")
pp = raw("https://sfgov.legistar.com/People.aspx")
per = sorted(set(re.findall(r'href="(PersonDetail\.aspx[^"]+)"[^>]*>([^<]*)<', pp)))
print(per)
du = urllib.parse.urljoin("https://sfgov.legistar.com/People.aspx", html.unescape(per[0][0]))
d = raw(du)
def show(pat, w=1500, n=3):
    for m in list(re.finditer(pat, d))[:n]:
        print("----", pat, m.start()); print(d[max(0,m.start()-300):m.start()+w])
show(r'id="ctl00_ContentPlaceHolder1_(?:tabBottom|tabTop|RadTabStrip|tabs?)', 2500, 2)
show(r'Votes \(', 1200, 2)
show(r'id="ctl00_ContentPlaceHolder1_gridVoting"', 4000, 1)
print("FORM fields:", re.findall(r'<input[^>]+name="([^"]+)"', d)[:80])
print("doPostBack calls:", sorted(set(re.findall(r"__doPostBack\([^)]*\)", d)))[:40])
print("menuVoting:", re.findall(r'id="(ctl00_ContentPlaceHolder1_menuVot[^"]*)"', d))
