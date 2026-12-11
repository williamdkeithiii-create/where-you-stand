"""Keep only the matches whose official page passed the check in Actions, and write data/leg_links.json.

A page passes when it opened with HTTP 200 over https, was not a bot check, and the member's last name is on it.
The district is checked too; a page that shows the name but not the district is kept only when the official
member list already placed the member in that district (every match here was made that way), and is listed.
Usage: python3 scripts/leg_links/collect.py <raw dir> <cands.json> [out]"""
import json, os, sys, glob, collections
RAW, CANDS = sys.argv[1], sys.argv[2]
OUT = sys.argv[3] if len(sys.argv) > 3 else 'data/leg_links.json'
ROSTER = ('https://www.house.mi.gov/AllRepresentatives',)
found = json.load(open(CANDS))['found']
res = {}
for f in glob.glob(os.path.join(RAW, 'V*.json')):
    r = json.load(open(f))
    err = r.get('error') or ''
    # runs before Dec 11 10:30 UTC set this error after the checks were made (the bot-check test read text it had just removed)
    if "reading 'slice'" in err and r.get('checks'):
        err = ''
    ok_page = r.get('status') == 200 and str(r.get('final', '')).startswith('https://') and not r.get('botcheck') and not err
    for cid, name_hit, dist_hit, snip in r.get('checks', []):
        if cid in res and res[cid]['page'] and res[cid]['name']:
            continue  # a page checked again: keep the pass
        res[cid] = dict(page=ok_page, name=name_hit, dist=dist_hit, snip=snip, url=r['url'], status=r.get('status'), final=r.get('final'), err=r.get('error'))
out = json.load(open(OUT)) if os.path.exists(OUT) else {'links': {}}
links = out.setdefault('links', {})
fails, nodist, unchecked, held = [], [], [], []
for cid, v in sorted(found.items()):
    key, name = cid.split('|', 1)
    c = res.get(cid)
    if not c:
        unchecked.append(cid); continue
    if not (c['page'] and c['name']) or ('page must show the district' in v['how'] and c['dist'] is not True):
        fails.append((cid, c)); continue
    if v['how'].startswith('surname'):
        g = res.get(cid + '#given')
        if not (g and g['page'] and g['dist']):
            held.append((cid, v['off'], v['u'], 'not checked' if not g else 'page does not show this given name')); continue
    if c['dist'] is False:
        nodist.append((cid, c['url']))
    row = {'n': name, 'u': v['u'], 'src': v['src'], 'how': v['how']}
    if v['u'] in ROSTER:
        row['r'] = 1
    lst = links.setdefault(key, [])
    lst[:] = [x for x in lst if x['n'] != name] + [row]
json.dump(out, open(OUT, 'w'), indent=0, ensure_ascii=False, sort_keys=True)
n = sum(len(v) for v in links.values())
print('held (given name not on the page)', len(held))
for h in held:
    print('HELD', *h)
print('links kept', n, '| checked here', len(res), '| failed', len(fails), '| name ok but district not shown', len(nodist), '| not yet checked', len(unchecked))
print('by state', dict(sorted(collections.Counter(k[1:3] for k, v in links.items() for _ in v).items())))
for cid, c in fails:
    print('FAIL', cid, c['url'], c['status'], c['final'], 'name' if c['name'] else 'NONAME', c['err'] or '', c['snip'][:80])
for cid, u in nodist:
    print('NODIST', cid, u)
