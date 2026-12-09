#!/usr/bin/env python3
"""Build the paywall version of Where You Stand into dist/.

dist/public/         what anyone can download: page shell (no data, no scripts of the site),
                     the free quiz questions, About, privacy, terms, icons, photos.
dist/public/locked/  the site's own scripts, one file each, in page order. The worker only
                     serves these (and data/, news/, newsleg/, hr/, judges.json, lobby.json)
                     to members when the PAYWALL switch is "on".

The live site on GitHub Pages is not touched: this only writes dist/.
Run from the repo root:  python3 scripts/build_paywall.py
"""
import json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, 'dist')
PUB = os.path.join(DIST, 'public')
LOCK = os.path.join(PUB, 'locked')

# Copied to dist/public as is. Paths under LOCKED_DIRS are gated by the worker.
PUBLIC_FILES = ['about.html', 'manifest.webmanifest', 'favicon.ico', 'CNAME',
                'cong.jpg', 'cong.webp', 'house.jpg', 'house.webp', 'wiki.jpg', 'wiki.webp']
PUBLIC_DIRS = ['icons']
LOCKED_FILES = ['judges.json', 'lobby.json']
LOCKED_DIRS = ['data', 'news', 'newsleg', 'hr']
EXTRA_PAGES = ['about.html', 'privacy.html', 'terms.html']  # from paywall/site/ when present

SCRIPT_RE = re.compile(r'<script(\s[^>]*)?>(.*?)</script>', re.S | re.I)


def main():
    src = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    os.makedirs(LOCK)

    # 1. Pull every inline script out of the page, in order.
    manifest, n = [], 0

    def take(m):
        nonlocal n
        attrs, code = m.group(1) or '', m.group(2)
        if re.search(r'\ssrc\s*=', attrs):
            return m.group(0)  # external script tags stay as they are
        n += 1
        name = 's%02d.js' % n
        with open(os.path.join(LOCK, name), 'w', encoding='utf-8') as f:
            f.write(code)
        item = {'src': '/locked/' + name}
        idm = re.search(r'\sid\s*=\s*"([^"]+)"', attrs)
        if idm:
            item['id'] = idm.group(1)
        manifest.append(item)
        return ''

    shell = SCRIPT_RE.sub(take, src)
    if n == 0:
        sys.exit('No scripts found in index.html')
    json.dump(manifest, open(os.path.join(LOCK, 'manifest.json'), 'w'))

    # 2. Free quiz questions (from the page's own ISSUES list, so they stay in sync).
    m = re.search(r'const ISSUES\s*=\s*\[(.*?)\];', src, re.S)
    if not m:
        sys.exit('ISSUES list not found in index.html')
    issues = []
    for row in re.finditer(r"\{k:'([^']+)',\s*n:'([^']+)',\s*s:'((?:[^'\\]|\\.)*)'\}", m.group(1)):
        issues.append({'k': row.group(1), 'n': row.group(2), 's': row.group(3).replace("\\'", "'")})
    if len(issues) < 5:
        sys.exit('Quiz parse looks wrong: %d issues' % len(issues))
    json.dump(issues, open(os.path.join(PUB, 'quiz.json'), 'w'), ensure_ascii=False)

    # 3. Page shell: add sign-in and the paywall, nothing else.
    head = ('<link rel="stylesheet" href="/paywall/paywall.css">\n'
            '<script src="/paywall/vendor/firebase-app-compat.js"></script>\n'
            '<script src="/paywall/vendor/firebase-auth-compat.js"></script>\n'
            '<script src="/paywall/config.js"></script>\n')
    shell = shell.replace('</head>', head + '</head>', 1)
    # Copy that no longer holds once everything past the quiz is for members.
    shell = shell.replace('Free and nonpartisan.', 'Nonpartisan, from official records.')
    shell = shell.replace('</body>', '<script src="/paywall/paywall.js"></script>\n</body>', 1)
    open(os.path.join(PUB, 'index.html'), 'w', encoding='utf-8').write(shell)

    # 4. Copy the rest.
    for f in PUBLIC_FILES + LOCKED_FILES:
        p = os.path.join(ROOT, f)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(PUB, f))
    for d in PUBLIC_DIRS + LOCKED_DIRS:
        p = os.path.join(ROOT, d)
        if os.path.isdir(p):
            shutil.copytree(p, os.path.join(PUB, d))
    site = os.path.join(ROOT, 'paywall', 'site')
    shutil.copytree(site, os.path.join(PUB, 'paywall'),
                    ignore=shutil.ignore_patterns(*EXTRA_PAGES))
    for f in EXTRA_PAGES:
        p = os.path.join(site, f)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(PUB, f))

    # 5. Offline support: never keep members-only files in the phone's cache.
    sw = open(os.path.join(ROOT, 'sw.js'), encoding='utf-8').read()
    sw = sw.replace("const CACHE = 'wys-v2';", "const CACHE = 'wys-v3-paywall';")
    sw = re.sub(r"const CORE = \[.*?\];", "const CORE = ['./', './index.html', './manifest.webmanifest', './icons/icon-192.png'];", sw, flags=re.S)
    sw = sw.replace("if (u.origin !== location.origin) return;",
                    "if (u.origin !== location.origin) return;\n"
                    "  if (/^\\/(locked|data|news|newsleg|hr|api)\\/|^\\/(judges|lobby)\\.json$/.test(u.pathname)) return;")
    open(os.path.join(PUB, 'sw.js'), 'w', encoding='utf-8').write(sw)

    # 6. Check: nothing graded is left in the public shell.
    bad = [k for k in ('recGrade', 'myGrade', 'const CONG', 'var G=JSON', 'ROLLS=', 'CG_GRADES') if k in shell]
    if bad:
        sys.exit('Public shell still contains: ' + ', '.join(bad))
    print('Built dist/public: %d locked scripts, %d quiz questions, shell %d KB'
          % (n, len(issues), len(shell) // 1024))


if __name__ == '__main__':
    main()
