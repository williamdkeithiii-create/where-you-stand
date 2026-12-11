#!/usr/bin/env python3
"""Headlines by issue, for the "Your issues in the news" panel.

Reads the saved headline files (news/*.json and newsleg/*.json), files each
headline under the quiz issues its title is about (issue_topics in
news_rules.json), and writes data/topics.json.

Topic only, never side: every visitor downloads the same file, and the page
picks the issues a person ranks highest on their own device. Nothing about a
visitor is sent anywhere.

Each issue keeps up to MAX_PER_TOPIC headlines, newest first, at most one per
outlet and one per official, so one outlet or one person can't fill a topic.
Press releases are left out: this panel is for reporting, not statements.

Usage: python3 -I scripts/build_topics.py <repo dir>
"""
import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

MAX_PER_TOPIC = 12
MAX_AGE = timedelta(days=7)


def parse_date(s):
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except Exception:
        return None


def build(root, now=None):
    now = now or datetime.now(timezone.utc)
    here = os.path.dirname(os.path.abspath(sys.argv[0] if sys.argv[0].endswith('.py') else __file__))
    rules = json.load(open(os.path.join(here, 'news_rules.json'), encoding='utf-8'))
    topics = {k: re.compile(v, re.I) for k, v in rules['issue_topics'].items() if not k.startswith('_')}
    not_src = re.compile(rules['not_news_sources'], re.I)
    not_title = re.compile(rules['not_news_titles'], re.I)
    rel_src = re.compile(rules['press_release_sources'], re.I)
    rel_title = re.compile(rules['press_release_titles'], re.I)

    pool = []
    for col in ('news', 'newsleg'):
        for f in sorted(glob.glob(os.path.join(root, col, '*.json'))):
            st = os.path.basename(f)[:-5]
            try:
                people = json.load(open(f, encoding='utf-8')).get('people') or {}
            except Exception:
                continue
            for name, items in people.items():
                for x in items or []:
                    t, u, s = (x.get('t') or '').strip(), x.get('u') or '', (x.get('s') or '').strip()
                    if not t or not u.startswith('https://'):
                        continue
                    if x.get('k') == 'release' or rel_src.search(s) or rel_title.search(t) or not_src.search(s) or not_title.search(t):
                        continue
                    d = parse_date(x.get('d'))
                    if not d or now - d > MAX_AGE:
                        continue
                    pool.append({'t': t, 'u': u, 's': s, 'd': x.get('d'), 'n': name, 'st': st, '_d': d, **({'k': 'newsletter'} if x.get('k') == 'newsletter' else {})})

    pool.sort(key=lambda x: x['_d'], reverse=True)
    out = {}
    for key, rx in topics.items():
        got, outlets, people, seen = [], set(), set(), set()
        for x in pool:
            if not rx.search(x['t']):
                continue
            tkey = re.sub(r'\W+', ' ', x['t'].lower()).strip()
            okey = x['s'].lower()
            if x['u'] in seen or tkey in seen or okey in outlets or x['n'] in people:
                continue
            seen.update((x['u'], tkey))
            outlets.add(okey)
            people.add(x['n'])
            got.append({k: v for k, v in x.items() if not k.startswith('_')})
            if len(got) >= MAX_PER_TOPIC:
                break
        out[key] = got
    return {'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'topics': out}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    data = build(root)
    os.makedirs(os.path.join(root, 'data'), exist_ok=True)
    path = os.path.join(root, 'data', 'topics.json')
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)
    print('topics:', {k: len(v) for k, v in data['topics'].items()})


if __name__ == '__main__':
    main()
