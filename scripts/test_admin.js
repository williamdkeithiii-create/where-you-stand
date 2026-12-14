// The administration section (data/admin*.json): ticker, Said vs. Done grade, interview checks, moments.
// Checks: shows only for testers (tester link turns it on, tester=off turns it off), others see no change; tester notes
// open an email with the answers; grade letter matches the published rule; held interviews show no letter; clips say
// "Not graded"; all links https; no sideways scroll; no script errors; other grades on the page unchanged with or
// without this section; a missing ticker file or admin file shows a message instead of breaking the page; a new
// president shows "Grade coming"; reduced motion stops the crawl. Saves screenshots to test-shots/.
// Run: PW=<path to playwright> node scripts/test_admin.js
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd(); const PORT = 8767;
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const A = JSON.parse(fs.readFileSync('data/admin.json', 'utf8')); const T = JSON.parse(fs.readFileSync('data/admin_ticker.json', 'utf8'));
const PTS = { 'Kept': 1, 'Blocked': 1, 'Partly kept': .5, 'Broken': 0, 'No action found': 0 };
const t = A.president.promises.filter(p => p.rating in PTS); const pct = Math.round(100 * t.reduce((s, p) => s + PTS[p.rating], 0) / t.length);
const letter = pct >= 90 ? 'A' : pct >= 80 ? 'B' : pct >= 70 ? 'C' : pct >= 60 ? 'D' : 'F';
fs.mkdirSync('test-shots', { recursive: true });
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  async function page(vp, opts = {}) {
    const p = await b.newPage({ viewport: vp, reducedMotion: opts.reduce ? 'reduce' : 'no-preference' }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:' + PORT), r => r.abort());
    for (const [f, body] of Object.entries(opts.files || {})) await p.route('**/data/' + f, r => body === null ? r.fulfill({ status: 404, body: '' }) : r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) }));
    await p.goto('http://localhost:' + PORT + '/', { waitUntil: 'load' });
    await p.evaluate(tester => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); if (tester) localStorage.setItem('wysTester', '1'); }, opts.tester !== false);
    await p.goto('http://localhost:' + PORT + '/' + (opts.query || ''), { waitUntil: 'load' });
    await p.waitForTimeout(3000); p.errs = errs; return p;
  }
  const info = p => p.evaluate(() => { const s = document.getElementById('wysAdmin'); const box = document.getElementById('adBox');
    return { exists: !!s, visible: !!s && s.offsetParent !== null, text: box ? box.textContent.replace(/\s+/g, ' ') : '', grades: [...document.querySelectorAll('#adBox .ad-g')].map(x => x.textContent.trim()),
      tick: document.querySelectorAll('#adBox .ad-tk a').length, links: box ? [...box.querySelectorAll('a')].map(a => a.href) : [], share: document.querySelectorAll('#adBox .ad-sh').length,
      anim: (() => { const r = document.querySelector('#adBox .ad-run'); return r ? getComputedStyle(r).animationName : ''; })(),
      other: [...document.querySelectorAll('#officials .pct, .rc-grade, .wh-my')].map(x => x.textContent.trim()).join('|') }; });
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width;
    let p = await page(vp); let r = await info(p);
    ok(r.exists && r.visible, 'The administration section shows' + w);
    ok(r.tick === Math.min(40, T.items.length), `ticker crawl shows ${r.tick} official actions` + w);
    ok(r.grades[0] === letter, `Said vs. Done letter is ${r.grades[0]}, rule says ${letter} (${pct})` + w);
    ok(r.text.includes(pct + ' of 100'), 'score shows ' + pct + ' of 100' + w);
    const held = A.interviews.filter(i => i.status !== 'published').length;
    ok(held === 0 || (r.grades.length === 1 && /Held for a second check/.test(r.text)), 'held interviews show no letter (' + held + ' held)' + w);
    ok(/never changes the Said vs\. Done grade/.test(r.text), 'page says interview score never changes the grade' + w);
    ok(/never count toward any grade/i.test(r.text) && /Not graded/.test(r.text), 'clips marked Not graded' + w);
    ok(r.share > 0, 'share buttons on clips' + w);
    ok(r.links.length > 20 && r.links.every(h => h.startsWith('https://')), `all ${r.links.length} links are https` + w);
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'no sideways scroll' + w);
    ok(p.errs.length === 0, 'no script errors (' + p.errs.join(' | ') + ')' + w);
    await p.evaluate(() => document.getElementById('wysAdmin').scrollIntoView());
    await p.screenshot({ path: `test-shots/admin-${vp.width}.png` });
    await p.evaluate(() => document.querySelectorAll('#wysAdmin details').forEach(d => d.open = true));
    await p.screenshot({ path: `test-shots/admin-${vp.width}-open.png`, fullPage: false });
    // Tester notes: three questions, Send opens an email to the team with the answers filled in
    ok(await p.evaluate(() => document.querySelectorAll('#adFb textarea').length === 3 && /Test version/.test(document.getElementById('wysAdmin').textContent)), 'test version label and 3 tester questions show' + w);
    await p.fill('#adQ1', 'Ticker date looks off'); await p.fill('#adQ3', 'No'); await p.click('#adFbGo').catch(() => {});
    const href = await p.evaluate(() => document.getElementById('adFbGo').getAttribute('data-href') || '');
    ok(href.startsWith('mailto:current.hue83@gmail.com?') && decodeURIComponent(href).includes('Ticker date looks off') && decodeURIComponent(href).includes('(no answer)'), 'Send to the team fills an email with the answers' + w);
    const otherWith = r.other; await p.close();
    // Only testers see it: no tester flag, no section, every other grade the same
    p = await page(vp, { tester: false }); r = await info(p);
    ok(!r.exists && r.other === otherWith && p.errs.length === 0, 'visitors who are not testers see no change' + w); await p.close();
    p = await page(vp, { tester: false, query: '?tester=wys-test-7k2' }); r = await info(p);
    ok(r.exists && r.visible && await p.evaluate(() => localStorage.getItem('wysTester') === '1'), 'tester link turns the section on for that device' + w); await p.close();
    p = await page(vp, { query: '?tester=off' }); r = await info(p);
    ok(!r.exists, 'tester=off turns it back off' + w); await p.close();
    // Other grades on the page are the same when this section's files are missing
    p = await page(vp, { files: { 'admin.json': null, 'admin_ticker.json': null, 'admin_moments.json': null } }); r = await info(p);
    ok(r.other === otherWith, 'every other grade on the page unchanged without this section' + w);
    ok(/could not load/.test(r.text), 'missing files show a message, not a broken page' + w);
    ok(await p.evaluate(() => !!document.getElementById('adFbGo')), 'tester notes still work when files are missing' + w);
    ok(p.errs.length === 0, 'no script errors when files are missing' + w); await p.close();
    p = await page(vp, { files: { 'admin_ticker.json': null } }); r = await info(p);
    ok(/ticker could not load/.test(r.text) && r.grades[0] === letter, 'missing ticker keeps the grade showing' + w); await p.close();
    p = await page(vp, { files: { 'admin_ticker.json': Object.assign({}, T, { new_administration: true }) } }); r = await info(p);
    ok(/Grade coming/.test(r.text) && !r.grades.length, 'new president shows Grade coming, no old letter' + w); await p.close();
    p = await page(vp, { reduce: true }); r = await info(p);
    ok(r.anim === 'none', 'reduced motion stops the crawl' + w); await p.close();
  }
  console.log(`${n - bad} of ${n} checks passed`); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
