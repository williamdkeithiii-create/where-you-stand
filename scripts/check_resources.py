"""Where You Stand: check every help resource the site lists (Needs and Help after prison).

  python3 -I scripts/check_resources.py [ROOT]

- Every https link in the help sections of index.html must load (status below 400 after redirects).
- Locator links that take a ZIP are tried with sample ZIPs from several states.
- Every hotline number must appear on its provider's own page.
Writes data/resources_check.json with the date, counts and anything that failed. Exits 0 either way;
the freshness watchdog and the monthly workflow report failures.
"""
import json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
H = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
a = H.index('/* Help after prison'); b = H.index("[['wysSdoh',", a)
SEG = H[a:b]
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15',
      'Accept': 'text/html,application/xhtml+xml,*/*', 'Accept-Language': 'en-US,en;q=0.9'}

links = sorted({u.rstrip('.,') for u in re.findall(r"https://[^'\"\s)<>\\]+", SEG)})
ZIPS = ['90012', '10001', '60601', '77002', '33130', '98101']
zip_links = [u for u in links if u.endswith(('=', '/search_results/'))]
links = [u for u in links if u not in zip_links] + [u + z for u in zip_links for z in ZIPS[:3]]

# hotline number -> provider pages that should show it (any one is enough)
PHONES = {
    '988': ['https://988lifeline.org/'],
    '211': ['https://211.org/'],
    '1-866-348-6479': ['https://www.fna.usda.gov/national-hunger-hotline', 'https://www.usa.gov/emergency-food-assistance'],
    '1-877-842-6273': ['https://www.usa.gov/emergency-food-assistance', 'https://www.fna.usda.gov/national-hunger-hotline'],
    '1-800-662-4357': ['https://www.samhsa.gov/find-help/helplines/national-helpline'],
    '1-800-799-7233': ['https://www.thehotline.org/'],
    '1-866-674-6327': ['https://acf.gov/ocs/data/map/liheap-map-state-and-territory-contact-listing', 'https://acf.gov/ocs/programs/liheap'],
    '1-800-318-2596': ['https://www.healthcare.gov/contact-us/'],
    '1-800-633-4227': ['https://www.medicare.gov/talk-to-someone'],
    '1-800-569-4287': ['https://www.hud.gov/stat/sfh/housing-counseling', 'https://www.hud.gov/counseling', 'https://www.hud.gov/topics/rental_assistance'],
    '1-800-677-1116': ['https://eldercare.acl.gov/'],
    '1-800-985-5990': ['https://www.samhsa.gov/find-help/helplines/disaster-distress-helpline'],
    '1-800-222-1222': ['https://www.poison.org/', 'https://poisonhelp.hrsa.gov/'],
}
listed = set(re.findall(r"'(1-8\d\d-\d{3}-\d{4}|988|211)'", SEG)) | set(re.findall(r"\b1-8\d\d-\d{3}-\d{4}\b", SEG))


def get(u, tries=2):
    err = None
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25)
            return r.status, r.read(600000).decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 503) and i + 1 < tries: time.sleep(4); err = e; continue
            return e.code, ''
        except Exception as e:
            err = e; time.sleep(3)
    return str(type(err).__name__), ''


def check_link(u):
    st, _ = get(u)
    return u, st


def check_phone(num):
    digits = re.sub(r'\D', '', num)[-10:] if len(num) > 3 else num
    tried = []
    for u in PHONES.get(num, []):
        st, body = get(u)
        tried.append('%s (%s)' % (u, st))
        flat = re.sub(r'\D', '', body)
        if (len(num) == 3 and re.search(r'\b' + num + r'\b', body)) or (len(num) > 3 and digits in flat):
            return num, True, u
    return num, False, '; '.join(tried) or 'no provider page on file'


with ThreadPoolExecutor(6) as ex:
    lres = list(ex.map(check_link, links))
    pres = list(ex.map(check_phone, sorted(listed)))

# 401/403/429 mean the site turned away an automated visitor, not that the page is gone: list them for a person
# to open in a browser, but only a missing page (404/410), a server error or no answer counts as a failure.
ROBOT = (401, 403, 429)
blocked = [{'u': u, 'status': st} for u, st in lres if st in ROBOT]
bad_links = [{'u': u, 'status': st} for u, st in lres if not (isinstance(st, int) and st < 400) and st not in ROBOT]
bad_phones = [{'n': n, 'tried': w} for n, ok, w in pres if not ok]
out = {'checked': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
       'links': len(lres), 'links_ok': len(lres) - len(bad_links) - len(blocked), 'links_blocked_robots': len(blocked), 'phones': len(pres), 'phones_ok': len(pres) - len(bad_phones),
       'bad_links': bad_links, 'bad_phones': bad_phones, 'blocked_robots': blocked,
       'rule': 'Monthly: every help link must load and every hotline number must appear on its provider’s own page.'}
os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, 'data', 'resources_check.json'), 'w'), indent=1, ensure_ascii=False)
print(json.dumps({k: out[k] for k in ('links', 'links_ok', 'links_blocked_robots', 'phones', 'phones_ok')}))
for x in blocked: print('BLOCKS ROBOTS (open by hand)', x['status'], x['u'])
for x in bad_links: print('LINK', x['status'], x['u'])
for x in bad_phones: print('PHONE', x['n'], x['tried'])
