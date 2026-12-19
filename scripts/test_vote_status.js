// Vote status and official links (Will, Dec 19, 2026): every vote in Recent votes and the vote card says Past or Today,
// a plain definition sits under the list, and each vote links to its official roll call (clerk.house.gov or senate.gov)
// and to its bill, resolution, amendment or nomination on congress.gov. Run: PW=<playwright> node scripts/test_vote_status.js
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const LIVE = !!process.env.BASE; const PORT = 8781; let srv = null;
if (!LIVE) srv = http.createServer((q, s) => { let f = path.join(process.cwd(), decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const BASE = process.env.BASE || ('http://localhost:' + PORT + '/');
(async () => {
  if (LIVE) { let live = false; for (let i = 0; i < 12 && !live; i++) { try { live = (await (await fetch(BASE + "?nc=" + Date.now())).text()).includes("VOTE_DEF"); } catch (_) {} if (!live) await new Promise(r => setTimeout(r, 20000)); }
    if (!live) { console.log('  FAIL live page does not have the new version yet'); process.exit(1); } }
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  fs.mkdirSync('test-shots', { recursive: true });
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width; const c = await b.newContext({ viewport: vp }); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    if (!LIVE) await p.route(u => !u.href.startsWith(BASE), r => r.abort());
    await p.goto(BASE, { waitUntil: 'load' }); await p.evaluate(() => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); });
    await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(LIVE ? 8000 : 4000);
    await p.evaluate(() => { const tab = document.querySelector('[data-tab="congress"]'); if (tab) tab.dispatchEvent(new MouseEvent('click', { bubbles: true })); }); await p.waitForTimeout(3000);
    const r = await p.evaluate(() => { const box = document.getElementById('cgRecent'); const rows = box ? [...box.querySelectorAll('.rv-w')] : [];
      const head = document.getElementById('cgHead');
      return { rows: rows.length, st: rows.map(x => (x.querySelector('.rv-st') || {}).textContent || ''), off: rows.map(x => [...x.querySelectorAll('.rv-l a')].map(a => a.href)),
        def: box ? ((box.querySelector('.rv-def') || {}).textContent || '') : '', head: head ? [...head.querySelectorAll('a')].map(a => a.href) : [], headSt: head ? ((head.querySelector('.rv-st') || {}).textContent || '') : '',
        homeRows: document.querySelectorAll('.rv.dark .rv-w').length, homeDef: !!document.querySelector('.rv.dark .rv-def') }; });
    ok(r.rows > 0 && r.st.every(s => s === 'Past' || s === 'Today'), `every recent vote says Past or Today (${r.rows} rows: ${[...new Set(r.st)].join(', ')})` + w);
    ok(/^Past: the vote is over/.test(r.def) && /Today:/.test(r.def) && /Upcoming votes are not shown yet/.test(r.def), 'the plain definition shows under the list' + w);
    ok(r.off.length > 0 && r.off.every(L => L.some(h => /^https:\/\/(clerk\.house\.gov|www\.senate\.gov)\//.test(h))), 'every recent vote links to its official roll call' + w);
    ok(r.off.filter(L => L.some(h => h.startsWith('https://www.congress.gov/'))).length >= Math.ceil(r.off.length / 2) && r.off.flat().filter(h => h.includes('congress.gov')).every(h => /^https:\/\/www\.congress\.gov\/(bill|amendment|nomination)\/1\d\dth-congress\//.test(h)), 'votes on a bill, resolution, amendment or nomination link to it on congress.gov' + w);
    ok((r.headSt === 'Past' || r.headSt === 'Today') && r.head.some(h => /clerk\.house\.gov|senate\.gov/.test(h)), `the vote card says ${r.headSt} and links to the official record` + w);
    ok(errs.length === 0, 'no script errors' + (errs[0] ? ' (' + errs[0] + ')' : '') + w);
    await p.evaluate(() => { const x = document.getElementById('cgRecent'); if (x) x.scrollIntoView(); }); await p.screenshot({ path: `test-shots/vote-status-${vp.width}${LIVE ? '-live' : ''}.png` });
    await c.close();
  }
  console.log(`VOTE STATUS: ${n - bad} of ${n} checks passed`); await b.close(); if (srv) srv.close(); process.exit(bad ? 1 : 0);
})();
