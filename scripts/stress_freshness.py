#!/usr/bin/env python3
"""Live-freshness check for the stress test.

How soon does a new real-world action show up on the website and in the phone app?

Usage: python3 -I scripts/stress_freshness.py SITE_REPO [APP_JS] [OUT_JSON]
SITE_REPO must be a full git clone of the site branch (history is used to measure
when each vote first appeared). Network checks (House Clerk, Senate) are skipped
if the network is unreachable. Prints one line per check: "  ok   F#  ..." or "  FAIL F#  ...".
"""
import json, os, re, statistics, subprocess, sys, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = sys.argv[1]
APP_JS = sys.argv[2] if len(sys.argv) > 2 else ''
OUT = sys.argv[3] if len(sys.argv) > 3 else ''
ET = ZoneInfo('America/New_York')
NOW = datetime.now(timezone.utc)
res = []


def log(ok, cid, name, detail=''):
    res.append({'id': cid, 'ok': ok, 'name': name, 'detail': detail})
    print(('  ok   ' if ok else '  FAIL ') + cid + '  ' + name + ('  -- ' + detail if detail else ''), flush=True)


def git(*a):
    return subprocess.run(['git', '-C', ROOT] + list(a), capture_output=True, text=True).stdout


def hrs(td):
    return td.total_seconds() / 3600


def fmt(h):
    if h is None: return 'n/a'
    return f'{h*60:.0f} min' if h < 1 else (f'{h:.1f} h' if h < 48 else f'{h/24:.1f} days')


def commits(since_days, path=None, grep=None):
    a = ['log', 'HEAD', f'--since={since_days} days ago', '--format=%H %cI']
    if grep: a += ['--grep', grep]
    if path: a += ['--', path]
    out = []
    for ln in git(*a).splitlines():
        h, t = ln.split(' ', 1)
        out.append((h, datetime.fromisoformat(t).astimezone(timezone.utc)))
    return sorted(out, key=lambda x: x[1])


def cadence(name, cid, cs, promise_h):
    """cs: commit list. promise_h: how often the site says it updates (hours)."""
    if not cs:
        log(False, cid, name + ' updated in the last 7 days', 'no updates found')
        return {'feed': name, 'updates_7d': 0}
    gaps = [hrs(b[1] - a[1]) for a, b in zip(cs, cs[1:])]
    age = hrs(NOW - cs[-1][1])
    med = statistics.median(gaps) if gaps else None
    mx = max(gaps) if gaps else None
    ok = age <= promise_h * 2 and (mx is None or mx <= promise_h * 3)
    log(ok, cid, f'{name}: changes at least every {fmt(promise_h)}',
        f'{len(cs)} changes in 7 days, typical gap {fmt(med)}, longest gap {fmt(mx)}, last change {fmt(age)} ago')
    return {'feed': name, 'updates_7d': len(cs), 'median_gap_h': med, 'max_gap_h': mx, 'age_h': age}


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={'User-Agent': 'where-you-stand-stress-test'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


summary = {}

# ---------- F1: vote lag, measured from history ----------
try:
    cs = commits(4, 'data/tally.json')
    first = {}
    base = None
    for h, t in cs:
        try:
            d = json.loads(git('show', f'{h}:data/tally.json'))
        except Exception:
            continue
        keys = {(r['ch'], r['roll']): r for r in d.get('rolls', [])}
        if base is None:
            base = set(keys)  # already there when the window opened: not measured
            continue
        for k, r in keys.items():
            if k not in base and k not in first:
                first[k] = (t, r)
    lags = {'H': [], 'S': []}
    ours = []   # minutes from the official file going up (its Last-Modified, kept since Dec 13) to the site
    for (ch, roll), (seen, r) in first.items():
        if r.get('posted'):
            try:
                p = datetime.strptime(r['posted'], '%Y-%m-%dT%H:%MZ').replace(tzinfo=timezone.utc)
                ours.append((ch, roll, hrs(seen - p)))
            except Exception:
                pass
        try:
            when = datetime.strptime(r['date'] + ' ' + r['time'], '%Y-%m-%d %I:%M %p').replace(tzinfo=ET).astimezone(timezone.utc)
        except Exception:
            continue
        lag = hrs(seen - when)
        if -0.5 < lag < 72: lags[ch].append(max(lag, 0))
    allv = lags['H'] + lags['S']
    if allv:
        med, mx = statistics.median(allv), max(allv)
        detail = (f"{len(allv)} new votes in 4 days; House typical {fmt(statistics.median(lags['H']) if lags['H'] else None)}, "
                  f"Senate typical {fmt(statistics.median(lags['S']) if lags['S'] else None)}; slowest {fmt(mx)}")
        log(med <= 0.75 and mx <= 3, 'LF1', 'Congress votes reach the site within 45 minutes (typical) and 3 hours (slowest)', detail)
        if ours:
            om = statistics.median(o[2] for o in ours); ox = max(o[2] for o in ours)
            log(om <= 0.17 and ox <= 0.5, 'LF1b', 'Votes reach the site within 10 minutes of the official record going up (typical), 30 at most',
                f"{len(ours)} votes; typical {fmt(om)}, slowest {fmt(ox)} after the House Clerk or Senate posted them")
        else:
            print('  info  LF1b: no vote yet carries the time its official record went up (kept from Dec 13 on the test branch)', flush=True)
        summary['vote_lag_after_posting'] = [{'ch': c, 'roll': n, 'h': h} for c, n, h in ours]
        summary['vote_lag'] = {'n': len(allv), 'median_h': med, 'max_h': mx,
                               'house_median_h': statistics.median(lags['H']) if lags['H'] else None,
                               'senate_median_h': statistics.median(lags['S']) if lags['S'] else None}
    else:
        log(False, 'LF1', 'Congress votes reach the site quickly', 'no new votes in the last 4 days to measure')
except Exception as e:
    log(False, 'LF1', 'Congress votes reach the site quickly', 'check crashed: ' + str(e)[:150])

# ---------- F2: are we behind the official sources right now? ----------
try:
    d = json.load(open(os.path.join(ROOT, 'data/tally.json')))
    rolls = d.get('rolls', [])
    hmax = max((r['roll'] for r in rolls if r['ch'] == 'H'), default=0)
    smax = max((r['roll'] for r in rolls if r['ch'] == 'S'), default=0)
    yr = NOW.astimezone(ET).year
    behind = []
    try:
        x = get(f'https://clerk.house.gov/evs/{yr}/roll{hmax+1:03d}.xml')
        if '<rollcall-vote' in x: behind.append(f'House roll {hmax+1}')
    except urllib.error.HTTPError:
        pass
    sess = 1 if yr % 2 == 1 else 2
    cong = (yr - 1789) // 2 + 1
    menu = get(f'https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_{cong}_{sess}.xml')
    nums = [int(n) for n in re.findall(r'<vote_number>(\d+)</vote_number>', menu)]
    if nums and max(nums) > smax: behind.append(f'Senate roll {max(nums)} (we have {smax})')
    try:
        def posted(u):
            with urllib.request.urlopen(urllib.request.Request(u, method='HEAD', headers={'User-Agent': 'where-you-stand-stress-test'}), timeout=20) as r:
                return r.headers.get('Last-Modified') or 'no Last-Modified'
        print('  info  official record posted: House roll %d %s; Senate roll %d %s' % (hmax, posted(f'https://clerk.house.gov/evs/{yr}/roll{hmax:03d}.xml'),
              smax, posted(f'https://www.senate.gov/legislative/LIS/roll_call_votes/vote{cong}{sess}/vote_{cong}_{sess}_{smax:05d}.xml')), flush=True)
    except Exception as e:
        print('  info  official record times unreadable: ' + str(e)[:80], flush=True)
    log(not behind, 'LF2', 'Site has the newest official House and Senate votes right now',
        ('missing: ' + ', '.join(behind)) if behind else f'House {hmax}, Senate {smax} are the newest')
    summary['behind_now'] = behind
except Exception as e:
    print('  info  LF2 skipped, official sites unreachable here: ' + str(e)[:80], flush=True)

# ---------- F3..F8: how often each feed changes ----------
summary['feeds'] = [
    cadence('Headlines and social posts (hourly update)', 'LF4', commits(7, grep='^Hourly update'), 1),
    cadence('Campaign money', 'LF6', commits(7, grep='^Campaign money'), 24),
    cadence('State lawmaker headlines (data/state.json)', 'LF7', commits(7, 'data/state.json'), 8),
]
# Feeds that are weekly or slower by design (reported, not failed)
slow = []
for label, path, grep in [('Lobby money', None, '^Weekly lobby'), ('LA City Council attendance', 'data/local/la_city_attendance.json', None),
                          ('Class years', 'data/classyear.json', None), ('Help resources (SDOH)', 'data/sdoh.json', None),
                          ('Governors (record and report cards)', 'data/gov_next.json', None),
                          ('Phone app grades file (changes only when a grade changes)', 'data/app.json', None)]:
    cs = commits(30, path, grep)
    age = hrs(NOW - cs[-1][1]) if cs else None
    slow.append({'feed': label, 'changes_30d': len(cs), 'age_h': age})
    print(f'  info  {label}: {len(cs)} changes in 30 days, last {fmt(age)} ago', flush=True)
summary['slow_feeds'] = slow

# ---------- F8: newest headline is from today or yesterday ----------
try:
    s = json.load(open(os.path.join(ROOT, 'data/state.json')))
    dates = []
    for doc in s.get('docs', {}).values():
        for it in doc.get('items', []):
            m = re.search(r'([A-Z][a-z]{2}) (\d{1,2}), (\d{4})', it.get('s', ''))
            if m:
                try: dates.append(datetime.strptime(' '.join(m.groups()), '%b %d %Y').date())
                except ValueError: pass
    newest = max(dates) if dates else None
    days = (NOW.astimezone(ET).date() - newest).days if newest else None
    log(days is not None and days <= 1, 'LF8', 'Newest state headline is from today or yesterday', f'newest {newest}, {len(dates)} dated headlines')
except Exception as e:
    log(False, 'LF8', 'Newest state headline is from today or yesterday', str(e)[:120])

# ---------- F9..F10: the phone app ----------
if APP_JS and os.path.exists(APP_JS):
    js = open(APP_JS).read()
    live = 'data/app.json' in js and 'data/tally.json' in js
    log(live, 'LF9', 'Phone app reads the same live files as the site (app.json, tally.json)', '' if live else 'app does not read both live files')
    interval = re.search(r'setInterval\([^)]*(refreshData|loadVotes)', js) is not None
    resume = "addEventListener('resume'" in js
    pushes = 'send_vote_alerts' in git('show', 'HEAD:.github/workflows/votes.yml')
    log(interval, 'LF10', 'Phone app picks up new data while it stays open',
        ('refreshes on a timer' if interval else 'refreshes only on launch and when brought back' + (' (resume)' if resume else '')) +
        ('; vote alerts are pushed after each vote check' if pushes else ''))
    summary['app'] = {'reads_live_files': live, 'timer_refresh': interval, 'resume_refresh': resume, 'vote_push_alerts': pushes}

# ---------- F3, F11: scheduled jobs actually ran on time (needs gh) ----------
def runs_ok(cid, wf, label, need, max_gap_h):
    try:
        out = subprocess.run(['gh', 'run', 'list', '-w', wf, '-L', '100', '--json', 'createdAt,conclusion'],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        rs = json.loads(out.stdout or '[]')
        ts = sorted(datetime.fromisoformat(r['createdAt'].replace('Z', '+00:00')) for r in rs)
        ts = [t for t in ts if NOW - t < timedelta(days=1)]
        gaps = [hrs(b - a) for a, b in zip(ts, ts[1:])] + ([hrs(NOW - ts[-1])] if ts else [])
        fails = sum(1 for r in rs if r.get('conclusion') == 'failure')
        if not ts:
            print(f'  info  {cid} skipped: no run list available here', flush=True); return
        mx = max(gaps)
        log(len(ts) >= need and mx <= max_gap_h, cid, f'{label} ran at least {need} times in the last day, no gap over {fmt(max_gap_h)}',
            f'{len(ts)} runs, longest gap {fmt(mx)}, {fails} failed of last {len(rs)}')
        summary.setdefault('runs_24h', {})[wf] = {'n': len(ts), 'max_gap_h': mx, 'failed': fails}
    except Exception as e:
        print(f'  info  {cid} skipped: ' + str(e)[:100], flush=True)

runs_ok('LF3', 'update.yml', 'Hourly update (headlines, social posts, app file)', 20, 2)
runs_ok('LF11', 'votes.yml', 'Vote checks', 48, 1)

p = sum(1 for r in res if r['ok'])
print(f'FRESHNESS RESULT {p} of {len(res)}', flush=True)
if OUT:
    json.dump({'results': res, 'summary': summary}, open(OUT, 'w'), indent=1, default=str)
