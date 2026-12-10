#!/usr/bin/env python3
"""Ohio state campaign money, from the Ohio Secretary of State's campaign finance bulk files.

Step 1 (this version): reach the SOS "File Transfer Page" and list its download links.
If the page answers with a bot / human check (e.g. Cloudflare), the script stops: it does
not try to get around the check.

Standard library only. Run: python3 -I scripts/money/oh.py <repo root>
"""
import html.parser
import sys
import urllib.error
import urllib.request

PAGES = [
    'https://www6.ohiosos.gov/ords/f?p=CFDISCLOSURE%3A73%3A0%3A',   # File Transfer Page (old disclosure system)
    'https://campaignfinance.ohiosos.gov/',                         # new system (Nov 2026)
]
ROBOTS = ['https://www6.ohiosos.gov/robots.txt', 'https://campaignfinance.ohiosos.gov/robots.txt']
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.cur = [], None

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.cur = [dict(attrs).get('href', ''), []]

    def handle_endtag(self, tag):
        if tag == 'a' and self.cur:
            self.links.append((self.cur[0], ' '.join(''.join(self.cur[1]).split())))
            self.cur = None

    def handle_data(self, d):
        if self.cur:
            self.cur[1].append(d)


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as e:  # noqa: BLE001
        return None, {}, repr(e).encode()


def challenged(code, hdr, body):
    h = {k.lower(): v for k, v in hdr.items()}
    t = body[:20000].decode('utf-8', 'replace')
    return (h.get('cf-mitigated') == 'challenge' or 'Just a moment' in t or 'challenge-platform' in t
            or 'security check before proceeding' in t)


def main():
    blocked = False
    for u in ROBOTS:
        code, hdr, body = get(u)
        print(f'robots {u}: HTTP {code}; challenged={challenged(code, hdr, body)}')
        if code == 200 and not challenged(code, hdr, body):
            print(body[:1500].decode('utf-8', 'replace'))
    for u in PAGES:
        code, hdr, body = get(u)
        ch = challenged(code, hdr, body)
        print(f'page {u}: HTTP {code}, {len(body)} bytes, server={hdr.get("Server") or hdr.get("server")}, '
              f'cf-mitigated={hdr.get("cf-mitigated")}, challenged={ch}')
        if ch or code != 200:
            blocked = True
            continue
        p = Links()
        p.feed(body.decode('utf-8', 'replace'))
        print(f'  {len(p.links)} links')
        for href, text in p.links:
            print(f'  link: {text[:80]!r} -> {href[:200]}')
    if blocked:
        sys.exit('stopped: an Ohio SOS page answered with a bot/human check or an error; not routing around it')


if __name__ == '__main__':
    main()
