"""Gate for interview checks in data/admin.json. The scheduled interview check must pass this before it pushes.
Fails (exit 1) on anything that would publish a grade the rules don't allow.

Rules checked (data/admin.json interview_rule is the full text):
  - every interview has id, official, role, outlet, date, an https transcript_url, status published|held
  - a published interview: every statement has kind promise|claim, a rating allowed for its kind, a one-line why,
    at least one https source, a second (independent) rating equal to the first, and agree true
  - "Does not match the record" / "Partly matches" / "Broken" / "Partly kept" need video_checked true
  - "No record found" / "No action found" need a searched list (the places searched)
  - a held interview has a held_reason
  - no loaded words in our own wording (labels.avoid_words), no "lie"/"lied"
  - roster and staff rows have name, title and an https src (staff only) ; no duplicate interview ids
Usage: python3 -I scripts/check_interviews.py [REPO_DIR]
"""
import json, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
A = json.load(open(os.path.join(ROOT, 'data', 'admin.json')))
PROMISE = {'Kept', 'Partly kept', 'Broken', 'Blocked', 'No action found', 'Not testable yet'}
CLAIM = {'Matches the record', 'Partly matches', 'Does not match the record', 'No record found', "Can't be checked yet"}
VIDEO = {'Does not match the record', 'Partly matches', 'Broken', 'Partly kept'}
SEARCHED = {'No record found', 'No action found'}
avoid = A.get('labels', {}).get('avoid_words', []) + ['lie', 'lied', 'lying', 'liar']
LOADED = re.compile(r'\b(' + '|'.join(map(re.escape, avoid)) + r')\b', re.I)
errs = []
https = lambda u: isinstance(u, str) and u.startswith('https://')

ids = set()
for i in A.get('interviews', []):
    tag = i.get('id', '?')
    for k in ('id', 'official', 'role', 'outlet', 'date', 'transcript_url', 'status', 'statements'):
        if not i.get(k) and k != 'statements':
            errs.append(tag + ': missing ' + k)
    if tag in ids:
        errs.append(tag + ': duplicate id')
    ids.add(tag)
    if not https(i.get('transcript_url')):
        errs.append(tag + ': transcript link must be https')
    if i.get('video_url') and not https(i['video_url']):
        errs.append(tag + ': video link must be https')
    if i.get('status') not in ('published', 'held'):
        errs.append(tag + ': status must be published or held')
    if i.get('status') == 'held' and not i.get('held_reason'):
        errs.append(tag + ': held without a reason')
    if i.get('status') == 'published':
        if not i.get('statements'):
            errs.append(tag + ': published with no statements')
        for s in i.get('statements', []):
            t = '%s #%s' % (tag, s.get('n'))
            allowed = PROMISE if s.get('kind') == 'promise' else CLAIM if s.get('kind') == 'claim' else None
            if allowed is None:
                errs.append(t + ': kind must be promise or claim'); continue
            if s.get('rating') not in allowed:
                errs.append(t + ': rating not allowed: %r' % s.get('rating'))
            if s.get('second') != s.get('rating') or s.get('agree') is not True:
                errs.append(t + ': the independent check does not agree; hold the interview')
            if not s.get('quote') or not s.get('why'):
                errs.append(t + ': quote and why are required')
            if not s.get('sources') or not all(https(d.get('u')) for d in s['sources']):
                errs.append(t + ': needs https sources')
            if s.get('rating') in VIDEO and s.get('video_checked') is not True:
                errs.append(t + ': %s needs the outlet video checked' % s['rating'])
            if s.get('rating') in SEARCHED and not s.get('searched'):
                errs.append(t + ': %s needs the list of places searched' % s['rating'])
            if LOADED.search(s.get('why', '')):
                errs.append(t + ': loaded word in why')
for r in A.get('roster', []) + A.get('staff', []):
    if not r.get('name') or not r.get('title'):
        errs.append('roster row missing name/title: %r' % r)
for r in A.get('staff', []):
    if not https(r.get('src')):
        errs.append('staff row needs an official https source: ' + r.get('name', '?'))

pub = sum(i.get('status') == 'published' for i in A.get('interviews', []))
print('interviews', len(A.get('interviews', [])), '| published', pub, '| staff', len(A.get('staff', [])), '| problems', len(errs))
for e in errs[:60]:
    print(' -', e)
sys.exit(1 if errs else 0)
