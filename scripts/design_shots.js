// Where You Stand: screenshots of the main screens, for design review (test branch only).
//   PW=... node scripts/design_shots.js ROOT OUTDIR
const fs = require('fs'), path = require('path'), http = require('http');
const { chromium } = require(process.env.PW || 'playwright');
const ROOT = path.resolve(process.argv[2] || '.'), OUT = path.resolve(process.argv[3] || 'shots');
fs.mkdirSync(OUT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json' };
const srv = http.createServer((req, rsp) => {
  let u = decodeURIComponent(req.url.split('?')[0]); if (u.endsWith('/')) u += 'index.html';
  const f = path.join(ROOT, u); if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { rsp.writeHead(404); return rsp.end(); }
  rsp.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(rsp);
}).listen(0, '127.0.0.1', async () => {
  const port = srv.address().port, base = 'http://127.0.0.1:' + port;
  const b = await chromium.launch();
  const jobs = [
    ['home-phone', '/', 430, 932, false],
    ['home-phone-full', '/', 430, 932, true],
    ['home-desktop', '/', 1366, 900, false],
    ['home-desktop-full', '/', 1366, 900, true],
    ['about-phone', '/about.html', 430, 932, true],
    ['zip-phone', '/?zip=90012', 430, 932, true],
    ['quiz-phone', '/?quiz=1', 430, 932, false, true],
  ];
  for (const f of fs.existsSync(path.join(ROOT, 'design-ads')) ? fs.readdirSync(path.join(ROOT, 'design-ads')).filter(f => f.endsWith('.html')) : [])
    jobs.push(['ad-' + f.replace('.html', ''), '/design-ads/' + f, 1080, f.startsWith('story') ? 1920 : 1350, false, false, 1]);
  for (const [name, url, w, h, full, onb, dpr] of jobs) {
    const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dpr || (full ? 1 : 2) });
    if (!onb) await ctx.addInitScript(() => { try { localStorage.setItem('wysOnbSeen', '2026-12-11'); } catch (e) {} });
    const p = await ctx.newPage(); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 160)));
    try {
      await p.goto(base + url, { waitUntil: 'load', timeout: 60000 }); await p.waitForTimeout(6000);
      await p.screenshot({ path: path.join(OUT, name + '.png'), fullPage: full });
      console.log('ok', name, errs.length ? 'errors: ' + errs.join(' | ') : '');
    } catch (e) { console.log('FAIL', name, String(e).slice(0, 200)); }
    await ctx.close();
  }
  await b.close(); srv.close();
});
