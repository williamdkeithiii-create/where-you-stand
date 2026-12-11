#!/usr/bin/env python3
"""Probe ORESTAR: xlsx export header, committee-by-election results layout. No donor names printed."""
import http.cookiejar, re, sys, time, urllib.parse, urllib.request, io, zipfile
import xml.etree.ElementTree as ET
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
    rq = urllib.request.Request(B + '/orestar/JavaScriptServlet', data=b'', headers={'User-Agent': UA,
         'FETCH-CSRF-TOKEN': '1', 'X-Requested-With': 'XMLHttpRequest', 'Referer': ref})
    tn, tv = op.open(rq, timeout=60).read().decode().strip().split(':', 1)
    TOK = {tn: tv}
    return tn, tv
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
def xlsx_rows(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    print('zip names', z.namelist())
    ss = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(NS + 'si'):
            ss.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    sheet = [n for n in z.namelist() if n.startswith('xl/worksheets/sheet')][0]
    for row in ET.fromstring(z.read(sheet)).iter(NS + 'row'):
        out = []
        for c in row.iter(NS + 'c'):
            v = c.find(NS + 'v'); t = c.get('t')
            if t == 's': out.append(ss[int(v.text)])
            elif t == 'inlineStr': out.append(''.join(x.text or '' for x in c.iter(NS + 't')))
            else: out.append(v.text if v is not None else '')
        yield c.get('r'), out
r, b = req('/orestar/gotoPublicTransactionSearch.do')
act = re.search(r'action="([^"]*gotoPublicTransactionSearchResults[^"]*)"', b.decode()).group(1)
tn, tv = token(B + '/orestar/gotoPublicTransactionSearch.do')
form = {'cneSearchButtonName': 'search', 'cneSearchPageIdx': '0', 'cneSearchFilerCommitteeTxtSearchType': 'C',
        'cneSearchTranStartDate': '11/03/2025', 'cneSearchTranEndDate': '11/03/2025', 'cneSearchTranType': 'C',
        'cneSearchContributorTxtSearchType': 'C', tn: tv}
r, b = req(act.split(';')[0], form)
r, b = req('/orestar/XcelCNESearch?' + urllib.parse.urlencode({tn: tv}), ref=B + '/orestar/gotoPublicTransactionSearchResults.do')
rows = list(xlsx_rows(b))
print('rows', len(rows))
hdr = rows[0][1]
print('HEADER', hdr)
i = {h: k for k, h in enumerate(hdr)}
from collections import Counter
for col in ('Book Type', 'Sub Type', 'Tran Status', 'Tran Date'):
    if col in i:
        print(col, Counter(r[1][i[col]] for r in rows[1:] if len(r[1]) > i[col]).most_common(12))
# second token for a second search (same session)?
r, b = req(act.split(';')[0], dict(form, cneSearchTranStartDate='11/04/2025', cneSearchTranEndDate='11/04/2025'))
m = re.search(r'([\d,]+) records found', b.decode('utf-8', 'replace'))
print('second search same token ->', m.group(1) if m else 'NO COUNT', r.geturl()[:80])
# committee search by election
r, b = req('/orestar/GotoSearchByElection.do', ref=B + '/orestar/GotoSearchByElection.do')
s = b.decode('utf-8', 'replace')
act2 = re.search(r'action="([^"]*CommitteeSearchSecondPage[^"]*)"', s).group(1)
tn, tv = token(B + '/orestar/GotoSearchByElection.do')
f2 = {'yearActive': '2026', 'election': '', 'filerType': 'CANDALL', 'committeeOffice': 'SS', 'locationLevel': '',
      'partyAffiliation': '', 'controlledCommCanLastName': '', 'search': 'Submit', 'discontinuedSOO': 'false',
      'approvedSOO': 'false', 'pendingApprovalSOO': 'false', 'insufficientSOO': 'false', 'resolvedSOO': 'false',
      'rejectedSOO': 'false', 'buttonName': 'electionSearch', tn: tv}
r, b = req(act2.split(';')[0], f2, ref=B + '/orestar/GotoSearchByElection.do')
s = b.decode('utf-8', 'replace')
print('committee search', r.geturl()[:90], len(s))
for m in re.finditer(r'(?i)[^<>]{0,80}(records? found|export|excel|maximum)[^<>]{0,80}', s):
    print('  TXT:', ' '.join(m.group(0).split())[:200])
ths = [re.sub('<[^>]+>', '', x).strip() for x in re.findall(r'<th[^>]*>(.*?)</th>', s, re.S | re.I)]
print('TH', ths[:40])
p = P(); p.feed(s)
print('\n'.join(sorted(set(l.split('?')[0] for l in p.out if l.startswith('  A /orestar') ))))
# first data row cells (committee names and candidates are public filers)
trs = re.findall(r'<tr[^>]*>(.*?)</tr>', s, re.S | re.I)
for t in trs[:60]:
    cells = [' '.join(re.sub('<[^>]+>', ' ', x).split()) for x in re.findall(r'<td[^>]*>(.*?)</td>', t, re.S | re.I)]
    if cells and any(cells) and len(cells) >= 3 and len(cells) < 15:
        print('ROW', cells[:10])
links = re.findall(r'href="([^"]*(?:CommitteeSearch|Detail|committee)[^"]*)"', s, re.I)
print('detail links', len(links), links[:3])
