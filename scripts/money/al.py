#!/usr/bin/env python3
"""Alabama state campaign money (probe stage 2): read the page scripts of the FCPA Reporting System's public
"Download Data" page and Principal Campaign Committee search, to find how the pages list their files and data.
Prints only script code (no data). Exits non-zero.
"""
import re
import sys
import urllib.request

UA = 'where-you-stand-data/1.0 (public voter guide; GitHub Actions)'
BASE = 'https://fcpa.alabamavotes.gov/'


def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=120)
    return r.read().decode('utf-8', 'replace')


for name in ('com.acf.common.page.pub.ResourcesDownloadData.html.ResourcesDownloadDataHtmlScript',
             'com.acf.common.page.pub.PrincipalCampaignCommitteeSearch.html.PrincipalCampaignCommitteeSearchHtmlScript'):
    js = get(BASE + 'page.resource.request.do?name=' + name)
    print('=====', name, len(js))
    print(js[:9000])
sys.exit(3)
