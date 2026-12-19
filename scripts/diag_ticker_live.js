// Diagnosis: does the administration ticker move on the live site, as a public visitor and inside the app (?source=app)?
// Chromium and WebKit (iPhone), with touch. Prints what it sees; saves screenshots. Read only.
const pw = require(process.env.PW); const fs = require('fs');
const BASE = process.env.BASE || 'https://whereyoustand.app/';
(async () => {
  fs.mkdirSync('test-shots', { recursive: true });
  for (const [name, type, dev] of [['chromium-desktop', 'chromium', null], ['webkit-iphone', 'webkit', 'iPhone 13'], ['chromium-iphone', 'chromium', 'iPhone 13']]) {
    for (const q of ['', '?source=app']) {
      const b = await pw[type].launch(); const opts = dev ? { ...pw.devices[dev] } : { viewport: { width: 1280, height: 900 } };
      const c = await b.newContext(opts); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
      await p.goto(BASE + q, { waitUntil: 'load' }); await p.waitForTimeout(9000);
      const look = () => p.evaluate(() => { const r = document.getElementById('abRun'), tm = document.getElementById('abTm'), bar = document.getElementById('wysAdminBar');
        const cs = r ? getComputedStyle(r) : null;
        return { bar: !!bar, vis: bar ? bar.offsetParent !== null : false, items: document.querySelectorAll('#abRun .ab-i:not(.ab-dup)').length, dups: document.querySelectorAll('#abRun .ab-dup').length,
          tmClass: tm ? tm.className : '', anim: cs ? cs.animationName : '', dur: cs ? cs.animationDuration : '', play: cs ? cs.animationPlayState : '', x: cs ? new DOMMatrix(cs.transform).m41 : null,
          w: r ? r.scrollWidth : 0, tmw: tm ? tm.clientWidth : 0, rm: matchMedia('(prefers-reduced-motion: reduce)').matches, hover: matchMedia('(hover:hover)').matches,
          text: r ? r.textContent.slice(0, 160) : '' }; });
      const a = await look(); await p.waitForTimeout(2000); const b2 = await look();
      console.log(`== ${name} ${q || '(site)'}\n   first: ${JSON.stringify(a)}\n   2s later x=${b2.x} play=${b2.play} class=${b2.tmClass}\n   moving=${Math.abs((b2.x || 0) - (a.x || 0)) > 2} errors=${errs.join(' | ')}`);
      // tap somewhere else on the page, then scroll, as a phone user would
      if (dev) { await p.tap('h1, header, body').catch(() => {}); await p.waitForTimeout(3000); const c1 = await look(); await p.waitForTimeout(2000); const c2 = await look();
        console.log(`   after a tap elsewhere: moving=${Math.abs((c2.x || 0) - (c1.x || 0)) > 2} class=${c2.tmClass} play=${c2.play}`);
        await p.mouse.wheel(0, 600).catch(() => {}); await p.evaluate(() => scrollBy(0, 600)); await p.waitForTimeout(1500); const d1 = await look(); await p.waitForTimeout(2000); const d2 = await look();
        console.log(`   after scrolling: moving=${Math.abs((d2.x || 0) - (d1.x || 0)) > 2} class=${d2.tmClass} play=${d2.play}`);
        const t = await p.$('#abRun .ab-i'); if (t) { await t.tap().catch(() => {}); await p.waitForTimeout(800); await p.evaluate(() => { const x = document.querySelector('#abCard .ab-x'); if (x) x.click(); }); await p.waitForTimeout(3500);
          const e1 = await look(); await p.waitForTimeout(2000); const e2 = await look(); console.log(`   after opening and closing a card: moving=${Math.abs((e2.x || 0) - (e1.x || 0)) > 2} class=${e2.tmClass} play=${e2.play}`); } }
      await p.evaluate(() => scrollTo(0, 0)); await p.screenshot({ path: `test-shots/diag-${name}${q ? '-app' : ''}.png` });
      await b.close();
    }
  }
})();
