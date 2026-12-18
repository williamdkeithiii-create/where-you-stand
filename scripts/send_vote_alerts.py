"""Where You Stand: vote alerts and the home-screen Tally.

1. Writes data/tally.json: the House and Senate vote to show first (bill, question, result, totals, date, link),
   small enough for the phone widget to read. A veto override leads for 3 days after the vote, won or lost;
   otherwise the newest big vote (passage, confirmation); otherwise the newest vote. Same rule as leadRoll in index.html.
   "newest" names the newest roll call in each chamber, so an open page knows when to load new votes.
2. When a newer roll call than last time is found, sends one push alert per member who was recorded on it,
   to the Firebase Cloud Messaging topic "m_<bioguide id>". The phone app subscribes to the topics of the
   members a visitor follows, so no list of users is kept anywhere. If a veto override is among the new votes,
   the alert is about the override, even when other votes came after it.

Alerts are sent only when the FCM_SERVICE_ACCOUNT secret (a Firebase service-account JSON) is set.
Without it the script still writes data/tally.json and sends nothing.
The first run with the secret only records the newest roll calls, so nobody gets an alert for an old vote.

Usage: python3 -I scripts/send_vote_alerts.py .
"""
import json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
CONG = os.path.join(ROOT, 'data', 'congress.json')
STATE = os.path.join(ROOT, 'data', 'alerts_state.json')
TALLY = os.path.join(ROOT, 'data', 'tally.json')
NAMES_SRC = 'https://unitedstates.github.io/congress-legislators/legislators-current.json'
VOTE_WORD = {'Y': 'voted Yes', 'N': 'voted No', 'P': 'voted Present', 'NV': 'did not vote', 'V': 'did not vote'}


KEYQ = re.compile(r'pass|nomination|conference report|concur|override|veto|joint resolution|agreeing to the resolution|on the resolution|treaty|impeach|convict', re.I)
PROC = re.compile(r'recommit|previous question|table|adjourn|quorum|motion to proceed|cloture|waive|point of order|motion to refer|discharge|consideration of the resolution|instruct|journal', re.I)
VETOQ = re.compile(r'overrid|objections of the president', re.I)
VETO_DAYS = 3


def is_key(r):
    return bool(KEYQ.search(r.get('q') or '')) and not PROC.search(r.get('q') or '')


def is_veto(r):
    q = r.get('q') or ''
    return bool(VETOQ.search(q + ' ' + (r.get('res') or ''))) and not re.search('postpone', q, re.I) and not PROC.search(q)


def veto_pinned(r, now):
    if not is_veto(r) or not r.get('date'):
        return False
    return now - datetime.fromisoformat(r['date'] + 'T05:00:00+00:00') < timedelta(days=VETO_DAYS + 1)


def lead(rolls, ch, now):
    L = sorted([r for r in rolls.values() if r.get('ch') == ch], key=lambda r: (r.get('date') or '', int(r.get('roll') or 0)), reverse=True)
    pick = [r for r in L if veto_pinned(r, now)] or [r for r in L if is_key(r)] or L
    return pick[0] if pick else None


def load(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def short(t, n):
    t = ' '.join(str(t or '').split())
    return t if len(t) <= n else t[:n - 1].rstrip() + '…'


def tally_row(ch, d):
    tot = d.get('tot') or {}
    return {'ch': ch, 'roll': d.get('roll'), 'date': d.get('date'), 'time': d.get('time'),
            'bill': d.get('bill'), 'title': short(d.get('title'), 120), 'q': d.get('question') or d.get('q'),
            'res': d.get('result') or d.get('res'), 'veto': is_veto({'q': d.get('question') or d.get('q'), 'res': d.get('result') or d.get('res')}), 'y': tot.get('Y', 0), 'n': tot.get('N', 0),
            'nv': tot.get('NV', tot.get('V', 0)), 'url': d.get('url')}


SESSION_OVERRIDE = None   # tests put a fake (session, project) here


def fcm_session():
    raw = os.environ.get('FCM_SERVICE_ACCOUNT', '').strip()
    if not raw:
        return None
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    info = json.loads(raw)
    cred = service_account.Credentials.from_service_account_info(
        info, scopes=['https://www.googleapis.com/auth/firebase.messaging'])
    return AuthorizedSession(cred), info['project_id']


def names():
    try:
        with urllib.request.urlopen(NAMES_SRC, timeout=60) as r:
            people = json.loads(r.read().decode('utf-8'))
        return {p['id']['bioguide']: (p['name'].get('official_full') or p['name']['first'] + ' ' + p['name']['last'],
                                      'Sen.' if p['terms'][-1]['type'] == 'sen' else 'Rep.') for p in people}
    except Exception as e:
        print('names unavailable:', e)
        return {}


def main():
    docs = load(CONG, {}).get('docs', {})
    latest = {ch: (docs.get('latest_' + ch) or {}).get('data') for ch in ('H', 'S')}
    rolls = load(os.path.join(ROOT, 'data', 'rolls.json'), {}).get('docs', {})
    now = datetime.now(timezone.utc)
    rows = [tally_row(ch, lead(rolls, ch, now) or d) for ch, d in latest.items() if d]
    newest_ids = {ch: '%s-%s-%s' % (ch, str(d.get('date'))[:4], d.get('roll')) for ch, d in latest.items() if d}
    json.dump({'updated': now.strftime('%Y-%m-%dT%H:%MZ'), 'newest': newest_ids, 'rolls': rows},
              open(TALLY, 'w'), separators=(',', ':'))
    print('tally.json:', [(r['ch'], r['roll'], r['bill']) for r in rows])

    sess = SESSION_OVERRIDE or fcm_session()
    if not sess:
        print('No FCM_SERVICE_ACCOUNT secret yet: alerts not sent.')
        return
    session, project = sess
    state = load(STATE, None)
    if state is None:
        state = {ch: (d or {}).get('date', '') + '#' + str((d or {}).get('roll')) for ch, d in latest.items()}
        json.dump(state, open(STATE, 'w'))
        print('First run: recorded the newest roll calls, no alerts sent.')
        return
    url = f'https://fcm.googleapis.com/v1/projects/{project}/messages:send'
    who = None

    def key(d):
        return (d.get('date', ''), int(d.get('roll') or 0))

    def parse(mark):
        dte, _, r = (mark or '#0').partition('#')
        try: return (dte, int(r))
        except ValueError: return (dte, 0)

    for ch, d in latest.items():
        if not d or not d.get('v'):
            continue
        mark = d.get('date', '') + '#' + str(d.get('roll'))
        if state.get(ch) == mark:
            continue
        last = parse(state.get(ch))
        # every roll call since the last alert run (votes now update every 20 minutes, so several can land at once)
        new = sorted([r for r in rolls.values() if r.get('ch') == ch and key(r) > last and r.get('vm')], key=key)
        if not new or key(new[-1]) < key(d):
            new.append({**d, 'vm': d['v'], 'q': d.get('question'), 'res': d.get('result')})
        newest = ([r for r in new if is_veto(r)] or new)[-1]   # a veto override is never buried under a later vote
        who = who or names()
        sent = failed = 0
        for bid, vote in newest['vm'].items():
            nm, title = who.get(bid, (None, None))
            if not nm:
                continue
            more = sum(1 for r in new if r is not newest and bid in r['vm'])
            tail = f' (+{more} more new vote{"s" if more > 1 else ""} in the app)' if more else ''
            word = VOTE_WORD.get(vote, 'was recorded')
            if is_veto(newest):
                word = {'Y': 'voted Yes to override the veto', 'N': 'voted No on overriding the veto'}.get(vote, word + ' on overriding the veto')
            msg = {'message': {
                'topic': 'm_' + bid,
                'notification': {'title': f'{title} {nm} {word}',
                                 'body': short(f"{newest.get('bill') or ''} {newest.get('q') or ''}: {newest.get('res') or ''}.{tail} {newest.get('title') or ''}", 170)},
                'data': {'member': bid, 'roll': str(newest.get('roll')), 'ch': ch, 'url': newest.get('url') or '', 'more': str(more), 'veto': '1' if is_veto(newest) else ''},
                'apns': {'payload': {'aps': {'sound': 'default'}}},
                'android': {'priority': 'normal'}}}
            for attempt in range(3):
                r = session.post(url, json=msg, timeout=30)
                if r.status_code == 200:
                    sent += 1; break
                if r.status_code in (429, 500, 503):
                    time.sleep(2 * (attempt + 1)); continue
                failed += 1; print('FCM', r.status_code, r.text[:200]); break
        state[ch] = mark
        print(f'{ch} roll {newest.get("roll")} (+{len(new) - 1} earlier new): {sent} alerts sent, {failed} failed')
    json.dump(state, open(STATE, 'w'))


if __name__ == '__main__':
    main()
