"""Boston City Council roll call votes from the City's official roll call page.

Source: https://www.boston.gov/departments/city-council/city-council-roll-call-votes
(10 roll calls per page, newest first; each lists every councilor's recorded vote).
Python 3 stdlib only. Run: python3 -I scripts/local_votes/boston.py
Writes data/local/votes/boston.json
"""
import html, json, os, re, sys, time, urllib.error, urllib.request
from datetime import date

SRC = 'https://www.boston.gov/departments/city-council/city-council-roll-call-votes'
FROM = '2025-01-01'
UA = {'User-Agent': 'where-you-stand civic data (github actions; polite, one request every few seconds)'}
OUT = 'data/local/votes/boston.json'
MAX_PAGES = 120
KEEP = 300

ROSTER = [  # name as on roster, seat, surname label used on the City page
    ('Ruthzee Louijeune', 'At-large', 'Louijeune'),
    ('Julia M. Mejia', 'At-large', 'Mejia'),
    ('Erin J. Murphy', 'At-large', 'Murphy'),
    ('Henry Santana', 'At-large', 'Santana'),
    ('Gabriela Coletta Zapata', 'District 1', 'Coletta'),
    ('Edward M. Flynn', 'District 2', 'Flynn'),
    ('John FitzGerald', 'District 3', 'FitzGerald'),
    ('Brian Worrell', 'District 4', 'Worrell'),
    ('Enrique J. Pepén', 'District 5', 'Pepen'),
    ('Benjamin J. Weber', 'District 6', 'Weber'),
    ('Miniard Culpepper', 'District 7', 'Culpepper'),
    ('Sharon Durkan', 'District 8', 'Durkan'),
    ('Liz Breadon', 'District 9', 'Breadon'),
]
LABEL = {lab.lower(): full for full, seat, lab in ROSTER}
LABEL['coletta zapata'] = 'Gabriela Coletta Zapata'
LABEL['pepén'] = 'Enrique J. Pepén'

CODE = {'yes': 'Y', 'no': 'N', 'present': 'A', 'absent': 'Abs', 'not present': 'Abs'}

REC = re.compile(r'<div\s+class="node-(\d+) node clearfix node-roll-call-dockets')
TIME = re.compile(r'<time datetime="(\d{4}-\d{2}-\d{2})')
DOCKET = re.compile(r'<div class="dr-t">\s*(Docket #[^<]*?)\s*<div[^>]*>\s*(.*?)\s*</div>', re.S)
DESC = re.compile(r'<h5>Description:</h5>(.*?)<h5>Votes:</h5>', re.S)
VBLOCK = re.compile(r'paragraph--type--roll-call-vote')
VLAB = re.compile(r'<div class="g--8">(.*?)</div>', re.S)
VVAL = re.compile(r'<div class="g--4">(.*?)</div>', re.S)
STATS = {'blank': 0, 'absent': {}, 'not_present': {}}
RESULT = re.compile(r'\b(?:was|were)\s+((?:not\s+)?(?:passed|adopted|accepted|approved|rejected|defeated|failed|sustained|overridden|confirmed|ordained|enacted|granted|denied|reconsidered|laid on the table|referred|tabled)(?:\s+in\s+(?:an\s+)?amended\s+form)?)', re.I)


def text(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def get(url):
    err = None
    for i in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90)
            return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            body = e.read()[:400]
            if e.code in (401, 403, 429) or b'Access Denied' in body:
                sys.exit(f'BLOCKED {e.code} at {url}: {body!r}')
            err = e
        except Exception as e:
            err = e
        time.sleep(10 * (i + 1))
    sys.exit(f'FAILED {url}: {err!r}')


def parse(page_html):
    parts = REC.split(page_html)
    out = []
    for k in range(1, len(parts), 2):
        body = parts[k + 1].split('class="pager')[0]
        t = TIME.search(body)
        d = DOCKET.search(body)
        if not t or not d:
            continue
        desc = DESC.search(body)
        desc_t = text(desc.group(1)) if desc else ''
        by = {}
        vpart = body.split('<h5>Votes:</h5>', 1)[-1]
        for blk in VBLOCK.split(vpart)[1:]:
            lm, vm = VLAB.search(blk), VVAL.search(blk)
            if not lm:
                continue
            lab = text(lm.group(1)).rstrip(':').strip()
            name = LABEL.get(lab.lower(), lab)
            raw = text(vm.group(1)) if vm else ''
            if not raw:
                STATS['blank'] += 1  # seat listed with no recorded vote (e.g. vacancy); not counted
                continue
            v = CODE.get(raw.lower())
            if v is None:
                v = 'other:' + raw
            if raw.lower() in ('absent', 'not present'):
                k2 = 'absent' if raw.lower() == 'absent' else 'not_present'
                STATS[k2][name] = STATS[k2].get(name, 0) + 1
            by[name] = v
        res = RESULT.findall(desc_t)
        out.append({'node': parts[k], 'date': t.group(1), 'item': text(d.group(1)), 'title': text(d.group(2)),
                    'result': (res[-1].strip().capitalize() if res else None), 'by': by})
    return out


def main():
    today = date.today().isoformat()
    rows, seen, older_pages = [], set(), 0
    for p in range(MAX_PAGES):
        url = SRC if p == 0 else f'{SRC}?page={p}'
        recs = parse(get(url))
        if not recs:
            print('no records on page', p)
            break
        new = 0
        for r in recs:
            if r['node'] in seen:
                continue
            seen.add(r['node'])
            if FROM <= r['date'] <= today:
                rows.append(r)
                new += 1
        print(f'page {p}: {len(recs)} records {recs[0]["date"]}..{recs[-1]["date"]}, kept {new}')
        if max(r['date'] for r in recs) < FROM:
            older_pages += 1
            if older_pages >= 2:
                break
        time.sleep(3)
    if not rows:
        sys.exit('no roll calls found in window')
    rows.sort(key=lambda r: (r['date'], int(r['node'])), reverse=True)

    members = {full: {'seat': seat, 'votes': 0, 'yes': 0, 'no': 0, 'abstain': 0, 'absent': 0, 'missed_pct': 0.0}
               for full, seat, lab in ROSTER}
    others, odd = {}, {}
    for r in rows:
        for n, v in r['by'].items():
            if n not in members:
                others[n] = others.get(n, 0) + 1
                continue
            m = members[n]
            m['votes'] += 1
            key = {'Y': 'yes', 'N': 'no', 'A': 'abstain', 'Abs': 'absent'}.get(v)
            if key:
                m[key] += 1
            else:
                odd[v] = odd.get(v, 0) + 1
    for m in members.values():
        m['missed_pct'] = round(100.0 * m['absent'] / m['votes'], 1) if m['votes'] else 0.0
    print('vote labels not on roster (former members):', others)
    print('blank vote cells skipped:', STATS['blank'])
    print('Absent by member:', STATS['absent'])
    print('Not Present by member:', STATS['not_present'])
    if odd:
        print('unmapped vote values:', odd)

    votes = []
    for r in rows[:KEEP]:
        y = sum(1 for v in r['by'].values() if v == 'Y')
        n = sum(1 for v in r['by'].values() if v == 'N')
        votes.append({'date': r['date'], 'item': r['item'], 'title': r['title'], 'url': None,
                      'result': r['result'], 'tally': f'{y}-{n}', 'by': r['by']})
    out = {
        'city': 'Boston', 'st': 'MA',
        'source': 'Boston City Council roll call votes (City of Boston, boston.gov)',
        'src': SRC, 'from': FROM, 'through': rows[0]['date'],
        'notes': ('Every roll call listed on the City roll call page, counted once each; Y=Yes, N=No, '
                  'A=Present (recorded present, not voting), Abs=Absent or Not Present (both count as missed); '
                  'titles are the City page headlines (the City labels them AI-generated), result is read from the clerk text; '
                  'members count only roll calls held while they served; former members appear in by under the page surname; '
                  'items have no separate official URL.'),
        'members': members,
        'votes': votes,
        'roll_calls_total': len(rows),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('roll calls in window:', len(rows), 'kept:', len(votes))


if __name__ == '__main__':
    main()
