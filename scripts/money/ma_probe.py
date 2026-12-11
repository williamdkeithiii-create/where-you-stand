#!/usr/bin/env python3
"""Probe: OCPF public API reference (endpoint paths and parameter names) and ocpf.us data links. No donor data."""
import json, re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=90).read().decode('utf-8', 'replace')
h = get('https://api.ocpf.us/swagger')
print('SWAGGER PAGE', len(h), re.findall(r'(?:url|href|src)\s*[:=]\s*["\']([^"\']+)', h)[:30])
cands = re.findall(r'["\']([^"\']*swagger[^"\']*\.json)["\']', h)
for js in ['index.js']:
    try:
        t = get('https://api.ocpf.us/swagger/' + js)
        print('INDEXJS', t[:800])
        cands += re.findall(r'["\']([^"\']*\.json)["\']', t)
    except Exception as e:
        print('idx err', e)
for js in re.findall(r'src="([^"]+\.js)"', h):
    try:
        t = get(js if js.startswith('http') else 'https://api.ocpf.us/swagger/' + js.lstrip('./'))
        cands += re.findall(r'["\']([^"\']*swagger[^"\']*\.json)["\']', t)
    except Exception as e:
        print('js err', js, e)
print('SPEC CANDIDATES', cands)
for c in cands[:3]:
    u = c if c.startswith('http') else 'https://api.ocpf.us/' + c.lstrip('/')
    try:
        spec = json.loads(get(u))
    except Exception as e:
        print('spec err', u, e); continue
    for path, ops in spec.get('paths', {}).items():
        for meth, op in ops.items():
            ps = [(p.get('name'), p.get('in'), (p.get('schema') or {}).get('type'), (p.get('description') or '')[:80]) for p in op.get('parameters', [])]
            print('PATH', meth.upper(), path, ps)
    break
t = get('https://www.ocpf.us/')
for js in re.findall(r'src="([^"]+main[^"]*\.js)"', t):
    m = get('https://www.ocpf.us' + js)
    print('OCPF JS', js, len(m))
    for s2 in sorted(set(re.findall(r'["\'`](/?(?:search|data|download|bulk|filer|reports?|items)[A-Za-z0-9/_${}.?=&-]{0,80})["\'`]', m, re.I)))[:150]:
        print('  OCPF PATH', s2)
    for s2 in sorted(set(re.findall(r'https?://[a-z0-9.-]*ocpf[a-z0-9./_-]*', m)))[:40]:
        print('  OCPF URL', s2)
