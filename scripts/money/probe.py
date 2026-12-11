#!/usr/bin/env python3
"""Probe public pages: print form structure and links only (no page body text). Standard library only.
Usage: python3 -I probe.py URL [URL ...]"""
import html.parser, http.cookiejar, sys, urllib.request, time

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


class P(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.sel, self.nopt = [], None, 0

    def handle_starttag(self, t, a):
        a = dict(a)
        if t == 'form':
            self.out.append(f'FORM action={a.get("action")} method={a.get("method")} name={a.get("name")} id={a.get("id")}')
        elif t in ('input', 'textarea', 'button'):
            self.out.append(f'  {t.upper()} name={a.get("name")} type={a.get("type")} id={a.get("id")} value={(a.get("value") or "")[:80]!r} onclick={(a.get("onclick") or "")[:120]!r}')
        elif t == 'select':
            self.sel, self.nopt = a.get('name'), 0
            self.out.append(f'  SELECT name={a.get("name")} id={a.get("id")}')
        elif t == 'option' and self.sel:
            self.nopt += 1
            if self.nopt <= 40:
                self.out.append(f'    OPT {a.get("value")!r}{" SELECTED" if "selected" in a else ""}')
        elif t == 'a' and a.get('href'):
            self.out.append(f'  A {a.get("href")[:200]}')
        elif t == 'script' and a.get('src'):
            self.out.append(f'  SCRIPT {a.get("src")}')
        elif t in ('iframe', 'frame'):
            self.out.append(f'  {t.upper()} {a.get("src")}')
        for k, v in a.items():
            if v and 'captcha' in (k + v).lower():
                self.out.append(f'  ** CAPTCHA-ish attr on {t}: {k}={v[:100]}')

    def handle_endtag(self, t):
        if t == 'select':
            self.sel = None


for u in sys.argv[1:]:
    print('=' * 20, u, flush=True)
    try:
        r = op.open(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60)
        b = r.read()
        print('status', r.status, 'final', r.geturl(), 'type', r.headers.get('Content-Type'), 'bytes', len(b))
        s = b.decode('utf-8', 'replace')
        p = P()
        p.feed(s)
        print('\n'.join(p.out[:400]))
        low = s.lower()
        for w in ('captcha', 'recaptcha', 'terms', 'disclaimer', 'export', 'download', 'csv', 'excel'):
            print(f'  word {w!r}: {low.count(w)}')
    except Exception as e:
        print('ERROR', type(e).__name__, e)
    time.sleep(2)
