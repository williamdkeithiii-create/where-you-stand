"""Shared helpers for the state legislature attendance graders.

Attendance = roll-call votes a member was recorded on, minus the ones they did
not cast (absent, excused absence, or present but not voting), from the
legislature's own official vote records. Every member links to that record.
"""
import datetime, html, json, re, subprocess, time, urllib.request

UA = 'WhereYouStand/1.0 (nonpartisan voter guide; contact current.hue83@gmail.com)'


def get(url, tries=5, timeout=90, data=None):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={'User-Agent': UA})
            return urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'replace')
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(8 * (i + 1))


def try_get(url, **kw):
    """get() that returns None if the page is missing or keeps failing; callers count these."""
    try:
        return get(url, **kw)
    except Exception:
        return None


def text(s):
    s = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', s, flags=re.S | re.I)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def table_rows(s):
    out = []
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', s, re.S | re.I):
        c = [text(x) for x in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S | re.I)]
        if any(c):
            out.append(c)
    return out


def roster(state_fips):
    """Current members for one state from the site's own roster (index.html LEGP)."""
    js = r'''const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');
const k='const LEGP=JSON.parse(';const a=s.indexOf(k)+k.length;const e=s.indexOf("');",a);
console.log(JSON.stringify(JSON.parse(eval(s.slice(a,e+1)))));'''
    raw = subprocess.run(['node', '-e', js, 'index.html'], capture_output=True, text=True, check=True).stdout
    out = []
    for key, v in json.loads(raw).items():
        if key[1:3] != state_fips:
            continue
        for m in (v if isinstance(v, list) else [v]):
            out.append(dict(m, seat=key, chamber='upper' if key[0] == 'U' else 'lower'))
    return out


def member(seat, m, votes, notvoting, excused, absent, url, extra=None):
    missed = notvoting + excused + absent
    d = {'seat': seat, 'n': m['n'], 'p': m.get('p'), 'chamber': m['chamber'], 'votes': votes,
         'missed': missed, 'notvoting': notvoting, 'excused': excused, 'absent': absent,
         'pct': round(100 * (votes - missed) / votes, 1) if votes else None, 'src': url}
    if extra:
        d.update(extra)
    return d


def write(state, source, session, method, members, unmatched, path):
    out = {'state': state, 'source': source, 'session': session,
           'checked': datetime.date.today().isoformat(), 'method': method,
           'members': members, 'unmatched': unmatched}
    with open(path, 'w') as f:
        json.dump(out, f, indent=0, ensure_ascii=False)
    return out


def norm(s):
    import unicodedata
    s = re.sub(r"['\u2019\u2018`]", '', s)
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().upper()
    s = re.sub(r'\b(JR|SR|II|III|IV)\b\.?', ' ', s)
    s = re.sub(r'["(].*?[")]', ' ', s)          # nicknames
    return re.sub(r'[^A-Z ]', ' ', s.replace('-', ' ')).split()


class Matcher:
    """Match a journal-style name ("GREEN, P." / "HABUSH SINYKIN" / "DASSLER-ALFHEI")
    to one roster member of that chamber. Returns None when unsure."""

    def __init__(self, members):
        self.m = members

    def find(self, raw):
        raw = raw.strip()
        init = None
        g = re.match(r'(.+?),\s*([A-Za-z])\.?(?:\s|$)', raw) or re.match(r'([A-Za-z])\.\s+(.+)', raw)
        if g:
            if len(g.group(1)) == 1:
                init, raw = g.group(1).upper(), g.group(2)
            else:
                raw, init = g.group(1), g.group(2).upper()
        v = norm(raw)
        if not v:
            return None
        hits = self._hits(v, init)
        if not hits and len(v) > 1:
            hits = self._hits(v[-1:], init)      # "Myers-Phillips" vs roster "Phillips"
        return hits[0] if len(hits) == 1 else None

    def _hits(self, v, init):
        out = []
        L = len(v)
        for m in self.m:
            w = norm(m['n'])
            if len(w) < L:
                continue
            tail = w[-L:]
            if tail[:-1] == v[:-1] and tail[-1].startswith(v[-1]) and (len(v[-1]) >= 3 or tail[-1] == v[-1]):
                if init is None or w[0].startswith(init):
                    out.append(m)
        return out
