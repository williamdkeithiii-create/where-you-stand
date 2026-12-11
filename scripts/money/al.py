#!/usr/bin/env python3
"""Alabama state campaign money (probe stage 4): check one data file's shape (header and type-column counts only)
and the committee search by office. No contributor names printed. Exits non-zero.
"""
import csv
import io
import json
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from collections import Counter

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://fcpa.alabamavotes.gov/'


def get(u, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=600)
    b = r.read()
    print('  GET', u[:120], r.headers.get('Content-Type'), r.headers.get('Content-Disposition'), len(b))
    return b if raw else b.decode('utf-8', 'replace')


h = get(BASE + 'page.request.do?page=page.acfPublicPrincipalCampaignCommitteeSearch')
for t in re.findall(r'<input[^>]*(?:hidden|pccType)[^>]*>', h):
    print('hidden:', t[:200])
m = re.search(r'id="pccTypeId"[^>]*value="([^"]*)"', h) or re.search(r'value="([^"]*)"[^>]*id="pccTypeId"', h)
pcc = m.group(1) if m else ''
for office in ('41', '23'):
    crit = [{'field_key': 'office', 'comparison_type': 'equalTo', 'comparison_value_1': office},
            {'field_key': 'committeeType', 'comparison_type': 'equalTo', 'comparison_value_1': pcc}]
    r = json.loads(get(BASE + 'page.request.do?page=com.acf.common.page.committeesearchresults&' + urllib.parse.urlencode(
        {'pageNumber': 1, 'pageSize': 50, 'sortDirection': 'ASC', 'sortBy': 'candidateLastName', 'criteria': json.dumps(crit)})))
    print('office', office, 'total', r['data'].get('totalRecords'), 'items:', r['data']['list'][:4])
b = get(BASE + 'page.request.do?page=getTransactionData&id=12', raw=True)
print('magic', b[:4])
if b[:2] == b'PK':
    z = zipfile.ZipFile(io.BytesIO(b))
    print('zip entries:', [(i.filename, i.file_size) for i in z.infolist()])
    data = z.read(z.infolist()[0]).decode('utf-8-sig', 'replace')
else:
    data = b.decode('utf-8-sig', 'replace')
rd = csv.reader(io.StringIO(data))
hdr = next(rd)
print('header:', hdr)
cnt = {k: Counter() for k in ('CONTRIBUTION TYPE', 'CONTRIBUTOR TYPE', 'COMMITTEE TYPE', 'AMENDED')}
idx = {k: hdr.index(k) for k in cnt if k in hdr}
n = 0
ids = Counter()
for row in rd:
    n += 1
    for k, i in idx.items():
        if i < len(row):
            cnt[k][row[i]] += 1
    ids[row[0] if row else ''] += 1
print('rows', n, 'distinct ORG IDs', len(ids), 'sample ORG IDs', list(ids)[:5])
for k, v in cnt.items():
    print(k, v.most_common(30))
sys.exit(3)
