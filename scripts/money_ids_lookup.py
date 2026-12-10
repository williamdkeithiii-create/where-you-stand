#!/usr/bin/env python3
"""One-off look-up (test branch): official FEC totals for members the page shows with no campaign money."""
import json, os, sys, time, urllib.parse, urllib.request
KEY = os.environ.get('FEC_API_KEY') or 'DEMO_KEY'
def get(path, params):
    q = urllib.parse.urlencode(dict(params, api_key=KEY), doseq=True)
    for i in range(5):
        try:
            with urllib.request.urlopen('https://api.open.fec.gov/v1/' + path + '?' + q, timeout=60) as r: return json.load(r)
        except Exception as e:
            print('retry', path, e); time.sleep(10 * (i + 1))
    return {}
leg = {p['id']['bioguide']: p for p in json.load(open(sys.argv[1]))}
for b in sys.argv[2:]:
    p = leg.get(b) or {}
    print('MEMBER', b, (p.get('name') or {}).get('official_full'), 'legislators fec ids:', (p.get('id') or {}).get('fec'))
    ids = set((p.get('id') or {}).get('fec') or [])
    nm = (p.get('name') or {}).get('last', '')
    st = ((p.get('terms') or [{}])[-1]).get('state', '')
    for r in get('candidates/search/', {'q': nm, 'state': st, 'per_page': 20}).get('results', []):
        if 2026 in (r.get('election_years') or []) or 2024 in (r.get('election_years') or []): ids.add(r['candidate_id'])
    for c in sorted(ids):
        for full in ('false',):
            for r in get(f'candidate/{c}/totals/', {'cycle': 2026, 'election_full': full}).get('results', []):
                print(' TOT', c, json.dumps({k: r.get(k) for k in ('receipts', 'individual_contributions', 'other_political_committee_contributions',
                      'political_party_committee_contributions', 'candidate_contribution', 'loans_made_by_candidate',
                      'transfers_from_other_authorized_committee', 'last_cash_on_hand_end_period', 'coverage_end_date', 'last_report_type_full')}))
        cm = get(f'candidate/{c}/committees/', {'cycle': 2026}).get('results', [])
        print(' CMTES', c, [(x['committee_id'], x.get('designation'), x.get('name')) for x in cm])
        for x in cm:
            if x.get('designation') in ('P', 'A'):
                for r in get('totals/house-senate/', {'committee_id': x['committee_id'], 'cycle': 2026}).get('results', []):
                    print('  CTOT', x['committee_id'], r.get('receipts'), r.get('coverage_end_date'), r.get('last_cash_on_hand_end_period'))
        time.sleep(1)
