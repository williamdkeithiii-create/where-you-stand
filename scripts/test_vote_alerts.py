"""Rehearsal for vote alerts with a fake Firebase: python3 -I scripts/test_vote_alerts.py
Copies the data to a temp folder, pretends two new Senate votes arrived since the last alert run, and checks
that each member gets exactly one alert for the newest vote, naming how many earlier new votes there were."""
import copy, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import send_vote_alerts as A

tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, 'data'))
for f in ('congress.json', 'rolls.json'):
    shutil.copy(os.path.join(ROOT, 'data', f), os.path.join(tmp, 'data', f))
C = json.load(open(os.path.join(tmp, 'data', 'congress.json'))); R = json.load(open(os.path.join(tmp, 'data', 'rolls.json')))
H = sorted([r for r in R['docs'].values() if r.get('ch') == 'S' and r.get('vm')], key=lambda r: (r['date'], r['roll']))
prev, cur = H[-3], H[-1]   # the last alert run saw H[-3]; H[-2] and H[-1] are new
json.dump({'S': prev['date'] + '#' + str(prev['roll']), 'H': (C['docs']['latest_H']['data']['date'] + '#' + str(C['docs']['latest_H']['data']['roll']))},
          open(os.path.join(tmp, 'data', 'alerts_state.json'), 'w'))
sent = []
class R_:
    status_code = 200; text = 'ok'
class S_:
    def post(self, url, json=None, timeout=None): sent.append(json); return R_()
A.ROOT = tmp; A.CONG = os.path.join(tmp, 'data', 'congress.json'); A.STATE = os.path.join(tmp, 'data', 'alerts_state.json'); A.TALLY = os.path.join(tmp, 'data', 'tally.json')
A.SESSION_OVERRIDE = (S_(), 'test-project')
A.names = lambda: {b: ('Member ' + b, 'Rep.') for b in cur['vm']}
A.main()
topics = [m['message']['topic'] for m in sent]
ok = [len(sent) == len(cur['vm']), len(set(topics)) == len(topics), all(m['message']['data']['roll'] == str(cur['roll']) for m in sent),
      any('+1 more new vote' in m['message']['notification']['body'] for m in sent),
      json.load(open(A.STATE))['S'] == cur['date'] + '#' + str(cur['roll'])]
sent.clear(); A.main(); ok.append(len(sent) == 0)   # a second run with nothing new sends nothing
names = ['one alert per member', 'no duplicate topics', 'alerts name the newest vote', 'earlier new vote is mentioned',
         'state moves to the newest vote', 'no repeat alerts on the next run']
for n, o in zip(names, ok): print('PASS' if o else 'FAIL', n)
shutil.rmtree(tmp); sys.exit(0 if all(ok) else 1)
