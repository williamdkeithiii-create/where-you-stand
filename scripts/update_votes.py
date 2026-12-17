"""Where You Stand: add new House and Senate roll-call votes from the official records.

Reads and rewrites data/congress.json and data/rolls.json (the files the page reads).
Sources (official only):
  House:  https://clerk.house.gov/evs/<year>/roll<NNN>.xml
  Senate: https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_<congress>_<session>.xml
          https://www.senate.gov/legislative/LIS/roll_call_votes/vote<congress><session>/vote_<congress>_<session>_<NNNNN>.xml
          https://www.senate.gov/general/contact_information/senators_cfm.xml (bioguide ids)
A roll is only added if every recorded vote is matched to one member and the counts equal the official totals.
Waits (writes nothing) after a new Congress starts (noon Eastern, Jan 3 of odd years) until scripts/build_roster.py has switched
the roster; then counts restart. Roll calls that are not yea/nay votes (the Election of the Speaker) are skipped.
"""
import json, os, re, sys, time, unicodedata, urllib.request, email.utils
from datetime import datetime, timezone, date

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
CONG_F = os.path.join(ROOT, 'data', 'congress.json')
ROLLS_F = os.path.join(ROOT, 'data', 'rolls.json')
UA = {'User-Agent': 'WhereYouStand/1.0 (nonpartisan voter guide; contact via GitHub)'}
MAX_PER_RUN = 25


POSTED = {}   # url -> when the official site says it last changed the file (Last-Modified), UTC


def posted_at(h):
    # when the official record went up, so the stress test can tell their delay from ours
    try:
        return email.utils.parsedate_to_datetime(h).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%MZ') if h else None
    except Exception:
        return None


def get(url, tries=2):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                POSTED[url] = posted_at(getattr(getattr(r, 'headers', None), 'get', lambda k: None)('Last-Modified'))
                return r.status, r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, ''
            if e.code == 403 and i + 1 < tries:
                time.sleep(90); continue
            return e.code, ''
        except Exception:
            if i + 1 < tries:
                time.sleep(5); continue
            return 0, ''
    return 0, ''


def tag(x, t):
    m = re.search(r'<%s[^>]*>(.*?)</%s>' % (t, t), x, re.S)
    return re.sub(r'\s+', ' ', m.group(1)).strip() if m else ''


def key(name, st):
    n = unicodedata.normalize('NFD', name).encode('ascii', 'ignore').decode().lower().strip()
    return (n, st)


def num(x):
    try: return int(x)
    except Exception: return 0


# The clock (WYS_NOW=2027-01-03T18:00Z overrides it, for tests). A Congress starts at noon Eastern (17:00 UTC) on Jan 3 of an
# odd year; its 1st session is that year, its 2nd session the next year and on until noon Jan 3 of the year after (so Jan 1-3, 2027
# still belong to the 119th Congress, 2nd session).
_now = os.environ.get('WYS_NOW')
NOWDT = datetime.fromisoformat(_now.replace('Z', '+00:00')) if _now else datetime.now(timezone.utc)
if NOWDT.tzinfo is None: NOWDT = NOWDT.replace(tzinfo=timezone.utc)
NOW = NOWDT.strftime('%Y-%m-%dT%H:%M:%SZ')
CONG = 1 + (NOWDT.year - 1789) // 2
if NOWDT < datetime(1789 + 2 * (CONG - 1), 1, 3, 17, 0, tzinfo=timezone.utc):
    CONG -= 1
SESS = 1 if NOWDT.year == 1789 + 2 * (CONG - 1) else 2
_m = re.search(r'/\*CONG-NUM:(\d+)\*/', open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read())
if _m and int(_m.group(1)) != CONG:
    print(json.dumps({'waiting': 'the %dth Congress has started; votes resume once the roster switches (scripts/build_roster.py)' % CONG}))
    sys.exit(0)

C = json.load(open(CONG_F)); docs = C['docs']
R = json.load(open(ROLLS_F)); rdocs = R['docs']
party = docs.get('party', {}).get('data', {})
out = {'house_new': [], 'senate_new': [], 'skipped': []}

# ---------------- House ----------------
attH = docs['att_H']['data']
year = NOWDT.year
if int(attH.get('yr') or str(attH.get('to') or year)[:4]) < year:   # roll numbers restart each January
    attH['rolls_prev'] = attH.get('rolls_prev', 0) + len(attH.get('rolls', [])); attH['rolls'] = []
attH['yr'] = year
have = set(attH.get('rolls', []))
n = (max(have) if have else 0) + 1
added = 0
latestH = None
while added < MAX_PER_RUN:
    st, x = get('https://clerk.house.gov/evs/%d/roll%03d.xml' % (year, n))
    if st != 200 or '<rollcall-vote>' not in x:
        break
    tm = re.search(r'<totals-by-vote>(.*?)</totals-by-vote>', x, re.S)
    if not tm:   # e.g. the Election of the Speaker on Jan 3 (votes are names, totals by candidate): not a yea/nay roll call
        out['skipped'].append('H-%d not a yea/nay vote (%s)' % (n, tag(x, 'vote-question') or 'no totals')); n += 1; continue
    tot = tm.group(1)
    T = {'Y': num(tag(tot, 'yea-total')), 'N': num(tag(tot, 'nay-total')), 'P': num(tag(tot, 'present-total')), 'NV': num(tag(tot, 'not-voting-total'))}
    v = {}
    for m in re.finditer(r'<recorded-vote>\s*<legislator name-id="([A-Z0-9]+)"[^>]*>.*?</legislator>\s*<vote>(.*?)</vote>', x, re.S):
        c = m.group(2).strip()
        v[m.group(1)] = 'Y' if c in ('Yea', 'Aye') else 'N' if c in ('Nay', 'No') else 'P' if c == 'Present' else 'NV'
    cnt = {k: sum(1 for z in v.values() if z == k) for k in ('Y', 'N', 'P', 'NV')}
    if cnt != T:
        out['skipped'].append('H-%d count mismatch' % n); n += 1; continue
    md = tag(x, 'vote-metadata')
    d = datetime.strptime(tag(x, 'action-date'), '%d-%b-%Y').strftime('%Y-%m-%d')
    bill = re.sub(r'^H R ', 'H.R. ', re.sub(r'^H RES ', 'H.Res. ', re.sub(r'^S ', 'S. ', tag(x, 'legis-num'))))
    rec = {'bill': bill, 'date': d, 'question': tag(x, 'vote-question'), 'result': tag(x, 'vote-result'), 'roll': n,
           'time': re.sub(r'<[^>]+>', '', tag(x, 'action-time')), 'title': tag(x, 'vote-desc') or bill, 'tot': T,
           'url': 'https://clerk.house.gov/Votes/%d%d' % (year, n), 'v': v,
           'posted': POSTED.get('https://clerk.house.gov/evs/%d/roll%03d.xml' % (year, n))}
    for b, z in v.items():
        mm = attH['m'].setdefault(b, [0, 0]); mm[1] += 1
        if z == 'NV': mm[0] += 1
    attH.setdefault('rolls', []).append(n); attH['n'] = attH.get('n', 0) + 1; attH['to'] = d
    rdocs['H-%d-%d' % (year, n)] = {'ch': 'H', 'roll': n, 'yr': year, 'date': d, 'time': rec['time'], 'bill': bill, 'title': rec['title'],
                                   'q': rec['question'], 'res': rec['result'], 'tot': {'Y': T['Y'], 'N': T['N'], 'P': T['P'], 'V': T['NV']},
                                   'url': rec['url'], 'vm': v, 'updated': NOW}
    latestH = rec; out['house_new'].append(n); added += 1; n += 1
if latestH:
    docs['latest_H'] = {'data': latestH, 'updated': NOW}
docs['att_H'] = {'data': attH, 'updated': NOW}

# ---------------- Senate ----------------
attS = docs['att_S']['data']
cong, sess = CONG, SESS
if attS.get('sess') not in (None, sess) or (attS.get('sess') is None and int(str(attS.get('to') or year)[:4]) < year):   # Senate numbers restart each session
    attS['rolls_prev'] = attS.get('rolls_prev', 0) + len(attS.get('rolls', [])); attS['rolls'] = []
attS['sess'] = sess
st, menu = get('https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_%d_%d.xml' % (cong, sess))
st2, roster = get('https://www.senate.gov/general/contact_information/senators_cfm.xml')
if st == 200 and st2 == 200:
    ids = {}
    for m in re.finditer(r'<member>(.*?)</member>', roster, re.S):
        y = m.group(1); ids[key(tag(y, 'last_name'), tag(y, 'state'))] = tag(y, 'bioguide_id')
        party[tag(y, 'bioguide_id')] = tag(y, 'party')
    newest = max([num(z) for z in re.findall(r'<vote_number>(\d+)</vote_number>', menu)] or [0])
    haveS = set(attS.get('rolls', []))
    start = (max(haveS) if haveS else 0) + 1
    latestS = None; addedS = 0
    # the vote's own page may be posted before the votes menu lists it (not yet confirmed), so also try the next number
    for vn in range(start, max(newest, start - 1) + 2):
        if addedS >= MAX_PER_RUN: break
        time.sleep(10)  # senate.gov asks for slow requests
        st, x = get('https://www.senate.gov/legislative/LIS/roll_call_votes/vote%d%d/vote_%d_%d_%05d.xml' % (cong, sess, cong, sess, vn))
        if st != 200 or '<roll_call_vote>' not in x:
            if vn <= newest: out['skipped'].append('S-%d not available (%s)' % (vn, st))
            break
        cnt_x = tag(x, 'count')
        T = {'Y': num(tag(cnt_x, 'yeas')), 'N': num(tag(cnt_x, 'nays')), 'P': num(tag(cnt_x, 'present')), 'NV': num(tag(cnt_x, 'absent'))}
        v = {}; raw = {'Y': 0, 'N': 0, 'P': 0, 'NV': 0}; bad = False
        for m in re.finditer(r'<member>(.*?)</member>', x, re.S):
            y = m.group(1); c = tag(y, 'vote_cast')
            z = 'Y' if c in ('Yea', 'Guilty') else 'N' if c in ('Nay', 'Not Guilty') else 'P' if c == 'Present' else 'NV'
            raw[z] += 1
            b = ids.get(key(tag(y, 'last_name'), tag(y, 'state')))
            if b: v[b] = z
            else: out.setdefault('senate_unmatched', []).append('%s %s' % (tag(y, 'last_name'), tag(y, 'state')))
        if raw != T:
            out['skipped'].append('S-%d count mismatch' % vn); continue
        dm = re.match(r'(\w+ \d+, \d{4}),\s+(\d+:\d+ [AP]M)', tag(x, 'vote_date'))
        d = datetime.strptime(dm.group(1), '%B %d, %Y').strftime('%Y-%m-%d') if dm else ''
        bill = tag(tag(x, 'document'), 'document_name') or tag(x, 'vote_question_text')
        res = tag(x, 'vote_result_text'); res = re.sub(r'\s*\(\d+-\d+\)$', '', res)
        url = 'https://www.senate.gov/legislative/LIS/roll_call_votes/vote%d%d/vote_%d_%d_%05d.htm' % (cong, sess, cong, sess, vn)
        title = (bill + '; ' if bill else '') + (tag(tag(x, 'document'), 'document_title') or tag(x, 'vote_document_text'))
        q = tag(x, 'question') or re.sub(r'\s+' + re.escape(bill) + r'$', '', tag(x, 'vote_question_text'))
        rec = {'bill': bill, 'date': d, 'question': q, 'result': res, 'roll': vn, 'time': dm.group(2).lstrip('0') if dm else '', 'title': title, 'tot': T, 'url': url, 'v': v,
               'posted': POSTED.get('https://www.senate.gov/legislative/LIS/roll_call_votes/vote%d%d/vote_%d_%d_%05d.xml' % (cong, sess, cong, sess, vn))}
        for b, z in v.items():
            mm = attS['m'].setdefault(b, [0, 0]); mm[1] += 1
            if z == 'NV': mm[0] += 1
        attS.setdefault('rolls', []).append(vn); attS['n'] = attS.get('n', 0) + 1; attS['to'] = d
        rdocs['S-%d-%d' % (year, vn)] = {'ch': 'S', 'roll': vn, 'yr': year, 'date': d, 'time': rec['time'], 'bill': bill, 'title': title, 'q': q,
                                        'res': res, 'tot': {'Y': T['Y'], 'N': T['N'], 'P': T['P'], 'V': T['NV']}, 'url': url, 'vm': v, 'updated': NOW}
        latestS = rec; out['senate_new'].append(vn); addedS += 1
    if latestS:
        docs['latest_S'] = {'data': latestS, 'updated': NOW}
    docs['att_S'] = {'data': attS, 'updated': NOW}
    docs['party'] = {'data': party, 'updated': NOW}
else:
    out['skipped'].append('senate.gov not reachable (%s/%s)' % (st, st2))

C['exported'] = NOW; R['exported'] = NOW
json.dump(C, open(CONG_F, 'w'), separators=(',', ':'), ensure_ascii=False)
json.dump(R, open(ROLLS_F, 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps(out))
