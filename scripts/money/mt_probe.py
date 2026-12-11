#!/usr/bin/env python3
"""Probe the Montana CERS contribution search results page (structure only). Prints no donor names or data rows."""
import re, urllib.request, urllib.parse, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://cers-ext.mt.gov/CampaignTracker/'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def go(u, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA}), timeout=120)
    return r.status, r.geturl(), dict(r.headers), r.read().decode('utf-8', 'replace')
st, fu, hd, h = go(BASE + 'public/search/searchCandidateContributions')
print('search page', st, fu)
# Candidate search (registration list): statewide candidates, 2026
for name, path, form in [
    ('cand', 'public/search/searchResults/searchCandidates', {'lastName': '', 'firstName': '', 'middleInitial': '', 'electionYear': '2026', 'candidateTypeCode': 'SW', 'officeCode': '', 'countyCode': '', 'partyCode': ''}),
    ('contr', 'public/search/searchResults/searchFinancials', {'financialSearchType': 'CONTR', 'contrSearchTypeCode': 'CANDIDATE', 'contrCanLastName': '', 'contrCanFirstName': '', 'contrCommitteeName': '', 'contributorLastName': '', 'contributorFirstName': '', 'contrPartyCode': '', 'contrCandidateTypeCode': 'SW', 'contrOfficeCode': '', 'contrContributorTypeCode': '', 'contrAmountRangeCode': '', 'electionYear': '2026', 'contrSearchFromDate': '', 'contrSearchToDate': ''})]:
    try:
        st, fu, hd, h = go(BASE + path, form)
    except Exception as e:
        print('fail', name, e); continue
    print('==', name, st, fu, hd.get('Content-Type'), len(h))
    for m in re.findall(r'<(?:form|a|button|input)\b[^>]*>', h):
        if re.search(r'download|export|xls|csv|excel|action=|ajax|grid|hidden', m, re.I):
            print('  EL', m[:300])
    for t in re.findall(r'<(?:div|span|h\d|p)[^>]*class="[^"]*(?:alert|error|message|header)[^"]*"[^>]*>([^<]{0,200})', h):
        if t.strip(): print('  MSG', t.strip())
    for blk in re.findall(r'<script(?![^>]*src)[^>]*>(.*?)</script>', h, re.S):
        for line in blk.split('\n'):
            l = line.strip()
            if re.search(r'url|ajax|download|export|colNames|colModel|name\s*:|datatype|postData|\.xls|window\.location', l, re.I) and len(l) < 400:
                print('  JS', l)
