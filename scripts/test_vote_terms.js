// Vote terms (Will, Dec 18, 2026): tapping a ticker item shows what that kind of action or vote means; Tally shows what the
// current vote means (tap a term); Voting resources lists every term. Live for everyone since Dec 18, 2026.
// The ticker's scrolling and tap-to-see-grade stay as they are (scripts/test_ticker_motion.js checks those).
// Run: PW=<playwright> node scripts/test_vote_terms.js   (BASE=https://whereyoustand.app/ for live)
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const LIVE = !!process.env.BASE; const PORT = 8781; let srv = null;
if (!LIVE) srv = http.createServer((q, s) => { let f = path.join(process.cwd(), decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : f.endsWith('.png') ? 'image/png' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const BASE = process.env.BASE || ('http://localhost:' + PORT + '/');
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  fs.mkdirSync('test-shots', { recursive: true });
  const open = async (vp, tester) => { const c = await b.newContext({ viewport: vp }); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 160)));
    if (!LIVE) await p.route(u => !u.href.startsWith(BASE), r => r.abort());
    await p.goto(BASE, { waitUntil: 'load' });
    await p.evaluate(t => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); if (t) localStorage.setItem('wysTester', '1'); }, tester);
    await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(LIVE ? 9000 : 5000); p.errs = errs; return p; };
  const pick = p => p.evaluate(() => { const want = ['Vetoed', 'Signed into law', 'Executive order', 'Final rule'];
    const L = () => [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')];
    let x = null; for (const k of want) { x = L().find(i => (i.querySelector('b') || {}).textContent === k); if (x) break; }
    if (!x) { document.querySelector('[data-abf="act"]').click(); for (const k of want) { x = L().find(i => (i.querySelector('b') || {}).textContent === k); if (x) break; } }
    if (!x) x = L()[0]; const kind = (x.querySelector('b') || {}).textContent; x.dispatchEvent(new MouseEvent('click', { bubbles: true })); return kind; });
  for (const vp of [{ width: 390, height: 844 }, { width: 1280, height: 900 }]) {
    const w = ' at ' + vp.width; const p = await open(vp, true);
    const kind = await pick(p); await p.waitForTimeout(400);
    const tk = await p.evaluate(() => { const c = document.getElementById('abCard'); const d = c && c.querySelector('.wt details[open]'); return { open: !!(c && !c.hidden), term: d ? d.querySelector('summary').textContent : '', next: d ? /Next:/.test(d.textContent) : false, held: document.getElementById('abTm').classList.contains('ab-held') }; });
    ok(tk.open && tk.term && tk.next, `tapping a "${kind}" item opens its card with what it means ("${tk.term}")` + w);
    ok(tk.held, 'the card still holds the ticker while open, as before' + w);
    await p.evaluate(() => document.getElementById('wysAdminBar').scrollIntoView()); await p.waitForTimeout(200);
    await p.evaluate(() => { const c = document.getElementById('abCard'); c.style.maxHeight = 'none'; }); await (await p.$('#wysAdminBar')).screenshot({ path: `test-shots/terms-ticker-${vp.width}.png` }); await p.evaluate(() => { document.getElementById('abCard').style.maxHeight = ''; });
    await p.evaluate(() => document.querySelector('#abCard .ab-x').dispatchEvent(new MouseEvent('click', { bubbles: true }))); await p.waitForTimeout(300);
    ok(await p.evaluate(() => !document.getElementById('abTm').classList.contains('ab-held')), 'closing the card lets the ticker move again' + w);
    await p.evaluate(() => { const h = document.querySelector('.wh-live[data-act="tally"]'); if (h && document.documentElement.classList.contains('wh-on')) h.click(); else document.querySelector('#mapTabs [data-tab="congress"]').click(); }); await p.waitForTimeout(4000);
    const tl = await p.evaluate(() => { const t = document.getElementById('cgTerm'); if (!t) return null; const s = [...t.querySelectorAll('summary')].map(x => x.textContent); const d2 = t.querySelectorAll('details')[1]; if (d2) d2.querySelector('summary').click(); return { s, opened2: d2 ? d2.open : null }; });
    ok(tl && tl.s.length >= 2, 'Tally shows what the current vote means: ' + (tl ? tl.s.join(' | ') : 'none') + w);
    ok(tl && tl.opened2 === true, 'tapping a term in Tally opens its explanation' + w);
    const rv = await p.evaluate(() => { const rows = [...document.querySelectorAll('#cgRecent [data-rv]')]; const r = rows[1] || rows[0]; if (!r) return null; r.click(); return true; }); await p.waitForTimeout(800);
    const tl2 = await p.evaluate(() => { const t = document.getElementById('cgTerm'); return t ? [...t.querySelectorAll('summary')].map(x => x.textContent).join(' | ') : ''; });
    ok(rv && tl2.length > 0, 'picking another recent vote shows its meaning: ' + tl2 + w);
    await p.evaluate(() => { const t = document.getElementById('cgTerm'); if (t) t.scrollIntoView({ block: 'center' }); }); await p.waitForTimeout(500);
    await p.screenshot({ path: `test-shots/terms-tally-${vp.width}.png` });
    await p.evaluate(() => document.querySelector('#cgTerm .wt-all').click()); await p.waitForTimeout(900);
    const rs = await p.evaluate(() => { const r = document.getElementById('resTerms'), w = document.getElementById('resWrap'); const bx = r ? r.getBoundingClientRect() : null; return { shown: !!(r && !r.hidden && w && !w.hidden && bx && bx.height > 50 && bx.top < innerHeight && bx.bottom > 0), n: r ? r.querySelectorAll('details').length : 0 }; });
    ok(rs.shown && rs.n >= 30, `"All vote terms" opens Voting resources with ${rs.n} terms` + w);
    await p.evaluate(() => { const d = document.querySelector('#resTerms details[data-wt="jres"]'); if (d) d.open = true; document.getElementById('resTerms').scrollIntoView({ block: 'start' }); }); await p.waitForTimeout(300);
    await p.screenshot({ path: `test-shots/terms-resources-${vp.width}.png` });
    ok(!p.errs.length, 'no page errors' + (p.errs.length ? ': ' + p.errs.join(' / ') : '') + w);
    await p.context().close();
  }
  const q = await open({ width: 390, height: 844 }, false);
  await pick(q); await q.waitForTimeout(400);
  const pub = await q.evaluate(() => ({ card: !!document.querySelector('#abCard .wt'), res: !(document.getElementById('resTerms') || { hidden: true }).hidden }));
  await q.evaluate(() => document.querySelector('#mapTabs [data-tab="congress"]').click()); await q.waitForTimeout(3000);
  const pubT = await q.evaluate(() => !!document.getElementById('cgTerm'));
  ok(pub.card && pub.res && pubT, 'everyone sees it, no tester link needed ' + JSON.stringify([pub, pubT]));
  console.log(`\n${n - bad} of ${n} checks pass`); await b.close(); if (srv) srv.close(); process.exit(bad ? 1 : 0);
})();
