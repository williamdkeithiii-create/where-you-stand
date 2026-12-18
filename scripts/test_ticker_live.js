// The ticker stays current (Will, Dec 18, 2026): "Live" shows only while an event is on; the crawl opens with the last 24 hours;
// a new official post appears on an open page without a reload; a quiet day shows the newest posts with their dates.
// Run: PW=<playwright> node scripts/test_ticker_live.js
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path'); const PORT = 8779;
const srv = http.createServer((q, s) => { let f = path.join(process.cwd(), decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const BASE = 'http://localhost:' + PORT + '/'; const T0 = JSON.parse(fs.readFileSync('data/admin_ticker.json', 'utf8'));
const iso = t => new Date(t).toISOString().slice(0, 19) + 'Z';
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const open = async (now, T) => { const c = await b.newContext({ viewport: vp, serviceWorkers: 'block' }); const p = await c.newPage(); p.errs = []; p.on('pageerror', e => p.errs.push(String(e).slice(0, 160))); p.T = T; p.ctx = c;
      await p.clock.install({ time: new Date(now) }); await p.addInitScript(() => localStorage.setItem('wysOnbSeen', '1'));
      await p.route(u => !u.href.startsWith(BASE), r => r.abort()); await p.route(u => u.pathname.endsWith('/admin_ticker.json'), r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(p.T) }));
      await p.goto(BASE, { waitUntil: 'load' }); await p.clock.runFor(3000); await p.waitForTimeout(1500); return p; };
    const see = p => p.evaluate(() => ({ live: [...document.querySelectorAll('#abEv .ab-ev')].map(x => x.textContent), items: [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup)')].map(x => x.querySelector('b').textContent + '|' + x.querySelector('span').textContent + '|' + x.querySelector('em').textContent) }));
    const w = ' at ' + vp.width; const g20 = { id: 'g20-2026', name: "G20 Leaders' Summit", where: 'Miami', start: '2026-12-14', end: '2026-12-15', last: '2026-12-17T00:11:44Z' };
    const at = (t, want, why) => (async () => { const p = await open(t, Object.assign({}, T0, { events: [g20] })); const s = await see(p); ok((s.live.length === 1) === want, why + w); await p.ctx.close(); })();
    await at('2026-12-14T02:00:00Z', false, 'evening before the summit: not Live'); await at('2026-12-14T15:00:00Z', true, 'first day: Live');
    await at('2026-12-16T03:00:00Z', true, 'last evening, Washington time: still Live'); await at('2026-12-16T06:00:00Z', false, 'after the last day: not Live, even with later posts about it');
    const now = Date.parse(T0.items[0].d) + 3600e3; const p = await open(now, T0); let s = await see(p);
    const day = T0.items.filter(i => now - Date.parse(i.d) < 864e5).length; ok(s.items.findIndex(x => /^(Graded|Cabinet)\|/.test(x)) === Math.min(40, day), `opens with the ${Math.min(40, day)} posts from the last 24 hours` + w);
    ok(!s.items.slice(0, Math.min(40, day)).some(x => /G20/.test(x)), 'no G20 item among them' + w);
    ok(await p.evaluate(() => [...document.querySelectorAll('#abRun .ab-i:not(.ab-dup) > span')].every(x => x.getBoundingClientRect().width >= 40)), 'every item shows its headline, not just its labels' + w);
    if (process.env.SHOT) await p.locator('#wysAdminBar').screenshot({ path: process.env.SHOT + vp.width + '.png' });
    const fresh = Object.assign({}, T0.items[0], { id: 'x:test', t: 'TEST brand new official post', lead: 1, who: [], d: iso(now) }); p.T = Object.assign({}, T0, { items: [fresh].concat(T0.items) });
    await p.clock.runFor(61000); await p.waitForTimeout(800); s = await see(p); ok(/TEST brand new/.test(s.items[0]), 'a new post shows first on an open page within about a minute, no reload' + w);
    const want = p.T.items.filter(i => now + 61e3 - Date.parse(i.d) < 864e5).map((i, k) => [i.lead || 2, k, i.t]).sort((a, c) => a[0] - c[0] || a[1] - c[1]).slice(0, 40);
    ok(want.every((x, k) => s.items[k].includes(x[2].slice(0, 30))), `big actions lead, then statements, then routine rules (${[1, 2, 3].map(l => want.filter(x => x[0] === l).length).join(', ')})` + w);
    // a reader's open card is not pulled away
    await p.evaluate(() => document.querySelector('#abRun .ab-i').click()); p.T = Object.assign({}, T0, { items: [Object.assign({}, fresh, { id: 'x:2', t: 'TEST second post' })].concat(p.T.items) });
    await p.clock.runFor(61000); await p.waitForTimeout(600); ok(await p.evaluate(() => /brand new/.test(document.getElementById('abCard').textContent) && !document.getElementById('abCard').hidden), 'an open card stays open when new posts arrive' + w);
    await p.evaluate(() => document.querySelector('#abCard .ab-x').click()); await p.clock.runFor(61000); await p.waitForTimeout(600); s = await see(p); ok(/second post/.test(s.items[0]), 'closing it lets the new post in' + w);
    ok(p.errs.length === 0, 'no script errors ' + p.errs.join(' | ') + w); await p.ctx.close();
    const q = await open(Date.parse(T0.items[0].d) + 2.5 * 864e5, T0); s = await see(q); ok(s.items.findIndex(x => /^(Graded|Cabinet)\|/.test(x)) === 12, 'quiet weekend: the newest 12, each with its date' + w); await q.ctx.close();
  }
  console.log(`TICKER LIVE: ${n - bad} of ${n} checks passed`); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
