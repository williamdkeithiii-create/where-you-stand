#!/usr/bin/env python3
"""Tennessee state campaign money (probe stage 3): sizes of contribution searches by contributor kind, and the shape
of the CSV export and the 'More' batch. Prints counts and headers only (no names). Exits non-zero.
"""
import csv
import http.cookiejar
import io
import re
import sys
import time
import urllib.parse
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
B = 'https://apps.tn.gov/tncamp/public/'
NREQ = 0


def req(u, data=None):
    global NREQ
    time.sleep(2)
    NREQ += 1
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA}), timeout=300)
    return r.read().decode('latin-1', 'replace'), r.headers.get('Content-Type')


def search(frm, ey, ry):
    req(B + 'cesearch.htm')
    f = [('searchType', 'contributions'), ('toType', 'candidate'), (frm, 'true'), ('electionYearSelection', ey),
         ('yearSelection', ry), ('typeOf', 'all'), ('amountSelection', 'equal'), ('typeField', 'true'),
         ('amountField', 'true'), ('dateField', 'true'), ('electionYearField', 'true'), ('reportNameField', 'true'),
         ('recipientNameField', 'true'), ('contributorNameField', 'true'), ('candidatePACNameField', 'true'),
         ('_continue', 'Search')]
    h, _ = req(B + 'cesearch.htm', f)
    m = re.search(r'([\d,]+) results? found', h)
    more = 'More records available' in h
    return (m.group(1) if m else ('one' if 'One item found' in h else 'none')), more, h


for frm in ('fromIndividual', 'fromOrganization', 'fromPAC', 'fromCandidate'):
    n, more, h = search(frm, '234', '2025')
    print(frm, 'election 2026 / report 2025:', n, 'more' if more else '')
n, more, h = search('fromOrganization', '234', '2025')
c, ct = req(B + 'ceresults.htm?d-1341904-e=1&6578706f7274=1')
rows = list(csv.reader(io.StringIO(c)))
print('export content-type', ct, 'rows', len(rows), 'header', rows[:1])
k = 0
while more and k < 3:
    h, _ = req(B + 'ceresultsnext.htm')
    m = re.search(r'([\d,]+) results? found', h)
    more = 'More records available' in h
    c, ct = req(B + 'ceresults.htm?d-1341904-e=1&6578706f7274=1')
    print('next batch:', m.group(1) if m else None, 'more' if more else '', 'export rows', len(list(csv.reader(io.StringIO(c)))))
    k += 1
print('requests', NREQ)
sys.exit(3)
