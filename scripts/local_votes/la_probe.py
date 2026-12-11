"""Probe 2: CVVS results paging, row layout, vote details, over-cap message (read-only)."""
import re, time, urllib.parse, urllib.request
BASE = 'https://cityclerk.lacity.org/cvvs/search/'
def squash(x): return re.sub(r'\s+', ' ', x)
def post(path, d):
    time.sleep(2.5)
    return urllib.request.urlopen(BASE + path, data=urllib.parse.urlencode(d).encode(), timeout=120).read().decode('latin-1')
base = {'sessiondate': "'All'", 'startdate': '12/02/2026', 'enddate': '12/09/2026', 'type': "'All'", 'cfn': '',
        'relevant_cd': "'All'", 'member_new': '50', 'member_old': "'All'", 'vote': "'All'", 'description': ''}
r = post('results.cfm', base)
for m in re.finditer(r'<script[^>]*>(.*?)</script>', r, re.S): print('SCRIPT:', squash(m.group(1))[:1500])
for m in re.finditer(r'<form[^>]*>', r): print('FORMTAG:', m.group(0))
for m in re.finditer(r'<input[^>]*type="?hidden"?[^>]*>', r, re.I): print('HIDDEN:', m.group(0)[:300])
i = r.find('class="evenclass"'); j = r.find('</tr>', r.find('</tr>', i) + 5)
print('ROWS:', squash(r[i:j + 5])[:3000])
v = re.search(r'votedetails\.cfm\?voteid=(\d+)', r).group(1)
time.sleep(2.5)
d = urllib.request.urlopen(BASE + 'votedetails.cfm?voteid=' + v, timeout=60).read().decode('latin-1')
k = d.find('<body'); print('DETAILS:', squash(re.sub(r'<(img|td|table|tr)[^>]*>', lambda m: '<' + m.group(1) + '>', d[k:]))[:5000])
big = post('results.cfm', dict(base, member_new="'All'", startdate='01/01/2025', enddate='12/09/2026'))
k = big.find('resultsmessage'); print('BIG:', squash(big[k:k + 800]))
