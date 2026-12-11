#!/usr/bin/env python3
"""Probe the ORESTAR transaction search results page: links, forms, export link. No names printed."""
import http.cookiejar, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, 'scripts/money')
from probe import P
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://secure.sos.state.or.us'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u, data=None, ref=None):
    time.sleep(3)
    h = {'User-Agent': UA}
    if ref: h['Referer'] = ref
    r = op.open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data else None, headers=h), timeout=120)
    return r, r.read()
r, b = get(B + '/orestar/gotoPublicTransactionSearch.do')
s = b.decode('utf-8', 'replace')
act = re.search(r'action="([^"]*gotoPublicTransactionSearchResults[^"]*)"', s).group(1)
r, js = get(B + '/orestar/JavaScriptServlet', ref=B + '/orestar/gotoPublicTransactionSearch.do')
js = js.decode('utf-8', 'replace')
print('servlet bytes', len(js))
for line in js.splitlines():
    if re.search(r'xhr\.open|PAGE|injectGetForms\s*=|isLoadedWrapper|tokenName|domainStrict|%', line):
        print('  JS:', line.strip()[:200])
form = {'cneSearchButtonName': 'search', 'cneSearchPageIdx': '0', 'cneSearchFilerCommitteeTxtSearchType': 'C',
        'cneSearchTranStartDate': '11/03/2025', 'cneSearchTranEndDate': '11/03/2025', 'cneSearchTranType': 'C',
        'cneSearchContributorTxtSearchType': 'C'}
time.sleep(2)
rq = urllib.request.Request(B + '/orestar/JavaScriptServlet', data=b'', headers={'User-Agent': UA,
     'FETCH-CSRF-TOKEN': '1', 'X-Requested-With': 'XMLHttpRequest', 'Referer': B + '/orestar/gotoPublicTransactionSearch.do'})
tp = op.open(rq, timeout=60).read().decode().strip()
tn, tv = tp.split(':', 1)
print('token name', tn, 'value len', len(tv))
form[tn] = tv
time.sleep(3)
rq = urllib.request.Request(B + act, data=urllib.parse.urlencode(form).encode(), headers={'User-Agent': UA,
     'Referer': B + '/orestar/gotoPublicTransactionSearch.do', tn: tv})
r = op.open(rq, timeout=120); b = r.read()
s = b.decode('utf-8', 'replace')
print('results status', r.status, r.geturl(), len(b))
p = P(); p.feed(s)
for l in p.out:
    if 'tranRsn' in l or 'SCRIPT' in l: continue
    print(l)
for m in re.finditer(r'(?i)[^<>]{0,80}(export|excel|xls|csv|records? found|of \d+|exceed|limit)[^<>]{0,80}', s):
    print('  TXT:', ' '.join(m.group(0).split())[:200])
print('detail links', s.count('tranRsn='))
