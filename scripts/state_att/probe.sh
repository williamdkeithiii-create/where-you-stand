#!/usr/bin/env bash
# Saves sample official vote pages so the WI and PA parsers can be written against real markup.
set -u
mkdir -p probe
UA="WhereYouStand/1.0 (nonpartisan voter guide; contact current.hue83@gmail.com)"
g() { curl -sL -m 90 -A "$UA" -o "probe/$1" -w "$1 %{http_code} %{size_download} %{url_effective}\n" "$2" || echo "$1 failed"; }
g wi_senate_list.html https://docs.legis.wisconsin.gov/2025/related/votes/senate
g wi_assembly_list.html https://docs.legis.wisconsin.gov/2025/related/votes/assembly
L=$(grep -o 'href="[^"]*/votes/senate/[^"]*"' probe/wi_senate_list.html | head -1 | sed 's/href="//;s/"$//')
[ -n "$L" ] && g wi_senate_vote1.html "https://docs.legis.wisconsin.gov${L}"
L=$(grep -o 'href="[^"]*/votes/assembly/[^"]*"' probe/wi_assembly_list.html | sed -n 30p | sed 's/href="//;s/"$//')
[ -n "$L" ] && g wi_assembly_vote30.html "https://docs.legis.wisconsin.gov${L}"
g wi_legislators.html https://docs.legis.wisconsin.gov/2025/legislators/assembly
g pa_new_home.html https://www.palegis.us/
g pa_new_house_rc.html "https://www.palegis.us/house/roll-calls"
g pa_new_senate_rc.html "https://www.palegis.us/senate/roll-calls"
g pa_old_rc_house.html "https://www.legis.state.pa.us/cfdocs/legis/RC/Public/rc_view_date.cfm?rc_body=H"
g pa_old_rc_senate.html "https://www.legis.state.pa.us/cfdocs/legis/RC/Public/rc_view_date.cfm?rc_body=S"
ls -la probe
g pa_house_summary.html "https://www.palegis.us/house/roll-calls/summary?sessYr=2025&sessInd=0&rcNum=1617"
g pa_house_summary_early.html "https://www.palegis.us/house/roll-calls/summary?sessYr=2025&sessInd=0&rcNum=100"
S=$(grep -o 'href="[^"]*/senate/roll-calls/summary[^"]*"' probe/pa_new_senate_rc.html | head -1 | sed 's/href="//;s/"$//;s/&amp;/\&/g')
[ -n "$S" ] && g pa_senate_summary.html "https://www.palegis.us${S}"
g pa_house_members.html "https://www.palegis.us/house/members"
