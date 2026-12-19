#!/usr/bin/env python3
"""Builds data/bills.json: what each bill voted on does, in the words of the official summary.

Will, Dec 18, 2026: explain what each bill does next to every vote. The words are the opening sentences of the summary
written by the Congressional Research Service (Library of Congress), a nonpartisan office, copied as posted on
govinfo.gov. Nothing here is written by AI and nothing here touches a grade. A bill with no official summary yet says so
on the page. Each entry names the version the summary describes, because a bill can change between votes.

Usage: python3 -I scripts/build_bill_info.py REPO_DIR [--all]
  New bills are added right away; bills voted on in the last 45 days are checked again every run (summaries are often
  posted late or updated); older ones once a week. --all checks every bill now.
"""
import html, json, os, re, sys, time, urllib.error, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ROOT = sys.argv[1]
OUT = os.path.join(ROOT, 'data', 'bills.json')
UA = {'User-Agent': 'WhereYouStand/1.0 (nonpartisan voter guide; whereyoustand.app)'}
NOW = datetime.now(timezone.utc)
KIND = [('hjres', r'H\.?\s?J\.?\s?RES\.?'), ('sjres', r'S\.?\s?J\.?\s?RES\.?'), ('hconres', r'H\.?\s?CON\.?\s?RES\.?'), ('sconres', r'S\.?\s?CON\.?\s?RES\.?'),
        ('hres', r'H\.?\s?RES\.?'), ('sres', r'S\.?\s?RES\.?'), ('hr', r'H\.?\s?R\.?'), ('s', r'S\.?')]
PATH = {'hr': 'house-bill', 's': 'senate-bill', 'hjres': 'house-joint-resolution', 'sjres': 'senate-joint-resolution', 'hres': 'house-resolution',
        'sres': 'senate-resolution', 'hconres': 'house-concurrent-resolution', 'sconres': 'senate-concurrent-resolution'}
LIMIT = 420


def measure(bill, title=''):
    """('hr', 185) for 'H.R. 185'; for an amendment, the bill it would change."""
    s = re.sub(r'S\.?\s?Amdt\.?\s?\d+(\s*\(.*?\))?', ' ', bill or '', flags=re.I)
    for text in (s, title if re.search(r'amdt', bill or '', re.I) else ''):
        text = re.sub(r'S\.?\s?Amdt\.?\s?\d+', ' ', text or '', flags=re.I)
        best = None
        for k, p in KIND:
            m = re.search(r'(?<![A-Za-z.])' + p + r'\s*(\d+)\b', text, re.I)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), k, int(m.group(1)))
        if best:
            return best[1], best[2]
    return None


def plain(x):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', x)).replace('\xa0', ' ')).strip()


def sentences(t):
    t2 = re.sub(r'\b(U\.S|D\.C|No|Sec|Rep|Sen|Inc|Dr|Mr|Ms|Mrs|Jr|Sr|St|Co|Corp|vs|Pub|L|H\.R|e\.g|i\.e|P\.L|U\.S\.C|[A-Z])\.(?=\s)', lambda m: m.group(0)[:-1] + '\x00', t)
    return [s.replace('\x00', '.').strip() for s in re.split(r'(?<=[.!?])["”’)]*\s+(?=[A-Z“"(])', t2) if s.strip()]


END = re.compile(r'[.!?]["”’)]*$')


def opening(raw):
    """The first whole sentences of the summary, up to about LIMIT characters. Never cuts a sentence or changes a word.
    Skips headings and the notice that the summary was written from draft text (returned separately)."""
    blocks = [(m.group(1).lower(), plain(m.group(2))) for m in re.finditer(r'<(p|li)\b[^>]*>(.*?)(?=</\1>|<li\b|<p\b)', raw, re.S | re.I)]
    blocks = [b for b in blocks if b[1]] or [('p', plain(raw))]
    draft = any(b[1].startswith('The following analysis is based on') for b in blocks)
    out, more, n = '', False, 0
    while n < len(blocks):
        tag, t = blocks[n]
        isli = n + 1 < len(blocks) and blocks[n + 1][0] == 'li'
        if t.startswith('The following analysis is based on') or (tag == 'p' and not END.search(t) and not isli) or (tag == 'li' and not out):
            n += 1; continue
        if tag == 'li' or len(out) > 170:
            more = True; break
        if not END.search(t):                      # a sentence that runs into a list: keep it only with whole list items
            items = []
            k = n + 1
            while k < len(blocks) and blocks[k][0] == 'li' and len(t) + sum(map(len, items)) + len(blocks[k][1]) <= LIMIT + 120:
                items.append(blocks[k][1]); k += 1
            if items:
                out = (out + ' ' + t).strip() + ''.join('\n• ' + x for x in items)
            more = k < len(blocks); break
        S = sentences(t)
        for x in S:
            if out and len(out) + len(x) + 1 > LIMIT:
                more = True; break
            out = (out + ' ' + x).strip()
        if more: break
        n += 1
    m = re.match(r'([^.!?]{3,140}?) (?=This (bill|act|resolution|joint resolution|concurrent resolution) )', out)   # a heading run into the first sentence
    if m:
        out = out[m.end():]
    return out, more or n + 1 < len(blocks), draft


def fetch(k, n, cong):
    u = f'https://www.govinfo.gov/bulkdata/BILLSUM/{cong}/{k}/BILLSUM-{cong}{k}{n}.xml'
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
                return ET.fromstring(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):
                return None
            time.sleep(4 * (i + 1))
        except Exception:
            time.sleep(4 * (i + 1))
    raise IOError(u)


def main():
    rolls = json.load(open(os.path.join(ROOT, 'data', 'rolls.json')))['docs']
    try:
        old = json.load(open(OUT))['bills']
    except Exception:
        old = {}
    last = {}
    for r in rolls.values():
        m = measure(r.get('bill'), r.get('title'))
        if m:
            c = 119 + max(0, (int(r['date'][:4]) - 2025) // 2)
            key = f'{c}-{m[0]}{m[1]}'
            last[key] = max(last.get(key, ''), r['date'])
    new, n, fail = {}, 0, 0
    for key, d in sorted(last.items(), key=lambda x: x[1], reverse=True):
        c, k, num = re.match(r'(\d+)-([a-z]+)(\d+)', key).groups()
        o = old.get(key)
        age = (NOW - datetime.fromisoformat(o['checked'].replace('Z', '+00:00'))).total_seconds() if o else 9e9
        recent = d >= (NOW - timedelta(days=45)).strftime('%Y-%m-%d')
        if o and '--all' not in sys.argv and age < (50 * 60 if recent else 7 * 86400):
            new[key] = o
            continue
        try:
            x = fetch(k, num, c); n += 1
        except Exception as e:
            fail += 1; print('could not check', key, e)
            if o:
                new[key] = o
            continue
        e = {'checked': NOW.strftime('%Y-%m-%dT%H:%MZ'), 'u': f'https://www.congress.gov/bill/{c}th-congress/{PATH[k]}/{num}'}
        it = x.find('.//item') if x is not None else None
        S = it.findall('summary') if it is not None else []
        if S:
            s = max(S, key=lambda s: (s.findtext('action-date') or '', s.get('summary-id') or ''))
            t, more, draft = opening(s.findtext('summary-text') or '')
            e.update(t=plain(it.findtext('title') or ''), v=plain(s.findtext('action-desc') or ''), d=s.findtext('action-date'))
            if t:
                e.update(s=t, more=more)
            if draft:
                e['draft'] = True
        if o and {a: b for a, b in o.items() if a != 'checked'} == {a: b for a, b in e.items() if a != 'checked'} and recent and age < 20 * 3600:
            e = o   # nothing new: keep the saved entry so the file does not change every hour
        new[key] = e
        time.sleep(0.25)
    doc = {'about': 'Opening sentences of the official bill summaries by the Congressional Research Service, Library of Congress, copied from govinfo.gov. v and d name the version each summary describes.', 'bills': dict(sorted(new.items()))}
    if doc['bills'] != old:
        json.dump(doc, open(OUT + '.tmp', 'w'), indent=0, ensure_ascii=False); os.replace(OUT + '.tmp', OUT)
    print(f"bills.json: {len(new)} bills, {sum('s' in b for b in new.values())} with an official summary, {n} checked now, {fail} failed")


if __name__ == '__main__':
    main()
