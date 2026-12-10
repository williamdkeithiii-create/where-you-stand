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
srcs = set(re.findall(r'<script[^>]*src="(/[^"]+)"', h))
for s in sorted(srcs):
    if re.search(r'_amountFields|_dateFields|_isOrg|_searchReset|flatpickr|site\.|_committeeSearch|AdvancedSearch\.cshtml|jquery', s): continue
    js, _ = req(BASE + s)
    for k in re.finditer(r'.{0,120}(handler|export|csv|url|ajax|fetch\(|location).{0,160}', js, re.I):
        print('  srcjs:', redact(k.group(0))[:300])
