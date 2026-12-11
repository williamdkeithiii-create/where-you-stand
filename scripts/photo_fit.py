"""Shared portrait framing for Where You Stand photos.

fit(im) returns a 288x352 image. If one clear face is found (OpenCV, when installed), the crop is
framed around it so every portrait looks alike in the round frame: the face about 45% of the width,
its middle about 37% down. Otherwise it crops from the top centre. Never enlarges past 2x.
"""
from PIL import Image, ImageOps

W, H = 288, 352
try:
    import os, cv2, numpy as np
    _CASC = cv2.CascadeClassifier(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'haarcascade_frontalface_default.xml'))   # OpenCV's standard face file
    if _CASC.empty(): cv2 = None
except Exception:
    cv2 = None


def _face(im):
    if cv2 is None: return None
    g = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    s = 600 / max(g.shape)
    if s < 1: g = cv2.resize(g, None, fx=s, fy=s)
    else: s = 1
    m = int(min(g.shape) * 0.08)
    f = _CASC.detectMultiScale(g, 1.1, 6, minSize=(m, m))
    if len(f) == 0: return None
    f = sorted(f, key=lambda r: -r[2] * r[3])
    if len(f) > 1 and f[1][2] * f[1][3] > 0.6 * f[0][2] * f[0][3]: return None   # two similar faces: unsure
    x, y, w, h = [v / s for v in f[0]]
    return x, y, w, h


def fit(im):
    im = ImageOps.exif_transpose(im).convert('RGB')
    r = W / H
    f = _face(im)
    if f:
        x, y, w, h = f
        cw = min(w / 0.45, im.width, im.height * r)
        cw = max(cw, W / 2)                      # never enlarge past 2x
        cw = min(cw, im.width, im.height * r)
        ch = cw / r
        cx, cy = x + w / 2, y + h / 2
        left = min(max(cx - cw / 2, 0), im.width - cw)
        top = min(max(cy - ch * 0.37, 0), im.height - ch)
        im = im.crop((int(left), int(top), int(left + cw), int(top + ch)))
    elif im.width / im.height > r:
        nw = int(im.height * r); x0 = (im.width - nw) // 2; im = im.crop((x0, 0, x0 + nw, im.height))
    else:
        im = im.crop((0, 0, im.width, int(im.width / r)))
    return im.resize((W, H), Image.LANCZOS)
