"""Probe: show the structure of the LA City Clerk CVVS results page (read-only)."""
import re, sys, time, urllib.parse, urllib.request
BASE = 'https://cityclerk.lacity.org/cvvs/search/'
def post(d):
    time.sleep(2)
    return urllib.request.urlopen(BASE + 'results.cfm', data=urllib.parse.urlencode(d).encode(), timeout=120).read().decode('latin-1')
s = urllib.request.urlopen(BASE + 'search.cfm', timeout=60).read().decode('latin-1')
i = s.find('<form'); print('FORM:', re.sub(r'\s+', ' ', s[i:i+600]))
for nm in ['sessiondate', 'type', 'vote', 'member_old']:
    j = s.find('name="%s"' % nm); print(nm, re.sub(r'\s+', ' ', s[j-80:j+500])[:600])
base = {'sessiondate': "'All'", 'startdate': '12/02/2026', 'enddate': '12/09/2026', 'type': "'All'", 'cfn': '',
        'relevant_cd': "'All'", 'member_new': '50', 'member_old': "'All'", 'vote': "'All'", 'description': ''}
r = post(base)
open('.probe/la_member.html', 'w').write(r)
k = r.find('returned'); print('MEMBER RESULT len', len(r)); print(re.sub(r'\s+', ' ', r[max(0,k-300):k+5000]))
b2 = dict(base, member_new="'All'", startdate='12/09/2026')
r2 = post(b2); open('.probe/la_all.html', 'w').write(r2)
k = r2.find('returned'); print('ALL RESULT len', len(r2)); print(re.sub(r'\s+', ' ', r2[max(0,k-300):k+4000]))
links = sorted(set(re.findall(r'href="([^"]+)"', r2)))
print('LINKS', links[:60])
