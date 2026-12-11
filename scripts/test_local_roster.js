// City council and county board names show in the officials list for a picked city (data/local/roster.json).
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8765);
(async () => {
  const b = await chromium.launch(); let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const R = JSON.parse(fs.readFileSync('data/local/roster.json', 'utf8'));
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const p = await b.newPage({ viewport: vp }); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8765'), r => r.abort());
    await p.goto('http://localhost:8765/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    let shown = 0, cities = 0;
    for (const k of Object.keys(R)) {
      const x = R[k]; if (k === 'Los Angeles|CA') continue; cities++;
      const r = await p.evaluate(async k => { pickCity(k); for (let i = 0; i < 30 && !document.querySelector('.lroster'); i++) await new Promise(r => setTimeout(r, 100));
        return [...document.querySelectorAll('.lroster')].map(d => d.textContent.replace(/\s+/g, ' ').slice(0, 160)); }, k);
      const want = (x.council.length ? 1 : 0) + (x.county && x.county.board.length ? 1 : 0);
      if (r.length >= want) shown++; else ok(false, k + ' expected ' + want + ' lists, got ' + r.length);
      if (['Chicago|IL', 'Seattle|WA', 'Indianapolis|IN'].includes(k)) console.log('  info ' + k + ': ' + JSON.stringify(r));
    }
    ok(shown === cities, `city and county lists shown for ${shown} of ${cities} cities`);
    const more = await p.evaluate(() => { pickCity('Chicago|IL'); return new Promise(res => setTimeout(() => { const d = document.querySelector('.lroster'); const b = d && d.querySelector('.lmb'); if (!b) return res('no button'); b.click(); res(d.querySelectorAll('li').length + ' ' + getComputedStyle(d.querySelector('.lmore')).display); }, 800)); });
    ok(/^50 block$/.test(more), 'Show all opens the full Chicago list: ' + more);
    const http_ = await p.evaluate(() => [...document.querySelectorAll('.lroster a')].filter(a => !a.href.startsWith('https://')).length); ok(http_ === 0, 'all list links are https');
    const ov = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1); ok(ov, 'no sideways scroll at ' + vp.width);
    ok(errs.length === 0, 'no script errors at ' + vp.width + ' (' + errs.join(' | ') + ')');
    await p.close();
  }
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
