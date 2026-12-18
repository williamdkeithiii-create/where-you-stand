"""Where You Stand: check that every kind of data is as fresh as the site promises.

  python3 -I scripts/freshness_check.py [ROOT] [--act]

Prints one line per kind of data with its age and limit, and exits 0. With --act (in GitHub Actions):
  - if headlines are more than 75 minutes old and no headline update is running or queued, it starts one;
  - if anything is past its limit, it opens a GitHub issue titled "Data is behind" (once), which emails the repo owner;
  - when everything is fresh again, it closes that issue.
Standard library plus the gh command line tool (preinstalled on GitHub runners).
"""
import glob, json, os, subprocess, sys
from datetime import datetime, timezone

ROOT = next((a for a in sys.argv[1:] if not a.startswith('--')), '.')
ACT = '--act' in sys.argv
NOW = datetime.now(timezone.utc)


def ts(s):
    if not s: return None
    s = str(s).strip().replace('Z', '+00:00')
    if len(s) == 10: s += 'T00:00:00+00:00'
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def j(p):
    try: return json.load(open(os.path.join(ROOT, p)))
    except Exception: return {}


def newest_news(col):
    best = None
    for f in glob.glob(os.path.join(ROOT, col, '*.json')):
        d = j(os.path.relpath(f, ROOT)); d = d.get('data', d)
        t = ts(d.get('updated'))
        if t and (best is None or t > best): best = t
    return best


# kind, time of last update, limit in hours (what the site promises plus slack for a skipped GitHub run)
CHECKS = [
    ('Votes and attendance', ts(j('data/congress.json').get('exported')), 2),
    ('Administration ticker', ts(j('data/admin_ticker.json').get('updated')), 2),
    ('Congress and governor headlines', newest_news('news'), 2),
    ('Officials headlines feed', ts(j('data/official.json').get('exported')), 2),
    ('State news', ts(j('data/state.json').get('exported')), 2),
    ('Members\' posts', ts(j('data/social.json').get('exported')), 3),
    ('State lawmaker headlines (every 8 hours per state)', newest_news('newsleg'), 10),
    ('Trending stories (hourly refresh)', ts(j('data/trending.json').get('updated')), 3),
    ('Class year labels (weekly)', ts(j('data/classyear.json').get('checked')), 24 * 9),
    ('Community numbers by ZIP (monthly)', ts(j('data/sdoh.json').get('checked')), 24 * 40),
    ('Help resources (monthly check)', ts(j('data/resources_check.json').get('checked')), 24 * 40),
]
# Campaign money is watched once its daily FEC refresh has run at least once (it needs the FEC_API_KEY secret).
_mt = ts(((j('data/money.json').get('docs') or {}).get('latest') or {}).get('updated'))
if _mt: CHECKS.append(('Campaign money from the FEC (daily)', _mt, 24 * 3))
la = j('lobby.json').get('asof') or {}
lt = [ts(v) for v in (la.values() if isinstance(la, dict) else [la]) if ts(v)]
if lt: CHECKS.append(('Lobbying (weekly)', max(lt), 24 * 9))

late = []
for name, t, lim in CHECKS:
    age = (NOW - t).total_seconds() / 3600 if t else None
    bad = age is None or age > lim
    if bad: late.append((name, age, lim))
    print('%-52s %s  limit %sh  %s' % (name, ('%.1fh old' % age) if age is not None else 'no date', lim, 'LATE' if bad else 'ok'))


def gh(*a):
    r = subprocess.run(['gh', *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ''


if ACT:
    head_age = next(((NOW - t).total_seconds() / 60 for n, t, _ in CHECKS if n.startswith('Congress and') and t), 999)
    if head_age > 75:
        busy = gh('run', 'list', '--workflow', 'update.yml', '--limit', '5', '--json', 'status', '-q',
                  '[.[] | select(.status=="queued" or .status=="in_progress" or .status=="waiting" or .status=="pending")] | length')
        if (busy or '0') == '0':
            gh('workflow', 'run', 'update.yml', '--ref', 'main'); print('started a headline update (headlines were %d minutes old)' % head_age)
    tick_age = next(((NOW - t).total_seconds() / 60 for n, t, _ in CHECKS if n == 'Administration ticker' and t), 999)
    if tick_age > 70:
        gh('workflow', 'run', 'ticker.yml', '--ref', 'main'); print('started a ticker check (ticker was %d minutes old)' % tick_age)
    title = 'Data is behind'
    num = gh('issue', 'list', '--state', 'open', '--search', 'in:title "%s"' % title, '--json', 'number', '-q', '.[0].number')
    if late and not num:
        body = 'The freshness watchdog found data past what the site promises:\n\n' + '\n'.join(
            '- %s: %s (limit %s hours)' % (n, ('%.1f hours old' % a) if a is not None else 'no date', l) for n, a, l in late) + \
            '\n\nIt closes this issue by itself once everything is fresh again.'
        gh('issue', 'create', '--title', title, '--body', body); print('opened issue')
    elif not late and num:
        gh('issue', 'close', num, '--comment', 'Everything is fresh again.'); print('closed issue', num)
