"""Where You Stand: newest posts by members of Congress from their official accounts.

Bluesky (public API) and YouTube (channel feeds) are free and always run.
X runs only when the repository secret APIFY_TOKEN is set (Apify actor
kaitoeasyapi/twitter-x-data-tweet-scraper-pay-per-result-cheapest, about $0.14 per 1,000 posts;
capped at 30 actor runs and $0.05 per run, at most once every 6 hours).

Reads/writes data/social.json ({"docs": {"posts_0".."posts_3": {"m": {bioguide: [items]}, "updated"}, "posts_meta": {...}}}).
Item: {"p": "X"|"Bluesky"|"YouTube", "i": id, "t": text (plain, <= 600 chars), "u": url, "d": ISO UTC, "l": likes/views}.
Per member: the 2 newest posts per platform. Post text is stored as written, never edited or summarized.
Usage: python3 -I scripts/update_social.py [ROOT]
"""
import concurrent.futures as cf, datetime as dt, html, json, os, re, sys, time, urllib.parse, urllib.request

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
F = os.path.join(ROOT, 'data', 'social.json')
H = json.load(open(os.path.join(ROOT, 'scripts', 'social_handles.json')))   # {bioguide: {"x": handle, "b": bluesky handle}}
Y = json.load(open(os.path.join(ROOT, 'scripts', 'youtube_ids.json')))      # {bioguide: channel id}
UA = {'User-Agent': 'WhereYouStand-feed/1.0 (nonpartisan voter guide)'}
NOW = dt.datetime.now(dt.timezone.utc)
S = json.load(open(F)); docs = S['docs']
meta = docs.get('posts_meta', {})
since = NOW - dt.timedelta(hours=24)
if meta.get('last_run'):
    since = max(NOW - dt.timedelta(hours=48), dt.datetime.fromtimestamp(meta['last_run'] - 900, dt.timezone.utc))


def get(u, data=None, headers=None, timeout=15):
    err = None
    for a in range(2):
        try:
            req = urllib.request.Request(u, data=data, headers={**UA, **(headers or {})})
            return urllib.request.urlopen(req, timeout=timeout).read().decode('utf8', 'ignore')
        except Exception as e:
            err = e; time.sleep(3 * (a + 1))
    raise err


def iso(s):
    s = re.sub(r'(\.\d{6})\d+', r'\1', s.replace('Z', '+00:00'))
    d = dt.datetime.fromisoformat(s)
    return (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def z(d): return d.strftime('%Y-%m-%dT%H:%M:%SZ')


def cut(t, n=600):
    t = re.sub(r'\s+', ' ', t or '').strip()
    return t if len(t) <= n else t[:n].rsplit(' ', 1)[0] + '…'


def bsky(k, h):
    j = json.loads(get('https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?' + urllib.parse.urlencode({'actor': h, 'limit': 10, 'filter': 'posts_no_replies'})))
    r = []
    for it in j.get('feed', []):
        if it.get('reason'): continue
        p = it['post']; rec = p.get('record', {})
        if rec.get('reply'): continue
        d = iso(rec.get('createdAt') or p['indexedAt'])
        if d < since: continue
        who = p['author'].get('handle') if p['author'].get('handle', 'handle.invalid') != 'handle.invalid' else p['author']['did']
        r.append({'p': 'Bluesky', 'i': p['uri'], 't': cut(rec.get('text', '')), 'u': 'https://bsky.app/profile/%s/post/%s' % (who, p['uri'].rsplit('/', 1)[1]), 'd': z(d), 'l': p.get('likeCount', 0)})
    return k, r


def yt(k, c):
    x = get('https://www.youtube.com/feeds/videos.xml?channel_id=' + c); r = []
    for e in re.findall(r'<entry>(.*?)</entry>', x, re.S):
        vid = re.search(r'<yt:videoId>([\w-]{11})</yt:videoId>', e).group(1)
        d = iso(re.search(r'<published>(.*?)</published>', e).group(1))
        if d < since: continue
        t = html.unescape(re.search(r'<title>(.*?)</title>', e, re.S).group(1))
        v = re.search(r'<media:statistics views="(\d+)"', e)
        r.append({'p': 'YouTube', 'i': 'yt:' + vid, 't': cut(t), 'u': 'https://www.youtube.com/watch?v=' + vid, 'd': z(d), 'l': int(v.group(1)) if v else 0})
    return k, r


new = {}; fails = []
jobs = [(bsky, k, e['b']) for k, e in H.items() if e.get('b')] + [(yt, k, c) for k, c in Y.items() if c]
T0 = time.time(); BUDGET = 7 * 60   # stop starting new fetches after 7 minutes so the update always saves
def run(a):
    if time.time() - T0 > BUDGET: fails.append(a[1] + ':late'); return a[1], []
    try: return a[0](a[1], a[2])
    except Exception: fails.append(a[1] + ':' + a[0].__name__); return a[1], []
with cf.ThreadPoolExecutor(10) as ex:
    for k, r in ex.map(run, jobs):
        if r: new.setdefault(k, []).extend(r)

# ---- X (optional, paid) ----
xruns = 0; busy = []; xnote = 'skipped (no APIFY_TOKEN)'
tok = os.environ.get('APIFY_TOKEN', '').strip()
X_EVERY = 6 * 3600   # X runs at most every 6 hours (paid); Bluesky and YouTube run every time
x_last = meta.get('x_last') or (meta.get('last_run', 0) if meta.get('x') == 'ok' else 0)
if tok and NOW.timestamp() - x_last < X_EVERY - 600 and os.environ.get('FORCE_X') != 'true':
    tok = ''; xnote = 'waiting (runs every 6 hours; last %s)' % z(dt.datetime.fromtimestamp(x_last, dt.timezone.utc))
if tok:
    xnote = 'ok'
    xsince = max(NOW - dt.timedelta(hours=48), dt.datetime.fromtimestamp(x_last - 900, dt.timezone.utc)) if x_last else since
    hmap = {e['x'].lower(): k for k, e in H.items() if e.get('x')}
    tail = ' -filter:replies -filter:nativeretweets since_time:%d' % int(xsince.timestamp())
    batches, cur = [], []
    for k in sorted(H):
        h = H[k].get('x')
        if not h: continue
        q = '(' + ' OR '.join('from:' + x for x in cur + [h]) + ')' + tail
        if len(q) > 480 and cur: batches.append(cur); cur = [h]
        else: cur.append(h)
    if cur: batches.append(cur)
    q = lambda b: '(' + ' OR '.join('from:' + x for x in b) + ')' + tail
    url = 'https://api.apify.com/v2/acts/kaitoeasyapi~twitter-x-data-tweet-scraper-pay-per-result-cheapest/run-sync-get-dataset-items?' + urllib.parse.urlencode({'token': tok, 'timeout': 180, 'maxTotalChargeUsd': 0.05})

    def pull(terms):
        global xruns
        xruns += 1
        body = json.dumps({'searchTerms': terms, 'maxItems': 50, 'queryType': 'Latest'}).encode()
        return json.loads(get(url, data=body, headers={'Content-Type': 'application/json'}, timeout=240))

    got = [0, 0]   # posts returned by Apify, posts kept

    def keep(items, allowed):
        got[0] += len(items) if isinstance(items, list) else 0
        for it in items if isinstance(items, list) else []:
            a = ((it.get('author') or {}).get('userName') or '').lower()
            u = it.get('url') or ''
            if a not in allowed or it.get('isReply') or it.get('isRetweet') or not re.match(r'https://(x|twitter)\.com/', u): continue
            c = str(it.get('createdAt', ''))
            try: d = dt.datetime.strptime(c, '%a %b %d %H:%M:%S %z %Y').astimezone(dt.timezone.utc)   # X format, e.g. "Thu Dec 10 20:15:54 +0000 2026"
            except ValueError:
                try: d = iso(c)
                except Exception: continue
            got[1] += 1
            new.setdefault(hmap[a], []).append({'p': 'X', 'i': str(it.get('id')), 't': cut(it.get('text', '')), 'u': u, 'd': z(d), 'l': it.get('likeCount', 0) or 0})

    try:
        for i in range(0, len(batches), 6):
            if xruns >= 30: break
            group = batches[i:i + 6]
            items = pull([q(b) for b in group])
            if isinstance(items, list) and len(items) >= 50:
                for j, b in enumerate(group):
                    if xruns >= 30: break
                    its = pull([q(b)])
                    if isinstance(its, list) and len(its) >= 50: busy.append(i + j)
                    keep(its, {h.lower() for h in b})
            else:
                keep(items, {h.lower() for b in group for h in b})
    except Exception as e:
        xnote = 'error: ' + str(e)[:200]
    if xnote == 'ok' and got[0] == 0:
        xnote = 'no results (Apify free queue busy?); retrying next hour'   # nothing billed; x_last not moved
    elif xnote == 'ok' and got[0] >= 10 and got[1] == 0:
        xnote = 'ok (WARNING: Apify returned %d posts, none kept; check the parser)' % got[0]
        x_last = int(NOW.timestamp())   # paid run; still wait 6 hours

# ---- merge ----
ok_url = re.compile(r'^(https://(x|twitter)\.com/|https://bsky\.app/profile/|https://www\.youtube\.com/watch\?v=[\w-]{11}$)')
valid = set(H) | set(Y)
def bucket(b):
    c = b[0]
    return 'posts_0' if c <= 'D' else 'posts_1' if c <= 'K' else 'posts_2' if c <= 'R' else 'posts_3'
changed = set()
for b, items in new.items():
    if b not in valid: continue
    doc = docs.setdefault(bucket(b), {'m': {}})
    old = doc['m'].get(b, [])
    allp = {x['i']: x for x in old + items if ok_url.match(x.get('u', ''))}
    out = []
    for p in ('X', 'Bluesky', 'YouTube'):
        out += sorted([x for x in allp.values() if x.get('p', 'X') == p], key=lambda x: x['d'], reverse=True)[:2]
    out.sort(key=lambda x: x['d'], reverse=True)
    if out != old:
        doc['m'][b] = out; changed.add(bucket(b))
for c in changed: docs[c]['updated'] = z(NOW)
count = lambda p: sum(1 for v in new.values() for x in v if x['p'] == p)
docs['posts_meta'] = {'last_run': int(NOW.timestamp()), 'updated': z(NOW), 'posts_added': {'X': count('X'), 'Bluesky': count('Bluesky'), 'YouTube': count('YouTube')},
                      'runs': xruns, 'busy': busy, 'x_last': int(NOW.timestamp()) if xnote == 'ok' else x_last, 'free_fails': len(fails), 'x': xnote, 'fail_count': 0}
S['exported'] = z(NOW)
json.dump(S, open(F, 'w'), separators=(',', ':'), ensure_ascii=False)
print(json.dumps({'since': z(since), 'members': len(new), **docs['posts_meta']['posts_added'], 'x': xnote, 'x_runs': xruns, 'free_fails': len(fails), 'docs_changed': sorted(changed)}))
