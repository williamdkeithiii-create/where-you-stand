// Live check of the administration bar on https://whereyoustand.app (public since Will's yes, Dec 15)
// 1. Waits until the live page reads data/grades.json. 2. A public visitor sees the bar, items and grade, and no tester
// notes or paid test panel. 3. The tester link adds the tester notes. 4. It stays on for that device on the next visit.
const { chromium } = require(process.env.PW); const fs = require('fs');
const BASE = 'https://whereyoustand.app/';
(async () => {
  let live = false;
  for (let i = 0; i < 30 && !live; i++) { try { const r = await fetch(BASE + '?nc=' + Date.now()); live = (await r.text()).includes('data/grades.json'); } catch (_) {} if (!live) await new Promise(r => setTimeout(r, 20000)); }
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  ok(live, 'live page has the new version');
  const look = p => p.evaluate(() => { const s = document.getElementById('wysAdmin'), bar = document.getElementById('wysAdminBar'); return { on: !!s || !!bar, top: bar ? Math.round(bar.getBoundingClientRect().top + scrollY) : 9999, tick: document.querySelectorAll('#abRun .ab-i:not(.ab-dup)').length, g: (document.getElementById('abG') || {}).textContent || '', notes: !!document.getElementById('adFbGo') }; });
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width;
    let c = await b.newContext({ viewport: vp }); let p = await c.newPage();
    await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(6000); let r = await look(p);
    ok(r.on && r.top < 320 && r.tick > 0 && r.g.trim() === 'C' && !r.notes && !(await p.evaluate(() => !!document.getElementById('abTry'))), `public visitor sees the bar (${r.tick} items, grade ${r.g.trim()}) and no tester or paid parts` + w);
    fs.mkdirSync('test-shots', { recursive: true }); await p.screenshot({ path: `test-shots/live-public-${vp.width}.png` });
    await c.close();
    c = await b.newContext({ viewport: vp }); p = await c.newPage();
    await p.goto(BASE + '?tester=wys-test-7k2', { waitUntil: 'load' }); await p.waitForTimeout(8000); r = await look(p);
    ok(r.on && r.top < 320 && r.tick > 0 && r.g.trim() === 'C' && r.notes, `tester link shows the bar at the top (${r.top}px down, ${r.tick} actions, grade ${r.g.trim()}, notes box ${r.notes})` + w);
    await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(6000); r = await look(p);
    ok(r.on, 'stays on for that device on the next visit' + w);
    await p.evaluate(() => scrollTo(0, 0));
    await p.screenshot({ path: `test-shots/live-tester-${vp.width}.png` }); await c.close();
  }
  console.log(`${n - bad} of ${n} live checks passed`); await b.close(); process.exit(bad ? 1 : 0);
})();
