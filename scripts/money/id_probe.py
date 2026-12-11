#!/usr/bin/env python3
"""Probe the Idaho Sunshine public data-download feature (code context only). Prints no transaction rows."""
import re, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://sunshine.voteidaho.gov/'
js = urllib.request.urlopen(urllib.request.Request(BASE + 'main.d9f11cdb491e2a85.js', headers={'User-Agent': UA}), timeout=120).read().decode('utf-8', 'replace')
def show(kw, before=1500, after=2500, n=3):
    for mm in list(re.finditer(re.escape(kw), js))[:n]:
        print('[%s @%d] ...%s...' % (kw, mm.start(), js[max(0, mm.start()-before):mm.end()+after]))
        print()
show('.getDataDownloadDetails(', 2500, 2500)
show('.getDownloadDataDocument(', 2500, 2500)
show('.exportPublicDownloadData(', 3000, 1500)
show('Authorization', 800, 800, 6)
show('downloadDocument(', 300, 1500, 2)
show('"publicdownload"', 300, 600, 2)
show('DataDownload=', 300, 300, 3)
