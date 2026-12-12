"""Michigan: roll calls printed in the official House and Senate Journals for
2025-26 (legislature.mi.gov). Each roll call lists names under Yeas / Nays and,
when any, Excused / Not Voting. Members who are seated but appear in none of
those lists for a roll call are counted as not voting. A member's count starts
at the first roll call they appear on, so members seated mid-session are not
charged for votes before they took office.
Usage (from repo root): python3 scripts/state_att/mi.py data/state_att/mi.json
"""
import collections, html, json, re, sys, time, urllib.request
sys.path.insert(0, 'scripts/state_att')
from common import UA, get, roster, member, write, Matcher

SITE = 'https://legislature.mi.gov'


def raw(url):
    for i in range(5):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=90).read().decode('cp1252', 'replace')
        except Exception:
            if i == 4:
                raise
            time.sleep(8 * (i + 1))


def paragraphs(s):
    s = re.sub(r"<span[^>]*mso-tab-count[^>]*>.*?</span>", '\t', s, flags=re.S)
    out = []
    for p in re.split(r'</p>', s):
        t = html.unescape(re.sub(r'<[^>]+>', '', p)).replace('\xa0', ' ')
        t = re.sub(r'[ \r\n]+', ' ', t).strip()
        if t:
            out.append(t)
    return out


def rollcalls(s):
    """Yield (number, {code: [names]}) for every roll call in one journal."""
    ps = paragraphs(s)
    i = 0
    while i < len(ps):
        g = re.match(r'Roll Call No\. (\d+)\s*(Yeas)\s*[—-]\s*(\d+)', ps[i])
        if not g:
            i += 1
            continue
        num, res = int(g.group(1)), {}
        label, need = 'Y', int(g.group(3))
        i += 1
        while True:
            names = []
            while len(names) < need and i < len(ps):
                if re.match(r'(Yeas|Nays|Excused|Not Voting)\s*[—-]', ps[i]):
                    break
                names += [n.strip() for n in ps[i].split('\t') if n.strip()]
                i += 1
            # names written as "Green,\tP." across a tab: rejoin initials
            fixed = []
            for n in names:
                if fixed and re.fullmatch(r'[A-Z]\.', n) and fixed[-1].endswith(','):
                    fixed[-1] += ' ' + n
                else:
                    fixed.append(n)
            res[label] = fixed
            if len(fixed) != need:
                res['_bad'] = True
            if i < len(ps):
                h = re.match(r'(Yeas|Nays|Excused|Not Voting)\s*[—-]\s*(\d+)', ps[i])
                if h and h.group(1) != 'Yeas':
                    label, need = {'Nays': 'N', 'Excused': 'EX', 'Not Voting': 'NV'}[h.group(1)], int(h.group(2))
                    i += 1
                    continue
            break
        yield num, res


path = sys.argv[1]
ros = roster('26')
tally = collections.defaultdict(lambda: collections.Counter())
unknown, bad, calls = collections.Counter(), 0, 0
skipped_journals = []
for body, code, ch in (('House', 'HJ', 'lower'), ('Senate', 'SJ', 'upper')):
    match = Matcher([m for m in ros if m['chamber'] == ch])
    q = SITE + '/Search/ExecuteSearch?docTypes=%s%%20Journal&sessions=2025-2026' % body
    names = sorted(set(re.findall(r'20\d\d-%s-\d\d-\d\d-\d+' % code, get(q))), key=lambda x: (x[:4], x[8:13], x))
    seen = []          # ordered roll calls in this chamber: list of sets of seat keys present
    first = {}
    for nm in names:
        try:
            s = raw('%s/documents/2025-2026/journal/%s/htm/%s.htm' % (SITE, body, nm))
        except Exception:
            skipped_journals.append(nm)
            continue
        for num, res in rollcalls(s):
            if res.pop('_bad', False):
                bad += 1
                continue
            calls += 1
            idx = len(seen)
            present = {}
            for c, lst in res.items():
                for n in lst:
                    m = match.find(n)
                    if m is None:
                        unknown[(ch, n)] += 1
                        continue
                    key = m['seat'] + '|' + m['n']
                    present[key] = c
                    first.setdefault(key, idx)
            seen.append(present)
        time.sleep(0.5)
    for m in ros:
        if m['chamber'] != ch:
            continue
        key = m['seat'] + '|' + m['n']
        if key not in first:
            continue
        for present in seen[first[key]:]:
            tally[key][present.get(key, 'NV')] += 1

members, unmatched = [], []
for m in ros:
    c = tally.get(m['seat'] + '|' + m['n'])
    if not c:
        unmatched.append({'seat': m['seat'], 'n': m['n'], 'why': 'name not found on any roll call'})
        continue
    members.append(member(m['seat'], m, sum(c.values()), c['NV'], c['EX'], 0,
                          SITE + '/Search/ExecuteSearch?docTypes=%s%%20Journal&sessions=2025-2026' % ('House' if m['chamber'] == 'lower' else 'Senate')))
out = write('MI', SITE, '2025-2026',
            'Every roll call printed in the official House and Senate Journals; missed = listed as Excused or '
            'Not Voting, or not listed at all while seated (counted from the member\'s first recorded vote).',
            members, unmatched, path)
out['unmatched_names'] = [{'chamber': k[0], 'name': k[1], 'calls': n} for k, n in unknown.most_common()]
out['skipped_rollcalls'] = bad
out['journals_not_loaded'] = skipped_journals
json.dump(out, open(path, 'w'), indent=0, ensure_ascii=False)
print(calls, 'roll calls;', len(skipped_journals), 'journals not loaded;', bad, 'skipped (name count mismatch);', len(members), 'graded,', len(unmatched), 'not graded;', len(unknown), 'unmatched names')
