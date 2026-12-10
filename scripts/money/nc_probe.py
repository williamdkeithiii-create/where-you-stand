#!/usr/bin/env python3
"""Probe the NC SBE transaction search result page: prints structure only (no transaction data, no names)."""
import html.parser, re, sys, time, urllib.request, urllib.parse, http.cookiejar

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
BASE = 'https://cf.ncsbe.gov'

def req(url, data=None, hdr=None):
    time.sleep(3)
    h = {'User-Agent': UA}
    h.update(hdr or {})
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    try:
        r = op.open(urllib.request.Request(url, data=body, headers=h), timeout=120)
        b = r.read()
        print(f'{"POST" if body else "GET"} {url} -> {r.status} {len(b)} bytes, ctype {r.headers.get("Content-Type")}, '
              f'disp {r.headers.get("Content-Disposition")}, final {r.geturl()}', flush=True)
        return b.decode('utf-8', 'replace'), r
    except Exception as e:
        print(f'{url} -> {type(e).__name__}: {e}', flush=True)
        try: print(e.read()[:600])
        except Exception: pass
        return '', None

def redact(s):
    # drop quoted strings that look like names (contain a space, no slash/handler)
    return re.sub(r'"([^"/?=]*\s[^"/?=]*)"', '"<x>"', s)

class P(html.parser.HTMLParser):
    def __init__(s):
        super().__init__(); s.out = []; s.intd = 0
    def handle_starttag(s, t, a):
        a = dict(a)
        if t == 'form': s.out.append(f'FORM {a}')
        elif t == 'input' and a.get('type') != 'checkbox': s.out.append(f'  input name={a.get("name")} id={a.get("id")} type={a.get("type")} value={(a.get("value") or "")[:30]!r}')
        elif t == 'script' and a.get('src'): s.out.append(f'  script {a["src"]}')
        elif t == 'a' and a.get('href') and re.search(r'export|csv|download|handler|excel|page', a['href'], re.I): s.out.append(f'  a {a["href"]}')
        elif t == 'button' and 'navbar' not in str(a): s.out.append(f'  button {a}')
        elif t in ('table', 'th') or (t == 'div' and re.search(r'grid|result|export', str(a), re.I)): s.out.append(f'  {t} {a}')

def show(h):
    p = P(); p.feed(h); print('\n'.join(p.out))
    txt = re.sub(r'<[^>]+>', ' ', re.sub(r'<script.*?</script>|<style.*?</style>|<td.*?</td>', ' ', h, flags=re.S))
    for m in re.finditer(r'[^.\n]{0,80}\b(records?|results?|found|items?|export|maximum|limit|exceed)\b[^.\n]{0,80}', txt, re.I):
        print('  text:', ' '.join(m.group(0).split())[:200])
    for m in re.finditer(r'<script(?![^>]*src)[^>]*>(.*?)</script>', h, re.S):
        s = m.group(1)
        if 'KendoLicensing' in s or 'sitesUrl' in s: continue
        for k in re.finditer(r'.{0,120}(transport|read|url|excel|toolbar|export|handler|pageSize|serverPaging|total|csv|fileName|proxy).{0,160}', s, re.I):
            print('  js:', redact(k.group(0))[:300])
    return h



import json, collections, csv, io
h, _ = req(BASE + '/CFOrgLkup/CommitteeGeneralResult?name=*&useOrgName=True&useCandName=False&useInHouseName=False&useAcronym=False')
m = re.search(r'"data":\{"Data":(\[.*?\]),"Total":(\d+)', h, re.S)
print('wildcard committees:', (m.group(2) if m else None), re.search(r'Results Returned:\s*\d+', h))
if m:
    d = json.loads(m.group(1))
    print(len(d), collections.Counter(x['StatusDesc'] for x in d).most_common(), collections.Counter((x['SBoEID'] or '')[:3] + (x['SBoEID'] or '')[-6:-4] for x in d).most_common(10))
    print('example keys', list(d[0].keys()))
else:
    i = h.find('divResultCount'); print(re.sub(r'\s+', ' ', h[i:i+400]))
c, _ = req('https://s3.amazonaws.com/dl.ncsbe.gov/Elections/2026/Candidate%20Filing/Candidate_Listing_2026.csv')
rows = list(csv.reader(io.StringIO(c.lstrip('﻿'))))
print('CANDLIST header', rows[0], 'rows', len(rows) - 1)
hi = {k: i for i, k in enumerate(rows[0])}
cn = [k for k in rows[0] if 'contest' in k.lower()][0]
print(collections.Counter(r[hi[cn]] for r in rows[1:] if re.search(r'NC (HOUSE|STATE SENATE)|SENATE|HOUSE', r[hi[cn]])).most_common(8))
for k in rows[0]:
    if re.search(r'party|election|contest|has_primary|is_unexpired|vote_for|term|status', k, re.I):
        print(' ', k, collections.Counter(r[hi[k]] for r in rows[1:]).most_common(8))
l, _ = req('https://s3.amazonaws.com/dl.ncsbe.gov/Elections/layout_candidate_listing.txt'); print(l[:2500])
sys.exit(0)
h, _ = req(BASE + '/CFTxnLkup/AdvancedSearch')
tok = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', h).group(1)
form = [('Filter.ReceiptAll', 'true'), ('Filter.ReceiptAll', 'false'), ('Filter.ExpenditureAll', 'false'),
        ('Filter.CommitteeAll', 'false'), ('Filter.SelectedCommitteeTypes', 'CNC'),
        ('Filter.PartyAll', 'true'), ('Filter.PartyAll', 'false'),
        ('Filter.OfficeAll', 'false'), ('Filter.SelectedOfficeTypes', 'GOV '),
        ('Filter.CommitteeIDs', ''), ('Filter.CommitteeNames', ''),
        ('Filter.StartDate', '01/01/2025'), ('Filter.EndDate', ''), ('Filter.AmountFrom', ''), ('Filter.AmountTo', ''),
        ('Filter.FirstName', ''), ('Filter.OrgName', ''), ('Filter.LastName', ''), ('Filter.NameSoundsLike', 'false'),
        ('Filter.SelectedState', ''), ('Filter.Purpose', ''), ('Filter.Profession', ''), ('Filter.ProfessionSoundsLike', 'false'),
        ('Filter.PaymentMethodSelected', ''), ('Filter.EmployerName', ''), ('Filter.EmployerSoundsLike', 'false'),
        ('__RequestVerificationToken', tok)]
h, r = req(BASE + '/CFTxnLkup/AdvancedSearch', form)
show(h)

import json, csv, io, collections
def export(offices, label):
    h, _ = req(BASE + '/CFTxnLkup/AdvancedSearch')
    tok = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', h).group(1)
    f = [x for x in form if x[0] not in ('Filter.SelectedOfficeTypes', '__RequestVerificationToken')]
    f += [('Filter.SelectedOfficeTypes', o) for o in offices] + [('__RequestVerificationToken', tok)]
    h, r = req(BASE + '/CFTxnLkup/AdvancedSearch', f)
    sp = html.unescape(re.search(r'data-search-params="([^"]*)"', h).group(1)) if False else None
    m = re.search(r"data-search-params='([^']*)'", h) or re.search(r'data-search-params="([^"]*)"', h)
    import html as H
    sp = H.unescape(m.group(1))
    tok2 = re.search(r'id="frmExport".*?name="__RequestVerificationToken"[^>]*value="([^"]+)"', h, re.S).group(1)
    t0 = time.time()
    b, r = req(BASE + '/CFTxnLkup/Export', [('searchParamsJson', sp), ('__RequestVerificationToken', tok2)])
    print(label, 'export secs', round(time.time() - t0, 1), 'cookies', [(c.name, c.value[:20]) for c in cj if 'Download' in c.name])
    if not b: return
    print('first bytes repr:', repr(b[:3]), 'lines', b.count('\n'))
    rows = list(csv.reader(io.StringIO(b.lstrip('﻿'))))
    hdr = rows[0]; print('HEADER', hdr); print('rows', len(rows) - 1)
    safe = re.compile(r'type|form|office|party|method|report|state|committee|county|date|amount|sum', re.I)
    bad = re.compile(r'name|addr|street|employ|prof|job|city|zip|purpose|desc', re.I)
    for i, c in enumerate(hdr):
        vals = collections.Counter(r[i] for r in rows[1:] if len(r) > i)
        if safe.search(c) and not bad.search(c) or c.lower() in ('committee name', 'committee sboe id'):
            print(f'  col {c!r}: distinct {len(vals)} top {vals.most_common(12)}')
        else:
            print(f'  col {c!r}: distinct {len(vals)} (values not printed)')

