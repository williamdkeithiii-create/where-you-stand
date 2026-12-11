# Where the city, county and state data lives (for the stress test)

Every data set below is read by the page (`index.html`) and, where noted, copied into
`data/app.json`, the file the phone app reads. The stress test can load each file, apply the
checks listed, and compare it with what the page shows.

District keys used throughout: `U` (upper chamber) or `L` (lower chamber), then the two-digit
state FIPS code, then the three-digit district, for example `U06024` (California Senate 24) or
`L12001` (Florida House 1). City keys are `"<City>|<ST>"`, for example `"San Diego|CA"`.

## Mayors (Said vs. Done report cards)

- **File:** `data/local/mayors.json`, built by `scripts/local/build_mayors.py <folder of mayor cards>`.
  Only cards with `"checked_independent": true` are written; held and unchecked cards are left out.
- **Shape:**
  ```
  {"rule": "<how the grade is made>", "built": "YYYY-MM-DD",
   "cities": {"<City>|<ST>": {
     "city": str, "st": str, "name": str, "party": str,
     "term": str                      // only for a mayor leaving office (Los Angeles: Karen Bass)
     "status": "graded" | "not_enough_record",
     "grade": "A"-"F", "pct": int     // graded only; grade always = pct on the A 90 / B 80 / C 70 / D 60 scale
     "speech": str, "ssrc": https URL // the address the promises come from
     "p": [{"r": "kept|partly|broken|blocked|no_action_found|not_testable",
            "s": promise, "why": one sentence, "src": https URL}]   // graded only
     "n": int,                        // testable promises (not_testable not counted); graded needs n >= 5
     "total": int,                    // promises found
     "nr": str,                       // not_enough_record only: the sentence the page shows
     "checked": "YYYY-MM-DD"}}}       // date of the independent check
  ```
- **Page:** `mayorRC(c)` in `index.html` draws one card (`article.mrc`, `data-status` =
  `graded`, `not_enough_record` or `coming`) in the City group of My reps. Cities with no entry
  show "Grade coming". Los Angeles shows Bass's card labeled with her term next to the LA records.
  A card is used only when its `name` matches the city's current mayor (`curMayor(c)`), or it has `term`.
- **App:** `data/app.json` → `cities[]`: `{"c", "st", "m" (current mayor), "next"?, "u"?,
  "gr": {"g", "pct"}` for a graded mayor, or `"gs": "Not enough record"`}. No `gr`/`gs` = Grade coming.
  `local_rule` holds the mayor grade rule. Built by `scripts/build_app_home.py` from `CITIES` in
  `index.html` plus `data/local/mayors.json` (same name match as the page).
- **Checks:** grade letter = scale(pct); pct = (kept + blocked + half of partly) / testable;
  every `src` and `ssrc` is https; `n >= 5` for graded, `n < 5` for not_enough_record; app `gr` equals
  the file for the current mayor.

## City council and county board

- **File:** `data/local/roster.json` (50 cities).
- **Shape:**
  ```
  {"<City>|<ST>": {
     "checked": "YYYY-MM-DD", "src": https URL of the official council page,
     "council": [{"n": name, "s": seat or district, "r": role or "", "u": https member page or ""}],
     "county": null | {"name": str, "src": https URL,
                       "board": [{"n", "s", "r", "u"}],
                       "exec": null | {"n": name, "title": str}},
     "votes": {"system": str, "roll": bool | null}}}
  ```
  `county` is null for consolidated city-counties (for example Denver).
- **Page:** `localRoster()` and `localListCard()` replace the council and county placeholder cards
  (`.lroster`, one `li` per member) when a city is picked. Los Angeles keeps its own records view
  (`LA_STACK`) and does not use this file. Seats per council come from `CITIES[].council`; when fewer
  names than seats are confirmed the card says so.
- **App:** not in `data/app.json` (the app links to the council page, `cities[].u`).
- **Checks:** every `u` and `src` is https or empty; names shown on the page per city =
  `council.length + county.board.length`.

## State legislature links

- **Files:**
  - `index.html` `const LEGN=JSON.parse('...')`: `{"<district key>": "Name; Name"}` (who serves now).
  - `index.html` `const LEGP=JSON.parse('...')`: `{"<district key>": {"n": name, "p": party, "u": https URL, "r"?: 1}}`
    or a list of those for multi-member districts. `"r": 1` means the link is the chamber's official
    member list (no page per member); the card then says "Official member list".
  - `data/leg_links.json`: `{"links": {"<district key>": [{"n", "u", "src", "how", "p"?, "r"?}]}}`, the
    1,461 links added on this branch; `scripts/build_leg_links.py` merges them into `LEGP` (never
    replacing an existing link) and rebuilds `data/app.json` `leg`.
- **App:** `data/app.json` → `leg`: `{"<district key>": [[name, party letter, https URL, grade?], ...]}`
  (trailing empty fields dropped).
- **Page:** `legCard(key, name, label, extra)`; the link text is "Official page ↗" or
  "Official member list ↗".
- **Checks:** for every name in `LEGN`, the page link equals `app.leg[key][i][2]`; all links https.
  Today: 6,879 of 7,224 state lawmakers have an official link.

## Florida campaign money (state lawmakers and governor)

- **File:** `data/state_money/page/FL.json` (loaded only for Florida: `STM_F = {'12': 'FL'}` in `index.html`).
- **Shape:**
  ```
  {"st": "FL", "source": str, "src": https URL, "from": "YYYY-MM-DD", "through": "YYYY-MM-DD", "notes": str,
   "by": {"<district key>": {"<name>": {
        "t": total raised (USD), "n": number of contributions, "c": campaign committee name,
        "g": [[PAC or group name, USD], ...],          // top PAC and group donors; individuals never listed
        "bt": {"individuals"?, "pacs_orgs"?, "party"?, "self"?, "other"?}}}},   // USD by source
   "gov": null | {same fields as one "by" entry, plus "name"}}
  ```
- **Page:** "Who funds them" button on Florida state lawmaker cards (`stMoneyWire`), and on the
  Florida governor report card when `gov.name` matches.
- **App:** not in `data/app.json` (money stays on the site).
- **Checks:** names in `by` are on the page roster (`LEGN`) for that key; `t` equals the sum of `bt` within $1 (whole-dollar rounding; 18 of 154 differ by $1 today);
  no individual donor names in `g`.

## Governors (the model the mayor cards follow)

- `index.html` `var G=JSON.parse('[...]')`: `{"st", "name", "party", "grade", "pct", "speech", "ssrc",
  "p": [{"r", "s", "why", "src"}], "note"?}`; the page recomputes `grade` from `pct`.
- `data/app.json` → `gov`: `{"<ST>": {"n", "p", "gr": {"g", "pct"}}}`; `gov_rule` holds the rule.
