# One-time probe: can GitHub's runners read Seattle's official Legistar pages and web API?
import urllib.request, time, os
os.makedirs('data/local/votes/_probe', exist_ok=True)
UA = {'User-Agent': 'where-you-stand civic data (github actions)'}
URLS = [('legistar_main', 'https://seattle.legistar.com/MainBody.aspx'),
        ('legistar_people', 'https://seattle.legistar.com/People.aspx'),
        ('webapi_bodies', 'https://webapi.legistar.com/v1/seattle/bodies'),
        ('robots', 'https://seattle.legistar.com/robots.txt')]
for name, u in URLS:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
        b = r.read()
        print(name, u, r.status, len(b), r.headers.get('Content-Type'), r.headers.get('Server'))
        print('  head:', b[:200])
        open(f'data/local/votes/_probe/seattle_{name}.txt', 'wb').write(b[:400000])
    except Exception as e:
        print(name, u, 'ERR', repr(e)[:300])
        if hasattr(e, 'read'):
            body = e.read()[:800]
            print('  body:', body)
            if hasattr(e, 'headers'): print('  server:', e.headers.get('Server'))
    time.sleep(4)
