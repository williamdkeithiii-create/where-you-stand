"""Tests for a member's own words next to the vote behind the headline (scripts/member_statements.py, trending_votes.said).
Run: python3 -I scripts/test_member_statements.py"""
import json, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import member_statements as MS
import trending_votes as TV

R = []
def ok(c, m):
    R.append(bool(c)); print(('  ok   ' if c else '  FAIL ') + m)

W = 'https://min.house.gov'
RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Press</title>
<item><title>Rep. Min votes to keep the government open, H.R.1520</title><link>https://min.house.gov/media/press-releases/funding</link><pubDate>Thu, 10 Dec 2026 18:00:00 GMT</pubDate></item>
<item><title>Video: Min on the floor about the shutdown</title><link>/media/videos/floor-shutdown</link><pubDate>Fri, 11 Dec 2026 15:00:00 GMT</pubDate></item>
<item><title>Min statement on the funding bill</title><link>https://x.com/RepMin/status/1</link><pubDate>Fri, 11 Dec 2026 16:00:00 GMT</pubDate></item>
<item><title>Min hosts a veterans fair</title><link>https://min.house.gov/media/press-releases/vets</link><pubDate>Fri, 11 Dec 2026 17:00:00 GMT</pubDate></item>
<item><title>Min on the October funding bill</title><link>https://min.house.gov/media/press-releases/old</link><pubDate>Mon, 05 Oct 2026 17:00:00 GMT</pubDate></item>
</channel></rss>"""

items = MS.parse_feed(RSS, W + '/rss.xml', W)
ok(items is not None and len(items) == 4, 'the feed keeps 4 items from the official site and drops the social post (%s)' % (len(items or [])))
ok(all(MS.same_site(x['u'], W) for x in items), 'every item kept links to the member\'s own house.gov site')
ok([x['k'] for x in items].count('Video') == 1 and any(x['u'] == W + '/media/videos/floor-shutdown' for x in items), 'a video on the official site is marked Video, with its full official address')
ok(not MS.same_site('https://youtube.com/watch?v=1', W) and not MS.same_site('http://min.house.gov/x', W) and not MS.same_site('https://min.house.gov.evil.com/x', W),
   'third-party video, plain http and look-alike hosts are refused')
ok(MS.parse_feed('<html>not a feed', W, W) is None, 'a page that is not a feed is not read as one')

# run(): reads members' own sites only, marks a member with no official site, keeps nothing off-site
root = tempfile.mkdtemp()
try:
    os.makedirs(os.path.join(root, 'data'))
    json.dump({'members': {'M001241': {'n': 'Dave Min', 'w': W}, 'X000001': {'n': 'No Site', 'w': 'https://example.com'}}}, open(os.path.join(root, 'data', 'app.json'), 'w'))
    json.dump({'stories': [{'id': 's', 'cv': {'M001241': ['Y']}}]}, open(os.path.join(root, 'data', 'trending.json'), 'w'))
    def fake(u, w=None):
        if u is None:
            return W + '/rss.xml', MS.parse_feed(RSS, W + '/rss.xml', w)
        return RSS, u
    db = MS.run(root, fetch=fake)
    st = json.load(open(os.path.join(root, 'data', 'member_statements.json')))
    ok(st['feeds']['M001241']['ok'] and len(st['items']['M001241']) >= 3, 'a member\'s official feed is read and saved')
    ok(not st['feeds']['X000001']['ok'] and 'X000001' not in st['items'], 'a member without an official house.gov or senate.gov site gets nothing, and says why')
finally:
    shutil.rmtree(root)

# said(): only the member's own words on this story, inside the story's window
members = {'M001241': {'n': 'Dave Min', 'w': W}, 'P000145': {'n': 'Alex Padilla', 'w': 'https://www.padilla.senate.gov'}, 'S001150': {'n': 'Adam Schiff', 'w': 'https://www.schiff.senate.gov'}}
st = {'feeds': {'M001241': {'ok': True}, 'P000145': {'ok': True}}, 'items': {'M001241': items, 'P000145': [{'t': 'Padilla on wildfire aid', 'u': 'https://www.padilla.senate.gov/a', 'd': '2026-12-11T00:00:00Z', 'k': 'Statement'}]}}
s = {'id': 'us-funding', 'd': '2026-12-11', 'until': '2026-12-26', 'bill': ['H.R. 1520'], 'must': 'shutdown|funding bill|spending bill|stopgap',
     'rolls': [{'date': '2026-12-09'}], 'cv': {'M001241': ['Y'], 'P000145': ['Y'], 'S001150': ['Y']}}
TV.said(s, st, members)
d = s.get('said') or {}
ok(len(d.get('M001241', [])) == 2 and all(('1520' in x['t'] or 'shutdown' in x['t'].lower() or 'funding' in x['t'].lower()) for x in d['M001241']),
   'a member\'s statements that name the bill or the story show (%d)' % len(d.get('M001241', [])))
ok(not any('October' in x['t'] for x in d.get('M001241', [])) and not any('veterans' in x['t'] for x in d.get('M001241', [])), 'statements outside the story\'s dates or on other subjects are left out')
ok(d.get('P000145') == [], 'a member whose site was read but said nothing on this shows as no statement yet')
ok('S001150' not in d, 'a member whose site was not read yet shows as not checked, never as silent')
ok(TV.check_said(s, members) == [], 'the statements shown pass the checks')
s2 = json.loads(json.dumps(s)); s2['said']['M001241'][0]['u'] = 'https://youtube.com/watch?v=2'
ok(TV.check_said(s2, members), 'a statement that is not on the member\'s own site is refused')
s3 = json.loads(json.dumps(s)); s3['said']['Z9'] = [{'t': 'x', 'u': W + '/x', 'd': '2026-12-11', 'k': 'Statement'}]
ok(TV.check_said(s3, members), 'a statement for someone with no recorded vote on the story is refused')
ok('gr' not in json.dumps(d) and 'grade' not in json.dumps(d), 'statements carry no grade')

print('\n%d of %d passed' % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)
