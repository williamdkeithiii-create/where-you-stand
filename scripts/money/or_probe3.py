#!/usr/bin/env python3
"""Probe ORESTAR: transaction export format, export size cap, committee-by-election search. No donor names printed."""
import http.cookiejar, re, sys, time, urllib.parse, urllib.request, io
sys.path.insert(0, 'scripts/money')
from probe import P
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://secure.sos.state.or.us'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
TOK = {}
def req(path, data=None, ref=None):
    time.sleep(3)
    h = {'User-Agent': UA, 'Referer': ref or B + '/orestar/gotoPublicTransactionSearch.do'}
    h.update(TOK)
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    r = op.open(urllib.request.Request(B + path, data=body, headers=h), timeout=300)
    return r, r.read()
def token(ref):
    global TOK
    time.sleep(2)
    rq = urllib.request.Request(B + '/orestar/JavaScriptServlet', data=b'', headers={'User-Agent': UA,
         'FETCH-CSRF-TOKEN': '1', 'X-Requested-With': 'XMLHttpRequest', 'Referer': ref})
    tn, tv = op.open(rq, timeout=60).read().decode().strip().split(':', 1)
    TOK = {tn: tv}
    return tn, tv
def txsearch(start, end):
    r, b = req('/orestar/gotoPublicTransactionSearch.do')
    s = b.decode('utf-8', 'replace')
    act = re.search(r'action="([^"]*gotoPublicTransactionSearchResults[^"]*)"', s).group(1)
    tn, tv = token(B + '/orestar/gotoPublicTransactionSearch.do')
    form = {'cneSearchButtonName': 'search', 'cneSearchPageIdx': '0', 'cneSearchFilerCommitteeTxtSearchType': 'C',
            'cneSearchTranStartDate': start, 'cneSearchTranEndDate': end, 'cneSearchTranType': 'C',
            'cneSearchContributorTxtSearchType': 'C', tn: tv}
    r, b = req(act.split(';')[0], form)
    s = b.decode('utf-8', 'replace')
    m = re.search(r'([\d,]+) records found', s)
    print('search', start, end, '->', m.group(1) if m else 'no count', '| msg:',
          [' '.join(x.split())[:150] for x in re.findall(r'(?i)[^<>]{0,60}(?:exceed|limit|maximum|too many|narrow)[^<>]{0,80}', s)][:3])
    return s
s = txsearch('11/03/2025', '11/03/2025')
tn, tv = list(TOK.items())[0]
r, b = req('/orestar/XcelCNESearch?' + urllib.parse.urlencode({tn: tv}), ref=B + '/orestar/gotoPublicTransactionSearchResults.do')
print('export type', r.headers.get('Content-Type'), 'disp', r.headers.get('Content-Disposition'), 'bytes', len(b))
print('first bytes', b[:16])
t = b.decode('utf-8', 'replace')
if t.lstrip().startswith('<'):
    hdr = re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', t, re.S | re.I)[:60]
    print('html-table first cells (header):', [re.sub('<[^>]+>', '', h).strip() for h in hdr[:45]])
    print('rows', len(re.findall(r'<tr', t, re.I)))
else:
    first = t.splitlines()[0] if t else ''
    print('first line (header):', first[:1500])
    print('lines', t.count('\n'))
# bigger windows to find caps
for a, z in [('10/01/2025', '10/31/2025'), ('01/01/2025', '12/10/2026')]:
    txsearch(a, z)
# committee search by election
r, b = req('/orestar/GotoSearchByElection.do')
p = P(); p.feed(b.decode('utf-8', 'replace'))
print('\n'.join(l for l in p.out if not l.startswith('  A ') and 'SCRIPT' not in l))
