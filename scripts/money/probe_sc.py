#!/usr/bin/env python3
"""Probe the South Carolina Ethics Commission public reporting site (no results requested): script bundles, API base
and endpoint names for public campaign data, and any captcha/terms text. Exits 1 so nothing is committed."""
import re, sys, time, urllib.request, urllib.parse
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
B = 'https://ethicsfiling.sc.gov/'
def get(u):
    time.sleep(2)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60)
        return r.geturl(), r.status, r.read().decode('utf-8', 'replace')
    except Exception as e:
        return u, getattr(e, 'code', None), str(e)
url, st, h = get(B + 'public/home')
print('==', url, st, len(h)); print(h[:800])
print('ROBOTS', get(B + 'robots.txt')[2][:400])
seen = {}
todo = [urllib.parse.urljoin(url, s) for s in re.findall(r'<script[^>]*src="([^"]+)"', h)]
while todo and len(seen) < 150:
    su = todo.pop()
    if su in seen or not su.startswith(B): continue
    _, st2, js = get(su); seen[su] = js
    todo += [urllib.parse.urljoin(su, x) for x in set(re.findall(r'["\']((?:\./)?(?:chunk-[A-Za-z0-9]+|[0-9a-z\-]+\.[0-9a-f]{8,}(?:\.chunk)?)\.js)["\']', js))]
print('NSCRIPTS', len(seen), [(k, len(v)) for k, v in seen.items()])
for su, js in seen.items():
    for m in re.finditer(r'(apiUrl|baseUrl|BaseUrl|webApiUrl|apiEndpoint|ApiUrl)\s*[:=]\s*["\'][^"\']+["\']', js): print('ENV', su, m.group(0))
    names = sorted(set(re.findall(r'["\'`]((?:/?api/)?[A-Za-z]+/[A-Za-z/]*(?:Export|Download|Csv|CSV|Contribution|Receipt|Search|Campaign|Public)[A-Za-z/]*)["\'`]', js)))
    if names: print('NAMES', su, names[:200])
    for k in ('recaptcha', 'grecaptcha', 'hcaptcha', 'Terms of', 'disclaimer'):
        for m in list(re.finditer(k, js))[:2]: print('CTX', k, js[max(0, m.start()-200): m.start()+250].replace('\n', ' '))
for su, js in seen.items():
    for m in list(re.finditer(r'https://[a-z0-9.\-]+\.sc\.gov[^"\'` ]*', js))[:20]: print('URL', su[-30:], m.group(0))
    for m in list(re.finditer(r'["\'`](?:/?api/)[^"\'`]{3,120}["\'`]', js))[:400]: print('API', m.group(0))
    for m in list(re.finditer(r'public/[a-zA-Z\-/]+', js))[:80]: print('ROUTE', m.group(0))
sys.exit(1)
