#!/usr/bin/env python3
"""Print the structure (action, method, field names, option values) of the Florida Division of
Elections public query forms, so the fetcher can use the right field names. No data rows read."""
import html.parser, sys, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
PAGES = ['https://dos.elections.myflorida.com/campaign-finance/contributions/',
         'https://dos.elections.myflorida.com/candidates/downloadcanlist.asp']

class P(html.parser.HTMLParser):
    def __init__(s):
        super().__init__(); s.sel = None; s.opt = None; s.text = ''
    def handle_starttag(s, t, a):
        a = dict(a)
        if t == 'form': print('FORM', a)
        elif t == 'input': print('  INPUT', {k: a.get(k) for k in ('type', 'name', 'value', 'checked', 'id')})
        elif t == 'select': s.sel = a.get('name'); s.n = 0; print('  SELECT', a.get('name'))
        elif t == 'option': s.opt = a; s.text = ''
        elif t == 'textarea': print('  TEXTAREA', a.get('name'))
        elif t == 'label': s.lab = ''
    def handle_data(s, d):
        if s.opt is not None: s.text += d
    def handle_endtag(s, t):
        if t == 'option' and s.opt is not None:
            s.n += 1
            txt = ' '.join(s.text.split())
            if s.n <= 25 or any(x in txt for x in ('2025', '2026', '2028', 'Governor', 'Senat', 'Represent', 'Tab', 'Agric', 'Financial', 'Attorney')):
                print('    OPT', repr(s.opt.get('value')), txt[:70], 'SEL' if 'selected' in s.opt else '')
            s.opt = None
        if t == 'select': s.sel = None

for u in PAGES:
    print('=====', u)
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60).read().decode('latin-1')
    except Exception as e:
        print('ERR', e); continue
    print('bytes', len(b))
    P().feed(b)
    # radio labels context
    import re
    for m in re.finditer(r'type="?radio"?[^>]*>([^<]{0,80})', b, re.I):
        print('  RADIOTXT', m.group(0)[:200].replace('\n', ' '))
