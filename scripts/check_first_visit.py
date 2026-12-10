"""Stress-test check: the issue quiz opens by itself for a first-time visitor, once.

Checks the site page (index.html) for the first-visit opener and that it runs at startup, that it skips
returning visitors, and that ?quiz=1 links open it. With an app folder (the ios-build branch's app/www),
also checks the phone app's one-time first-launch prompt.
Usage: check_first_visit.py REPO_ROOT [APP_WWW_DIR]"""
import os
import re
import sys

root = sys.argv[1]
s = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
fails = []
def need(ok, what):
    print(('PASS ' if ok else 'FAIL ') + what)
    if not ok:
        fails.append(what)

need('function firstVisit(' in s, 'site: first-visit quiz opener exists')
need(re.search(r'tryAlerts\(\);\s*firstVisit\(\);', s) is not None, 'site: opener runs when the page starts')
need("localStorage.setItem('wysOnbSeen'" in s and "getItem('wysOnbSeen')" in s, 'site: opens once, then not again')
need('quiz=1' in s, 'site: ?quiz=1 links open the quiz')
if len(sys.argv) > 2:
    w = sys.argv[2]
    js = open(os.path.join(w, 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(w, 'index.html'), encoding='utf-8').read()
    need('id="quizAsk"' in html and 'quiz=1' in html, 'app: first-launch quiz prompt on the first screen')
    need(re.search(r'start\(\)\s*\{\s*quizAsk\(\);', js) is not None, 'app: prompt runs at launch')
    need("put('wysAppQuizAsked'" in js, 'app: asks once, then not again')
sys.exit(1 if fails else 0)
