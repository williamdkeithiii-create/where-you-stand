#!/usr/bin/env python3
"""Michigan state candidate money -- PROBE stage: looks at the official download pages and file layouts.
Prints only page structure, column names and code counts (never contributor names)."""
import html, io, json, os, re, subprocess, sys, tempfile, time, urllib.request, zipfile
from collections import Counter

UA = {'User-Agent': 'Mozilla/5.0 (where-you-stand data bot)'}
LEGACY = 'https://www.michigan.gov/sos/0,4670,7-127-1633_8723_8751-169289--,00.html'
EXPORT = 'https://mi-boe.entellitrak.com/etk-mi-boe-prod/page.request.do?page=gov.mi.boe.component.cfrexport.page.cfrexportdownload'


def get(url, binary=False, data=None, hdr=None):
    h = dict(UA); h.update(hdr or {})
    r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=120)
    b = r.read()
    print('GET', url[:140], r.status, r.headers.get('Content-Type'), len(b), 'final', r.geturl()[:140], flush=True)
    return b if binary else b.decode('utf-8', 'replace')


def probe_export():
    try: t = get(EXPORT)
    except Exception as e: print('export page failed:', e); return
    try:
        js = get(EXPORT + '.js')
        print('----- export page JS -----'); print(js[:12000]); print('----- end JS -----')
    except Exception as e: print('export js failed:', e)
    i = t.find('<body'); print('----- body -----'); print(re.sub(r'\n\s*\n+', '\n', t[i:i + 5000])); print('----- end body -----')
    for m in sorted(set(re.findall(r'''(?:src|href|action|url)\s*[:=]\s*["']([^"']{3,200})["']''', t))): print('  ref:', m)
    for m in sorted(set(re.findall(r'''["']([^"'\s]*(?:ajax|Ajax|cfrexport|\.zip|download|Download|servlet|\.do\?)[^"'\s]*)["']''', t))): print('  hint:', m[:200])
    i = t.find('cfrexport'); 
    for k in [m.start() for m in re.finditer(r'(?i)datatable|ajax|tableData|fileDownload', t)][:12]:
        print('  ctx:', re.sub(r'\s+', ' ', t[max(0, k - 200):k + 300]))


def probe_legacy():
    tmp = tempfile.mkdtemp()
    t = None
    for u in (LEGACY, 'https://www.michigan.gov/sos/elections/disclosure/cfr/committee-search/intro/welcome-to-the-michigan-campaign-finance-searchable-database'):
        try: t = get(u, hdr={'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en-US,en;q=0.9'}); break
        except Exception as e: print('legacy page failed:', u[:90], e)
    if t is None: return
    links = sorted(set(html.unescape(x) for x in re.findall(r'href="([^"]+\.7z[^"]*)"', t)))
    for l in links: print('  7z:', l[:200])
    for l in links:
        if not re.search(r'/(2025|2026)_mi_cfr', l): continue
        url = l if l.startswith('http') else 'https://www.michigan.gov' + l
        b = get(url, binary=True); p = os.path.join(tmp, os.path.basename(url.split('?')[0]))
        open(p, 'wb').write(b)
        out = subprocess.run(['7z', 'x', '-y', '-o' + p + '_x', p], capture_output=True, text=True)
        print('7z rc', out.returncode, out.stdout[-300:])
        for dp, _, fs in os.walk(p + '_x'):
            for f in fs:
                fp = os.path.join(dp, f); print('  file', fp.replace(tmp, ''), os.path.getsize(fp))
                with open(fp, encoding='latin-1', newline='') as fh:
                    head = fh.readline(); print('    header:', head.strip()[:600])
                    delim = '\t' if head.count('\t') > head.count(',') else ','
                    import csv
                    rd = csv.reader(fh, delimiter=delim); cols = next(csv.reader([head], delimiter=delim))
                    cnt = {c: Counter() for c in cols if re.search(r'(?i)type|desc|year|com_type|office|form|status|party', c)}
                    dates = Counter(); n = 0
                    for r in rd:
                        n += 1
                        for c in cnt:
                            i = cols.index(c)
                            if i < len(r): cnt[c][r[i][:40]] += 1
                        for i, c in enumerate(cols):
                            if re.search(r'(?i)date', c) and i < len(r): dates[r[i][:7]] += 1
                    print('    rows', n)
                    for c, k in cnt.items(): print('    ', c, k.most_common(15))
                    print('     date months', sorted(dates.items())[-20:])


probe_export()
probe_legacy()
