"""Source check for the live ticker (Will, Dec 14, 2026: "ensure we have every resource connected properly").

Tries every official source the ticker reads and writes data/admin_sources.json with one line per source:
  working        - answered and returned items
  blocked        - the site refused automated reads (401/403/429 or a bot check page). Not retried any other way.
  not reachable  - no answer, no feed at that address, or it needs a key or paid access we do not have.
For department sites the listed feed addresses are tried, then the feed the homepage itself advertises
(<link rel="alternate">). Nothing else is tried: no copies, caches or mirrors.
"""
import json, os, re, sys, html, urllib.request, urllib.error, urllib.parse, socket
from datetime import datetime, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
P = lambda *a: os.path.join(ROOT, *a)
UA = {'User-Agent': 'WhereYouStand-admin/1.0 (nonpartisan voter guide; whereyoustand.app)', 'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml, application/json, text/html;q=0.5'}
BOT = re.compile(r'access denied|captcha|cf-chl|are you a robot|request blocked|bot detection|akamai reference', re.I)


def fetch(u, timeout=20):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout)
        return r.status, r.read(600000).decode('utf-8', 'replace'), r.geturl()
    except urllib.error.HTTPError as e:
        body = ''
        try: body = e.read(20000).decode('utf-8', 'replace')
        except Exception: pass
        return e.code, body, u
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
        return 0, type(e).__name__ + ': ' + str(getattr(e, 'reason', e))[:120], u


def count_items(body):
    return len(re.findall(r'<item[\s>]', body)) + len(re.findall(r'<entry[\s>]', body)) + len(re.findall(r'<Nomination>', body))


def judge(code, body):
    if code in (401, 403, 429) or (code == 200 and BOT.search(body[:5000]) and count_items(body) == 0):
        return 'blocked', 'HTTP %s%s' % (code, ', bot check page' if BOT.search(body[:5000]) else '')
    if code == 200 and count_items(body):
        return 'working', '%d items' % count_items(body)
    if code == 0:
        return 'not reachable', body
    return 'not reachable', 'HTTP %s, no feed items' % code


def check_feed(tries, home):
    seen, first_bad = [], None
    for u in tries:
        code, body, _ = fetch(u)
        st, why = judge(code, body)
        seen.append(u)
        if st == 'working':
            return {'status': st, 'why': why, 'feed': u, 'tried': seen}
        if st == 'blocked':      # a block is final: say so, don't look for another way in
            return {'status': st, 'why': why, 'feed': '', 'tried': seen}
        first_bad = first_bad or why
    if home:
        code, body, base = fetch(home)
        st, why = judge(code, body)
        if st == 'blocked':
            return {'status': st, 'why': 'homepage ' + why, 'feed': '', 'tried': seen + [home]}
        for m in re.finditer(r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', body, re.I):
            h = re.search(r'href=["\']([^"\']+)', m.group(0))
            if not h: continue
            u = urllib.parse.urljoin(base, html.unescape(h.group(1)))
            if not u.startswith('https://') or u in seen: continue
            code, b2, _ = fetch(u); st, why = judge(code, b2); seen.append(u)
            if st == 'working':
                return {'status': st, 'why': why + ' (feed the homepage lists)', 'feed': u, 'tried': seen}
            if st == 'blocked':
                return {'status': st, 'why': why, 'feed': '', 'tried': seen}
    return {'status': 'not reachable', 'why': first_bad or 'no feed found', 'feed': '', 'tried': seen}


def main():
    A = json.load(open(P('data', 'admin.json')))
    out = []
    for s in A.get('source_list', []):
        row = {'id': s['id'], 'name': s['name'], 'kind': s['kind'], 'u': s['u']}
        if s.get('needs') == 'paid X API':
            row.update(status='not reachable', why='X only allows reading posts through its paid API. We do not read X any other way.', feed='')
        elif s.get('needs') == 'YOUTUBE_API_KEY':
            if os.environ.get('YOUTUBE_API_KEY'):
                code, body, _ = fetch('https://www.googleapis.com/youtube/v3/channels?part=id&forHandle=WhiteHouse&key=' + os.environ['YOUTUBE_API_KEY'])
                row.update(status='working' if code == 200 else 'not reachable', why='HTTP %s' % code, feed='youtube-api')
            else:
                row.update(status='not reachable', why='Waiting on the free YouTube key (Will adds it himself).', feed='')
        elif s['id'] == 'fr-agencies':
            code, body, _ = fetch(s['u'] + '?per_page=1&conditions[type][]=RULE')
            row.update(status='working' if code == 200 and '"results"' in body else judge(code, body)[0], why='HTTP %s' % code, feed=s['u'])
        else:
            row.update(check_feed([s['u']], ''))
        out.append(row)
    for h in A.get('heads', []):
        row = {'id': 'dept:' + h['slug'], 'name': h['title'] + ' (official site)', 'kind': 'said', 'u': h.get('site', ''), 'who': h['slug']}
        row.update(check_feed(h.get('feed_try', []), h.get('site', '')))
        out.append(row)
    n = {k: sum(1 for r in out if r['status'] == k) for k in ('working', 'blocked', 'not reachable')}
    res = {'checked': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'counts': n, 'sources': out}
    json.dump(res, open(P('data', 'admin_sources.json'), 'w'), indent=1, ensure_ascii=False)
    for r in out:
        print('%-14s %-60s %s' % (r['status'], r['name'][:60], r.get('why', '')))
    print('SOURCES', n)


if __name__ == '__main__':
    main()
