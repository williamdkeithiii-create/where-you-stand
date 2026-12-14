// Mayor report cards, city and county lists, and state lawmaker links: the page shows what the data files hold,
// and data/app.json (the phone app's file) says the same thing as the page.
// Local server on 8765, every outside request blocked, checked at 1280 and 390 wide.
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8765);
const M = JSON.parse(fs.readFileSync('data/local/mayors.json', 'utf8')).cities;
const R = JSON.parse(fs.readFileSync('data/local/roster.json', 'utf8'));
const APP = JSON.parse(fs.readFileSync('data/app.json', 'utf8'));
const today = new Date().toISOString().slice(0, 10);
(async () => {
  const b = await chromium.launch(); let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const first = [];
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    console.log('-- ' + vp.width + ' wide');
    const p = await b.newPage({ viewport: vp }); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8765'), r => r.abort());
    await p.goto('http://localhost:8765/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    const keys = await p.evaluate(() => CITIES.map(c => c.key));
    ok(keys.length >= 50, keys.length + ' cities on the page');
    const tally = { graded: 0, ner: 0, coming: 0, council: 0, county: 0 }; const wide = [];
    for (const k of keys) {
      const r = await p.evaluate(async k => {
        pickCity(k);
        let d = null;
        for (let i = 0; i < 50; i++) { d = document.querySelector('#officials .mrc'); if (d && d.dataset.status && !/Loading/.test(d.textContent)) break; await new Promise(r => setTimeout(r, 100)); }
        for (let i = 0; i < 20 && !document.querySelector('.lroster') && k !== 'Los Angeles|CA'; i++) await new Promise(r => setTimeout(r, 100));
        const cards = [...document.querySelectorAll('#officials .mrc')];
        const lists = [...document.querySelectorAll('#officials .lroster')].map(x => x.querySelectorAll('li').length);
        const out = { n: cards.length, lists, over: document.documentElement.scrollWidth > innerWidth + 1 };
        if (!d) return out;
        const det = d.querySelector('details'); if (det) det.open = true;
        out.status = d.dataset.status; out.label = (d.querySelector('.mnum') || {}).textContent; out.name = (d.querySelector('h3') || {}).textContent;
        out.grade = (d.querySelector('.mgr') || {}).textContent || ''; out.text = d.textContent.replace(/\s+/g, ' ');
        out.promises = [...d.querySelectorAll('.rcp')].map(x => { const a = [...x.querySelectorAll('a')].find(a => a.textContent === 'Source'); return a ? a.href : ''; });
        out.links = [...d.querySelectorAll('a')].map(a => a.href);
        out.fits = d.getBoundingClientRect().right <= innerWidth + 1 && d.scrollWidth <= d.clientWidth + 1;
        out.cur = curMayor(CITIES.find(c => c.key === k));
        out.past = !!(MAYD && MAYD.cities && MAYD.cities[k]) && mayNameKey(MAYD.cities[k].name) !== mayNameKey(out.cur);
        return out;
      }, k);
      const m = M[k]; const a = APP.cities.find(c => c.c + '|' + c.st === k) || {};
      if (r.n !== 1) { ok(false, k + ': expected one mayor card, found ' + r.n); continue; }
      if (r.over || !r.fits) wide.push(k);
      const past = m && r.past;  // that mayor's term is over: the card follows the mayor serving today
      if (past) {
        tally.coming++;
        ok(r.status === 'coming' && r.name === r.cur && !r.grade, `${k}: term over, card shows today's mayor ${r.cur}: "${r.name}" ${r.status}`);
        ok(!a.gr && a.m === r.cur, `${k}: app.json shows ${a.m} with no grade, same as the page`);
      } else if (m && m.status === 'graded') {
        tally.graded++;
        const g = m.pct >= 90 ? 'A' : m.pct >= 80 ? 'B' : m.pct >= 70 ? 'C' : m.pct >= 60 ? 'D' : 'F';
        const good = r.status === 'graded' && r.grade === 'Grade ' + g + ' · ' + m.pct + '%' && r.name === m.name && r.promises.length === m.p.length &&
          r.promises.every(u => /^https:\/\//.test(u)) && r.links.every(u => /^https:\/\//.test(u)) && /independent review/.test(r.text);
        ok(good, `${k}: ${r.name} shows "${r.grade}", ${r.promises.length} promises, every source https`);
        const appSame = a.gr && a.gr.g === g && a.gr.pct === m.pct && a.m === r.cur;
        ok(appSame, `${k}: app.json mayor ${a.m} ${a.gr ? a.gr.g + ' ' + a.gr.pct : 'no grade'} matches the page`);
        if (m.term) ok(r.label.includes(m.term) && r.name === m.name, `${k}: card labeled with the term: "${r.label}"`);
      } else if (m && m.status === 'not_enough_record') {
        tally.ner++;
        ok(r.status === 'not_enough_record' && /Not enough record\./.test(r.text) && !r.grade && r.links.every(u => /^https:\/\//.test(u)), `${k}: ${r.name} says Not enough record`);
        ok(!a.gr && a.gs === 'Not enough record', `${k}: app.json says Not enough record too`);
      } else {
        tally.coming++;
        ok(r.status === 'coming' && /Grade coming\./.test(r.text) && !r.grade, `${k}: ${r.name} says Grade coming`);
        ok(!a.gr && !a.gs, `${k}: app.json has no mayor grade either`);
      }
      const x = R[k];
      if (x && k !== 'Los Angeles|CA') {
        const wantC = x.council.length, wantB = x.county && x.county.board ? x.county.board.length : 0;
        const got = r.lists.reduce((s, n) => s + n, 0);
        ok(got === wantC + wantB, `${k}: ${got} council and county names shown (file has ${wantC} + ${wantB})`);
        tally.council += wantC; tally.county += wantB;
      }
    }
    ok(wide.length === 0, 'mayor cards fit with no sideways scroll at ' + vp.width + (wide.length ? ': ' + wide.join(', ') : ''));
    console.log('  info mayor cards: ' + tally.graded + ' graded, ' + tally.ner + ' not enough record, ' + tally.coming + ' grade coming; names shown: ' + tally.council + ' council, ' + tally.county + ' county board');
    if (!first.length) first.push(tally);
    // state lawmakers: every card's official link is the one data/app.json holds
    const leg = await p.evaluate(() => { let n = 0, links = 0, rows = [];
      for (const [k, txt] of Object.entries(LEGN)) for (const nm of txt.split(';').map(s => s.trim()).filter(Boolean)) {
        n++; const d = legCard(k, nm, 'State lawmaker', ''); const a = [...d.querySelectorAll('a')].find(x => /Official (page|member list)/.test(x.textContent));
        if (a) links++; rows.push([k, nm, a ? a.getAttribute('href') : '']); }
      return { n, links, rows }; });
    const appLeg = APP.leg; let diff = 0, appN = 0, appLinks = 0;
    for (const rows of Object.values(appLeg)) for (const r of rows) { appN++; if (r[2]) appLinks++; }
    const bads = [];
    for (const [k, nm, href] of leg.rows) { const row = (appLeg[k] || []).find(x => x[0] === nm) || []; if ((row[2] || '') !== href) { diff++; bads.push(k + ' ' + nm); } }
    if (bads.length) console.log('  info differ: ' + bads.slice(0, 20).join(', '));
    ok(diff === 0 && leg.n === appN && leg.links === appLinks, `state lawmakers: page shows ${leg.links} official links for ${leg.n} lawmakers; app.json ${appLinks} of ${appN}; ${diff} differ`);
    const ov = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1); ok(ov, 'no sideways scroll at ' + vp.width);
    ok(errs.length === 0, 'no script errors at ' + vp.width + (errs.length ? ' (' + errs.join(' | ') + ')' : ''));
    await p.close();
  }
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
