"""Open each official page for a statewide officer lead and report whether the page names that person (run log only)."""
import json, re, sys, html, urllib.request
rows = json.load(open(sys.argv[1])); out = []
def text(u):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (WhereYouStand roster check)'})
    with urllib.request.urlopen(req, timeout=25) as r:
        b = r.read(3_000_000).decode('utf-8', 'replace')
    b = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', b)
    return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', b)))
for r in rows:
    last = r['name'].split()[-1].lower(); res = []
    for u in r['urls']:
        host = re.sub(r'^https?://([^/]+).*', r'\1', u).lower()
        if not (host.endswith('.gov') or '.state.' in host or host.endswith('.us')): res.append([u, 'not official']); continue
        try:
            t = text(u); low = t.lower(); i = low.find(last)
            res.append([u, 'named' if r['name'].lower() in low else ('last name only' if i >= 0 else 'not named'), t[max(0, i - 120):i + 120] if i >= 0 else t[:200]])
        except Exception as e: res.append([u, 'error ' + str(e)[:80]])
    out.append({**r, 'checks': res}); print('CHECKROW', json.dumps(out[-1], ensure_ascii=False), flush=True)
