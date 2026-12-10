# Where You Stand

A free, nonpartisan guide to what your representatives say and do: every member of Congress, governors and state legislators, with official voting records, attendance, campaign money and recent news. Includes "Help after prison": voting-rights rules for all 50 states and DC and who to contact.

**Live site:** https://whereyoustand.app/

## How it stays current
- `.github/workflows/update.yml` runs every hour: new House and Senate roll-call votes and attendance from the official Clerk of the House and senate.gov records (`scripts/update_votes.py`), recent headlines for every official from Google News (`scripts/news_refresh.py`), members' newest posts from Bluesky and YouTube, plus X when the `APIFY_TOKEN` secret is set (`scripts/update_social.py`), and news about each state's government (`scripts/update_state_news.py`).
- `.github/workflows/money.yml` runs daily: campaign totals from the FEC (`scripts/update_money.py`) and the funding part of each record grade (`scripts/build_funding.py`; needs the `FEC_API_KEY` secret).
- `.github/workflows/lobby.yml` runs weekly: "Who funds them" totals from FEC, the federal lobbying database (LDA) and FARA.
- A vote is added only when every recorded vote matches a member and the counts equal the official totals.

## Data sources
Clerk of the U.S. House, U.S. Senate, Federal Election Commission, U.S. Census Bureau (ZIP-to-district files), U.S. Justice Department (state voting-rights guide), state election offices and legislatures, Google News.

No accounts, ads or sign-in. Visits are counted with Cloudflare Web Analytics (no cookies). Personal choices (your ZIP and views) stay in your own browser.
