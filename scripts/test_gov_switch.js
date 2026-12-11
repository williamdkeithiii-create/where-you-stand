// Where You Stand: rehearsal of the governor switch (Jan 2027) in a real browser with a simulated clock.
//   node scripts/test_gov_switch.js ROOT
// 1. Fixture run: a made-up list (a new governor, a re-elected one, an uncertified winner) checks the switch logic.
// 2. Real run: the page's own GOV_NEXT list, one minute before and one minute after each state's start time.
// Checks GOVS (map list and resources), the report-card picker, the My reps governor grade, and that no script errors.
const fs = require('fs'), path = require('path'), http = require('http');
const { chromium } = require(process.env.PW || 'playwright');
const ROOT = path.resolve(process.argv[2] || '.');
let fails = 0, passes = 0;
const ok = (c, w) => { if (c) passes++; else fails++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };

function serve(dir, page) {
  return new Promise(res => {
    const s = http.createServer((req, rsp) => {
      let u = decodeURIComponent(req.url.split('?')[0]); if (u === '/') u = '/index.html';
      if (u === '/index.html' && page) { rsp.writeHead(200, { 'content-type': 'text/html' }); return rsp.end(page); }
      const f = path.join(dir, u); if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { rsp.writeHead(404); return rsp.end(); }
      rsp.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(rsp);
    }).listen(0, '127.0.0.1', () => res(s));
  });
}

async function look(browser, port, when, states) {
  const ctx = await browser.newContext(); const p = await ctx.newPage();
  await p.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());   // no outside requests
  await p.clock.setFixedTime(new Date(when));
  const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await p.goto('http://127.0.0.1:' + port + '/', { waitUntil: 'load' }); await p.waitForTimeout(400);
  const r = await p.evaluate(sts => {
    const NM = NAME_BY_ABBR, out = {};
    sts.forEach(st => {
      const g = GOVS.find(x => x.st === st);
      const s = STATES.find(x => x.n === NM[st]); const lst = s && BY[s.id] ? BY[s.id].list : [];
      const sel = document.getElementById('rcState'), o = document.getElementById('rcOut'); let card = '';
      if (sel && o) { sel.value = NM[st]; sel.dispatchEvent(new Event('change')); card = o.textContent; }
      const wg = (window.WYS_GOV || []).find(x => x.st === NM[st]);
      out[st] = { gov: g && g.governor, map: lst[0] && lst[0].name, card, graded: wg ? wg.name : null };
    });
    return { out, now: new Date().toISOString() };
  }, states);
  await ctx.close(); return { ...r, errs };
}

(async () => {
  const browser = await chromium.launch();
  const real = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
  const m = real.match(/const GOV_NEXT = (.*?);\/\*GOV-NEXT-END\*\//s); ok(!!m, 'page has the GOV_NEXT slot');
  const list = JSON.parse(m[1]);

  // ---- 1. fixture
  console.log('Fixture run');
  const fx = [{ st: 'AZ', name: 'Test Newcomer', at: '2027-01-05T19:00:00Z', tz: 'America/Phoenix', certified: true },
              { st: 'NY', name: 'Kathy Hochul', at: '2027-01-01T05:00:00Z', tz: 'America/New_York', certified: true },
              { st: 'KS', name: 'Test Uncertified', at: '2027-01-11T18:00:00Z', tz: 'America/Chicago', certified: false }];
  const fpage = real.replace(m[0], 'const GOV_NEXT = ' + JSON.stringify(fx) + ';/*GOV-NEXT-END*/');
  let srv = await serve(ROOT, fpage), port = srv.address().port;
  let a = await look(browser, port, '2027-01-05T18:59:00Z', ['AZ', 'NY', 'KS']);
  ok(a.errs.length === 0, 'no script errors one minute before (' + a.errs.join(' | ') + ')');
  ok(a.out.AZ.gov === 'Katie Hobbs' && a.out.AZ.map === 'Katie Hobbs', 'AZ still shows Katie Hobbs one minute before');
  ok(a.out.AZ.graded === 'Katie Hobbs' && /Katie Hobbs/.test(a.out.AZ.card) && /Grade [A-F]/.test(a.out.AZ.card), 'AZ report card still shows Hobbs\'s grade');
  a = await look(browser, port, '2027-01-05T19:01:00Z', ['AZ', 'NY', 'KS']);
  ok(a.errs.length === 0, 'no script errors one minute after (' + a.errs.join(' | ') + ')');
  ok(a.out.AZ.gov === 'Test Newcomer' && a.out.AZ.map === 'Test Newcomer', 'AZ map and lists switch to the new governor');
  ok(a.out.AZ.graded === null, 'Hobbs\'s grade no longer shows for Arizona (My reps)');
  ok(/Test Newcomer/.test(a.out.AZ.card) && /Grade coming/.test(a.out.AZ.card) && /January 5, 2027/.test(a.out.AZ.card), 'AZ report card says Grade coming for the new governor, with the date');
  ok(a.out.NY.gov === 'Kathy Hochul' && a.out.NY.graded === 'Kathy Hochul', 'a re-elected governor keeps the name and grade');
  a = await look(browser, port, '2027-01-12T00:00:00Z', ['KS']);
  ok(a.out.KS.gov === 'Laura Kelly', 'an uncertified winner never switches, even after the start time');
  srv.close();

  // ---- 2. real list
  console.log('Real run: ' + list.length + ' states');
  srv = await serve(ROOT, null); port = srv.address().port;
  const sts = list.map(x => x.st);
  a = await look(browser, port, new Date().toISOString(), sts);
  ok(a.errs.length === 0, 'page loads today with no script errors');
  for (const x of list) {
    const t = Date.parse(x.at);
    const b = await look(browser, port, new Date(t - 60000).toISOString(), [x.st]);
    const c = await look(browser, port, new Date(t + 60000).toISOString(), [x.st]);
    const before = b.out[x.st], after = c.out[x.st];
    ok(b.errs.length === 0 && c.errs.length === 0, x.st + ': no script errors around ' + x.at);
    if (!x.certified) { ok(after.gov === before.gov, x.st + ': not certified yet, so nothing changes'); continue; }
    ok(before.gov !== x.name || before.gov === after.gov, x.st + ': one minute before, the outgoing governor still shows (' + before.gov + ')');
    ok(after.gov === x.name && after.map === x.name, x.st + ': one minute after, ' + x.name + ' shows on the map and lists');
    if (before.gov !== x.name) ok(after.graded === null && /Grade coming/.test(after.card) && after.card.includes(x.name), x.st + ': report card says Grade coming for ' + x.name);
  }
  a = await look(browser, port, '2027-01-21T12:00:00Z', sts);
  ok(a.errs.length === 0 && list.filter(x => x.certified).every(x => a.out[x.st].gov === x.name), 'Jan 21: every certified incoming governor shows');
  srv.close(); await browser.close();
  console.log(JSON.stringify({ passed: passes, failed: fails }));
  process.exit(fails ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
