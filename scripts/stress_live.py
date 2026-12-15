"""Live-event stress test for the administration ticker (Will, Dec 14, 2026: "stress test the functionality of the live
ticker first ... right after we ensure we have every resource connected properly"). Runs right after a live refresh
during a real event (G20, Miami, Dec 14-15, 2026) and scores what the ticker actually holds. Writes data/admin_stress.json.
Page-side checks (labels on screen, alerts firing, nothing paywalled) are in scripts/test_admin.js."""
import json, os, re, sys
from datetime import datetime, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
P = lambda *a: os.path.join(ROOT, *a)
A = json.load(open(P('data', 'admin.json')))
T = json.load(open(P('data', 'admin_ticker.json')))
S = json.load(open(P('data', 'admin_sources.json'))) if os.path.exists(P('data', 'admin_sources.json')) else {'sources': []}
NOW = datetime.now(timezone.utc)
OFFICIAL = re.compile(r'^https://([a-z0-9\-]+\.)*(gov|mil|usmission\.gov|youtube\.com)(/|$)')
age = lambda d: (NOW - datetime.fromisoformat(d.replace('Z', '+00:00'))).total_seconds() / 3600
items = T['items']
res = []


def check(name, cond, detail=''):
    res.append({'check': name, 'pass': bool(cond), 'detail': detail})
    print(('  ok   ' if cond else '  FAIL ') + name + (' (' + detail + ')' if detail else ''))


src = S.get('sources', [])
check('every source was checked and labeled working, blocked or not reachable', src and all(r.get('status') in ('working', 'blocked', 'not reachable') for r in src),
      ', '.join('%s %d' % (k, sum(1 for r in src if r.get('status') == k)) for k in ('working', 'blocked', 'not reachable')))
check('ticker refreshed within the last 2 hours', age(T['updated']) < 2, '%.1f h ago' % age(T['updated']))
wh = [i for i in items if i['src'] == 'The White House']
check('newest White House item is under 24 hours old', wh and min(age(i['d']) for i in wh) < 24, '%.1f h' % min([age(i['d']) for i in wh] or [999]))
check('every feed answered or kept its last good items', all(v == 'ok' or v.startswith('kept') for v in T.get('feeds', {}).values()), json.dumps(T.get('feeds', {})))
check('every feed answered this hour (none fell back)', all(v == 'ok' for v in T.get('feeds', {}).values()))
check('every item is labeled Said or Done', all(i.get('side') in ('said', 'done') for i in items))
check('no statement is linked to a promise as if it were done', not any(i.get('side') == 'said' and (i.get('related') or i.get('head_related')) for i in items))
WD = tuple(json.load(open(os.path.join(ROOT, 'data', 'admin.json'))).get('world_domains', []))
bad = [i['u'] for i in items if not OFFICIAL.match(i['u']) and not (i.get('foreign') and re.match(r'^https://([a-z0-9\-]+\.)*(' + '|'.join(re.escape(d) for d in WD) + r')/', i['u']))]
check('every item links to an official source (.gov, .mil, official mission)', not bad, '; '.join(bad[:3]))
check('no duplicate items', len({i['id'] for i in items}) == len(items))
dept_said = [i for i in items if i['id'].startswith('st:')]
dept_done = [i for i in items if i['id'].startswith('fra:')]
check('department statements are coming in', len(dept_said) > 0, '%d from %d departments' % (len(dept_said), len({w for i in dept_said for w in i.get('who', [])})))
check('department actions (Federal Register) are coming in', len(dept_done) > 0, '%d from %d departments' % (len(dept_done), len({w for i in dept_done for w in i.get('who', [])})))
check('items are tied to the right department head', all(set(i.get('who', [])) <= {h['slug'] for h in A['heads']} for i in items))
check('cross-checking finds items in 2+ official sources', any(i.get('matched') for i in items), '%d matched' % sum(1 for i in items if i.get('matched')))
g20 = [i for i in items if any('g20' in e for e in i.get('event', []))]
check('G20 items found and tagged to the summit', len(g20) > 0, '%d items: %s' % (len(g20), ' | '.join(i['t'][:70] for i in g20[:3])))
check('summit shows as a live event', any('g20' in e['id'] for e in T.get('events', [])))
check('department heads all have a grade or a reason', all(h.get('promises') for h in A['heads']) and all(m.get('why') for m in A.get('heads_missing', [])))
check('pledge window is 3 to 30 days', 3 <= A['pledge_rule']['window']['first_check_days'] <= A['pledge_rule']['window']['grade_days'] <= 30)
n = sum(r['pass'] for r in res)
out = {'ran': NOW.strftime('%Y-%m-%dT%H:%M:%SZ'), 'event': 'G20 Leaders\' Summit, Miami', 'score': '%d of %d' % (n, len(res)), 'checks': res}
json.dump(out, open(P('data', 'admin_stress.json'), 'w'), indent=1, ensure_ascii=False)
print('STRESS', out['score'])
