// The administration ticker keeps moving (Will, Dec 15, 2026): it scrolls across the top, holds only while paused, while a
// card is open or under a finger, then starts again. Every item opens a card; administration items show whose grade.
// Reps picked in the quiz / My Standpoint ride in the ticker only for paid test members (wysMember=test), with their grade.
// Reduced motion: no crawl, swipe instead. Run: PW=<playwright> node scripts/test_ticker_motion.js   (BASE=https://whereyoustand.app/ for live)
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const LIVE = !!process.env.BASE; const PORT = 8773; let srv = null;
if (!LIVE) srv = http.createServer((q, s) => { let f = path.join(process.cwd(), decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const BASE = process.env.BASE || ('http://localhost:' + PORT + '/');
const APPM = JSON.parse(fs.readFileSync('data/app.json', 'utf8')).members; const REP = Object.keys(APPM)[0];
(async () => {
  if (LIVE) { let live = false; for (let i = 0; i < 30 && !live; i++) { try { live = (await (await fetch(BASE + '?nc=' + Date.now())).text()).includes('syncHold'); } catch (_) {} if (!live) await new Promise(r => setTimeout(r, 20000)); }
    if (!live) { console.log('  FAIL live page does not have the new version yet'); process.exit(1); } console.log('  ok   live page has the new version'); }
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const open = async (vp, o = {}) => { const c = await b.newContext({ viewport: vp, reducedMotion: o.reduce ? 'reduce' : 'no-preference' }); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 160)));
    if (!LIVE) await p.route(u => !u.href.startsWith(BASE), r => r.abort());
    await p.goto(BASE, { waitUntil: 'load' });
    await p.evaluate(([o, REP]) => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); localStorage.setItem('wysTester', '1'); if (o.paid) localStorage.setItem('wysMember', 'test');
      if (o.follow) localStorage.setItem('wysProfile', JSON.stringify({ v: 1, done: true, zip: '90012', follows: [REP], alerts: false })); }, [o, REP]);
    await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(LIVE ? 9000 : 5000); p.errs = errs; p.ctx = c; return p; };
  const pos = p => p.evaluate(() => { const r = document.getElementById('abRun'); return r ? new DOMMatrix(getComputedStyle(r).transform).m41 : NaN; });
  const st = p => p.evaluate(() => { const r = document.getElementById('abRun'), tm = document.getElementById('abTm'); return { anim: r ? getComputedStyle(r).animationName : '', play: r ? getComputedStyle(r).animationPlayState : '', held: tm ? tm.classList.contains('ab-held') : null, still: tm ? tm.classList.contains('still') : null }; });
  const moving = async p => { const a = await pos(p); await p.waitForTimeout(1500); const c = await pos(p); return Math.abs(c - a) > 2; };
  fs.mkdirSync('test-shots', { recursive: true });
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width; let p = await open(vp); let s = await st(p);
    ok(s.anim !== 'none' && !s.still && s.play === 'running' && await moving(p), `ticker moves across the top (${s.anim}, ${s.play})` + w);
    await p.evaluate(() => { const i = document.querySelector('#abRun .ab-i:not(.ab-dup)'); i.dispatchEvent(new MouseEvent('click', { bubbles: true })); }); await p.waitForTimeout(400);
    s = await st(p); const card = await p.evaluate(() => { const c = document.getElementById('abCard'); return c && !c.hidden ? c.textContent : ''; });
    ok(card.length > 0 && s.held && s.play === 'paused', 'tapping an item opens its card and holds the ticker' + w);
    await p.evaluate(() => document.querySelector('#abCard .ab-x').dispatchEvent(new MouseEvent('click', { bubbles: true }))); await p.waitForTimeout(400);
    s = await st(p); ok(!s.held && s.play === 'running' && await moving(p), 'closing the card starts it moving again' + w);
    await p.evaluate(() => { const t = document.getElementById('abTm'); t.dispatchEvent(new Event('touchstart')); }); await p.waitForTimeout(300); s = await st(p); const heldTouch = s.held;
    await p.evaluate(() => document.getElementById('abTm').dispatchEvent(new Event('touchend'))); await p.waitForTimeout(3200); s = await st(p);
    ok(heldTouch && !s.held && await moving(p), 'a finger holds it, and it moves again after letting go' + w);
    await p.evaluate(() => document.getElementById('abPause').click()); await p.waitForTimeout(300); s = await st(p); const paused = s.held && !(await moving(p));
    await p.evaluate(() => document.getElementById('abPause').click()); await p.waitForTimeout(300);
    ok(paused && await moving(p), 'pause button stops it and play starts it again' + w);
    const g = await p.evaluate(() => { const out = []; const L = [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].filter(x => x.querySelector('.ab-ig')).slice(0, 6);
      for (const x of L) { x.dispatchEvent(new MouseEvent('click', { bubbles: true })); const c = document.getElementById('abCard'); out.push(/grade/i.test(c.textContent) && !!c.querySelector('.ab-cg')); x.dispatchEvent(new MouseEvent('click', { bubbles: true })); } return out; });
    ok(g.length > 0 && g.every(Boolean), `every graded item opens a card with the official's grade (${g.length} checked)` + w);
    ok(await p.evaluate(() => !document.querySelector('#abRun .ab-rep')), 'no quiz-picked reps in the free ticker' + w);
    ok(p.errs.length === 0, 'no script errors' + (p.errs[0] ? ' (' + p.errs[0] + ')' : '') + w);
    await p.screenshot({ path: `test-shots/ticker-moving-${vp.width}.png` }); await p.ctx.close();
    p = await open(vp, { follow: true }); ok(await p.evaluate(() => !document.querySelector('#abRun .ab-rep')), 'a free visitor who picked a rep does not get it in the ticker (paid)' + w); await p.ctx.close();
    p = await open(vp, { follow: true, paid: true });
    const r = await p.evaluate(() => { const x = document.querySelector('#abRun .ab-rep:not(.ab-dup)'); if (!x) return null; const chip = (x.querySelector('.ab-ig') || {}).textContent || ''; x.dispatchEvent(new MouseEvent('click', { bubbles: true })); const c = document.getElementById('abCard'); return { chip, first: document.querySelector('#abRun .ab-i') === x, card: c && !c.hidden ? c.textContent : '' }; });
    ok(!!r && r.first && /^[A-F]$/.test(r.chip) && /Where You Stand grade/.test(r.card), `paid member: picked rep leads the ticker with their grade (${r && r.chip}) and opens their card` + w);
    await p.evaluate(() => { const x = document.querySelector('#abCard .ab-x'); if (x) x.dispatchEvent(new MouseEvent('click', { bubbles: true })); }); await p.waitForTimeout(400);
    ok(p.errs.length === 0 && await moving(p), 'paid ticker still moves, no script errors' + w);
    await p.screenshot({ path: `test-shots/ticker-paid-rep-${vp.width}.png` }); await p.ctx.close();
    p = await open(vp, { reduce: true }); s = await st(p);
    ok(s.still && s.anim === 'none', 'reduced motion: no crawl, swipe instead' + w);
    ok(await p.evaluate(() => (document.getElementById('abPause') || {}).textContent === '▶'), 'reduced motion: a Play button waits' + w);
    await p.evaluate(() => document.getElementById('abPause').click()); await p.waitForTimeout(1200);
    ok(await moving(p), 'reduced motion: pressing Play starts the ticker' + w); await p.ctx.close();
    // A phone keeps :hover and focus on the last thing tapped. Neither may stop the ticker (Will, Dec 19: no animation in the app).
    p = await open(vp); await p.evaluate(() => { const b = document.querySelector('#wysAdminBar .ab-f'); if (b) b.focus(); });
    await p.hover('#wysAdminBar .ab-top').catch(() => {});
    ok(await p.evaluate(() => getComputedStyle(document.getElementById('abRun')).animationPlayState) === 'running' || (await moving(p)), 'focus or a leftover tap on the bar does not stop the ticker' + w);
    await p.evaluate(() => document.getElementById('abPause').click()); await p.waitForTimeout(300); await p.evaluate(() => document.getElementById('abPause').click()); await p.waitForTimeout(1200);
    ok(await moving(p), 'pause then play from the button: the ticker moves again' + w); await p.ctx.close();
  }
  console.log(`TICKER MOTION: ${n - bad} of ${n} checks passed`); await b.close(); if (srv) srv.close(); process.exit(bad ? 1 : 0);
})();
