#!/usr/bin/env python3
"""Probe the NC SBE campaign finance search pages: prints page structure only (no transaction data)."""
import html.parser, re, sys, time, urllib.request, http.cookiejar

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def get(url):
    time.sleep(2)
    try:
        r = op.open(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60)
        b = r.read()
        print(f'GET {url} -> {r.status} {len(b)} bytes, ctype {r.headers.get("Content-Type")}', flush=True)
        return b.decode('utf-8', 'replace')
    except Exception as e:
        print(f'GET {url} -> {type(e).__name__}: {e}', flush=True)
        return ''

class P(html.parser.HTMLParser):
    def __init__(s):
        super().__init__(); s.sel = None; s.opts = []; s.out = []
    def handle_starttag(s, t, a):
        a = dict(a)
        if t == 'form': s.out.append(f'FORM {a}')
        elif t == 'input': s.out.append(f'  input name={a.get("name")} id={a.get("id")} type={a.get("type")} value={(a.get("value") or "")[:40]!r}')
        elif t == 'select': s.sel = a; s.opts = []
        elif t == 'option' and s.sel is not None: s.opts.append(a.get('value'))
        elif t == 'script' and a.get('src'): s.out.append(f'  script {a["src"]}')
        elif t == 'a' and a.get('href') and re.search(r'export|csv|download|handler', a['href'], re.I): s.out.append(f'  a {a["href"]}')
        elif t == 'button': s.out.append(f'  button {a}')
    def handle_endtag(s, t):
        if t == 'select' and s.sel is not None:
            s.out.append(f'  select name={s.sel.get("name")} id={s.sel.get("id")} n={len(s.opts)} opts={s.opts[:80]}'); s.sel = None

for u in ['https://cf.ncsbe.gov/robots.txt']:
    print(get(u)[:1500])
base = 'https://cf.ncsbe.gov'
scripts = set()
for u in ['/CFTxnLkup/', '/CFTxnLkup/AdvancedSearch', '/CFOrgLkup/']:
    h = get(base + u)
    p = P(); p.feed(h)
    print('\n'.join(p.out))
    for m in re.finditer(r'<script[^>]*src="([^"]+)"', h):
        scripts.add(m.group(1))
    # inline scripts: lines mentioning ajax/url/handler/export
    for m in re.finditer(r'<script(?![^>]*src)[^>]*>(.*?)</script>', h, re.S):
        for line in m.group(1).splitlines():
            if re.search(r'url|handler|export|csv|ajax|action|fetch\(|location', line, re.I):
                print('  inline:', line.strip()[:220])
for s in sorted(scripts):
    if s.startswith('http') and 'ncsbe' not in s: continue
    u = s if s.startswith('http') else base + (s if s.startswith('/') else '/' + s)
    if re.search(r'jquery|bootstrap|kendo\.all|popper', u, re.I): continue
    js = get(u)
    for line in js.splitlines():
        if re.search(r'handler|export|csv|ajax|url\s*:|\.post\(|fetch\(', line, re.I):
            print('  js:', line.strip()[:220])
