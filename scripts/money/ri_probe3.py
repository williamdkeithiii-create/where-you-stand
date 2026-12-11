#!/usr/bin/env python3
"""Probe: submit the public Contributions search (all organizations, PAC type only, one month) and print the
result page structure: links, buttons, column headers, row count. Prints no donor names."""
import re, html, urllib.request, urllib.parse, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
URL = 'https://www.ricampaignfinance.com/RIPublic/Contributions.aspx'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def fetch(url, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    r = op.open(urllib.request.Request(url, data=body, headers={'User-Agent': UA}), timeout=120)
    return r.geturl(), r.headers.get('content-type'), r.read().decode('utf-8', 'replace')
u, ct, t = fetch(URL)
hidden = dict(re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', t))
form = dict(hidden)
form.update({'txtDateFrom': '01/01/2025', 'txtDateTo': '01/31/2025', 'lstContributionType': '4', 'txtAmount': '',
             'txtLastName': '', 'txtFirstName': '', 'txtCity': '', 'txtState': '', 'txtZip': '', 'txtEmployerName': '',
             'lstSort1': 'ReceiptDate', 'rblSort1': 'desc', 'lstSort2': 'None', 'rblSort2': 'asc', 'lstSort3': 'None',
             'rblSort3': 'asc', 'btnSearch': 'Search'})
u, ct, t = fetch(URL, form)
print('RESULT', u, ct, len(t))
for m in re.finditer(r'<(a|input|iframe|frame|form)\b([^>]*)>', t, re.I):
    a = ' '.join(m.group(2).split())
    if 'VIEWSTATE' in a or 'EVENTVALIDATION' in a or 'UcMenu' in a:
        continue
    print(' ', m.group(1).lower(), a[:250])
ths = re.findall(r'<th[^>]*>(.*?)</th>', t, re.S | re.I)
print('TH', [' '.join(re.sub('<[^>]+>', ' ', x).split()) for x in ths][:40])
print('TR count', len(re.findall(r'<tr', t, re.I)))
txt = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', t, flags=re.S | re.I)
txt = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', txt)).split())
i = txt.find('Note:')
print('TEXT HEAD:', txt[:1500])
