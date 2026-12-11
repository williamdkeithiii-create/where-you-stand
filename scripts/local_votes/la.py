"""Los Angeles City Council roll-call votes from the City Clerk's Council Vote search (CVVS).

Source: https://cityclerk.lacity.org/cvvs/search/search.cfm (read-only public search, no login).
The Clerk marks CVVS data "unofficial"; the official record is the Council Journal.
CVVS records each vote as YES, NO or ABSENT (no abstain option).

Method (keeps requests to about two hundred):
  * roll-call totals: count of all CVVS votes per month (member = All);
  * per member: count of NO and of ABSENT votes over the window; YES = total - NO - ABSENT
    (CVVS lists every seated member on every vote; checked against the member's own count
    for the most recent window, mismatches listed under "checks");
  * most recent 300 roll calls: listed in full, with the Clerk's text report for descriptions,
    and each member's NO / ABSENT lists for that window give their vote on each item.
Usage: python3 -I la.py [START MM/DD/YYYY] [END MM/DD/YYYY] > la.json
"""
import datetime as dt, http.cookiejar, json, re, sys, time, urllib.parse, urllib.request

BASE = 'https://cityclerk.lacity.org/cvvs/search/'
SRC = BASE + 'search.cfm'
# Roster names and seats as in the Where You Stand roster (City Clerk "Current Elected Officials", Oct 2026).
ROSTER = [("Eunisses Hernandez", "District 1"), ("Adrin Nazarian", "District 2"), ("Bob Blumenfield", "District 3"),
          ("Nithya Raman", "District 4"), ("Katy Young Yaroslavsky", "District 5"), ("Imelda Padilla", "District 6"),
          ("Monica Rodriguez", "District 7"), ("Marqueece Harris-Dawson", "District 8"), ("Curren D. Price Jr.", "District 9"),
          ("Heather Hutt", "District 10"), ("Traci Park", "District 11"), ("John Lee", "District 12"),
          ("Hugo Soto-Martinez", "District 13"), ("Ysabel J. Jurado", "District 14"), ("Tim McOsker", "District 15")]
LAST = {"Katy Young Yaroslavsky": "YAROSLAVSKY", "Curren D. Price Jr.": "PRICE", "Ysabel J. Jurado": "JURADO"}
KEEP = 300
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders = [('User-Agent', 'where-you-stand-votes/1.0 (public-record reader)')]
NREQ = [0]


def req(path, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    for attempt in range(5):
        try:
            time.sleep(2.5)
            NREQ[0] += 1
            return op.open(BASE + path, data=body, timeout=120).read().decode('latin-1')
        except Exception as e:
            print('retry', path, e, file=sys.stderr)
            if attempt == 4:
                raise
            time.sleep(15 * (attempt + 1))


def form(a, b, member="'All'", vote="'All'"):
    return {'sessiondate': "'All'", 'startdate': a.strftime('%m/%d/%Y'), 'enddate': b.strftime('%m/%d/%Y'),
            'type': "'All'", 'cfn': '', 'relevant_cd': "'All'", 'member_new': member, 'member_old': "'All'",
            'vote': vote, 'description': ''}


class Over(Exception):
    pass


def query(a, b, member="'All'", vote="'All'"):
    s = req('results.cfm', form(a, b, member, vote))
    if 'over 500 records' in s:
        raise Over
    m = re.search(r'returned\s+([\d,]+)\s+record', s)
    if not m:
        raise RuntimeError('unexpected CVVS response %s %s %s %s' % (a, b, member, vote))
    return int(m.group(1).replace(',', '')), s


def count(a, b, member="'All'", vote="'All'"):
    try:
        return query(a, b, member, vote)[0]
    except Over:
        if a >= b:
            raise
        mid = a + (b - a) // 2
        return count(a, mid, member, vote) + count(mid + dt.timedelta(days=1), b, member, vote)


ROW = re.compile(r'votedetails\.cfm\?voteid=(\d+)[^"]*".*?</a></td>\s*'
                 r'<td class="info">([^<]*)</td>\s*<td class="info">([^<]*)</td>\s*<td class="info">([^<]*)</td>\s*'
                 r'<td class="info">([^<]*)</td>\s*<td class="info">([^<]*)</td>\s*<td class="info">([^<]*)</td>', re.S)


def rows(a, b, member="'All'", vote="'All'", report=False):
    """All result rows (and optionally the Clerk's text report) for one query of <= 500 records."""
    n, s = query(a, b, member, vote)
    rep = req('resultsreport.cfm?sort=' + urllib.parse.quote('item.sessiondate DESC')) if report and n else ''
    out = ROW.findall(s)
    pm = re.search(r'page \d+ of (\d+)', s)
    pages = int(pm.group(1)) if pm else 1
    up = {k.upper(): v for k, v in form(a, b, member, vote).items()}
    for p in range(2, pages + 1):
        out += ROW.findall(req('results.cfm?page=%d' % p, up))
    if len(out) != n:
        raise RuntimeError('row count %d != %d for %s %s %s %s' % (len(out), n, a, b, member, vote))
    return out, rep


def fix(t):
    try:
        return t.encode('latin-1').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return t


def parse_report(rep):
    """(date, item, cf) -> list of descriptions, from the Clerk's text report."""
    d = {}
    for blk in re.split(r'_{20,}', rep):
        def g(k):
            m = re.search(re.escape(k) + r':\s*([^\n]*)', blk)
            return m.group(1).strip() if m else ''
        if not g('Item Number'):
            continue
        try:
            day = dt.datetime.strptime(g('Meeting Date'), '%B %d, %Y').date().isoformat()
        except ValueError:
            continue
        desc = blk.split('Description:', 1)[1] if 'Description:' in blk else ''
        desc = re.sub(r'\s+', ' ', fix(desc)).strip()
        desc = re.sub(r'^ITEM NO\. \([^)]*\) - \S+ (\(CD[^)]*\) )?', '', desc)
        d.setdefault((day, g('Item Number'), g('Council File #')), []).append(desc[:600])
    return d


def months(a, b):
    while a <= b:
        nxt = (a.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        yield a, min(b, nxt - dt.timedelta(days=1))
        a = nxt


def main():
    a = dt.datetime.strptime(sys.argv[1], '%m/%d/%Y').date() if len(sys.argv) > 1 else dt.date(2025, 1, 1)
    b = dt.datetime.strptime(sys.argv[2], '%m/%d/%Y').date() if len(sys.argv) > 2 else dt.date.today()
    s = req('search.cfm')
    opts = {}
    for sel in ('member_new', 'member_old'):
        i = s.find('name="%s"' % sel)
        for v, t in re.findall(r'<option value="(\d+)"[^>]*>([^<]*)', s[i:s.find('</select>', i)]):
            m = re.match(r'(.+?),\s*(.+?)\s*-\s*CD(\d+)', t.strip())
            if m:
                opts.setdefault(m.group(1).strip().upper(), []).append((sel, v, m.group(2).strip().title(), int(m.group(3))))
    mem, unmatched = {}, []
    for name, seat in ROSTER:
        last = LAST.get(name, name.split()[-1].upper())
        cd = int(seat.split()[-1])
        hit = [o for o in opts.get(last, []) if o[3] == cd and o[0] == 'member_new']
        if hit:
            mem[name] = {'seat': seat, 'id': hit[0][1], 'cvvs': '%s, %s - CD%d' % (last, hit[0][2], cd)}
        else:
            unmatched.append(name)
            print('NOT MATCHED as current member:', name, opts.get(last), file=sys.stderr)
    # roll-call totals per month
    total, permonth = 0, []
    for x, y in months(a, b):
        n = count(x, y)
        permonth.append((x, y, n))
        total += n
    print('roll calls', total, file=sys.stderr)
    # most recent months covering >= KEEP roll calls
    recent, got = [], 0
    for x, y, n in reversed(permonth):
        if n:
            recent.append((x, y))
            got += n
        if got >= KEEP:
            break
    calls, desc = [], {}

    def take(x, y):
        r, rep = rows(x, y, report=True)
        calls.extend(r)
        for k, v in parse_report(rep).items():
            desc.setdefault(k, []).extend(v)
    for x, y in recent:
        try:
            take(x, y)
        except Over:
            mid = x + (y - x) // 2
            take(x, mid)
            take(mid + dt.timedelta(days=1), y)
    ids = {c[0] for c in calls}
    by = {c[0]: {} for c in calls}
    members, checks = {}, []
    for name, m in mem.items():
        no = count(a, b, m['id'], '2')
        ab = count(a, b, m['id'], '3')
        mine = sum(count(x, y, m['id']) for x, y in recent)
        if mine != len(calls):
            checks.append('%s recorded on %d of %d votes in the recent window' % (name, mine, len(calls)))
        for v, code in (('N', '2'), ('A', '3')):
            for x, y in recent:
                try:
                    found = rows(x, y, m['id'], code)[0]
                except Over:
                    mid = x + (y - x) // 2
                    found = rows(x, mid, m['id'], code)[0] + rows(mid + dt.timedelta(days=1), y, m['id'], code)[0]
                for r in found:
                    if r[0] in ids:
                        by[r[0]][name] = v
        for vid in by:
            by[vid].setdefault(name, 'Y')
        yes = total - no - ab
        members[name] = {'seat': m['seat'], 'votes': total, 'yes': yes, 'no': no, 'abstain': 0, 'absent': ab,
                         'missed_pct': round(100.0 * ab / total, 1) if total else 0.0, 'as_recorded': m['cvvs']}
        print(name, members[name], file=sys.stderr)
    seen, votes, notitle = {}, [], 0
    for vid, day, item, cf, ay, no, ab in calls:
        d = dt.datetime.strptime(day.strip(), '%m/%d/%Y').date().isoformat()
        key = (d, item.strip(), cf.strip())
        i = seen.get(key, 0)
        seen[key] = i + 1
        lst = desc.get(key, [])
        title = lst[min(i, len(lst) - 1)] if lst else None
        notitle += title is None
        votes.append({'date': d, 'item': 'Item %s, Council File %s' % (item.strip(), cf.strip()), 'title': title,
                      'url': BASE + 'votedetails.cfm?voteid=' + vid, 'result': None,
                      'tally': '%s-%s' % (ay.strip(), no.strip()), 'absent': int(ab.strip() or 0), 'by': by[vid],
                      '_vid': int(vid)})
    # cross-check member votes against the Clerk's own tallies
    bad = sum(1 for v in votes if len(v['by']) == len(mem) == 15 and
              '%d-%d' % (sum(x == 'Y' for x in v['by'].values()), sum(x == 'N' for x in v['by'].values())) != v['tally'])
    if bad:
        checks.append('%d recent votes where member votes do not add up to the Clerk tally' % bad)
    if notitle:
        checks.append('%d recent votes without a description match' % notitle)
    votes.sort(key=lambda v: (v['date'], v['_vid']), reverse=True)
    votes = votes[:KEEP]
    for v in votes:
        del v['_vid']
    last_day = max((v['date'] for v in votes), default=b.isoformat())
    out = {'city': 'Los Angeles', 'st': 'CA', 'source': 'Los Angeles City Clerk, Council Vote search (CVVS)',
           'src': SRC, 'from': a.isoformat(), 'through': last_day,
           'notes': ('Every roll call recorded in CVVS (regular, special and other meetings), each agenda item counted once; '
                     'CVVS records YES, NO or ABSENT only, so abstain is 0 and absent = marked ABSENT; '
                     'the Clerk labels CVVS results unofficial until the Council Journal is approved; '
                     'tally is ayes-noes (absent count separate); CVVS does not state pass/fail, so result is null.'),
           'members': members, 'votes': votes,
           'unmatched': unmatched, 'checks': checks, 'requests': NREQ[0],
           'roll_calls': total}
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main()
