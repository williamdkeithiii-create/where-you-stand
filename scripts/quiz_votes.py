"""Quiz: pull per-member votes for the quiz's new questions from the official records (read-only, prints JSON).
House:  https://clerk.house.gov/evs/<year>/roll<NNN>.xml
Senate: https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_119_2.xml and the vote XML; senators_cfm.xml for bioguide ids.
"""
import json, re, sys, time, unicodedata, urllib.request
UA = {'User-Agent': 'WhereYouStand/1.0 (nonpartisan voter guide; contact via GitHub)'}
def get(u):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return r.read().decode('utf-8', 'replace')
        except Exception as e:
            print('retry', u, e, file=sys.stderr); time.sleep(15)
    return ''
def tag(x, t):
    m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), x, re.S); return re.sub(r'\s+', ' ', m.group(1)).strip() if m else ''
def k(n, s): return (unicodedata.normalize('NFD', n).encode('ascii', 'ignore').decode().lower().strip(), s)
out = {'H': {}, 'S': {}}
def house(n):
    x = get('https://clerk.house.gov/evs/2026/roll%03d.xml' % n)
    if '<rollcall-vote>' not in x: return None
    v = {}
    for m in re.finditer(r'<recorded-vote>\s*<legislator name-id="([A-Z0-9]+)"[^>]*>.*?</legislator>\s*<vote>(.*?)</vote>', x, re.S):
        c = m.group(2).strip(); v[m.group(1)] = 'y' if c in ('Yea', 'Aye') else 'n' if c in ('Nay', 'No') else 'x'
    return {'roll': n, 'date': tag(x, 'action-date'), 'bill': tag(x, 'legis-num'), 'q': tag(x, 'vote-question'), 'desc': tag(x, 'vote-desc'),
            'res': tag(x, 'vote-result'), 'Y': tag(x, 'yea-total'), 'N': tag(x, 'nay-total'), 'v': v}
# House: scan June 2026 for the ICE / Border Patrol funding vote (214-212 on June 9), plus roll 332 (H.R. 2347, Dec 1) and 345 (H.R. 11236)
for n in list(range(196, 236)) + [330, 331, 332, 345, 346, 354]:
    r = house(n); time.sleep(1)
    if not r: continue
    print('H', n, r['date'], r['bill'], r['q'], r['Y'], r['N'], r['desc'][:80], file=sys.stderr)
    if r['date'] in ('9-Jun-2026', '09-Jun-2026') or n in (332, 345, 346, 354): out['H'][n] = r
# Senate
menu = get('https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_119_2.xml')
roster = get('https://www.senate.gov/general/contact_information/senators_cfm.xml')
ids = {k(tag(y, 'last_name'), tag(y, 'state')): tag(y, 'bioguide_id') for y in re.findall(r'<member>(.*?)</member>', roster, re.S)}
for m in re.finditer(r'<vote>(.*?)</vote>', menu, re.S):
    y = m.group(1); vn = int(tag(y, 'vote_number')); d = tag(y, 'vote_date'); yt = tag(tag(y, 'vote_tally'), 'yeas'); nt = tag(tag(y, 'vote_tally'), 'nays')
    want = (d.endswith('Nov') and (yt, nt) == ('62', '33')) or ((d.endswith('Jun') or d.endswith('May')) and (yt, nt) == ('52', '47'))
    if not want: continue
    time.sleep(8)
    x = get('https://www.senate.gov/legislative/LIS/roll_call_votes/vote1192/vote_119_2_%05d.xml' % vn)
    v = {}
    for mm in re.finditer(r'<member>(.*?)</member>', x, re.S):
        z = mm.group(1); c = tag(z, 'vote_cast'); b = ids.get(k(tag(z, 'last_name'), tag(z, 'state')))
        if b: v[b] = 'y' if c == 'Yea' else 'n' if c == 'Nay' else 'x'
        else: print('unmatched', tag(z, 'last_name'), tag(z, 'state'), file=sys.stderr)
    out['S'][vn] = {'roll': vn, 'date': tag(x, 'vote_date'), 'q': tag(x, 'vote_question_text'), 'doc': tag(tag(x, 'document'), 'document_name'),
                    'title': tag(tag(x, 'document'), 'document_title'), 'res': tag(x, 'vote_result_text'), 'v': v}
    print('S', vn, d, yt, nt, out['S'][vn]['q'][:120], '|', out['S'][vn]['title'][:120], file=sys.stderr)
open('quiz_votes.json', 'w').write(json.dumps(out))
# run 1
