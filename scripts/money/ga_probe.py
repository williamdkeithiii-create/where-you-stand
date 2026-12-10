#!/usr/bin/env python3
"""Discovery only: filer-type code the public Candidates page sends."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
js = get('https://peachfile.ethics.ga.gov/chunk-V3AKNFLI.js')
imp = re.findall(r'import\{([^}]*)\}from"\./(chunk-[A-Z0-9]+\.js)"', js)
print('imports of ae:', [(b, a[:200]) for a, b in imp if re.search(r'\bas ae\b|\bae\b', a)])
for a, b in imp:
    if re.search(r'(\w+) as ae\b', a):
        src = re.search(r'(\w+) as ae\b', a).group(1)
        js2 = get('https://peachfile.ethics.ga.gov/' + b)
        for m in re.finditer(r'\w\.Candidate="([^"]+)"', js2):
            print('Candidate code in', b, m.group(0), js2[max(0, m.start()-300):m.start()+200])
for m in re.finditer(r'\w\.Candidate="([^"]+)"', js):
    print('local', m.group(0))
