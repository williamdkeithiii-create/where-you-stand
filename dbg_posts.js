const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const PORT = 8779; const srv = http.createServer((q, s) => { let f = path.join(process.cwd(), decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : f.endsWith('.js') ? 'text/javascript' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const BASE = 'http://localhost:' + PORT + '/';
(async () => { const b = await chromium.launch(); const c = await b.newContext({ viewport: { width: 1280, height: 900 } }); const p = await c.newPage();
  const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 300))); p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 200)); });
  await p.route(u => !u.href.startsWith(BASE), r => r.abort());
  await p.goto(BASE, { waitUntil: 'load' });
  await p.evaluate(() => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); localStorage.setItem('wysMember', 'test'); });
  await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(5000);
  await p.evaluate(() => { const t = document.getElementById('cgTick'); if (t) t.scrollIntoView(); });
  for (const t of [5000, 10000, 20000]) { await p.waitForTimeout(t === 5000 ? 5000 : 5000 * (t / 10000));
    const r = await p.evaluate(() => { const T = document.getElementById('cgTick'); return { t: Date.now(), xpErr: window.__xpErr, xpMsg: window.__xpMsg, filedb: !!window.WYS_FILEDB, tick: !!T, hidden: T && T.hidden, items: T ? T.querySelectorAll('.cg-ti').length : -1, html: T ? T.innerHTML.slice(0, 300) : '' }; });
    console.log('after', t, JSON.stringify(r)); }
  console.log('errors', JSON.stringify(errs.slice(0, 10))); await b.close(); srv.close(); })();
