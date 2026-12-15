"""Each member of Congress's own words, from their own official site, for "The vote behind the headline".

Will (Dec 15): a follower should get a rep's official video or statement right next to the vote behind the story.
The framework comes first; full video and audio playback can come later.

Rules (real, reliable, verifiable):
1. The only source is the member's own official site (data/app.json 'w': a house.gov or senate.gov address).
   Every item kept links to that same site. No news, no social posts, no third-party video hosts.
2. Each item is marked as what it is: a Statement or a Video from their site ("Said"). It is never graded.
3. A member whose site has not been read yet shows as not checked, never as silent.

Writes data/member_statements.json:
  {"_about", "updated", "feeds": {bioguide: {"site", "feed", "checked", "ok", "why"}}, "items": {bioguide: [{t,u,d,k}]}}
Each run reads up to LIMIT members, the members in current trending stories first, oldest checked first,
within a time budget, so every member is read over a few runs.

Run: python3 -I scripts/member_statements.py [ROOT] [--offline]
"""
import html, json, os, re, sys, time, urllib.request
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

UA = 'WhereYouStand/1.0 (+https://whereyoustand.app; official statements reader)'
LIMIT = 80          # members read per run
BUDGET = 150        # seconds per run
KEEP_DAYS = 45
OFFICIAL = re.compile(r'(^|\.)(house|senate)\.gov$')
FEED_TRY = ['/rss.xml', '/feed', '/rss', '/news/rss.xml', '/press-releases/rss.xml', '/media/press-releases/rss.xml',
            '/rss/feeds/?type=press', '/public/?a=rss.feed', '/news/press-releases/rss.xml']
LINK = re.compile(r'<link\b[^>]*>', re.I)


def host(u):
    try:
        return (urlparse(u).hostname or '').lower()
    except Exception:
        return ''


def site_host(w):
    h = host(w)
    return h[4:] if h.startswith('www.') else h


def same_site(u, w):
    """An item counts only if it is https and on the member's own official host."""
    h, s = host(u), site_host(w)
    return bool(s) and OFFICIAL.search(s) is not None and u.startswith('https://') and (h == s or h.endswith('.' + s))


def kind(t, u):
    p = (urlparse(u).path or '').lower()
    return 'Video' if ('/video' in p or re.search(r'\bvideo\b', t or '', re.I)) else 'Statement'


def get(u, timeout=12):
    r = urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': '*/*'})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return f.read(2_000_000).decode('utf-8', 'replace'), f.geturl()


def when(x):
    x = (x or '').strip()
    if not x:
        return ''
    try:
        d = parsedate_to_datetime(x)
    except Exception:
        try:
            d = datetime.fromisoformat(x.replace('Z', '+00:00'))
        except Exception:
            return ''
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_feed(text, base, w):
    """RSS or Atom. Returns [{t,u,d,k}] for items on the member's own site only."""
    try:
        root = ET.fromstring(text.strip().encode('utf-8'))
    except Exception:
        return None
    out = []
    for it in root.iter():
        tag = it.tag.split('}')[-1]
        if tag not in ('item', 'entry'):
            continue
        f = {c.tag.split('}')[-1]: c for c in it}
        t = (f.get('title').text if f.get('title') is not None else '') or ''
        u = ''
        if f.get('link') is not None:
            u = (f['link'].text or f['link'].get('href') or '').strip()
        d = when((f.get('pubDate') if f.get('pubDate') is not None else f.get('published') if f.get('published') is not None else f.get('updated') if f.get('updated') is not None else ET.Element('x')).text)
        t = re.sub(r'\s+', ' ', html.unescape(html.unescape(t))).strip()
        u = urljoin(base, u) if u else ''
        if u.startswith('http://'):
            u = 'https://' + u[7:]
        if t and u and d and same_site(u, w):
            out.append({'t': t[:240], 'u': u, 'd': d, 'k': kind(t, u)})
    return out


def find_feed(w):
    """The member's own feed: the one the home page names, else a few usual addresses on the same site."""
    tried = []
    try:
        html, final = get(w)
        for tag in LINK.findall(html):
            if re.search(r'rel=["\']?alternate', tag, re.I) and re.search(r'type=["\']?application/(rss|atom)\+xml', tag, re.I):
                m = re.search(r'href=["\']([^"\']+)', tag, re.I)
                if m:
                    u = urljoin(final, m.group(1))
                    if same_site(u.replace('http://', 'https://', 1), w):
                        tried.append(u)
    except Exception:
        pass
    base = w.rstrip('/')
    tried += [base + p for p in FEED_TRY]
    for u in tried:
        try:
            text, final = get(u)
        except Exception:
            continue
        items = parse_feed(text, final, w)
        if items is not None:
            return u, items
    return '', None


def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def wanted(root):
    """Members in current trending stories first, then everyone else."""
    tr = load(os.path.join(root, 'data', 'trending.json'), {})
    first = []
    for s in tr.get('stories', []):
        for b in (s.get('cv') or {}):
            if b not in first:
                first.append(b)
    return first


def run(root, offline=False, limit=LIMIT, budget=BUDGET, fetch=None):
    app = load(os.path.join(root, 'data', 'app.json'), {})
    members = app.get('members', {})
    path = os.path.join(root, 'data', 'member_statements.json')
    db = load(path, {})
    feeds, items = db.get('feeds', {}), db.get('items', {})
    now = datetime.now(timezone.utc)
    cut = (now - timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%dT%H:%M:%SZ')
    first = set(wanted(root))
    order = sorted(set(members) | first, key=lambda b: (b not in first, (feeds.get(b) or {}).get('checked', ''), b))
    start, n = time.time(), 0
    if not offline:
        for b in order:
            if n >= limit or time.time() - start > budget:
                break
            m = members.get(b) or {}
            w = m.get('w') or ''
            if not w.startswith('https://') or not OFFICIAL.search(site_host(w)):
                feeds[b] = {'site': w, 'feed': '', 'checked': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'ok': False, 'why': 'no official house.gov or senate.gov site on file'}
                continue
            n += 1
            f = (feeds.get(b) or {}).get('feed')
            got = None
            if f:
                try:
                    text, final = (fetch or get)(f)
                    got = parse_feed(text, final, w)
                except Exception:
                    got = None
            if got is None:
                f, got = (fetch and fetch(None, w)) or find_feed(w)
            ok = got is not None
            feeds[b] = {'site': w, 'feed': f, 'checked': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'ok': ok, 'why': '%d items' % len(got) if ok else 'no readable feed on the official site'}
            if ok:
                old = {x['u']: x for x in items.get(b, [])}
                for x in got:
                    old[x['u']] = x
                items[b] = sorted(old.values(), key=lambda x: x['d'], reverse=True)[:40]
    for b in list(items):
        items[b] = [x for x in items[b] if x['d'] >= cut and same_site(x['u'], (members.get(b) or {}).get('w', ''))]
    db = {'_about': "Each member of Congress's own statements and videos, read only from their own official house.gov or senate.gov site. "
                    "Used by the vote behind the headline, next to how they voted. Marked Said; never graded. scripts/member_statements.py.",
          'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'feeds': feeds, 'items': items}
    if not offline:
        with open(path, 'w') as fh:
            json.dump(db, fh, ensure_ascii=False, separators=(',', ':'))
    print('read %d member sites; %d with a readable feed; %d items kept' % (n, sum(1 for v in feeds.values() if v.get('ok')), sum(len(v) for v in items.values())))
    return db


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    run(args[0] if args else '.', offline='--offline' in sys.argv)
