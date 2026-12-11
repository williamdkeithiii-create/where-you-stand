"""LA City Council attendance from the City Clerk's Council Vote search (CVVS).

For each current member, counts roll-call votes in the window and how many they
were marked Absent. Source: https://cityclerk.lacity.org/cvvs/search/search.cfm
(the Clerk labels this vote data "unofficial" until the Council Journal is approved).
Usage: python3 la_city_attendance.py START END  (MM/DD/YYYY)
"""
import json, re, sys, time, urllib.parse, urllib.request, datetime

BASE = 'https://cityclerk.lacity.org/cvvs/search/'


def members():
    s = urllib.request.urlopen(BASE + 'search.cfm', timeout=60).read().decode('latin-1')
    i = s.find('name="member_new"')
    seg = s[i:s.find('</select>', i)]
    out = []
    for v, t in re.findall(r'<option value="(\d+)"[^>]*>([^<]*)', seg):
        m = re.match(r'(.+?),\s*(.+?)\s*-\s*CD(\d+)', t.strip())
        if m:
            out.append({'id': v, 'last': m.group(1).title(), 'first': m.group(2).title(), 'cd': int(m.group(3))})
    return out


def count(mid, start, end, vote):
    data = urllib.parse.urlencode({
        'sessiondate': "'All'", 'startdate': start, 'enddate': end, 'type': "'All'", 'cfn': '',
        'relevant_cd': "'All'", 'member_new': mid, 'member_old': "'All'", 'vote': vote, 'description': ''}).encode()
    for attempt in range(5):
        try:
            time.sleep(1.5)
            s = urllib.request.urlopen(BASE + 'results.cfm', data=data, timeout=120).read().decode('latin-1')
            break
        except Exception:
            if attempt == 4:
                raise
            time.sleep(10 * (attempt + 1))
    if 'over 500 records' in s:
        raise OverflowError
    m = re.search(r'returned\s+([\d,]+)\s+record', s)
    if m:
        return int(m.group(1).replace(',', ''))
    if re.search(r'returned\s+0|No records', s, re.I):
        return 0
    raise RuntimeError('unexpected response for member %s' % mid)


def months(start, end):
    a = datetime.datetime.strptime(start, '%m/%d/%Y').date()
    b = datetime.datetime.strptime(end, '%m/%d/%Y').date()
    while a <= b:
        nxt = (a.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
        e = min(b, nxt - datetime.timedelta(days=1))
        yield a.strftime('%m/%d/%Y'), e.strftime('%m/%d/%Y')
        a = nxt


def count_split(mid, a, b, vote):
    try:
        return count(mid, a.strftime('%m/%d/%Y'), b.strftime('%m/%d/%Y'), vote)
    except OverflowError:
        if a >= b:
            raise
        mid_d = a + (b - a) // 2
        return count_split(mid, a, mid_d, vote) + count_split(mid, mid_d + datetime.timedelta(days=1), b, vote)


def count_range(mid, start, end, vote):
    p = lambda x: datetime.datetime.strptime(x, '%m/%d/%Y').date()
    return sum(count_split(mid, p(a), p(b), vote) for a, b in months(start, end))


def main():
    start, end = sys.argv[1], sys.argv[2]
    out = {'source': BASE + 'search.cfm', 'window': [start, end],
           'checked': datetime.date.today().isoformat(),
           'note': 'City Clerk vote system; marked unofficial until the Council Journal is approved',
           'members': []}
    for m in members():
        tot = count_range(m['id'], start, end, "'All'")
        ab = count_range(m['id'], start, end, '3')
        m.update({'votes': tot, 'absent': ab, 'att': round(100 * (tot - ab) / tot, 1) if tot else None})
        out['members'].append(m)
        print(m, file=sys.stderr)
    json.dump(out, sys.stdout, indent=1)


if __name__ == '__main__':
    main()
