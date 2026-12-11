#!/usr/bin/env python3
"""Probe the Campaign Spending Commission's open-data datasets (Socrata): metadata and counts only, no names."""
import json, time, urllib.parse, urllib.request
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
H = 'https://hicscdata.hawaii.gov'
def get(path):
    time.sleep(2)
    r = urllib.request.urlopen(urllib.request.Request(H + path, headers={'User-Agent': UA}), timeout=120)
    return r.read().decode('utf-8', 'replace')
for ds in ('jexd-xbcg', 'ue3d-efjr', 'yf4f-x3r4'):
    m = json.loads(get(f'/api/views/{ds}.json'))
    print('==', ds, m.get('name'))
    print('  updated', m.get('rowsUpdatedAt'), 'license', m.get('license'), 'attribution', m.get('attribution'))
    print('  columns', [(c.get('fieldName'), c.get('dataTypeName')) for c in m.get('columns', [])])
    print('  description', (m.get('description') or '')[:600])
q = {'$select': 'count(*)', '$where': "date >= '2025-01-01T00:00:00'"}
for ds in ('jexd-xbcg',):
    try:
        print('count since 2025:', get(f'/resource/{ds}.json?' + urllib.parse.urlencode(q)))
    except Exception as e:
        print('count query failed', e)
    for col in ('contributor_type', 'office', 'party', 'election_period'):
        try:
            print(col, get(f'/resource/{ds}.json?' + urllib.parse.urlencode({'$select': f'{col}, count(*)', '$group': col, '$order': 'count(*) desc', '$limit': 40})))
        except Exception as e:
            print(col, 'failed', e)
    try:
        print('max date', get(f'/resource/{ds}.json?' + urllib.parse.urlencode({'$select': 'max(date)'})))
    except Exception as e:
        print('max date failed', e)
