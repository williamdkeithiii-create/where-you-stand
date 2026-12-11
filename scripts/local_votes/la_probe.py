"""Probe 4: CVVS text report, page 2, description page (read-only)."""
import re, time, urllib.parse, urllib.request, http.cookiejar
BASE = 'https://cityclerk.lacity.org/cvvs/search/'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def squash(x): return re.sub(r'\s+', ' ', x)
def req(path, d=None):
    time.sleep(2.5)
    return op.open(BASE + path, data=urllib.parse.urlencode(d).encode() if d else None, timeout=120).read().decode('latin-1')
base = {'sessiondate': "'All'", 'startdate': '12/09/2026', 'enddate': '12/09/2026', 'type': "'All'", 'cfn': '',
        'relevant_cd': "'All'", 'member_new': "'All'", 'member_old': "'All'", 'vote': "'All'", 'description': ''}
r = req('results.cfm', base)
print('P1 rows', len(re.findall(r'voteid=(\d+)&', r)), re.search(r'returned\s+\d+', r).group(0))
up = {k.upper(): v for k, v in base.items()}
r2 = req('results.cfm?page=2', up)
print('P2 rows', len(re.findall(r'voteid=(\d+)&', r2)), re.findall(r'page \d+ of \d+', r2), re.findall(r'voteid=(\d+)&', r2)[:3], re.findall(r'voteid=(\d+)&', r)[:3])
rep = req('resultsreport.cfm?sort=' + urllib.parse.quote('item.sessiondate DESC'))
print('REPORT len', len(rep)); print('REPORT:', rep[:4000].replace('\n', ' || ')); print('REPORT TAIL:', rep[-800:].replace('\n', ' || '))
d = req('description.cfm?voteid=133922')
k = d.lower().find('<body'); print('DESC:', squash(re.sub(r'<[^>]+>', ' ', d[k:]))[:1500])
r3 = req('results.cfm', dict(base, member_new='54', vote='3'))
print('M54 ABSENT', re.findall(r'returned\s+\d+', r3), len(re.findall(r'voteid=(\d+)&', r3)))
