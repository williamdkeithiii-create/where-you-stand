"""Probe 3: CVVS paging script and over-cap message (read-only)."""
import re, time, urllib.parse, urllib.request
BASE = 'https://cityclerk.lacity.org/cvvs/search/'
def squash(x): return re.sub(r'\s+', ' ', x)
def get(u):
    time.sleep(2.5); return urllib.request.urlopen(u, timeout=120).read().decode('latin-1')
def post(path, d):
    time.sleep(2.5)
    return urllib.request.urlopen(BASE + path, data=urllib.parse.urlencode(d).encode(), timeout=120).read().decode('latin-1')
base = {'sessiondate': "'All'", 'startdate': '12/09/2026', 'enddate': '12/09/2026', 'type': "'All'", 'cfn': '',
        'relevant_cd': "'All'", 'member_new': "'All'", 'member_old': "'All'", 'vote': "'All'", 'description': ''}
r = post('results.cfm', base)
print('SRCS:', re.findall(r'<script[^>]*src="([^"]+)"', r, re.I))
print('HEAD:', squash(r[:r.lower().find('<body')])[-3000:])
for s in re.findall(r'<script[^>]*src="([^"]+)"', r, re.I):
    u = urllib.parse.urljoin(BASE + 'results.cfm', s)
    if 'lacity' in u:
        try: print('JS', u, squash(get(u))[:3000])
        except Exception as e: print('JS ERR', u, e)
big = post('results.cfm', dict(base, startdate='01/01/2025', enddate='12/09/2026'))
i = big.lower().find('500'); print('BIG len', len(big), squash(big[max(0, i - 600):i + 300]))
