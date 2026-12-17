"""Independent check: open each official page a city row cites and report whether it names that person (run log only)."""
import json, re, sys, html, urllib.request, subprocess, tempfile
rows = json.load(open(sys.argv[1])); cache = {}
def text(u):
    if u in cache: return cache[u]
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (WhereYouStand roster check)'})
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read(8_000_000); ct = r.headers.get('content-type', '')
        if 'pdf' in ct or b[:4] == b'%PDF':
            with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
                f.write(b); f.flush(); t = subprocess.run(['pdftotext', f.name, '-'], capture_output=True, text=True).stdout
        else:
            t = b.decode('utf-8', 'replace'); t = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', t)
            t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
        cache[u] = re.sub(r'\s+', ' ', t)
    except Exception as e: cache[u] = 'ERROR ' + str(e)[:80]
    return cache[u]
SKIP = {'jr', 'jr.', 'sr', 'sr.', 'ii', 'iii', 'iv'}
for r in rows:
    toks = [t.strip(',.') for t in r['name'].split() if t.strip(',.').lower() not in SKIP and t.strip(',.')]
    last = toks[-1].lower() if toks else ''
    if 'vacan' in r['name'].lower(): print('CHECKROW', json.dumps({**r, 'result': 'vacant'})); continue
    t = text(r['urls'][0] or ''); low = t.lower()
    if t.startswith('ERROR'): res = t
    elif r['name'].lower() in low: res = 'named'
    elif last and last in low: res = 'last name only'
    else: res = 'not named'
    print('CHECKROW', json.dumps({**r, 'result': res}, ensure_ascii=False), flush=True)
