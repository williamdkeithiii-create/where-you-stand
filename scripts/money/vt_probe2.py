#!/usr/bin/env python3
"""Probe: list API path strings in the Vermont campaign finance web app's JavaScript. No donor data."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
base = 'https://campaignfinance.vermont.gov/'
h = urllib.request.urlopen(urllib.request.Request(base, headers={'User-Agent': UA}), timeout=60).read().decode()
for js in re.findall(r'src="([^"]+\.js[^"]*)"', h):
    u = js if js.startswith('http') else base + js.lstrip('/')
    try:
        t = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
    except Exception as e:
        print(u, 'ERR', e); continue
    print('=====', u, len(t))
    seen = set()
    for m in re.finditer(r'["\'`]([^"\'`\s]{0,80}(?:api|Api|API|Search|search|Export|export|Download|download|Contribution|contribution|Receipt|receipt|Transaction|transaction|Public|public)[^"\'`\s]{0,80})["\'`]', t):
        s = m.group(1)
        if s not in seen and ('/' in s or 'http' in s):
            seen.add(s); print('  ', s)
    for m in re.finditer(r'(apiUrl|baseUrl|apiBase|API_URL|environment)[^;]{0,200}', t):
        print('  ENV', m.group(0)[:220])
