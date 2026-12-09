"""Rehearse vote alerts against the real Firebase project without sending anything.

Signs in with the FCM_SERVICE_ACCOUNT secret, builds an alert in the same shape send_vote_alerts.py sends,
and posts it with validate_only=true, so Firebase checks the key, the project and the message but delivers
nothing. Prints only whether each step passed (never the key).
Usage: python3 -I scripts/check_fcm.py .
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import send_vote_alerts as A

raw = os.environ.get('FCM_SERVICE_ACCOUNT', '').strip()
if not raw:
    raise SystemExit('FCM_SERVICE_ACCOUNT secret: not found')
print('FCM_SERVICE_ACCOUNT secret: found')
try:
    info = json.loads(raw)
except Exception:
    raise SystemExit('secret is not valid JSON (it should be the whole downloaded key file)')
missing = [k for k in ('type', 'project_id', 'private_key', 'client_email') if not info.get(k)]
if missing or info.get('type') != 'service_account':
    raise SystemExit('secret is missing %s or is not a service account key' % (missing or 'type'))
print('key file shape: ok, project', info['project_id'])

session, project = A.fcm_session()
docs = A.load(os.path.join(sys.argv[1] if len(sys.argv) > 1 else '.', 'data', 'congress.json'), {}).get('docs', {})
d = (docs.get('latest_H') or {}).get('data') or {}
msg = {'validate_only': True, 'message': {
    'topic': 'wys_rehearsal',
    'notification': {'title': 'Rehearsal: Rep. Example voted Yes',
                     'body': A.short(f"{d.get('bill') or ''} {d.get('question') or ''}: {d.get('result') or ''}.", 170)},
    'data': {'member': 'X000000', 'roll': str(d.get('roll')), 'ch': 'H', 'url': d.get('url') or '', 'more': '0'},
    'apns': {'payload': {'aps': {'sound': 'default'}}},
    'android': {'priority': 'normal'}}}
r = session.post(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send', json=msg, timeout=30)
print('sign-in to Google: ok')
print('Firebase validate-only send:', r.status_code)
if r.status_code != 200:
    print(r.text[:400]); raise SystemExit(1)
print('Firebase accepted the alert format; nothing was delivered (validate_only).')
