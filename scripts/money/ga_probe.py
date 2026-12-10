#!/usr/bin/env python3
"""Discovery only: print how the public Candidates page builds its search request."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
js = urllib.request.urlopen(urllib.request.Request('https://peachfile.ethics.ga.gov/chunk-V3AKNFLI.js', headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
for m in re.finditer(r'getCandidateDetails\(e,i\)\{', js):
    print('CTX', js[m.start():m.start() + 2600])
i = js.find('candidatePublicServices.getCandidateCommitteeDetails(n)')
print('BEFORE', js[max(0, i - 2600):i + 80])
