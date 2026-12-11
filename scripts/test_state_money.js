// State campaign money: Florida is the only state turned on. Checks the panel on Florida lawmaker cards,
// that no other state shows a money button, privacy of listed donors, and that the app and the site read the same data.
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };

// ---- file checks (no browser) ----
const pageDir = path.join(root, 'data/state_money/page');
const files = fs.readdirSync(pageDir).filter(f => f.endsWith('.json'));
ok(files.length === 1 && files[0] === 'FL.json', 'only Florida page data is present (' + files.join(', ') + ')');
const FL = JSON.parse(fs.readFileSync(path.join(pageDir, 'FL.json'), 'utf8'));
ok(FL.st === 'FL' && /^https:\/\/dos\.fl\.gov\//.test(FL.src) && FL.from === '2025-01-01' && /^\d{4}-\d\d-\d\d$/.test(FL.through), 'Florida file: official source, dates ' + FL.from + ' to ' + FL.through);
const keys = Object.keys(FL.by);
ok(keys.length > 100 && keys.every(k => /^[UL]12\d{3}$/.test(k)), 'Florida file has only Florida seats (' + keys.length + ')');
// privacy: every listed donor must read as an organization; never a person or a one-person practice
const ORG = /\b(PAC|PC|COMMITTEE|COMMITTE|CMTE|COMM|INC|LLC|LLP|LTD|PLLC|PL|PLC|UNION|ASSOCIATION|ASSN|PARTY|CORP|CORPORATION|COMPANY|FUND|COUNCIL|FEDERATION|CLUB|CAUCUS|FOUNDATION|COALITION|INSTITUTE|HOLDINGS|ENTERPRISES|SERVICES|DEMOCRATIC|DEMOCRATS|REPUBLICAN|GOP|INDUSTRIES|SYSTEMS|SOLUTIONS|MANAGEMENT|PROPERTIES|DEVELOPMENT|INVESTMENTS|CONSULTING|HOSPITAL|INSURANCE|INTERNATIONAL|NATIONAL|ASSOCIATES|REALTY|CONSTRUCTION|ENERGY|MEDICAL|PHARMACY|UNIVERSITY|FIREFIGHTERS|FIREPAC|WORKERS|EMPLOYEES|BANK|GROUP|PARTNERS|ALLIANCE|LEAGUE|CENTER|LOCAL|CO|FLORIDA|FLORIDIANS|CONSERVATIVES|FRIENDS OF|LAW FIRM|P\.?A)\b/i;
const PERSONAL = /\b(LAW OFFICES? OF|REVOCABLE|LIVING TRUST|FAMILY TRUST|TRUSTEE|ESTATE OF)\b/i;
let nGroups = 0; const badNames = [];
for (const k of keys) for (const [nm, m] of Object.entries(FL.by[k])) {
  if (!(m.t > 0 && Number.isInteger(m.n) && /^Campaign account of /.test(m.c))) badNames.push('shape ' + k);
  for (const [g, a] of m.g || []) { nGroups++; if (!ORG.test(g) || PERSONAL.test(g) || !(a > 0)) badNames.push(k + ' #' + (m.g.findIndex(x => x[0] === g) + 1)); }
}
ok(badNames.length === 0, 'privacy: all ' + nGroups + ' listed donors read as organizations (problems: ' + badNames.length + ' ' + badNames.slice(0, 5).join(' ') + ')');
ok(!/individuals"\s*:\s*[1-9]/.test(JSON.stringify(FL)), 'no individual-donor amounts or names in the Florida file');
// app and site: the phone app opens the site, so both read data/state_money/page/FL.json; the app's own free file carries no money copy
const appShell = fs.readFileSync(path.join(root, 'app/www/index.html'), 'utf8'); const capCfg = JSON.parse(fs.readFileSync(path.join(root, 'app/capacitor.config.json'), 'utf8'));
ok(/location\.replace\('https:\/\/whereyoustand\.app\//.test(appShell) && /^https:\/\/whereyoustand\.app\//.test(capCfg.server.url), 'phone app loads the website, so app and site show the same Florida money');
const appJson = fs.readFileSync(path.join(root, 'data/app.json'), 'utf8');
ok(!/state_money|Campaign account of|"raised"|"top_groups"/.test(appJson), 'data/app.json (free first screen) holds no second copy of campaign money that could drift');

// ---- browser checks ----
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8765);
(async () => {
  const b = await chromium.launch();
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    console.log('viewport ' + vp.width);
    const p = await b.newPage({ viewport: vp }); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8765'), r => r.abort());
    await p.goto('http://localhost:8765/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    // every Florida lawmaker on the roster: button, paid tier, totals equal to the file, groups equal to the file
    const r = await p.evaluate(async FL => {
      const out = { cards: 0, money: 0, none: 0, wrong: [], sample: [] };
      const fmt = n => '$' + Math.round(n).toLocaleString();
      for (const k of Object.keys(LEGN).filter(k => k.slice(1, 3) === '12')) for (let nm of LEGN[k].split(';')) {
        nm = nm.trim(); if (!nm || /vacant/i.test(nm)) continue; out.cards++;
        const d = legCard(k, nm, 'test', ''); document.body.appendChild(d); const btn = d.querySelector('.mx');
        if (!btn || btn.parentElement.dataset.tier !== 'paid') { out.wrong.push(k + ' no button'); d.remove(); continue; }
        btn.click(); for (let i = 0; i < 50 && /Loading/.test(d.querySelector('.mxd').textContent); i++) await new Promise(r => setTimeout(r, 100));
        const x = d.querySelector('.mxd'), t = x.textContent.replace(/\s+/g, ' '); const M = FL.by[k] && FL.by[k][nm];
        if (!/Individual donors are not listed/.test(t)) out.wrong.push(k + ' no privacy line');
        if (M) { out.money++;
          if (!t.includes('This campaign account raised since Jan 1, 2025') || !x.querySelector('.big') || x.querySelector('.big').textContent !== fmt(M.t)) out.wrong.push(k + ' total');
          const li = [...x.querySelectorAll('.mlist li span')].map(s => s.textContent); if (JSON.stringify(li) !== JSON.stringify((M.g || []).map(g => g[0]))) out.wrong.push(k + ' groups');
          if (!/Oct 29, 2026/.test(t)) out.wrong.push(k + ' through date');
          if (out.sample.length < 3) out.sample.push(k + ' ' + nm + ': ' + t.slice(0, 110));
        } else { out.none++; if (!/No campaign filings matched/.test(t)) out.wrong.push(k + ' none-line'); }
        d.remove();
      }
      return out; }, FL);
    ok(r.cards >= 150 && r.money === Object.values(FL.by).reduce((a, v) => a + Object.keys(v).length, 0) && r.wrong.length === 0,
      `Florida panel opens on all ${r.cards} lawmaker cards: ${r.money} with totals equal to the file, ${r.none} with no matched filings; problems ${r.wrong.length} ${r.wrong.slice(0, 5).join(', ')}`);
    r.sample.forEach(s => console.log('       ' + s));
    // a known Florida lawmaker with a large total, left open on the page for the layout checks
    const big = await p.evaluate(async () => { const k = 'U12038'; const nm = LEGN[k].split(';')[0].trim(); const d = legCard(k, nm, 'Florida State Senator, District 38', '');
      d.id = 'flOpen'; (document.querySelector('main') || document.body).appendChild(d); d.querySelector('.mx').click();
      for (let i = 0; i < 50 && /Loading/.test(d.querySelector('.mxd').textContent); i++) await new Promise(r => setTimeout(r, 100));
      const x = d.querySelector('.mxd'); return { t: x.textContent.replace(/\s+/g, ' ').slice(0, 160), bar: x.querySelectorAll('.mbar i').length, li: x.querySelectorAll('.mlist li').length, w: Math.round(x.getBoundingClientRect().width) }; });
    ok(/This campaign account raised since Jan 1, 2025\s*\$1,064,774/.test(big.t) && big.bar > 0 && big.li > 0, 'open panel (U12038): ' + big.t + ' | bar parts ' + big.bar + ', groups ' + big.li + ', width ' + big.w);
    // other states: no money button anywhere
    const other = await p.evaluate(() => { const seen = {}, withBtn = [];
      for (const k of Object.keys(LEGN)) { const f = k.slice(1, 3); if (f === '12') continue; seen[f] = (seen[f] || 0) + 1; if (seen[f] > 2) continue;
        const nm = (LEGN[k] || '').split(';')[0].trim(); const d = legCard(k, nm || 'X', 't', ''); if (d.querySelector('.mx')) withBtn.push(k); }
      return { states: Object.keys(seen).length, withBtn }; });
    ok(other.states >= 45 && other.withBtn.length === 0, `other states show no money button (${other.states} states checked; with button: ${other.withBtn.join(',') || 'none'})`);
    const gov = await p.evaluate(async () => { const s = document.getElementById('rcState'); const res = {};
      for (const st of ['Florida', 'Illinois', 'Texas', 'California']) { s.value = st; s.dispatchEvent(new Event('change')); await new Promise(r => setTimeout(r, 400)); res[st] = !!document.querySelector('#rcOut .mx'); }
      return res; });
    ok(Object.values(gov).every(v => !v), 'governor report cards show no money button (Florida has no matched governor account): ' + JSON.stringify(gov));
    const ov = await p.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: innerWidth })); ok(ov.sw <= ov.iw + 1, 'no sideways scroll at ' + vp.width + ' (' + ov.sw + ' <= ' + ov.iw + ')');
    ok(errs.length === 0, 'no script errors at ' + vp.width + ' (' + errs.join(' | ') + ')');
    await p.close();
  }
  await b.close(); srv.close(); console.log(bad ? 'FAILED ' + bad : 'ALL PASSED'); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
