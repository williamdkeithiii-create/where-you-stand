// Where You Stand: website Home check in a real browser, on a phone-size screen.
//   node scripts/test_home_web.js ROOT [rounds]
// For several ZIPs: Congress cards, Your state (governor + state lawmakers), Your city (pick a city, see the mayor),
// the resigned label, the save line, and no script errors. Runs every ZIP `rounds` times (default 3).
// Prints small JPEG screenshots into the log between =====SHOT name BEGIN/END lines (base64).
const fs = require('fs'), path = require('path'), http = require('http');
const { chromium } = require(process.env.PW || 'playwright');
const ROOT = path.resolve(process.argv[2] || '.');
const ROUNDS = +(process.argv[3] || 3);
let fails = 0, passes = 0;
const ok = (c, w) => { if (c) passes++; else fails++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };

function serve(dir) {
  return new Promise(res => {
    const s = http.createServer((req, rsp) => {
      let u = decodeURIComponent(req.url.split('?')[0]); if (u === '/') u = '/index.html';
      const f = path.join(dir, u); if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { rsp.writeHead(404); return rsp.end(); }
      rsp.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(rsp);
    }).listen(0, '127.0.0.1', () => res(s));
  });
}

// zip, a city to pick (or null), whether state lawmakers are expected
const CASES = [
  ['90012', 'Los Angeles|CA', true],   // Los Angeles: resigned House member, Assembly
  ['10001', 'New York|NY', true],      // New York City: Assembly
  ['68508', 'Omaha|NE', true],         // Nebraska: one-house legislature
  ['20001', 'Washington|DC', false],   // Washington, DC: no state legislature or governor
  ['99501', null, true],               // Anchorage, Alaska
];

async function one(browser, port, zip, city, wantLeg, round) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  const p = await ctx.newPage();
  await p.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());   // no outside requests
  const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  const url = 'http://127.0.0.1:' + port + '/';
  await p.goto(url, { waitUntil: 'load' }); await p.waitForTimeout(300);
  const g = await p.evaluate(async z => { const h = zipLook(await loadZip(), z); return h && h.CD ? h.CD[0] : null; }, zip);
  ok(!!g, `${zip}: ZIP lookup finds a district (${g})`);
  if (!g) { await ctx.close(); return; }
  const st = await p.evaluate(g => { const id = g.slice(0, 2); const s = STATES.find(x => x.id === id); return s ? ABBR[s.n] : null; }, g);
  await p.evaluate(([zip, g, st, city]) => {
    localStorage.setItem('wysProfile', JSON.stringify({ v: 1, zip, g, st, issues: [], follows: [], alerts: true, seen: {}, done: true }));
    localStorage.setItem('wysOnbSeen', '1');
    if (city) localStorage.setItem('wysHomeCity', city); else localStorage.removeItem('wysHomeCity');
  }, [zip, g, st, city]);
  await p.goto(url, { waitUntil: 'load' }); await p.waitForTimeout(1200);
  const r = await p.evaluate(() => {
    const H = document.getElementById('wysHome'); const t = H ? H.innerText : '';
    const secs = [...(H ? H.querySelectorAll('.wh-sec') : [])].map(x => x.textContent);
    const stCards = H ? H.querySelectorAll('.wh-sec + .wh-reps .wh-st').length : 0;
    return { t, secs, stCards, gov: !!(H && H.querySelector('.wh-gov')), sel: !!document.getElementById('whCity'),
      reps: H ? H.querySelectorAll('.wh-rep[data-rep]').length : 0 };
  });
  ok(r.reps >= 1, `${zip}: Congress cards on Home (${r.reps})`);
  if (st !== 'DC') { ok(r.secs.includes('Your state'), `${zip}: Your state shows`); ok(r.gov, `${zip}: governor card is under Your state`); }
  else ok(!r.secs.includes('Your state'), `${zip}: no Your state for DC`);
  if (wantLeg) ok(r.stCards >= 1, `${zip}: state lawmakers listed (${r.stCards})`);
  ok(r.secs.includes('Your city'), `${zip}: Your city shows`);
  if (city) {
    ok(r.sel, `${zip}: city picker shows`);
    ok(/Mayor of /.test(r.t), `${zip}: mayor card for the picked city`);
    ok(/Grade coming/.test(r.t), `${zip}: "Grade coming" on state and city cards`);
  }
  if (zip === '90012') ok(/Resigned Dec 3, 2026 · grade covers time in office · seat open/.test(r.t), `${zip}: resigned label reads the new wording`);
  // the picker works by hand too: choose "Somewhere else", then the city again
  if (city && r.sel) {
    await p.selectOption('#whCity', '-'); await p.waitForTimeout(150);
    const t1 = await p.evaluate(() => document.getElementById('wysHome').innerText);
    ok(!/Mayor of /.test(t1), `${zip}: "Somewhere else" hides the mayor`);
    await p.selectOption('#whCity', city); await p.waitForTimeout(150);
    const t2 = await p.evaluate(() => document.getElementById('wysHome').innerText);
    ok(/Mayor of /.test(t2), `${zip}: picking the city again shows the mayor`);
  }
  ok(errs.length === 0, `${zip}: no script errors${errs.length ? ' (' + errs.join(' | ') + ')' : ''}`);
  if (round === 1) {
    const sh = await p.screenshot({ type: 'jpeg', quality: 45, fullPage: true, clip: undefined });
    console.log(`=====SHOT home-${zip} BEGIN`); const b = sh.toString('base64'); for (let i = 0; i < b.length; i += 76) console.log(b.slice(i, i + 76)); console.log(`=====SHOT home-${zip} END`);
  }
  await ctx.close();
}

(async () => {
  const s = await serve(ROOT); const port = s.address().port;
  const browser = await chromium.launch();
  // the save line on the profile screen (no account wording outside a Claude page)
  {
    const ctx = await browser.newContext(); const p = await ctx.newPage();
    await p.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
    await p.goto('http://127.0.0.1:' + port + '/', { waitUntil: 'load' });
    const src = await p.content();
    ok(/Saved only in this browser\. Nobody else can see it\./.test(src), 'save line: browser wording present');
    ok(/Saved only on this phone\. Nobody else can see it\./.test(src), 'save line: phone wording present');
    await ctx.close();
  }
  for (let round = 1; round <= ROUNDS; round++) {
    console.log(`--- round ${round} of ${ROUNDS}`);
    for (const [zip, city, leg] of CASES) await one(browser, port, zip, city, leg, round);
  }
  await browser.close(); s.close();
  console.log(`\n${passes} passed, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
