#!/usr/bin/env python3
"""Where You Stand: official portraits for city council and county board members.

Reads data/local/photo_urls.json:
  {"City|ST": {"council": {"Name": {"img": "<official image URL>", "page": "<official page it is shown on>"}},
               "county":  {"Name": {...}}}}
A member with "img": null has no official photo; they are listed as missing, never filled from another source.
Saves ph/l/<key-slug>/<name-slug>.png at 288x352 (same framing and size as the Congress portraits,
using scripts/photo_fit.py), lossless PNG. Writes data/local/photos.json:
  {"rule": ..., "built": ..., "p": {"City|ST": {"Name": {"p": "ph/l/...png", "src": page, "img": img}}},
   "missing": {"City|ST": {"Name": "reason"}}}
Rejects: download errors, non-images, images under 200 px on the short side (low quality),
and images where an image host is not the page's own domain unless --allow-cdn or the entry has cdn_ok (a host checked by hand as the
city's or county's own file host). An entry's 'check' note is kept in the review list (built, but a person looks before it goes live).
Only fetches members without a saved photo, unless --refresh.
Usage: python3 -I scripts/local/build_local_photos.py [ROOT] [--refresh] [--allow-cdn]   (needs Pillow; OpenCV optional for face framing)
"""
import io, json, os, re, sys, time, unicodedata, urllib.request
from urllib.parse import urlparse
from PIL import Image

ROOT = next((a for a in sys.argv[1:] if not a.startswith('--')), '.')
REFRESH, ALLOW_CDN = '--refresh' in sys.argv, '--allow-cdn' in sys.argv
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from photo_fit import fit  # noqa: E402

MIN_SIDE = 200


def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def base(host):
    p = (host or '').lower().split('.')
    return '.'.join(p[-3:]) if len(p) >= 3 and p[-2] in ('co', 'ci', 'gov', 'state', 'us') else '.'.join(p[-2:])


UA = 'Mozilla/5.0 (where-you-stand-bot; official portraits)'  # honest bot name; a site that refuses it stays missing


def clean(u):
    # Encode spaces and non-ASCII in the path and query, keep what is already encoded.
    from urllib.parse import urlsplit, urlunsplit, quote
    a = urlsplit(u)
    return urlunsplit((a.scheme, a.netloc, quote(a.path, safe='/%:@!$&\'()*+,;=-._~'),
                       quote(a.query, safe='=&%:@!$\'()*+,;/?-._~'), a.fragment))


def bigger(u):
    """Larger copies of the SAME file on the same official host, tried before the listed one."""
    out = []
    if re.search(r'[?&]dimension=userprofile', u):
        out.append(re.sub(r'\?.*$', '?w=1200', u))
    if 'thumbnailSize=' in u:
        out.append(re.sub(r'&thumbnailSize=\d+', '', u))
    m = re.search(r'/styles/[^/]+/public/', u)
    if m:
        out.append(re.sub(r'\?.*$', '', u.replace(m.group(0), '/')))
    if re.search(r'-\d+x\d+(-preferred)?\.(jpe?g|png)$', u):
        out.append(re.sub(r'-\d+x\d+(-preferred)?(\.(jpe?g|png))$', r'\2', u))
    return out


def fetch(u, referer=None, tries=3):
    h = {'User-Agent': UA, 'Accept': 'image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8'}
    last = None
    for i in range(tries):
        try:
            d = urllib.request.urlopen(urllib.request.Request(clean(u), headers=h), timeout=40).read()
            im = Image.open(io.BytesIO(d))
            im.load()
            return im
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1 + 2 * i)
    raise last


def best(img, page):
    """Try larger copies of the same file first; fall back to the listed image."""
    for c in bigger(img):
        try:
            im = fetch(c, page, tries=1)
            if min(im.size) >= MIN_SIDE:
                return im, c
        except Exception:  # noqa: BLE001
            pass
    return fetch(img, page), img


src = json.load(open(os.path.join(ROOT, 'data', 'local', 'photo_urls.json')))
outp = os.path.join(ROOT, 'data', 'local', 'photos.json')
old = json.load(open(outp)) if os.path.exists(outp) else {}
P, MISS, REVIEW = old.get('p', {}), {}, {}
made = 0
for key, bodies in sorted(src.items()):
    for body in ('council', 'county'):
        for name, rec in (bodies.get(body) or {}).items():
            img, page = rec.get('img'), rec.get('page')
            if not img:
                MISS.setdefault(key, {})[name] = rec.get('why') or 'No photo on an official page'
                continue
            rel = f"ph/l/{slug(key)}/{slug(name)}.png"
            path = os.path.join(ROOT, rel)
            if os.path.exists(path) and not REFRESH and name in P.get(key, {}):
                continue
            hi, hp = urlparse(img).hostname, urlparse(page or '').hostname
            if rec.get('check'):
                REVIEW.setdefault(key, {})[name] = rec['check']
            if base(hi) != base(hp) and not ALLOW_CDN and not rec.get('cdn_ok'):
                REVIEW.setdefault(key, {})[name] = f'image host {hi} differs from page host {hp}'
                MISS.setdefault(key, {})[name] = 'Photo host needs a check'
                continue
            try:
                im, img = best(img, page)
            except Exception as e:
                MISS.setdefault(key, {})[name] = f'Download failed ({type(e).__name__})'
                continue
            if min(im.size) < MIN_SIDE:
                MISS.setdefault(key, {})[name] = f'Official photo too small ({im.size[0]}x{im.size[1]})'
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fit(im).save(path, 'PNG', optimize=True)
            P.setdefault(key, {})[name] = {'p': rel, 'src': page, 'img': img, 'w': im.size[0], 'h': im.size[1]}
            made += 1
            time.sleep(0.3)
json.dump({'rule': 'Official portraits only, from the city or county page that lists the member. 288x352 PNG, framed like the Congress portraits. No official photo: shown as missing, never filled from another source.',
           'built': time.strftime('%Y-%m-%d'), 'p': P, 'missing': MISS, 'review': REVIEW},
          open(outp, 'w'), ensure_ascii=False, separators=(',', ':'))
print(f'made {made}, have {sum(len(v) for v in P.values())}, missing {sum(len(v) for v in MISS.values())}, host checks {sum(len(v) for v in REVIEW.values())}')
