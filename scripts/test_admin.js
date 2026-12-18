// The administration section (data/admin*.json): ticker, Said vs. Done grade, interview checks, moments.
// Checks: the bar is public (Will's yes, Dec 15); the tester notes and paid test panel show only for testers; tester notes
// open an email with the answers; grade letter matches the published rule; held interviews show no letter; clips say
// "Not graded"; all links https; no sideways scroll; no script errors; other grades on the page unchanged with or
// without this section; a missing ticker file or admin file shows a message instead of breaking the page; a new
// president shows "Grade coming"; reduced motion stops the crawl. Saves screenshots to test-shots/.
// Run: PW=<path to playwright> node scripts/test_admin.js
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd(); const PORT = 8767;
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const A = JSON.parse(fs.readFileSync('data/admin.json', 'utf8')); const T = JSON.parse(fs.readFileSync('data/admin_ticker.json', 'utf8'));
const PTS = { 'Kept': 1, 'Blocked': 1, 'Partly kept': .5, 'Broken': 0, 'No action found': 0 };
const t = A.president.promises.filter(p => p.rating in PTS); const pct = Math.round(100 * t.reduce((s, p) => s + PTS[p.rating], 0) / t.length);
const letter = pct >= 90 ? 'A' : pct >= 80 ? 'B' : pct >= 70 ? 'C' : pct >= 60 ? 'D' : 'F';
fs.mkdirSync('test-shots', { recursive: true });
const RM = fs.existsSync('data/rep_media.json') ? JSON.parse(fs.readFileSync('data/rep_media.json', 'utf8')) : { m: {} }; const APPM = JSON.parse(fs.readFileSync('data/app.json', 'utf8')).members;
const RMV = Object.keys(RM.m).find(k => APPM[k] && RM.m[k].slice(0, 5).some(x => x.votes && x.votes.length)); const RMY = Object.keys(RM.m).find(k => k !== RMV && APPM[k] && RM.m[k].slice(0, 5).some(x => x.yt));
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  async function page(vp, opts = {}) {
    const p = await b.newPage({ viewport: vp, reducedMotion: opts.reduce ? 'reduce' : 'no-preference' }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:' + PORT), r => r.abort());
    for (const [f, body] of Object.entries(opts.files || {})) await p.route(u => u.pathname.endsWith('/data/' + f), r => body === null ? r.fulfill({ status: 404, body: '' }) : r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) }));
    await p.goto('http://localhost:' + PORT + '/', { waitUntil: 'load' });
    await p.evaluate(tester => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); if (tester) localStorage.setItem('wysTester', '1'); }, opts.tester !== false);
    await p.goto('http://localhost:' + PORT + '/' + (opts.query || ''), { waitUntil: 'load' });
    await p.waitForTimeout(3000); p.errs = errs; return p;
  }
  const info = p => p.evaluate(() => { const s = document.getElementById('wysAdmin'); const box = document.getElementById('adBox'); const bar = document.getElementById('wysAdminBar');
    const probe = document.createElement('div'); probe.style.background = 'var(--panel)'; document.body.appendChild(probe); const panel = getComputedStyle(probe).backgroundColor; probe.style.background = 'var(--bg)'; const bgc = getComputedStyle(probe).backgroundColor; probe.remove();
    const run = document.getElementById('abRun');
    return { exists: !!s || !!bar, bar: !!bar && bar.offsetParent !== null, barTop: bar ? bar.getBoundingClientRect().top + scrollY : 9999, barH: bar ? bar.getBoundingClientRect().height : 0,
      barTick: document.querySelectorAll('#abRun .ab-i:not(.ab-dup)').length, barGrade: (document.getElementById('abG') || {}).textContent || '', barText: bar ? bar.textContent.replace(/\s+/g, ' ') : '',
      panel, bgc, barBg: bar ? getComputedStyle(bar).backgroundColor : '', secBg: s ? getComputedStyle(s).backgroundColor : '',
      visible: !!s && s.offsetParent !== null, text: box ? box.textContent.replace(/\s+/g, ' ') : '', grades: [...document.querySelectorAll('#adBox .ad-g')].map(x => x.textContent.trim()), saidG: document.querySelectorAll('#adBox .ad-said .ad-g').length,
      tick: document.querySelectorAll('#adBox .ad-tk a').length, links: box ? [...box.querySelectorAll('a')].map(a => a.href) : [], share: document.querySelectorAll('#adBox .ad-sh').length,
      anim: run ? getComputedStyle(run).animationName : '',
      other: [...document.querySelectorAll('#officials .pct, .rc-grade, .wh-my')].map(x => x.textContent.trim()).join('|') }; });
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width;
    let p = await page(vp); let r = await info(p);
    ok(r.bar && r.barTop < 320, `live bar shows near the top of the front page (${Math.round(r.barTop)}px down)` + w);
    ok(r.barH > 0 && r.barH < 140, `bar is slim (${Math.round(r.barH)}px tall)` + w);
    const day = T.items.filter(i => Date.now() - Date.parse(i.d) < 864e5), wantN = day.length ? Math.min(40, day.length) : Math.min(12, T.items.length);
    const lead = await p.evaluate(() => [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].map(x => x.querySelector('b').textContent.trim()));
    ok(lead.findIndex(k => k === 'Graded' || k === 'Cabinet') === wantN && r.barTick > wantN, `crawl opens with the ${wantN} newest official posts (${day.length ? 'last 24 hours' : 'quiet day'}), then grades` + w);
    const vm = await p.evaluate(() => [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].map(x => { const v = x.querySelectorAll('.ab-v'); return v.length === 1 ? v[0].textContent : 'x' + v.length; }));
    const MK = ['✓ Verified', 'Matched: 2 sources', 'Being checked', 'Not checked yet'];
    ok(vm.length > 0 && vm.every(v => MK.includes(v)), `every ticker item shows one check mark (${MK.map(k => k + ' ' + vm.filter(v => v === k).length).join(', ')})` + w);
    const doneU = new Set(A.president.promises.flatMap(x => (x.done || []).map(d => d.u)));
    const chips = await p.evaluate(() => [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].map(x => ({ k: x.querySelector('b').textContent.trim(), s: (x.querySelector('.ab-s') || {}).textContent || '', v: (x.querySelector('.ab-v') || {}).className || '' })));
    const feed = chips.filter(c => c.k !== 'Graded' && c.k !== 'Cabinet');
    ok(feed.length > 0 && feed.every(c => c.s === 'Said' || c.s === 'Done'), `every action and statement says Said or Done (${feed.filter(c => c.s === 'Said').length} said, ${feed.filter(c => c.s === 'Done').length} done)` + w);
    ok(!feed.some(c => c.s === 'Said' && /\bok\b|\bchk\b/.test(c.v)), 'no statement is ever marked Verified or Being checked (said is never counted as done)' + w);
    const actOk = feed.filter(c => /\bok\b/.test(c.v)).length;
    ok(actOk === (day.length ? day : T.items.slice(0, 12)).slice().sort((x, y) => (x.lead || 2) - (y.lead || 2)).slice(0, 40).filter(i => doneU.has(i.u)).length, `only actions counted in the grade say Verified (${actOk})` + w);
    // Department heads, one by one
    await p.click('#wysAdminBar [data-abf="cab"]'); await p.waitForTimeout(300);
    const cab = await p.evaluate(() => [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].filter(x => x.querySelector('b').textContent.trim() === 'Cabinet').map(x => ({ t: x.querySelector('span').textContent, g: (x.querySelector('.ab-ig') || {}).textContent || '' })));
    const exp = A.heads.map(h => { const q = h.promises.filter(x => x.rating in PTS); const c = q.length >= 5 ? Math.round(100 * q.reduce((s, x) => s + PTS[x.rating], 0) / q.length) : null; return { name: h.name, g: c === null ? '' : c >= 90 ? 'A' : c >= 80 ? 'B' : c >= 70 ? 'C' : c >= 60 ? 'D' : 'F' }; });
    ok(cab.length === A.heads.length + (A.heads_missing || []).length, `Cabinet shows every department head (${cab.length})` + w);
    ok(exp.every(x => { const c = cab.find(y => y.t.startsWith(x.name + ' ·')); return c && c.g === x.g; }), `each head's letter matches the rule (${exp.filter(x => x.g).length} graded, ${exp.filter(x => !x.g).length} not enough record)` + w);
    // Follow a head (free, no account): alerts show "Said, not done yet" for their open gaps
    const gapHead = A.heads.find(h => h.promises.some(x => x.rating === 'Broken' || x.rating === 'No action found'));
    await p.evaluate(n => { const it = [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].find(x => x.querySelector('span').textContent.startsWith(n + ' ·')); it.click(); }, gapHead.name); await p.waitForTimeout(200);
    await p.click('#abCard .ab-fo'); await p.waitForTimeout(200);
    const bell = await p.evaluate(() => { const b = document.getElementById('abBn'); return b && !b.hidden ? +b.textContent : 0; });
    ok(bell > 0, `following ${gapHead.name} turns on alerts (${bell} new)` + w);
    await p.click('#abBell'); await p.waitForTimeout(200);
    const al = await p.evaluate(() => document.getElementById('abCard').textContent);
    ok(/Said, not done yet/.test(al) && /Free for everyone/.test(al), 'alerts list "Said, not done yet" and say free for everyone' + w);
    ok(await p.evaluate(() => !document.querySelector('#wysAdminBar [class*=paywall], #wysAdminBar [data-paid]')), 'nothing in the ticker or alerts is behind the paywall' + w);
    const tg = await p.evaluate(() => ({ free: !!document.querySelector('#wysAdminBar .ab-free'), chips: [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup) .ab-ig')].map(x => x.textContent) }));
    ok(tg.free, 'the ticker says Free' + w);
    ok(tg.chips.length > 0 && tg.chips.every(c => /^[ABCDF]$|^Grade coming$|^Not enough record$/.test(c)), `ticker items show the official's grade (${tg.chips.length} chips: ${[...new Set(tg.chips)].join(', ')})` + w);

    await p.screenshot({ path: `test-shots/admin-alerts-${vp.width}.png` });
    const evOn = v => v.start && Date.now() >= Date.parse(v.start + 'T05:00:00Z') && Date.now() < Date.parse((v.end || v.start) + 'T05:00:00Z') + 864e5;
    const liveEv = (T.events || []).filter(evOn);
    ok(await p.evaluate(n => document.querySelectorAll('#abEv .ab-ev').length === Math.min(2, n), liveEv.length), `live summits show as a chip in the bar (${liveEv.map(v => v.name).join(', ') || 'none live'})` + w);
    await p.evaluate(() => { localStorage.removeItem('wysFollow'); localStorage.removeItem('wysAlertSeen'); });
    // Paid side, test version only: locked until "Try the test version"; grades, ticker and basic alerts stay free
    await p.click('#wysAdminBar .ab-top'); await p.waitForTimeout(300);
    const lk = await p.evaluate(() => { const x = document.querySelector('#abPaid'); return x ? { lock: !!x.querySelector('[data-paid=lock]'), txt: x.textContent, q: !!x.querySelector('#abHq') } : null; });
    ok(lk && lk.lock && !lk.q && /\$4\.99/.test(lk.txt) && /charges nothing/.test(lk.txt), 'paid features start locked, show $4.99 and say the test charges nothing' + w);
    ok(lk && /stays? free/.test(lk.txt) && /reps? you follow|Follow any rep/i.test(lk.txt), 'lock says the administration ticker stays free and following reps is on the paid side' + w);
    await p.click('#abTry'); await p.waitForTimeout(1200);
    const hn = A.heads[0].name;
    await p.fill('#abHq', hn.split(' ').slice(-1)[0]); await p.waitForTimeout(300);
    const hs = await p.evaluate(() => ({ n: document.querySelectorAll('#abHres .ab-hl li').length, r: [...document.querySelectorAll('#abHres .ab-hr')].map(x => x.textContent) }));
    ok(hs.n > 0, `statement history search finds ${hn} (${hs.n} results)` + w);
    ok(hs.r.every(x => /^(Kept|Partly kept|Broken|Blocked|No action found|Too soon to grade|Not checked yet|Matched in 2 official sources|Being checked|Official action)$/.test(x)), 'every history result shows its Said vs. Done result' + w);
    await p.fill('#abHq', ''); await p.waitForTimeout(300);
    const allN = await p.evaluate(() => document.querySelector('#abHres .tn-note').textContent);
    ok(/found/.test(allN), `history lists everything when the search is empty (${allN})` + w);
    await p.fill('#abHq', 'zzqxv no such words'); await p.waitForTimeout(200);
    ok(await p.evaluate(() => /No statements match/.test(document.getElementById('abHres').textContent)), 'a search with no match says so' + w);
    await p.fill('#abHq', '');
    await p.click('.ab-is[data-is="Veterans"]'); await p.waitForTimeout(300);
    const iss = await p.evaluate(() => ({ on: document.querySelector('.ab-is[data-is="Veterans"]').getAttribute('aria-pressed'), n: document.querySelectorAll('[data-paid=issues] .ab-hl li').length, none: /Nothing on these issues/.test(document.querySelector('[data-paid=issues]').textContent) }));
    ok(iss.on === 'true' && (iss.n > 0 || iss.none), `picking Veterans shows issue alerts (${iss.n})` + w);
    // Reps you follow (paid): official posts and videos next to the rep's recorded vote; Said, not checked, never graded
    ok(await p.evaluate(() => !!document.querySelector('#abPaid [data-paid=reps]')), 'paid side shows Reps you follow' + w);
    for (const [key, why] of [[RMV, 'a post with a recorded vote'], [RMY, 'an official video']].filter(x => x[0])) {
      const nm = APPM[key].n; await p.fill('#abRq', nm.split(' ').slice(-1)[0]); await p.waitForTimeout(300);
      const has = await p.evaluate(k => !!document.querySelector('#abRres [data-rk="' + k + '"]'), key);
      ok(has, `searching "${nm.split(' ').slice(-1)[0]}" finds ${nm} to follow` + w);
      if (has) { await p.click('#abRres [data-rk="' + key + '"]'); await p.waitForTimeout(400); }
      const rs = await p.evaluate(() => [...document.querySelectorAll('[data-paid=reps] .ab-rm')].map(li => ({ said: !!li.querySelector('.ab-s.said'), mark: (li.querySelector('.ab-v') || {}).textContent, vote: (li.querySelector('.ab-rv') || {}).textContent || '', a: [...li.querySelectorAll('a')].map(x => x.href), yt: !!li.querySelector('.ab-play') })));
      ok(rs.length > 0, `following ${nm} shows their official posts (${rs.length}), for ${why}` + w);
      ok(rs.every(x => x.said && x.mark === 'Not checked yet'), 'every rep post says Said and Not checked yet' + w);
      ok(rs.every(x => /Their vote on this bill|No bill named/.test(x.vote)), 'every rep post shows their vote on the bill it names, or says no bill named' + w);
      ok(rs.every(x => x.a.every(u => u.startsWith('https://'))), 'every rep link is https' + w);
    }
    if (RMV) ok(await p.evaluate(() => [...document.querySelectorAll('[data-paid=reps] .ab-rv')].some(x => /Their vote on this bill: (Yes|No|Present|Did not vote) on/.test(x.textContent) && x.querySelector('a[href*="clerk.house.gov"],a[href*="senate.gov"]'))), 'a paired vote links the official roll call' + w);
    if (RMY) { await p.click('[data-paid=reps] .ab-play'); await p.waitForTimeout(300);
      ok(await p.evaluate(() => /^https:\/\/www\.youtube-nocookie\.com\/embed\/[\w-]{11}/.test((document.querySelector('[data-paid=reps] .ab-yt iframe') || {}).src || '')), 'Play official video loads the rep\'s own YouTube embed' + w); }
    const ra = await p.evaluate(() => { document.getElementById('abBell') && 0; return document.getElementById('abBn') ? document.getElementById('abBn').textContent : ''; });
    ok(+ra > 0 || ra === '', 'followed reps feed the alerts (' + (ra || 'none new') + ')' + w);
    const bar2 = await p.evaluate(() => document.getElementById('abG').textContent);
    ok(bar2 === letter, 'the test version changes no grade (' + bar2 + ')' + w);
    ok(await p.evaluate(() => !document.querySelector('#wysAdminBar [class*=paywall], #wysAdminBar [data-paid]')), 'the ticker bar still has nothing paid in it' + w);
    await p.locator('#abPaid').screenshot({ path: `test-shots/admin-paid-${vp.width}.png` });
    await p.click('#abLeave'); await p.waitForTimeout(200);
    ok(await p.evaluate(() => !!document.querySelector('#abPaid [data-paid=lock]')), 'Leave the test version locks it again' + w);
    await p.evaluate(() => { localStorage.removeItem('wysMember'); localStorage.removeItem('wysIssues'); localStorage.removeItem('wysProfile'); });
    await p.click('#wysAdminBar .ab-top'); await p.waitForTimeout(300);
    await p.click('#wysAdminBar [data-abf="all"]'); await p.waitForTimeout(200);
    ok(r.barGrade === letter, `bar grade is ${r.barGrade}, rule says ${letter}` + w);
    ok(r.anim !== 'none' && r.anim !== '', 'bar crawls (' + r.anim + ')' + w);
    ok((r.barBg === r.panel || r.barBg === r.bgc) && r.barBg !== 'rgb(255, 255, 255)' && r.secBg === r.panel, `bar and details use the app's own colors (${r.barBg}), no hard-coded white` + w);
    ok(!r.visible, 'details stay closed until tapped' + w);
    await p.screenshot({ path: `test-shots/admin-bar-${vp.width}.png` });
    await p.click('#wysAdminBar .ab-top'); await p.waitForTimeout(300); r = await info(p);
    ok(r.visible && await p.evaluate(() => document.querySelector('#wysAdminBar .ab-top').getAttribute('aria-expanded') === 'true'), 'tapping the bar opens the full list and grade' + w);
    await p.click('#wysAdminBar .ab-top'); await p.waitForTimeout(200); r = await info(p);
    ok(!r.visible, 'tapping again closes it' + w);
    await p.evaluate(() => document.querySelector('#abRun .ab-i').click()); await p.waitForTimeout(300); r = await info(p);
    ok(r.visible || await p.evaluate(() => { const c = document.getElementById('abCard'); return !!c && !c.hidden && c.textContent.trim().length > 20; }), 'tapping a headline in the crawl opens its detail card' + w);
    ok(r.grades[0] === letter, `Said vs. Done letter is ${r.grades[0]}, rule says ${letter} (${pct})` + w);
    ok(r.text.includes(pct + ' of 100'), 'score shows ' + pct + ' of 100' + w);
    const held = A.interviews.filter(i => i.status !== 'published').length;
    const heldOnly = [...new Set(A.interviews.map(i => i.official))].filter(n => A.interviews.filter(i => i.official === n).every(i => i.status !== 'published')).length;
    ok(held === 0 || (r.grades.filter(g => g === '?').length >= heldOnly && /Held for a second check/.test(r.text)), 'held interviews show no letter (' + held + ' held)' + w);
    ok(r.grades.slice(1).every(g => g === '?' || /^[ABCDF]$/.test(g)), 'each official shows one letter or ? (not enough record)' + w);
    ok(/never changes the Said vs\. Done grade/.test(r.text), 'page says interview score never changes the grade' + w);
    ok(/never count toward any grade/i.test(r.text) && /Not graded/.test(r.text), 'clips marked Not graded' + w);
    ok(r.share > 0, 'share buttons on clips' + w);
    ok(r.links.length > 20 && r.links.every(h => h.startsWith('https://')), `all ${r.links.length} links are https` + w);
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'no sideways scroll' + w);
    ok(p.errs.length === 0, 'no script errors (' + p.errs.join(' | ') + ')' + w);
    await p.evaluate(() => scrollTo(0, 0));
    await p.screenshot({ path: `test-shots/admin-${vp.width}.png` });
    await p.evaluate(() => { const s = document.getElementById('wysAdmin'); if (s && s.offsetParent === null) { const t = document.querySelector('#wysAdminBar .ab-top'); if (t) t.click(); } document.querySelectorAll('#wysAdmin details').forEach(d => d.open = true); });
    await p.screenshot({ path: `test-shots/admin-${vp.width}-open.png`, fullPage: false });
    // Tester notes: three questions, Send opens an email to the team with the answers filled in
    ok(await p.evaluate(() => document.querySelectorAll('#adFb textarea').length === 3 && /Test version/.test(document.getElementById('wysAdmin').textContent)), 'test version label and 3 tester questions show' + w);
    await p.fill('#adQ1', 'Ticker date looks off'); await p.fill('#adQ3', 'No'); await p.click('#adFbGo').catch(() => {});
    const href = await p.evaluate(() => document.getElementById('adFbGo').getAttribute('data-href') || '');
    ok(href.startsWith('mailto:current.hue83@gmail.com?') && decodeURIComponent(href).includes('Ticker date looks off') && decodeURIComponent(href).includes('(no answer)'), 'Send to the team fills an email with the answers' + w);
    const otherWith = r.other; await p.close();
    // Public: everyone sees the bar and its grade; only testers see the tester notes and the paid test panel
    const testParts = p => p.evaluate(() => ({ notes: !!document.getElementById('adFb'), paid: !!document.getElementById('abPaid') || !!document.getElementById('abTry'), label: /Test version/.test((document.getElementById('wysAdmin') || {}).textContent || '') }));
    p = await page(vp, { tester: false }); r = await info(p); let tp = await testParts(p);
    ok(r.bar && r.barGrade.trim() === letter && r.barTick > 0 && r.other === otherWith && p.errs.length === 0, `public visitor sees the bar with grade ${r.barGrade.trim()} and ${r.barTick} items; other grades unchanged` + w);
    ok(!tp.notes && !tp.paid && !tp.label, 'public visitor sees no tester notes, no test label and no paid test panel' + w);
    await p.evaluate(() => localStorage.setItem('wysMember', 'test')); await p.reload({ waitUntil: 'load' }); await p.waitForTimeout(3000); tp = await testParts(p);
    ok(!tp.paid && await p.evaluate(() => !document.querySelector('#abRun .ab-rep')), 'a stored test-member flag unlocks nothing for a non-tester' + w); await p.close();
    p = await page(vp, { tester: false, query: '?tester=wys-test-7k2' }); r = await info(p); tp = await testParts(p);
    ok(r.bar && tp.notes && tp.paid && await p.evaluate(() => localStorage.getItem('wysTester') === '1'), 'tester link adds the tester notes and paid test panel on that device' + w); await p.close();
    p = await page(vp, { query: '?tester=off' }); r = await info(p); tp = await testParts(p);
    ok(r.bar && !tp.notes && !tp.paid, 'tester=off goes back to the public view' + w); await p.close();
    // One grade source: the ticker shows what data/grades.json says, and follows it when it changes
    const GRF = JSON.parse(fs.readFileSync('data/grades.json', 'utf8'));
    ok(GRF.admin.president && GRF.admin.president.g === letter, `grades.json carries the same president grade as the rule (${GRF.admin.president && GRF.admin.president.g})` + w);
    const gs = Object.keys(GRF.admin.heads).find(k => GRF.admin.heads[k]); const alt = JSON.parse(JSON.stringify(GRF));
    alt.admin.president = { g: letter === 'A' ? 'B' : 'A', pct: letter === 'A' ? 85 : 95, n: 9 }; alt.admin.heads[gs] = { g: 'F', pct: 40, n: 5 };
    p = await page(vp, { tester: false, files: { 'grades.json': alt } }); r = await info(p);
    const gn = A.heads.find(h => h.slug === gs).name;
    const cabG = await p.evaluate(nm => { const b = [...document.querySelectorAll('#adBox li')].find(li => li.textContent.includes(nm)); return b ? (b.querySelector('.ad-g') || {}).textContent : ''; }, gn);
    ok(r.barGrade.trim() === alt.admin.president.g && cabG === 'F', `ticker and cards read grades.json (president ${r.barGrade.trim()}, ${gn} ${cabG})` + w); await p.close();
    p = await page(vp, { tester: false, files: { 'grades.json': null } }); r = await info(p);
    ok(r.barGrade.trim() === letter && p.errs.length === 0, 'without grades.json the same rule shows the same grade' + w); await p.close();
    // Other grades on the page are the same when this section's files are missing
    p = await page(vp, { files: { 'admin.json': null, 'admin_ticker.json': null, 'admin_moments.json': null } }); r = await info(p);
    ok(r.other === otherWith, 'every other grade on the page unchanged without this section' + w);
    ok(/could not load/.test(r.text) && /could not load/.test(r.barText), 'missing files show a message in the bar and the list, not a broken page' + w);
    ok(await p.evaluate(() => !!document.getElementById('adFbGo')), 'tester notes still work when files are missing' + w);
    ok(p.errs.length === 0, 'no script errors when files are missing' + w); await p.close();
    p = await page(vp, { files: { 'admin_ticker.json': null } }); r = await info(p);
    ok(/ticker could not load/.test(r.barText) && r.barGrade === letter && r.grades[0] === letter, 'missing ticker keeps the grade showing' + w); await p.close();
    p = await page(vp, { files: { 'admin_ticker.json': Object.assign({}, T, { new_administration: true }) } }); r = await info(p);
    ok(/Grade coming/.test(r.text) && /Grade coming/.test(r.barText) && r.saidG === 0, 'new president shows Grade coming, no old letter' + w); await p.close();
    p = await page(vp, { reduce: true }); r = await info(p);
    ok(r.anim === 'none', 'reduced motion stops the crawl' + w); await p.close();
  }
  console.log(`${n - bad} of ${n} checks passed`); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
