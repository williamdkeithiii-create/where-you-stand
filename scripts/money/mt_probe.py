#!/usr/bin/env python3
"""Probe Montana CERS: candidate list JSON and download-file JS (code + candidate-level fields only, no donor data)."""
import re, json, urllib.request, urllib.parse, http.cookiejar
UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://cers-ext.mt.gov/CampaignTracker/'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def go(u, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    r = op.open(urllib.request.Request(u, data=body, headers={'User-Agent': UA, 'X-Requested-With': 'XMLHttpRequest'}), timeout=120)
    return r.read().decode('utf-8', 'replace')
go(BASE + 'public/search/searchCandidateContributions')
h = go(BASE + 'public/searchResults/searchCandidates', {'lastName': '', 'firstName': '', 'middleInitial': '', 'electionYear': '2026', 'candidateTypeCode': 'SW', 'officeCode': '', 'countyCode': '', 'partyCode': ''})
for blk in re.findall(r'<script(?![^>]*src)[^>]*>(.*?)</script>', h, re.S):
    if re.search(r'prepareDownloadFile|listCandidateResults|fnServerParams|viewCandidate|financialCandidateForm', blk):
        print('BLOCK', len(blk)); print(blk[:20000]); print('/BLOCK')
t = go(BASE + 'public/searchResults/listCandidateResults?' + urllib.parse.urlencode({'sEcho': 1, 'iColumns': 8, 'iDisplayStart': 0, 'iDisplayLength': 10}))
print('LIST len', len(t)); print(t[:4000])
