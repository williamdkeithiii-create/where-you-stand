#!/usr/bin/env python3
"""Where You Stand: sharp official portraits for every member of Congress.

Saves ph/<bioguide>.webp at 288x352 (3x the largest size the page shows, 96 px).
Sources, in order: the public unitedstates/images set (official 450x550 portraits, on GitHub),
then the member's official photo on bioguide.congress.gov. A member with neither keeps the
small photo the page already has (the page layers the sharp one on top).
Only fetches members who don't have one yet, unless --refresh.
Usage: python3 -I scripts/build_photos.py [ROOT] [--refresh]   (needs Pillow)
"""
import io, json, os, re, sys, urllib.request
from PIL import Image

ROOT = next((a for a in sys.argv[1:] if not a.startswith('--')), '.')
REFRESH = '--refresh' in sys.argv
OUT = os.path.join(ROOT, 'ph')
W, H = 288, 352
os.makedirs(OUT, exist_ok=True)

html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
CONG = json.loads(re.search(r"const CONG = JSON\.parse\('(.*?)'\);", html, re.S).group(1).replace("\\'", "'").replace('\\\\', '\\'))
ids = {r['b'] for r in CONG}
try: ids |= set(json.load(open(os.path.join(ROOT, 'data', 'congress.json')))['docs']['party']['data'])
except Exception: pass
ids = sorted(b for b in ids if re.fullmatch(r'[A-Z]\d{6}', b))

SOURCES = ['https://raw.githubusercontent.com/unitedstates/images/gh-pages/congress/450x550/{}.jpg',
           'https://bioguide.congress.gov/bioguide/photo/{0}/{1}.jpg',
           'https://www.congress.gov/img/member/{1}_200.jpg']


def fetch(b):
    for s in SOURCES:
        u = s.format(b[0], b) if '{1}' in s else s.format(b)
        try:
            d = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'where-you-stand-bot'}), timeout=30).read()
            im = Image.open(io.BytesIO(d)).convert('RGB')
            if im.width >= 150: return im, u
        except Exception:
            continue
    return None, None


def fit(im):   # crop to 288:352 keeping the top (faces), then resize
    r = W / H
    if im.width / im.height > r:
        nw = int(im.height * r); x = (im.width - nw) // 2; im = im.crop((x, 0, x + nw, im.height))
    else:
        nh = int(im.width / r); im = im.crop((0, 0, im.width, nh))
    return im.resize((W, H), Image.LANCZOS)


made, missing = 0, []
for b in ids:
    p = os.path.join(OUT, b + '.webp')
    if os.path.exists(p) and not REFRESH: continue
    im, src = fetch(b)
    if not im: missing.append(b); continue
    fit(im).save(p, 'WEBP', quality=82, method=6)
    made += 1
have = sorted(f[:-5] for f in os.listdir(OUT) if f.endswith('.webp'))
print(json.dumps({'members': len(ids), 'made': made, 'have': len(have), 'missing': missing}))
