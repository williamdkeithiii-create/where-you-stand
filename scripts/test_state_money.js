// Test branch: state campaign money shows on state lawmaker cards and governor report cards.
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8765);
(async () => {
  const b = await chromium.launch(); let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const p = await b.newPage({ viewport: vp }); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8765'), r => r.abort());
    await p.goto('http://localhost:8765/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    const keys = { IL: 'U17057', TX: 'L48002', MN: 'L2721A', CA: 'L06001', NY: 'U36046', PA: 'L42001', WA: 'U53001', MI: 'U26001', CO: 'U08001', FL: 'L12001', GA: 'L13001', NC: 'L37001' };
    for (const [st, k] of Object.entries(keys)) {
      const r = await p.evaluate(async k => { const nm = (LEGN[k] || '').split(';')[0]; if (!nm || /vacant/i.test(nm)) return { skip: nm };
        const d = legCard(k, nm, 'test', ''); document.body.appendChild(d); const btn = d.querySelector('.mx'); if (!btn) return { nobtn: 1 };
        btn.click(); for (let i = 0; i < 40 && /Loading/.test(d.querySelector('.mxd').textContent); i++) await new Promise(r => setTimeout(r, 100));
        const t = d.querySelector('.mxd').textContent; d.remove(); return { nm, t, paid: btn.parentElement.dataset.tier }; }, k);
      if (r.skip !== undefined) { console.log('  skip ' + st + ' ' + k + ' ' + r.skip); continue; }
      ok(!r.nobtn && r.paid === 'paid' && /Raised since|No campaign filings matched/.test(r.t) && /Individual donors are not listed/.test(r.t), st + ' ' + k + ' ' + r.nm + ': ' + (r.t || '').replace(/\s+/g, ' ').slice(0, 140));
    }
    const nb = await p.evaluate(() => { const d = legCard('L32001', 'X', 't', ''); return !!d.querySelector('.mx'); });
    ok(!nb, 'states without data show no money button (Nevada)');
    const g = await p.evaluate(async () => { const s = document.getElementById('rcState'); s.value = 'Illinois'; s.dispatchEvent(new Event('change'));
      const btn = document.querySelector('#rcOut .mx'); if (!btn) return 'no button'; btn.click();
      for (let i = 0; i < 40 && /Loading/.test(document.querySelector('#rcOut .mxd').textContent); i++) await new Promise(r => setTimeout(r, 100));
      return document.querySelector('#rcOut .mxd').textContent.replace(/\s+/g, ' ').slice(0, 200); });
    ok(/Raised since/.test(g), 'governor report card (Illinois): ' + g);
    const ov = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1); ok(ov, 'no sideways scroll at ' + vp.width);
    ok(errs.length === 0, 'no script errors at ' + vp.width + ' (' + errs.join(' | ') + ')');
    await p.close();
  }
  // privacy: no person-looking names in any page file
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
