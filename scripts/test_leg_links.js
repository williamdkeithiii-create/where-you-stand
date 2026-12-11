// Test branch (leg-links): state lawmaker cards show an https official link, one card per state that got new links.
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
let picks = {}; try { const L = JSON.parse(fs.readFileSync(path.join(root, 'data', 'leg_links.json'), 'utf8')).links || {};
  for (const [k, rows] of Object.entries(L)) { const st = k.slice(1, 3); if (!picks[st] && rows.length) picks[st] = [k, rows[0].n]; } } catch (e) { console.log('no data/leg_links.json'); }
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8766);
(async () => {
  const b = await chromium.launch(); let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const app = JSON.parse(fs.readFileSync(path.join(root, 'data', 'app.json'), 'utf8')).leg;
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const p = await b.newPage({ viewport: vp }); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8766'), r => r.abort());
    await p.goto('http://localhost:8766/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    for (const [st, [k, nm]] of Object.entries(picks)) {
      const r = await p.evaluate(([k, nm]) => { const d = legCard(k, nm, 'State lawmaker', ''); document.body.appendChild(d);
        const a = [...d.querySelectorAll('a')].find(x => /Official (page|member list)/.test(x.textContent)); const w = d.scrollWidth <= d.clientWidth + 1;
        const o = { href: a ? a.href : '', txt: a ? a.textContent : '', fits: w, tag: (d.querySelector('.tag') || {}).textContent }; d.remove(); return o; }, [k, nm]);
      const row = (app[k] || []).find(x => x[0] === nm) || [];
      ok(/^https:\/\//.test(r.href) && r.href === row[2], st + ' ' + k + ' ' + nm + ': ' + r.txt + ' ' + r.href + ' (app.json same: ' + (r.href === row[2]) + ', party tag "' + r.tag + '")');
    }
    const ov = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1); ok(ov, 'no sideways scroll at ' + vp.width);
    ok(errs.length === 0, 'no script errors at ' + vp.width + ' (' + errs.join(' | ') + ')');
    await p.close();
  }
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
