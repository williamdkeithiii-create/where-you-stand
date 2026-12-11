# Data log

A dated record of test data changes. No personal names appear here.

## Dec 11, 2026: Florida campaign money test branch

**What the branch `money-fl` holds.** A Florida fetcher (`scripts/money/fl.py`), its workflow, and `data/state_money/FL.json`, built on Dec 10, 2026 from the Florida Division of Elections public contributions export (https://dos.elections.myflorida.com/campaign-finance/contributions/). The latest data commit is `c5ec57f`.

**Why it is being replaced.** An earlier data commit in that branch's history (`db2e3c2`) listed some contributor names that belong to private people, such as personal trusts and one-person practices named after people. The current file no longer has them, but the branch history on GitHub still does, and history can't be cleaned without removing the branch.

**What replaces it.** A single clean commit (`5ca92d3`) with the same fetcher and the current Florida file, built only from the Florida Division of Elections export. It shows totals and top organization or committee donors only, never individual donor names. It is pushed as `money-fl-official`, and the merged Florida page file is on `state-money`.

**Approval.** Will approved deleting `money-fl` on Dec 10, 2026 at 10:28 PM Pacific. The delete has to be done on GitHub's branches page by the repo owner, because this workspace can't delete branches.

**Status.** Test branches only. Nothing in this change is live on whereyoustand.app.
