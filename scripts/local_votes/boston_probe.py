# One-time probe: fetch two pages of the official roll call list and save the raw HTML for parser design.
import urllib.request, time, os
os.makedirs('data/local/votes/_probe', exist_ok=True)
UA = {'User-Agent': 'where-you-stand civic data (github actions)'}
for i, u in enumerate(['https://www.boston.gov/departments/city-council/city-council-roll-call-votes',
                       'https://www.boston.gov/departments/city-council/city-council-roll-call-votes?page=1']):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
        b = r.read()
        print(u, r.status, len(b), r.headers.get('Content-Type'))
        open(f'data/local/votes/_probe/boston_p{i}.html', 'wb').write(b)
    except Exception as e:
        print(u, 'ERR', repr(e)[:300])
        if hasattr(e, 'read'):
            print(e.read()[:500])
    time.sleep(4)
for u in ['https://www.boston.gov/robots.txt']:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
        open('data/local/votes/_probe/boston_robots.txt', 'wb').write(r.read())
        print(u, r.status)
    except Exception as e:
        print(u, 'ERR', repr(e)[:300])
