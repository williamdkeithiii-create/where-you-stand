"""Austin City Council votes from the City Clerk's "City of Austin Council Voting Record" open dataset.

Dataset page: https://data.austintexas.gov/City-Government/City-of-Austin-Council-Voting-Record/3c89-i35a
(linked from the Clerk's Council Voting History page; Public Domain; the dataset notes that the
approved minutes are the official record). Read-only Socrata API, no token.

One record per member per agenda item (the final vote on the item). Vote values seen:
Yes, No, Abstain, Absent, Off Dais, Recused, plus Withdrawn / No Action (item not voted on).
Counting: an item counts as a roll call when it has at least one Yes/No/Abstain/Absent/Off Dais/
Recused record. absent = Absent + Off Dais (did not vote); abstain = Abstain + Recused.
Usage: python3 -I austin.py [START YYYY-MM-DD] [END YYYY-MM-DD] > austin.json
"""
import collections, datetime as dt, json, sys, time, urllib.parse, urllib.request

HOST = 'https://data.austintexas.gov'
SRC = 'https://data.austintexas.gov/City-Government/City-of-Austin-Council-Voting-Record/3c89-i35a'
RES = HOST + '/resource/3c89-i35a.json'
# Roster names and seats as in the Where You Stand roster (austintexas.gov council page, Dec 2026).
ROSTER = {1: "Natasha Harper-Madison", 2: "Vanessa Fuentes", 3: "José Velásquez", 4: 'José "Chito" Vela',
          5: "Ryan Alter", 6: "Krista Laine", 7: "Mike Siegel", 8: "Paige Ellis", 9: 'Zohaib "Zo" Qadri',
          10: "Marc Duchen"}
MAYOR = "Kirk Watson"
KEEP = 300
VOTED = {'Yes': 'Y', 'No': 'N', 'Abstain': 'Abs', 'Recused': 'Abs', 'Absent': 'A', 'Off Dais': 'A'}
NREQ = [0]
BOARD = {'Director', 'President'}


def get(params):
    url = RES + '?' + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            time.sleep(3)
            NREQ[0] += 1
            r = urllib.request.Request(url, headers={'User-Agent': 'where-you-stand-votes/1.0 (public-record reader)'})
            return json.loads(urllib.request.urlopen(r, timeout=180).read().decode('utf-8'))
        except Exception as e:
            print('retry', e, file=sys.stderr)
            if attempt == 4:
                raise
            time.sleep(20 * (attempt + 1))


def norm(s):
    return ' '.join((s or '').replace('“', '"').replace('”', '"').split()).lower()


def main():
    a = sys.argv[1] if len(sys.argv) > 1 else '2025-01-01'
    b = sys.argv[2] if len(sys.argv) > 2 else dt.date.today().isoformat()
    where = "meeting_date >= '%sT00:00:00' AND meeting_date <= '%sT23:59:59'" % (a, b)
    recs, off = [], 0
    while True:
        page = get({'$where': where, '$order': 'meeting_date ASC, vote_id ASC', '$limit': 20000, '$offset': off})
        recs += page
        off += len(page)
        if len(page) < 20000:
            break
    print('records', len(recs), 'requests', NREQ[0], file=sys.stderr)
    for f in ('meeting_type', 'voter_title', 'vote_cast', 'action_taken'):
        print(f, collections.Counter(r.get(f) for r in recs).most_common(25), file=sys.stderr)
    names = collections.Counter((r.get('voter_title'), r.get('voter_district'), r.get('voter_name')) for r in recs)
    print('voters', sorted(names.items(), key=lambda x: str(x[0])), file=sys.stderr)

    # who is who: roster member by district, mayor by title; record the dataset names matched
    def who(r):
        t, d, n = r.get('voter_title') or '', r.get('voter_district'), r.get('voter_name') or ''
        if norm(n) == norm(MAYOR):
            return MAYOR
        try:
            d = int(float(d))
        except (TypeError, ValueError):
            d = None
        if d in ROSTER and norm(n) == norm(ROSTER[d]):
            return ROSTER[d]
        return None
    unmatched = collections.Counter()
    items = collections.OrderedDict()
    for r in recs:
        items.setdefault(r['item_id'], []).append(r)
    stats = {n: collections.Counter() for n in list(ROSTER.values()) + [MAYOR]}
    votes, total = [], 0
    board = 0
    for iid, rs in items.items():
        if not any(r.get('vote_cast') in VOTED for r in rs):
            continue
        if any(r.get('voter_title') in BOARD for r in rs):
            board += 1  # council members sitting as another board (e.g. Austin Housing Finance Corp.)
            continue
        total += 1
        by = {}
        for r in rs:
            n = who(r)
            v = r.get('vote_cast')
            if n is None:
                unmatched[(r.get('voter_title'), r.get('voter_district'), r.get('voter_name'))] += 1
                continue
            if v in VOTED:
                stats[n]['votes'] += 1
                stats[n][v] += 1
                by[n] = VOTED[v]
        r0 = rs[0]
        y = sum(r.get('vote_cast') == 'Yes' for r in rs)
        no = sum(r.get('vote_cast') == 'No' for r in rs)
        votes.append({'date': (r0.get('meeting_date') or '')[:10],
                      'item': 'Item %s (%s)' % (r0.get('meeting_item_number'), r0.get('meeting_type')),
                      'title': (r0.get('item_description') or '').strip()[:600] or None,
                      'url': None, 'result': r0.get('action_taken'), 'tally': '%d-%d' % (y, no), 'by': by,
                      '_k': iid})
    members = {}
    for d, n in sorted(ROSTER.items()):
        s = stats[n]
        members[n] = {'seat': 'District %d' % d}
    members[MAYOR] = {'seat': 'Mayor'}
    for n, m in members.items():
        s = stats[n]
        nv = s['votes']
        absent = s['Absent'] + s['Off Dais']
        m.update({'votes': nv, 'yes': s['Yes'], 'no': s['No'], 'abstain': s['Abstain'] + s['Recused'],
                  'absent': absent, 'missed_pct': round(100.0 * absent / nv, 1) if nv else 0.0,
                  'off_dais': s['Off Dais'], 'recused': s['Recused']})
        print(n, m, file=sys.stderr)
    votes.sort(key=lambda v: (v['date'], v['_k']), reverse=True)
    votes = votes[:KEEP]
    for v in votes:
        del v['_k']
    out = {'city': 'Austin', 'st': 'TX', 'source': 'City of Austin City Clerk, Council Voting Record (data.austintexas.gov)',
           'src': SRC, 'from': a, 'through': votes[0]['date'] if votes else b,
           'notes': ('Final recorded vote on each City Council agenda item (consent items listed one by one, as the Clerk records them; '
                     'items withdrawn or with no action, and votes taken as the Austin Housing Finance Corp. board, are not counted); '
                     'absent = Absent + Off Dais, abstain = Abstain + Recused; Mayor votes as a council member; '
                     'the Clerk notes the approved minutes are the official record.'),
           'members': members, 'votes': votes,
           'unmatched': [list(k) + [c] for k, c in unmatched.most_common()],
           'roll_calls': total, 'board_items_excluded': board, 'records': len(recs), 'requests': NREQ[0]}
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main()
