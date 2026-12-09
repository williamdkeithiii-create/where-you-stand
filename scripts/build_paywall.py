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
                    ignore=shutil.ignore_patterns(*EXTRA_PAGES, 'grades'))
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

    # 6. Free Help page: local help by ZIP, help after prison, national hotlines.
    build_help(shell)
    build_grades(shell)

    # 7. Check: nothing graded is left in the public shell.
    bad = [k for k in ('recGrade', 'myGrade', 'const CONG', 'var G=JSON', 'ROLLS=', 'CG_GRADES') if k in shell]
    if bad:
        sys.exit('Public shell still contains: ' + ', '.join(bad))
    print('Built dist/public: %d locked scripts, %d quiz questions, shell %d KB'
          % (n, len(issues), len(shell) // 1024))


def build_help(shell):
    """dist/public/help.html: the site's own help sections, run with a data file that has
    officials' names and office contacts only (no grades, positions, votes or money)."""
    import subprocess
    hd = os.path.join(PUB, 'help')
    os.makedirs(hd)
    files = sorted(f for f in os.listdir(LOCK) if f.endswith('.js'))
    def find(marker):
        hit = [f for f in files if marker in open(os.path.join(LOCK, f), encoding='utf-8').read()]
        if len(hit) != 1:
            sys.exit('Help section not found once: ' + marker)
        return open(os.path.join(LOCK, hit[0]), encoding='utf-8').read()
    reentry = find("S.id='wysReentry'")
    sdoh = find("S.id='wysSdoh'")
    # How members of Congress voted stays for members.
    call = 'if(h&&ab) votesBlock(h,ab);'
    if sdoh.count(call) != 1:
        sys.exit('SDOH votes call not found')
    sdoh = sdoh.replace(call, "if(h&&ab){ var mv=E('p','re-note'); mv.appendChild(document.createTextNode('Members also see how your members of Congress voted on SNAP, Medicaid and housing. ')); mv.appendChild(A(location.origin+'/','Join Where You Stand')); out.appendChild(mv); }")
    sdoh = sdoh.replace('your area’s numbers, how your members of Congress voted, and hotlines.', 'your area’s numbers and hotlines.')
    open(os.path.join(hd, 'reentry.js'), 'w', encoding='utf-8').write(reentry)
    open(os.path.join(hd, 'sdoh.js'), 'w', encoding='utf-8').write(sdoh)
    subprocess.run(['node', os.path.join(ROOT, 'scripts', 'build_help_base.mjs'),
                    os.path.join(ROOT, 'index.html'), os.path.join(hd, 'base.js')], check=True)
    free_page(shell, 'help.html', 'Free help near you', 'Free help, no account needed',
              ['/help/base.js', '/help/reentry.js', '/help/sdoh.js'],
              '<script>(function(){var d=document.getElementById("wysSdoh"); if(d) d.open=true;})();</script>\n')


def build_grades(shell):
    """dist/public/grades.html: officials' letter grades for everyone (Will, Dec 9, 2026).
    Data is grades only (scripts/build_grades.mjs); uses the Help page's names and ZIP lookup."""
    import subprocess
    gd = os.path.join(PUB, 'grades')
    os.makedirs(gd)
    live = os.path.join(ROOT, 'data', 'congress.json')
    subprocess.run(['node', os.path.join(ROOT, 'scripts', 'build_grades.mjs'), os.path.join(ROOT, 'index.html'),
                    os.path.join(gd, 'data.js'), live], check=True)
    for f in ('grades.js', 'grades.css'):
        shutil.copy(os.path.join(ROOT, 'paywall', 'site', 'grades', f), gd)
    free_page(shell, 'grades.html', 'Grades for every official', 'Free grades, no account needed',
              ['/help/base.js', '/grades/data.js', '/grades/grades.js'], '',
              '<link rel="stylesheet" href="/grades/grades.css">\n')


def free_page(shell, name, title, tagline, scripts, tail='', extra_head=''):
    """A free page built from the shell's head and CSS, with no sign-in scripts."""
    head = shell[:shell.index('<body')]
    for tag in ('<script src="/paywall/vendor/firebase-app-compat.js"></script>\n',
                '<script src="/paywall/vendor/firebase-auth-compat.js"></script>\n',
                '<script src="/paywall/config.js"></script>\n'):
        head = head.replace(tag, '')
    # The shell keeps most of its CSS in <body>; free pages need all of it.
    styles = ''.join(re.findall(r'<style[^>]*>.*?</style>', shell[shell.index('<body'):], re.S))
    head = head.replace('</head>', styles + '\n</head>', 1)
    head = head.replace('</head>', '<title>' + title + ' · Where You Stand</title>\n' + extra_head + '</head>', 1)
    body = ('<body>\n<header class="help-top"><a href="/"><img src="/icons/icon-192.png" alt="" width="28" height="28"> Where You Stand</a>'
            '<span>' + tagline + '</span></header>\n'
            '<div class="wrap"></div>\n'
            + ''.join('<script src="%s"></script>\n' % s for s in scripts) + tail +
            '</body>\n</html>\n')
    css = ('<style>.help-top{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;justify-content:space-between;max-width:980px;margin:12px auto 8px;padding:0 4px}'
           '.help-top a{display:flex;align-items:center;gap:8px;font-weight:800;text-decoration:none;color:inherit}.help-top img{border-radius:7px}'
           '.help-top span{font-size:13px;opacity:.75}</style>\n')
    open(os.path.join(PUB, name), 'w', encoding='utf-8').write(head.replace('</head>', css + '</head>', 1) + body)

if __name__ == '__main__':
    main()
