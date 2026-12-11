#!/usr/bin/env python3
"""Probe: how the OCPF site uses GroupByField, and grouped search shape. Prints code snippets, keys and counts only; no contributor names."""
import json, re, urllib.request, urllib.parse, time, collections
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def raw(u):
    time.sleep(2)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
h = raw('https://www.ocpf.us/')
js = re.findall(r'src="(/static/js/main[^"]+\.js)"', h)
t = raw('https://www.ocpf.us' + js[0])
for m in re.finditer(r'(?i)groupBy', t):
    print('JS', t[max(0, m.start()-200): m.start()+250].replace('\n', ' '))
    print('---')
for m in re.finditer(r'(?i)(terms of use|commercial|disclaimer)', t):
    print('TERMS', t[max(0, m.start()-200): m.start()+300].replace('\n', ' '))
