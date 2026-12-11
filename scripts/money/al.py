#!/usr/bin/env python3
"""Alabama state campaign money (probe stage 3): list the FCPA "Download Data" files and the committee search's
option values. Prints file metadata, form options and candidate-committee fields only. Exits non-zero.
"""
import json
import re
import sys
import urllib.parse
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://fcpa.alabamavotes.gov/'


def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    return r.read().decode('utf-8', 'replace')


j = json.loads(get(BASE + 'page.request.do?page=com.acf.common.page.transactiondatadownloadsresults&' +
                   urllib.parse.urlencode({'pageSize': 100, 'pageNumber': 1, 'sortDirection': 'ASC', 'sortBy': 'state'})))
print('download keys:', list(j.keys()), list(j.get('data', {}).keys()))
for it in j['data']['list']:
    print('file:', it)
h = get(BASE + 'page.request.do?page=page.acfPublicPrincipalCampaignCommitteeSearch')
for t in re.findall(r'<input[^>]*type="radio"[^>]*>', h):
    print('radio:', t[:200])
for sel in re.findall(r'<select([^>]*)>(.*?)</select>', h, re.S):
    opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel[1])
    print('select', sel[0].strip()[:150], len(opts), opts[:80])
for ctype in ('contains', 'startsWith', 'like'):
    crit = [{'field_key': 'candidateLastName', 'comparison_type': ctype, 'comparison_value_1': 'A'},
            {'field_key': 'committeeType', 'comparison_type': 'equalTo', 'comparison_value_1': ''}]
    try:
        r = json.loads(get(BASE + 'page.request.do?page=com.acf.common.page.committeesearchresults&' + urllib.parse.urlencode(
            {'pageNumber': 1, 'pageSize': 3, 'sortDirection': 'ASC', 'sortBy': 'candidateLastName', 'criteria': json.dumps(crit)})))
        print(ctype, 'total', r['data'].get('totalRecords'), 'first item:', r['data']['list'][:1])
    except Exception as e:  # noqa: BLE001
        print(ctype, 'error', type(e).__name__, e)
sys.exit(3)
