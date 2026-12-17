// Where You Stand: full stress test of the site and the phone app's first screen, in real browsers.
//   node scripts/stress_test.js SITE_ROOT [APP_WWW] [OUT_JSON]
// SITE_ROOT is a checkout of the site (index.html, about.html, data/). APP_WWW is app/www from the ios-build branch.
// Each check prints "ok", "FAIL" or "SKIP" with its id. Nothing outside 127.0.0.1 is fetched except where a check says so.
const fs = require('fs'), path = require('path'), http = require('http');
const PW = require(process.env.PW || 'playwright');
const SITE = path.resolve(process.argv[2] || '.');
const APP = process.argv[3] && fs.existsSync(path.resolve(process.argv[3])) ? path.resolve(process.argv[3]) : null;
const OUT = process.argv[4] || '/tmp/stress.json';
const R = [];
const ok = (id, area, c, what, detail) => { R.push({ id, area, pass: !!c, what, detail: detail || '' }); console.log((c ? '  ok   ' : '  FAIL ') + id + ' ' + what + (detail ? ' :: ' + String(detail).slice(0, 400) : '')); };
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.txt': 'text/plain' };
async function sec(name, fn) { try { await fn(); } catch (e) { ok('X-' + name.replace(/\W+/g, ''), name, false, 'This part of the test stopped early', String(e).slice(0, 300)); } }
const SITE_DATA = () => JSON.parse(fs.readFileSync(path.join(SITE, 'data/app.json'), 'utf8'));
const TRACKERS = /google-analytics|googletagmanager|doubleclick|facebook\.net|connect\.facebook|hotjar|segment\.(io|com)|mixpanel|tiktok|clarity\.ms|amplitude/i;

function serve(dir) {
  return new Promise(res => {
    const s = http.createServer((req, rsp) => {
      let u = decodeURIComponent(req.url.split('?')[0]); if (u.endsWith('/')) u += 'index.html';
      const f = path.join(dir, u); if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { rsp.writeHead(404); return rsp.end(); }
      rsp.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(rsp);
    }).listen(0, '127.0.0.1', () => res(s));
  });
}

async function openPage(browser, base, opts = {}) {
  const ctx = await browser.newContext(opts.ctx || {});
  if (opts.storage) await ctx.addInitScript(s => { try { for (const k in s) localStorage.setItem(k, s[k]); } catch (e) { } }, opts.storage);
  if (opts.init) await ctx.addInitScript(opts.init);
  const p = await ctx.newPage(); const errs = [], outside = [];
  p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await p.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => { outside.push(r.request().url()); r.abort(); });
  const t0 = Date.now();
  await p.goto(base + (opts.path || '/'), { waitUntil: 'load', timeout: 60000 });
  const loadMs = Date.now() - t0;
  await p.waitForTimeout(opts.wait || 1200);
  return { ctx, p, errs, outside, loadMs };
}

(async () => {
  const chromium = PW.chromium;
  const browser = await chromium.launch();
  const srv = await serve(SITE), base = 'http://127.0.0.1:' + srv.address().port;
  const RETURNING = { wysOnbSeen: '2026-12-01' };

  // ---------------- 1. Load, layout, privacy of requests ----------------
  await sec('Load, layout, privacy of requests', async () => {  console.log('Load and layout');
  let A = await openPage(browser, base, { ctx: { viewport: { width: 1280, height: 900 } }, storage: RETURNING });
  ok('L1', 'Load', A.errs.length === 0, 'Desktop: no script errors on load', A.errs.join(' | '));
  ok('L2', 'Load', A.loadMs < 8000, 'Desktop: page loads in under 8 seconds on the test server', A.loadMs + ' ms');
  const hosts = [...new Set(A.outside.map(u => { try { return new URL(u).host; } catch (e) { return u; } }))];
  ok('L3', 'Privacy', !A.outside.some(u => TRACKERS.test(u)), 'No ad or tracking scripts requested (Cloudflare visit count is the only analytics)', 'outside hosts: ' + hosts.join(', '));
  const size = fs.statSync(path.join(SITE, 'index.html')).size;
  ok('L4', 'Load', size < 6.5e6, 'Main page file under 6.5 MB', (size / 1e6).toFixed(2) + ' MB');
  await A.ctx.close();

  const M = await openPage(browser, base, { ctx: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 }, storage: RETURNING });
  ok('L5', 'Load', M.errs.length === 0, 'Phone (390 px): no script errors on load', M.errs.join(' | '));
  const ov = await M.p.evaluate(() => { const w = document.documentElement.clientWidth; const wide = []; document.querySelectorAll('body *').forEach(e => { const r = e.getBoundingClientRect(); if (r.width > 0 && r.right > w + 2 && getComputedStyle(e).position !== 'fixed') { const s = e.closest('[style*="overflow"],.cg-scroll,.tscroll,svg'); if (!s) wide.push((e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + (e.className && e.className.baseVal === undefined ? String(e.className).split(' ')[0] : ''))); } }); return { sw: document.documentElement.scrollWidth, w, wide: [...new Set(wide)].slice(0, 8) }; });
  ok('L6', 'Load', ov.sw <= ov.w + 1, 'Phone: no sideways scrolling', 'page ' + ov.sw + ' px vs screen ' + ov.w + ' px; wide: ' + ov.wide.join(' '));
  const tapSmall = await M.p.evaluate(() => [...document.querySelectorAll('button,a.btn,[role=tab]')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24); }).length);
  ok('L7', 'Load', tapSmall < 25, 'Phone: buttons big enough to tap (fewer than 25 under 24 px)', tapSmall + ' small');
  await M.ctx.close();
  });

  // ---------------- 2. First visit ----------------
  await sec('First visit', async () => {  console.log('First visit');
  let F = await openPage(browser, base, { wait: 2200 });
  let onb = await F.p.evaluate(() => { const d = document.getElementById('wysOnb'); return !!(d && !d.hidden && getComputedStyle(d).display !== 'none' && d.getBoundingClientRect().height > 50); });
  ok('F1', 'First visit', onb && F.errs.length === 0, 'New visitor gets the quiz and ZIP sheet', F.errs.join(' | '));
  // step through: ZIP 90012 in the sheet
  let onbZip = await F.p.evaluate(async () => { const i = document.getElementById('onbZip'); if (!i) return 'no ZIP box on first step'; i.value = '90012'; i.dispatchEvent(new Event('input', { bubbles: true })); const b = [...document.querySelectorAll('#wysOnb button')].find(x => /continue|next|find|go|see/i.test(x.textContent)); if (b) b.click(); else i.form && i.form.requestSubmit && i.form.requestSubmit(); await new Promise(r => setTimeout(r, 1500)); const m = document.getElementById('onbZipMsg'); return (m && m.textContent) || document.getElementById('wysOnb').textContent.slice(0, 200); });
  ok('F2', 'First visit', !/no district|enter a 5|not found/i.test(onbZip), 'First-visit sheet accepts ZIP 90012', onbZip.slice(0, 160));
  await F.ctx.close();
  F = await openPage(browser, base, { storage: RETURNING, wait: 2200 });
  onb = await F.p.evaluate(() => { const d = document.getElementById('wysOnb'); return !!(d && !d.hidden && getComputedStyle(d).display !== 'none'); });
  ok('F3', 'First visit', !onb, 'Returning visitor is not shown the sheet again');
  await F.ctx.close();
  F = await openPage(browser, base, { storage: RETURNING, path: '/?quiz=1', wait: 2200 });
  onb = await F.p.evaluate(() => { const d = document.getElementById('wysOnb'); return !!(d && !d.hidden); });
  ok('F4', 'First visit', onb, 'Quiz link (?quiz=1) opens the quiz');
  await F.ctx.close();
  });

  // ---------------- 3. ZIP lookups ----------------
  await sec('ZIP lookups', async () => {  console.log('ZIP lookups');
  const Z = await openPage(browser, base, { ctx: { viewport: { width: 1280, height: 900 } }, storage: RETURNING });
  const zipTry = z => Z.p.evaluate(async z => { const i = document.getElementById('zip'), m = document.getElementById('zipMsg'); i.value = z; document.getElementById('zipBtn').click(); for (let t = 0; t < 40 && /Looking up/.test(m.textContent); t++) await new Promise(r => setTimeout(r, 100)); await new Promise(r => setTimeout(r, 150)); return m.textContent; }, z);
  let t = await zipTry('90012'); ok('Z1', 'ZIP', /90012/.test(t) && !/No district/.test(t), 'ZIP 90012 finds downtown LA', t);
  t = await zipTry('99999'); ok('Z2', 'ZIP', /No district found/.test(t), 'ZIP 99999 is refused with a clear message', t);
  t = await zipTry('00100'); ok('Z3', 'ZIP', /No district found/.test(t), 'ZIP 00100 (not a real ZIP) is refused', t);
  t = await zipTry('abc12'); ok('Z4', 'ZIP', /5-digit/.test(t), 'Letters are refused with "Enter a 5-digit ZIP code"', t);
  const fx = await Z.p.evaluate(async () => {
    const X = await loadZip(); const K = X.CD.K, V = X.CD.V; let split = null, vac = {}, tested = 0, bad = [], tooSlow = 0; const t0 = performance.now();
    const pf = {}; ZPFX_S.split(',').forEach(e => pf[e.slice(0, 3)] = 1);
    for (let i = 0; i < K.length; i++) {
      const n = K[i]; if (n < 501 || n > 99950) continue; const z = String(n).padStart(5, '0'); if (!pf[z.slice(0, 3)]) continue;
      const a = performance.now(); const h = zipLook(X, z); if (performance.now() - a > 50) tooSlow++;
      if (!h || !h.CD) continue; tested++;
      const cds = [...new Set(h.CD.map(g => /98$/.test(g) ? g.slice(0, 2) + '00' : g))];
      cds.forEach(g => { if (VACANT[g]) { vac[g] = vac[g] || z; return; } if (!REP_BY_G[g] && !CDS[g]) bad.push(z + '>' + g); });
      if (!split && cds.length > 1 && cds.every(g => REP_BY_G[g])) split = z;
    }
    return { tested, bad: bad.slice(0, 10), nbad: bad.length, split, vac, ms: Math.round(performance.now() - t0), tooSlow };
  });
  ok('Z5', 'ZIP', fx.tested > 10000 && fx.nbad === 0, 'Every ZIP area in the table leads to a member of Congress or a vacancy', fx.tested + ' ZIP areas checked; ' + fx.nbad + ' with no member: ' + fx.bad.join(' '));
  ok('Z6', 'ZIP', fx.tooSlow === 0, 'Each ZIP lookup takes under 50 ms', fx.ms + ' ms for all; ' + fx.tooSlow + ' slow');
  if (fx.split) { t = await zipTry(fx.split); ok('Z7', 'ZIP', /crosses \d+ House districts/.test(t), 'A ZIP that crosses districts lets you pick yours (' + fx.split + ')', t); }
  else ok('Z7', 'ZIP', false, 'Found a ZIP that crosses districts to test', 'none found');
  const vz = Object.entries(fx.vac);
  if (vz.length) {
    const res = [];
    for (const [g, z] of vz) { await zipTry(z); const seen = await Z.p.evaluate(async g => { const b = document.querySelector('#zipMsg .zd[data-g="' + g + '"]'); if (b) { b.click(); await new Promise(r => setTimeout(r, 300)); } return document.getElementById('officials').textContent + ' ' + document.getElementById('zipMsg').textContent; }, g); res.push([g, z, /Vacant seat|vacant since/i.test(seen)]); }
    ok('Z8', 'ZIP', res.every(x => x[2]), 'ZIPs in vacant seats say the seat is vacant', res.map(x => x[1] + '>' + x[0] + (x[2] ? ' ok' : ' MISSING')).join(', '));
  } else ok('Z8', 'ZIP', false, 'Vacant-seat ZIPs found to test', 'none found');
  const mr = await Z.p.evaluate(async () => { const i = document.getElementById('mrZip'), f = document.getElementById('mrForm'); if (!i || !f) return { n: -1 }; i.value = '90012'; f.requestSubmit ? f.requestSubmit() : f.dispatchEvent(new Event('submit', { cancelable: true })); for (let t = 0; t < 40; t++) { await new Promise(r => setTimeout(r, 100)); if (document.querySelectorAll('#mrList > *').length) break; } return { n: document.querySelectorAll('#mrList > *').length, msg: (document.getElementById('mrMsg') || {}).textContent || '' }; });
  ok('Z9', 'ZIP', mr.n > 0, 'My races for ZIP 90012 lists races', mr.n + ' cards ' + (mr.msg || '').slice(0, 80));
  ok('Z10', 'ZIP', Z.errs.length === 0, 'No script errors during ZIP lookups', Z.errs.join(' | '));
  await Z.ctx.close();
  });

  // ---------------- 4. Members of Congress ----------------
  await sec('Members of Congress', async () => {  console.log('Members');
  const C = await openPage(browser, base, { storage: RETURNING });
  const mem = await C.p.evaluate(() => {
    const out = { n: CONGO.length, nog: [], noc: [], rend: [], nomon: [], conmoney: 0, link: [], cls: [] };
    CONGO.forEach(o => {
      let g = null, h0 = ''; try { g = HOME.gradeOf(o); } catch (e) { out.nog.push(o.name + ' (error)'); }
      try { h0 = (window.__memHTML || memHTML)(o) || ''; } catch (e) { }
      if (!(g && g.g) && !/Not enough record|no record grade|Sworn in after|Delegates cannot/i.test(h0 + ' ' + (o.note || ''))) out.nog.push(o.name);
      let c = ''; try { c = (window.__contactHTML || contactHTML)(o) || ''; } catch (e) { }
      if (!/tel:|https:\/\//.test(c) && !((window.__GONE || {})[o.key])) out.noc.push(o.name);
      try { const h = (window.__memHTML || memHTML)(o); if (!h || h.length < 200) out.rend.push(o.name); (h.match(/href="([^"]+)"/g) || []).forEach(x => { const u = x.slice(6, -1); if (/^(http:|javascript:)/i.test(u)) out.link.push(o.name + ' ' + u.slice(0, 60)); }); } catch (e) { out.rend.push(o.name + ' (' + String(e).slice(0, 60) + ')'); }
      const fid = o.funds && o.funds.fid; if (fid && /^[HSP]\d[A-Z]{2}\d{5}$/.test(fid)) { out.conmoney++; if (!moneyOf(fid)) out.nomon.push(o.name); }
    });
    return out;
  });
  ok('M1', 'Members', mem.n >= 535 && mem.n <= 541, 'Full Congress listed (535 seats plus delegates, minus vacancies)', mem.n + ' members');
  ok('M2', 'Members', mem.nog.length === 0, 'Every member shows a grade or "Not enough record yet"', mem.nog.length + ' without: ' + mem.nog.slice(0, 8).join(', '));
  ok('M3', 'Members', mem.noc.length === 0, 'Every member has a phone number or official contact link', mem.noc.length + ' without: ' + mem.noc.slice(0, 8).join(', '));
  ok('M4', 'Members', mem.rend.length === 0, 'Every member page opens without an error', mem.rend.length + ' failed: ' + mem.rend.slice(0, 6).join(', '));
  ok('M5', 'Members', mem.nomon.length === 0, 'Every member with a campaign committee shows campaign money', mem.conmoney + ' with a committee; ' + mem.nomon.length + ' missing: ' + mem.nomon.slice(0, 8).join(', '));
  ok('M6', 'Members', mem.link.length === 0, 'Member pages link only to secure (https) sources', mem.link.slice(0, 5).join(' | '));
  // personal grade needs 2 issues with a record
  const pg = await C.p.evaluate(() => { const o = CONGO.find(x => x.chamber === 'S'); const s = HOME.gradeOf(o); return { rec: s && s.k, src: String(HOME.gradeOf).slice(0, 60) }; });
  ok('M7', 'Members', !!pg.rec, 'With no quiz answers, members show the record grade', JSON.stringify(pg).slice(0, 120));
  const cy = await C.p.evaluate(() => CONGO.filter(o => !(CLS.m[o.key] && CLS.m[o.key].y)).map(o => o.name));
  ok('M8', 'Members', cy.length === 0, 'Every member has a class year', cy.length + ' without: ' + cy.slice(0, 8).join(', '));
  ok('M9', 'Members', C.errs.length === 0, 'No script errors while opening every member', C.errs.join(' | '));
  await C.ctx.close();
  });

  // ---------------- 5. Governors (Said vs. Done) ----------------
  await sec('Governors (Said vs. Done)', async () => {  console.log('Governors');
  const G = await openPage(browser, base, { storage: RETURNING });
  const gv = await G.p.evaluate(() => { const sel = document.getElementById('rcState'), o = document.getElementById('rcOut'); const res = { n: GOVS.length, bad: [], graded: 0, coming: 0, ver: GOVS.filter(g => g.verified).length };
    if (!sel || !o) return { err: 'no report-card picker' };
    GOVS.forEach(g => { sel.value = NAME_BY_ABBR[g.st]; sel.dispatchEvent(new Event('change')); const t = o.textContent; if (!t.includes(g.governor.split(' ').pop())) res.bad.push(g.st + ' name'); if (/Grade coming|Not enough record/i.test(t)) res.coming++; else if (/\b[ABCDF][+-]?\b/.test(t) && /promise/i.test(t)) res.graded++; else res.bad.push(g.st + ' no grade'); });
    return res; });
  ok('G1', 'Governors', gv.n === 50 && gv.ver === 50, 'All 50 governors listed and checked against official pages', JSON.stringify({ n: gv.n, verified: gv.ver }));
  ok('G2', 'Governors', gv.bad && gv.bad.length === 0, 'Every governor report card shows the right name and a grade or "Grade coming"', gv.err || ((gv.graded + ' graded, ' + gv.coming + ' coming; problems: ' + (gv.bad || []).join(', '))));
  ok('G3', 'Governors', G.errs.length === 0, 'No script errors on report cards', G.errs.join(' | '));
  await G.ctx.close();
  });

  // ---------------- 6. Headlines ----------------
  await sec('Headlines', async () => {  console.log('Headlines');
  const H = await openPage(browser, base, { storage: RETURNING });
  const hd = await H.p.evaluate(async () => { const res = { states: 0, items: 0, old: [], http: [], nodate: 0, empty: [] };
    for (const s of STATES) { try { pickState(s.id); } catch (e) { } await new Promise(r => setTimeout(r, 20)); const box = document.getElementById('newsBox'); if (!box) continue; const links = [...box.querySelectorAll('a[href]')]; if (links.length) res.states++; else res.empty.push(s.n);
      links.forEach(a => { res.items++; if (!/^https:\/\//.test(a.href)) res.http.push(a.href.slice(0, 50)); }); }
    // the 7-day rule on the data itself
    for (const k in NEWS) (NEWS[k] || []).forEach(x => { if (!x.d) { res.nodate++; return; } });
    const shown = []; for (const k in NEWS) shown.push(...fresh7(NEWS[k])); shown.forEach(x => { const t = Date.parse(x.d); if (!isNaN(t) && Date.now() - t > 7 * 864e5) res.old.push(x.d); });
    return res; });
  ok('N1', 'Headlines', hd.states >= 45, 'State headlines show for most states', hd.states + ' of 51 have headlines; none for: ' + hd.empty.join(', '));
  ok('N2', 'Headlines', hd.old.length === 0, 'No headline older than 7 days is shown', hd.old.length + ' old');
  ok('N3', 'Headlines', hd.http.length === 0, 'Every headline links to a secure (https) source', hd.http.slice(0, 4).join(' '));
  ok('N4', 'Headlines', hd.nodate === 0, 'Every headline carries a date', hd.nodate + ' without a date');
  ok('N5', 'Headlines', H.errs.length === 0, 'No script errors while switching states', H.errs.join(' | '));
  await H.ctx.close();
  });

  // ---------------- 7. Help resources ----------------
  await sec('Help resources', async () => {  console.log('Help resources');
  const S = await openPage(browser, base, { storage: RETURNING });
  const hr = await S.p.evaluate(async () => { const r = {};
    const st = document.getElementById('reSt'); r.re = st ? st.options.length - 1 : 0;
    const sd = document.getElementById('wysSdoh'), zi = document.getElementById('sdZip');
    if (sd && zi) { sd.open = true; zi.value = '90012'; const f = sd.querySelector('form'); f.requestSubmit ? f.requestSubmit() : f.dispatchEvent(new Event('submit')); for (let i = 0; i < 50; i++) { await new Promise(x => setTimeout(x, 100)); if (sd.querySelectorAll('a[href]').length > 5) break; }
      const L = [...sd.querySelectorAll('a[href]')]; r.sdLinks = L.length; r.sdHttp = L.filter(a => !/^(https:|tel:|mailto:|sms:)/.test(a.getAttribute('href'))).map(a => a.getAttribute('href')).slice(0, 5); r.sdText = sd.innerText.length; r.after = /After prison/.test(sd.innerText); r.n988 = /988/.test(sd.innerText); r.n211 = /211/.test(sd.innerText); }
    if (st) { const R = document.getElementById('wysReentry'); R.open = true; const bad = []; for (const o of [...st.options].slice(1)) { st.value = o.value; st.form.requestSubmit ? st.form.requestSubmit() : 0; await new Promise(x => setTimeout(x, 15)); if (!/Voting rights in/.test(R.innerText)) bad.push(o.value); } r.reBad = bad; }
    return r; });
  ok('H1', 'Help', hr.re === 51, 'Help after prison covers all 50 states and DC', hr.re + ' states');
  ok('H2', 'Help', hr.reBad && hr.reBad.length === 0, 'Every state in Help after prison shows its voting-rights rule', (hr.reBad || []).join(', '));
  ok('H3', 'Help', hr.sdLinks > 5 && hr.sdText > 400, 'Needs by ZIP (90012) shows local help with links', (hr.sdLinks || 0) + ' links');
  ok('H4', 'Help', (hr.sdHttp || []).length === 0, 'Needs by ZIP links are secure (https, phone or email)', (hr.sdHttp || []).join(' '));
  ok('H5', 'Help', hr.n988 && hr.n211, 'Crisis lines 988 and 211 are shown', JSON.stringify({ n988: hr.n988, n211: hr.n211 }));
  const sdj = JSON.parse(fs.readFileSync(path.join(SITE, 'data/sdoh.json'), 'utf8'));
  const sdAge = (Date.now() - Date.parse(sdj.checked)) / 864e5;
  ok('H6', 'Help', sdAge < 35, 'Needs-by-ZIP numbers checked in the last 35 days', 'checked ' + sdj.checked);
  ok('H7', 'Help', S.errs.length === 0, 'No script errors in help sections', S.errs.join(' | '));
  await S.ctx.close();
  });

  // ---------------- 8. About, privacy, share ----------------
  await sec('About, privacy, share', async () => {  console.log('About, privacy and sharing');
  const ab = fs.readFileSync(path.join(SITE, 'about.html'), 'utf8');
  ok('P1', 'About', /mailto:current\.hue83@gmail\.com/.test(ab), 'About page has the report-an-error email');
  ok('P2', 'About', /Nonpartisan/i.test(ab) && /Free/.test(ab) && /No account/i.test(ab), 'About page says nonpartisan, free and no account');
  ok('P3', 'About', /Cloudflare Web Analytics/.test(ab), 'Privacy section discloses Cloudflare visit counting');
  const SH = await openPage(browser, base, { storage: Object.assign({ wys_zip: '90012' }, RETURNING) });
  const src = fs.readFileSync(path.join(SITE, 'index.html'), 'utf8'); const evm = src.match(/function encodeView\(\)\{[\s\S]*?\n\}/);
  const keys = evm ? [...new Set((evm[0].match(/p\.set\('([a-z]+)'/g) || []).map(x => x.slice(7, -1)))] : [];
  ok('P4', 'Share', evm && keys.length && !keys.some(k => /^(z|zip|zc)$/i.test(k)) && !/wys_zip|zipLook|lastZip/.test(evm[0]), 'Share links never carry your ZIP', 'share link fields: ' + keys.join(', '));
  const ls = await SH.p.evaluate(() => Object.keys(localStorage));
  const ck = await SH.ctx.cookies();
  ok('P5', 'Privacy', ck.length === 0, 'Site sets no cookies', ck.map(c => c.name).join(','));
  const abp = await SH.p.goto(base + '/about.html').then(r => r.status());
  // inside the phone app: the site must not ask for alert permission until the person follows someone
  const capStub = () => { window.__asked = 0; window.Capacitor = { isNativePlatform: () => true, Plugins: { FirebaseMessaging: { requestPermissions: async () => { window.__asked++; return { receive: 'granted' }; }, checkPermissions: async () => ({ receive: 'prompt' }), subscribeToTopic: async () => { }, unsubscribeFromTopic: async () => { }, addListener: () => { } } } }; };
  const IA = await openPage(browser, base, { storage: RETURNING, init: capStub, wait: 2500 });
  const asked0 = await IA.p.evaluate(() => window.__asked);
  ok('P7', 'Privacy', asked0 === 0, 'Inside the phone app, the site does not ask for alert permission on first load', 'asked ' + asked0 + ' time(s) before following anyone');
  await IA.ctx.close();
  ok('P6', 'About', abp === 200, 'About page opens', 'HTTP ' + abp);
  await SH.ctx.close();
  });

  // ---------------- 9. Map, tabs, Tally ----------------
  await sec('Map, tabs, Tally', async () => {  console.log('Map, tabs and Tally');
  const T = await openPage(browser, base, { ctx: { viewport: { width: 1280, height: 900 } }, storage: RETURNING });
  const mp = await T.p.evaluate(async () => { const r = {}; const m = document.getElementById('map'); r.paths = m ? m.querySelectorAll('path').length : 0;
    const tabs = [...document.querySelectorAll('#mapTabs [role=tab]')]; r.tabs = tabs.length; r.tabBad = [];
    for (const b of tabs) { b.click(); await new Promise(x => setTimeout(x, 150)); if (b.getAttribute('aria-selected') !== 'true') r.tabBad.push(b.textContent); }
    if (tabs[0]) tabs[0].click();
    try { pickState('06'); await new Promise(x => setTimeout(x, 200)); r.ca = /California/.test(document.getElementById('officials').innerText); } catch (e) { r.ca = 'ERR ' + e; }
    return r; });
  ok('T1', 'Map', mp.paths >= 51, 'Map draws all states', mp.paths + ' shapes');
  ok('T2', 'Map', mp.tabs >= 4 && mp.tabBad.length === 0, 'Every map tab opens', mp.tabs + ' tabs; stuck: ' + mp.tabBad.join(', '));
  ok('T3', 'Map', mp.ca === true, 'Picking a state on the map shows its officials', String(mp.ca));
  const TL = JSON.parse(fs.readFileSync(path.join(SITE, 'data/tally.json'), 'utf8')).rolls; const tres = [];
  for (const r of TL) {
    try { let u, rx;
      if (r.ch === 'H') { const yr = r.date.slice(0, 4); u = 'https://clerk.house.gov/evs/' + yr + '/roll' + String(r.roll).padStart(3, '0') + '.xml'; }
      else u = r.url.replace(/\.htm$/, '.xml');
      const x = await (await fetch(u, { headers: { 'user-agent': 'Mozilla/5.0 (stress test)' } })).text();
      const num = re => { const m = x.match(re); return m ? +m[1] : null; };
      const tv = (x.match(/<totals-by-vote>[\s\S]*?<\/totals-by-vote>/) || [x])[0]; const o = r.ch === 'H' ? { y: +((tv.match(/<yea-total>(\d+)/) || [])[1]), n: +((tv.match(/<nay-total>(\d+)/) || [])[1]), nv: +((tv.match(/<not-voting-total>(\d+)/) || [])[1]) } : { y: num(/<yeas>(\d+)/), n: num(/<nays>(\d+)/), nv: num(/<absent>(\d+)/) };
      tres.push([r.ch + ' roll ' + r.roll, r.y === o.y && r.n === o.n && (o.nv == null || r.nv === o.nv), 'shown ' + r.y + '-' + r.n + '-' + r.nv + ', official ' + o.y + '-' + o.n + '-' + o.nv]);
    } catch (e) { tres.push([r.ch + ' roll ' + r.roll, false, 'could not read the official record: ' + String(e).slice(0, 80)]); } }
  ok('T4', 'Tally', tres.length >= 2 && tres.every(x => x[1]), 'Latest House and Senate vote counts match the official Clerk and Senate records', tres.map(x => x[0] + ': ' + x[2]).join('; '));
  ok('T5', 'Map', T.errs.length === 0, 'No script errors on map, tabs and Tally', T.errs.join(' | '));
  await T.ctx.close();
  });

  // ---------------- 9b. App matches site, every official is verifiable, About page rules at every level ----------------
  await sec('App and site match', async () => {  console.log('App and site match, verifiable facts, About page rules at every level');
  const shipped = APP && fs.existsSync(path.join(APP, 'app-data.json')) ? JSON.parse(fs.readFileSync(path.join(APP, 'app-data.json'), 'utf8')) : null;
  const live = SITE_DATA();
  const V = await openPage(browser, base, { storage: RETURNING });
  for (const [label, D] of [['app data phones download now', live], ['app data shipped inside the app', shipped]]) {
    if (!D && label !== 'app data phones download now' && !APP) { console.log('  skip  shipped app data (iPhone checks off)'); continue; }
    if (!D) { ok('V-' + label, 'App and site match', false, 'App data present: ' + label, 'missing'); continue; }
    const r = await V.p.evaluate(D => {
      const CT = (window.__CONTACT || {}).m || {}; const out = { fields: 0, mism: [], per: {} };
      const cmp = (who, field, a, b) => { out.fields++; out.per[field] = out.per[field] || [0, 0]; out.per[field][0]++; const eq = String(a == null ? '' : a).trim() === String(b == null ? '' : b).trim(); if (!eq) { out.per[field][1]++; out.mism.push(who + ' ' + field + ': app "' + a + '" vs site "' + b + '"'); } };
      const byKey = {}; CONGO.forEach(o => byKey[o.key] = o);
      for (const k in D.members) { const a = D.members[k], o = byKey[k]; if (!o) { out.mism.push(a.n + ': in the app, not on the site'); continue; }
        cmp(a.n, 'name', a.n, o.name); cmp(a.n, 'chamber', a.c, o.chamber); cmp(a.n, 'state', a.st, o.st); cmp(a.n, 'district', a.g || '', o.g || '');
        let g = null; try { g = HOME.gradeOf(o); } catch (e) { } cmp(a.n, 'grade', a.gr ? a.gr.g : '', g ? g.g : '');
        const F = (window.WYS_FUND || {})[k]; if (a.gr && a.gr.f != null || F) cmp(a.n, 'funding score', a.gr && a.gr.f != null ? a.gr.f : (a.fs != null ? a.fs : ''), F ? F[0] : '');
        const c = CT[k] || {}; const gn = (window.__GONE || {})[k] || {}; cmp(a.n, 'phone', a.ph || '', c.ph || gn.ph || ''); 
        const cl = CLS.m[k] || {}; cmp(a.n, 'class year', a.y || '', cl.y || '');
      }
      CONGO.forEach(o => { if (!D.members[o.key]) out.mism.push(o.name + ': on the site, not in the app'); });
      const SG = {}; (window.WYS_GOV || []).forEach(g => SG[g.st] = g);
      GOVS.forEach(g => { const a = (D.gov || {})[g.st] || {}; cmp(g.governor, 'governor name', a.n || '', g.governor); const sg = SG[NAME_BY_ABBR[g.st]]; cmp(g.governor, 'governor grade', a.gr ? a.gr.g : '', sg && sg.grade ? sg.grade : ''); });
      for (const k in (D.leg || {})) { const an = D.leg[k].map(x => x[0]).join('; '), sn = (typeof LEGN !== 'undefined' && LEGN[k]) || ''; const nz = x => String(x).split(';').map(y => y.trim()).filter(Boolean).sort().join('; '); cmp(k, 'state lawmaker name', nz(an), nz(sn)); }
      (D.cities || []).forEach(c => { const sc = CITIES.find(x => x.city === c.c && x.st === c.st); cmp(c.c, 'mayor name', c.m || '', sc ? (typeof curMayor === 'function' ? curMayor(sc) : sc.mayor) : ''); });
      return out; }, D);
    const per = Object.entries(r.per).map(([f, [n, b]]) => f + ' ' + (n - b) + '/' + n).join(', ');
    ok(label === 'app data phones download now' ? 'V1' : 'V2', 'App and site match', r.mism.length === 0, 'Every official shows the same facts in the app and on the site (' + label + ')', (r.fields - r.mism.length) + ' of ' + r.fields + ' facts match (' + (100 * (r.fields - r.mism.length) / r.fields).toFixed(1) + '%). ' + per + '. Differences: ' + r.mism.slice(0, 8).join(' | '));
  }
  // photos: the app shows the same official portrait file as the site
  const ph = Object.keys(live.members).filter(k => !fs.existsSync(path.join(SITE, 'ph', k + '.webp')));
  ok('V3', 'App and site match', ph.length === 0, 'Every member photo the app shows is the same official portrait file the site uses', ph.length + ' missing: ' + ph.slice(0, 8).join(', '));
  // verifiable: every official at every level has an official source behind what is shown
  const vf = await V.p.evaluate(() => { const LOC = (typeof REAL !== 'undefined' && REAL.local) || [];
    const u = { congress: [], gov: [], state: [], mayor: [], local: [] }, n = { congress: CONGO.length, gov: GOVS.length, state: 0, mayor: CITIES.length, local: LOC.length };
    const CT = (window.__CONTACT || {}).m || {};
    CONGO.forEach(o => { const c = CT[o.key]; const gn = (window.__GONE || {})[o.key]; if (!(c && (c.w || c.cf || c.ph)) && !(gn && /^https:/.test(gn.u || ''))) u.congress.push(o.name); });
    GOVS.forEach(g => { if (!g.verified) u.gov.push(g.governor); });
    if (typeof LEGN !== 'undefined') for (const k in LEGN) { LEGN[k].split(';').map(x => x.trim()).filter(x => x && !/^vacant$/i.test(x)).forEach(nm => { n.state++; let p = LEGP[k]; if (Array.isArray(p)) p = p.find(x => x.n === nm); if (!(p && p.n === nm && /^https:/.test(p.u || ''))) u.state.push(k + ' ' + nm); }); }
    CITIES.forEach(c => { if (!c.mayorVerified) u.mayor.push(c.city); });
    // city and county officials: who holds the seat and every position shown link to a source
    LOC.forEach(r => { const pos = Object.values(r.positions || {}).filter(x => x && x.v != null); if (!/^https:/.test(r.holderSource || '') || pos.some(x => !/^https:/.test(x.url || ''))) u.local.push(r.office); });
    return { u: Object.fromEntries(Object.entries(u).map(([k, v]) => [k, v.length])), ex: Object.fromEntries(Object.entries(u).map(([k, v]) => [k, v.slice(0, 5)])), n }; });
  const unv = Object.values(vf.u).reduce((a, b) => a + b, 0), tot = Object.values(vf.n).reduce((a, b) => a + b, 0);
  ok('V4', 'Verifiable', vf.u.congress === 0 && vf.u.gov === 0, 'Every member of Congress and governor is backed by an official source', JSON.stringify(vf.u));
  ok('V5', 'Verifiable', vf.u.state === 0, 'Every named state lawmaker links to their official legislature page', vf.u.state + ' of ' + vf.n.state + ' without one, e.g. ' + vf.ex.state.join(', '));
  ok('V6', 'Verifiable', vf.u.mayor === 0, 'Every big-city mayor is checked against the official city site', vf.u.mayor + ' of ' + vf.n.mayor + ' unchecked: ' + vf.ex.mayor.join(', '));
  ok('V7', 'Verifiable', vf.n.local > 0 && vf.u.local === 0, 'Every city and county official shown links to a source for who holds the seat and each position', vf.u.local + ' of ' + vf.n.local + ' without one' + (vf.ex.local.length ? ': ' + vf.ex.local.join(', ') : ''));
  // city councils: every seat in the cities the site lists has a named member
  const rj = f => { try { return JSON.parse(fs.readFileSync(path.join(SITE, f), 'utf8')); } catch (e) { return null; } };
  const ROSTER = rj('data/local/roster.json') || {}, MAYORS = (rj('data/local/mayors.json') || {}).cities || {};
  const cc = await V.p.evaluate(() => CITIES.map(c => ({ city: c.city, st: c.st, seats: +c.council || 0 })));
  let laAtt = 0; try { laAtt = (rj('data/local/la_city_attendance.json').members || []).length; } catch (e) { }
  cc.forEach(c => { const r = ROSTER[c.city + '|' + c.st]; c.named = c.city === 'Los Angeles' ? Math.max(laAtt, r ? r.council.length : 0) : (r ? (r.council || []).length : 0); });
  const seats = cc.reduce((a, c) => a + c.seats, 0), named = cc.reduce((a, c) => a + Math.min(c.named, c.seats), 0), none = cc.filter(c => c.seats && !c.named), short = cc.filter(c => c.seats && c.named < c.seats);
  ok('V8', 'Verifiable', seats > 0 && named === seats, 'Every city council seat in the cities the site lists has a named member', named + ' of ' + seats + ' seats named; ' + none.length + ' of ' + cc.length + ' cities have none; short: ' + short.slice(0, 8).map(c => c.city + ' ' + c.named + '/' + c.seats).join(', '));
  // city council and county board names link only to https pages
  const badLinks = []; let boards = 0;
  for (const k in ROSTER) { const r = ROSTER[k]; if (r.src && !/^https:/.test(r.src)) badLinks.push(k + ' council page');
    (r.council || []).concat((r.county && r.county.board) || []).forEach(m => { if (m.u && !/^https:/.test(m.u)) badLinks.push(k + ' ' + m.n); });
    if (r.county) { boards += (r.county.board || []).length; if (r.county.src && !/^https:/.test(r.county.src)) badLinks.push(k + ' county page'); } }
  ok('V9', 'Verifiable', Object.keys(ROSTER).length > 0 && badLinks.length === 0, 'Every city council and county board list comes from an official https page', Object.keys(ROSTER).length + ' cities, ' + boards + ' county board members; ' + badLinks.length + ' bad links ' + badLinks.slice(0, 5).join(', '));
  // mayor Said vs. Done cards: built by the About page's rule, and the app shows the same grade
  const letter = p => p >= 90 ? 'A' : p >= 80 ? 'B' : p >= 70 ? 'C' : p >= 60 ? 'D' : 'F';
  const mBad = [], appCities = (live.cities || []);
  for (const k in MAYORS) { const m = MAYORS[k], why = [];
    if (!/^https:/.test(m.ssrc || '')) why.push('speech link');
    if (m.status === 'graded') { const t = (m.p || []).filter(x => x.r !== 'not_testable'), c = r => t.filter(x => x.r === r).length;
      const pct = t.length ? Math.round(100 * (c('kept') + c('blocked') + c('partly') / 2) / t.length) : -1;
      if (t.length < 5 || m.n !== t.length) why.push('testable ' + t.length + ' vs n ' + m.n);
      if (Math.abs(pct - m.pct) > 1) why.push('pct ' + m.pct + ' vs ' + pct);
      if (m.grade !== letter(m.pct)) why.push('grade ' + m.grade + ' for ' + m.pct);
      if ((m.p || []).some(x => !/^https:/.test(x.src || ''))) why.push('promise source');
      const a = appCities.find(x => x.c + '|' + x.st === k); if (a && a.m === m.name && !(a.gr && a.gr.g === m.grade && a.gr.pct === m.pct)) why.push('app shows ' + JSON.stringify(a.gr || a.gs || null));
    } else if (m.status === 'not_enough_record') { if (!(m.n < 5)) why.push('n ' + m.n + ' but not enough record'); }
    else why.push('status ' + m.status);
    if (why.length) mBad.push(k + ': ' + why.join(', ')); }
  ok('V10', 'Verifiable', Object.keys(MAYORS).length > 0 && mBad.length === 0, 'Every mayor grade follows the About page rule (A 90, B 80, C 70, D 60), every promise links to a source, and the app shows the same grade', Object.keys(MAYORS).length + ' mayor cards; ' + (mBad.length ? mBad.slice(0, 5).join('; ') : 'all correct'));
  console.log('  UNVERIFIED ' + unv + ' of ' + tot + ' officials shown without an official source link');
  // About page: one scale and the same rules at every level
  const sc = await V.p.evaluate(D => { const app = [D.grade_rule || '', D.gov_rule || '', D.local_rule || ''].join(' '); return { app }; }, live);
  const about = fs.readFileSync(path.join(SITE, 'about.html'), 'utf8');
  const scaleSite = /A<\/td><td>90 or more|A90 or more|>A<[\s\S]{0,40}90 or more/.test(about);
  ok('R1', 'Same rules', scaleSite && /A 90\+?, B 80\+?, C 70\+?, D 60\+?/.test(sc.app.replace(/≥/g, '')), 'The app and site state the same A-to-F scale (A 90, B 80, C 70, D 60)', sc.app.slice(0, 200));
  const lv = await V.p.evaluate(() => { const LOC = (typeof REAL !== 'undefined' && REAL.local) || [];
    const n = { congress: 0, gov: 0, state: 0, mayor: 0, local: 0 }, of = { congress: CONGO.length, gov: GOVS.length, state: 0, mayor: CITIES.length, local: LOC.length };
    LOC.forEach(r => { if (r.grade || r.gr) n.local++; });
    CONGO.forEach(o => { let g = null; try { g = HOME.gradeOf(o); } catch (e) { } if (g && g.g) n.congress++; });
    (window.WYS_GOV || []).forEach(g => { if (g.grade) n.gov++; });
    if (typeof LEGN !== 'undefined') for (const k in LEGN) of.state += LEGN[k].split(';').filter(x => x.trim()).length;
    return { n, of }; });
  for (const k in MAYORS) if (MAYORS[k].status === 'graded') lv.n.mayor++;
  for (const k in (live.leg || {})) (live.leg[k] || []).forEach(x => { if (x[3]) lv.n.state++; });
  ok('R2', 'Same rules', lv.n.state > 0 && lv.n.mayor > 0 && lv.n.local > 0, 'Officials at every level are graded (Congress, governors, state lawmakers, mayors, city and county officials)', Object.keys(lv.n).map(k => k + ' ' + lv.n[k] + ' of ' + lv.of[k]).join(', '));
  const kinds = await V.p.evaluate(() => {
    const SVD = /said\s*vs\.?\s*done/i, out = { congress: {}, gov: {}, state: {}, mayor: {}, local: {} };
    const add = (lv, k) => { k = SVD.test(k || '') ? 'Said vs. Done' : (k || 'unlabeled'); out[lv][k] = (out[lv][k] || 0) + 1; };
    CONGO.forEach(o => { let g = null; try { g = HOME.gradeOf(o); } catch (e) { } if (g && g.g) add('congress', g.k); });
    (window.WYS_GOV || []).forEach(g => { if (g.grade) add('gov', 'Said vs. Done'); });
    try { (window.WYS_STATE_GRADES || []).forEach(g => add('state', g.k || g.kind)); } catch (e) { }
    try { ((typeof REAL !== 'undefined' && REAL.local) || []).forEach(r => { if (r.grade || r.gr) add('local', (r.grade || r.gr).k || (r.grade || r.gr).kind); }); } catch (e) { }
    return out; });
  const mRule = ((rj('data/local/mayors.json') || {}).rule) || '';
  for (const k in MAYORS) if (MAYORS[k].status === 'graded') { const kk = /said\s*vs\.?\s*done/i.test(mRule) ? 'Said vs. Done' : 'unlabeled'; kinds.mayor[kk] = (kinds.mayor[kk] || 0) + 1; }
  // Will, Dec 14, 2026 (11:38 PM): one grade for every official, the same four checks (Said vs. Done, shows up,
  // lawmaking, who funds them), graded on the checks that have data. A governor or mayor graded on Said vs. Done alone is
  // on the one grade (it is the first of the four checks); Congress must show the one grade, not the old Record grade.
  // Levels with no grades yet are R2's miss, not R3's.
  const one = await V.p.evaluate(() => !!(window.WYS_ONE && window.WYS_ONE.RULE));
  const ONEK = { 'Where You Stand grade': 1, 'Said vs. Done': 1 };
  const graded = Object.keys(kinds).filter(l => Object.keys(kinds[l]).length);
  const lvOk = one && /four checks/.test(sc.app) && graded.length > 0 && graded.every(l => Object.keys(kinds[l]).every(k => ONEK[k]));
  ok('R3', 'Same rules', lvOk, 'Every graded official is on the one grade: the same four checks (your pick, Dec 14)', (one ? '' : 'one grade not on this page; ') + Object.keys(kinds).map(l => l + ': ' + (Object.entries(kinds[l]).map(([k, n]) => n + ' ' + k).join(', ') || 'no grades yet')).join('; '));
  ok('R4', 'Same rules', /Every rule on this page is applied the same way to every official/.test(about), 'About page states that its rules apply the same way to every official');
  await V.ctx.close();
  });

  // ---------------- 10. State lawmakers ----------------
  // ---------------- 9b. Trending news ----------------
  await sec('Trending news', async () => {  console.log('Trending news');
  let TR = null; try { TR = JSON.parse(fs.readFileSync(path.join(SITE, 'data/trending.json'), 'utf8')); } catch (e) { }
  if (!TR) { ok('TN1', 'Trending', false, 'Trending news file is on the site', 'data/trending.json missing'); return; }
  const today = new Date().toISOString().slice(0, 10), live = (TR.stories || []).filter(x => !x.until || x.until >= today);
  const age = (Date.now() - Date.parse((TR.updated || '').replace(/Z?$/, 'Z'))) / 36e5;
  ok('TN1', 'Trending', age <= 2, 'Trending news refreshed within the last 2 hours (hourly cloud refresh)', 'last refresh ' + TR.updated + ' (' + (isFinite(age) ? age.toFixed(1) : '?') + ' h ago)');
  const links = []; live.forEach(x => ['facts', 'votes', 'news'].forEach(f => (x[f] || []).forEach(y => { const u = y.u || y.url || ''; if (!/^https:/.test(u)) links.push(x.id + ' ' + f); })));
  ok('TN2', 'Trending', links.length === 0, 'Every fact, vote and news link in trending stories is https', live.length + ' live stories; ' + links.length + ' bad: ' + links.slice(0, 5).join(', '));
  const grab = async (opts) => { const T = await openPage(browser, base, opts); await T.p.waitForTimeout(2500);
    const r = await T.p.evaluate(() => { const L = document.getElementById('trList');
      let g = []; try { g = CONGO.map(o => { const x = HOME.gradeOf(o); return x && x.g ? x.g + (x.pct != null ? x.pct : '') : ''; }); } catch (e) { }
      return { stories: L ? L.querySelectorAll('.tr-s').length : 0, visible: !!L && L.offsetParent !== null, grades: g.join(','), pct: [...document.querySelectorAll('.card:not(.tr-add) .pct, .gov-rc .grade, .rc-grade, .mrc .grade')].map(x => x.textContent.trim()).join(',') }; });
    r.errs = T.errs.slice(); await T.ctx.close(); return r; };
  const zip = (live[0] && live[0].zips && live[0].zips[0]) || '92626';
  const a = await grab({ storage: RETURNING }), b = await grab({ storage: Object.assign({ wys_zip: zip }, RETURNING) });
  ok('TN3', 'Trending', live.length > 0 && a.stories === live.length && b.stories === live.length, 'Every current trending story shows, for a visitor with no ZIP and one in the story\'s area', live.length + ' current; shown ' + a.stories + ' (no ZIP), ' + b.stories + ' (ZIP ' + zip + ')');
  const T = await openPage(browser, base, { storage: Object.assign({ wys_zip: zip }, RETURNING), init: () => {} });
  await T.p.route('**/data/trending.json', r => r.fulfill({ status: 404, body: '' })); await T.p.reload({ waitUntil: 'load' }); await T.p.waitForTimeout(2500);
  const c = await T.p.evaluate(() => { let g = []; try { g = CONGO.map(o => { const x = HOME.gradeOf(o); return x && x.g ? x.g + (x.pct != null ? x.pct : '') : ''; }); } catch (e) { }
    return { grades: g.join(','), pct: [...document.querySelectorAll('.card:not(.tr-add) .pct, .gov-rc .grade, .rc-grade, .mrc .grade')].map(x => x.textContent.trim()).join(',') }; });
  const cErr = T.errs.slice(); await T.ctx.close();
  ok('TN4', 'Trending', b.grades.length > 0 && b.grades === c.grades && b.pct === c.pct, 'Trending news never changes a grade (same grades with the news file on and off)', b.grades === c.grades && b.pct === c.pct ? 'same' : 'differ');
  ok('TN5', 'Trending', !a.errs.length && !b.errs.length && !cErr.length, 'No script errors with trending news on, or with its file missing', [].concat(a.errs, b.errs, cErr).slice(0, 3).join(' | '));
  console.log('  info phone app: trending news is not in app.json, so the app does not show it (app work on hold)');
  });

  await sec('State lawmakers', async () => {  console.log('State lawmakers');
  const SL = await openPage(browser, base, { storage: RETURNING });
  const sl = await SL.p.evaluate(async () => { const X = await loadZip(); const pf = {}; ZPFX_S.split(',').forEach(e => pf[e.slice(0, 3)] = 1);
    let n = 0, hit = 0, named = 0, coming = 0; const K = X.CD.K;
    for (let i = 0; i < K.length; i += 3) { const z = String(K[i]).padStart(5, '0'); if (!pf[z.slice(0, 3)]) continue; const h = zipLook(X, z); if (!h || !h.CD || h.CD[0].slice(0, 2) === '11') continue; n++;
      const keys = [...(h.SU || []).map(g => 'U' + g), ...(h.SL || []).map(g => 'L' + g)]; if (keys.length) hit++;
      if (keys.length && keys.every(k => typeof LEGN !== 'undefined' && LEGN[k])) named++; }
    const L = typeof LEGN !== 'undefined' ? Object.keys(LEGN).length : 0; const P = typeof LEGP !== 'undefined' ? Object.keys(LEGP).length : 0;
    return { n, hit, named, L, P }; });
  ok('S1', 'State', sl.hit / sl.n >= 0.95, 'ZIPs find their state lawmakers (95% or more)', sl.hit + ' of ' + sl.n + ' (' + (100 * sl.hit / sl.n).toFixed(1) + '%)');
  ok('S2', 'State', sl.named / sl.n >= 0.97, 'State lawmakers for a ZIP are named, not "Name coming" (97% or more)', sl.named + ' of ' + sl.n + ' (' + (100 * sl.named / sl.n).toFixed(1) + '%); districts with names ' + sl.L);
  ok('S3', 'State', sl.P >= 0.9 * sl.L, 'Named state lawmakers are checked against official pages (90% or more)', sl.P + ' checked of ' + sl.L + ' districts');
  ok('S4', 'State', SL.errs.length === 0, 'No script errors in state lawmaker lookups', SL.errs.join(' | '));
  await SL.ctx.close();
  });
  await browser.close(); srv.close();

  // ---------------- 11. Phone app first screen ----------------
  await sec('Phone app first screen', async () => {  if (APP && fs.existsSync(path.join(APP, 'index.html'))) {
    console.log('Phone app (first screen, in WebKit at iPhone size)');
    const wk = await PW.webkit.launch(); const asrv = await serve(APP), abase = 'http://127.0.0.1:' + asrv.address().port;
    const iph = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 3, userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148' };
    let P = await openPage(wk, abase, { ctx: iph, wait: 2500 });
    ok('A1', 'App', P.errs.length === 0, 'App opens with no script errors (first launch)', P.errs.join(' | '));
    const q = await P.p.evaluate(() => { const a = document.getElementById('quizAsk'); return !!(a && !a.hidden); });
    ok('A2', 'App', q, 'App offers the quiz on first launch');
    const zr = await P.p.evaluate(async () => { const a = document.getElementById('quizLater'); if (a) a.click(); const i = document.getElementById('zip'); i.value = '90012'; document.getElementById('zipf').requestSubmit(); for (let t = 0; t < 60; t++) { await new Promise(r => setTimeout(r, 100)); if (document.querySelectorAll('#reps .card').length) break; } const cards = [...document.querySelectorAll('#reps .card')]; return { n: cards.length, names: cards.map(c => (c.querySelector('b') || {}).textContent).slice(0, 8), grades: cards.filter(c => c.querySelector('.grade')).length, text: document.getElementById('reps').innerText.slice(0, 400) }; });
    ok('A3', 'App', zr.n >= 3, 'App: ZIP 90012 shows your reps', zr.n + ' cards: ' + zr.names.join(', '));
    ok('A4', 'App', zr.grades === zr.n && zr.n > 0, 'App: every rep card shows a grade or "No grade yet"', zr.grades + ' of ' + zr.n);
    const bad = await P.p.evaluate(async () => { const i = document.getElementById('zip'); i.value = '99999'; document.getElementById('zipf').requestSubmit(); await new Promise(r => setTimeout(r, 800)); const e = document.getElementById('ziperr'); return e && !e.hidden ? e.textContent : ''; });
    ok('A5', 'App', !!bad, 'App: ZIP 99999 is refused with a message', bad);
    const aw = await P.p.evaluate(() => ({ sw: document.documentElement.scrollWidth, w: document.documentElement.clientWidth }));
    ok('A6', 'App', aw.sw <= aw.w + 1, 'App: no sideways scrolling on an iPhone screen', JSON.stringify(aw));
    const asked = await P.p.evaluate(() => typeof Notification !== 'undefined' ? Notification.permission : 'n/a');
    ok('A7', 'App', asked !== 'granted', 'App does not ask for alert permission before you follow someone', asked);
    await P.ctx.close();
    // offline: the bundled data works with no network (all outside requests are already blocked), and the "offline" note shows
    P = await openPage(wk, abase, { ctx: iph, storage: { wys_zip: '90012' }, wait: 3000 });
    const off = await P.p.evaluate(() => ({ off: !document.getElementById('off').hidden, cards: document.querySelectorAll('#reps .card').length }));
    ok('A8', 'App', off.cards >= 3, 'App works with no signal using the saved grades', JSON.stringify(off));
    await P.ctx.close();
    const AD = JSON.parse(fs.readFileSync(path.join(APP, 'app-data.json'), 'utf8'));
    const mk = Object.keys(AD.members || {}).length;
    ok('A9', 'App', mk >= 535, 'App data has the full Congress', mk + ' members');
    ok('A10', 'App', (AD.gov ? Object.keys(AD.gov).length : 0) === 50, 'App data has all 50 governors', String(AD.gov ? Object.keys(AD.gov).length : 0));
    const built = Date.parse(AD.built), age = (Date.now() - built) / 864e5;
    ok('A11', 'App', age < 2, 'App data was built in the last 2 days', AD.built);
    // parity with the site: same members, same record letter
    const site = fs.readFileSync(path.join(SITE, 'data/app.json'), 'utf8'); let SD = null; try { SD = JSON.parse(site); } catch (e) { }
    if (SD) { const keys = Object.keys(SD.members); const diff = keys.filter(k => !AD.members[k] || ((AD.members[k].gr || {}).g !== (SD.members[k].gr || {}).g)); ok('A12', 'App', diff.length <= Math.ceil(keys.length * 0.02), 'App grades match the site (98% or more)', diff.length + ' differ of ' + keys.length + ': ' + diff.slice(0, 8).join(', ')); }
    else ok('A12', 'App', false, 'Site has a data/app.json to compare with the app', 'missing');
    await wk.close(); asrv.close();
  } else console.log('  SKIP phone app (no app folder given)');
  });

  const pass = R.filter(r => r.pass).length;
  console.log('\nRESULT ' + pass + ' of ' + R.length + ' passed');
  R.filter(r => !r.pass).forEach(r => console.log('  STILL FAILS ' + r.id + ' ' + r.what + ' :: ' + r.detail.slice(0, 300)));
  fs.writeFileSync(OUT, JSON.stringify({ pass, total: R.length, at: new Date().toISOString(), results: R }, null, 1));
})().catch(e => { console.log('CRASH ' + (e.stack || e)); process.exit(2); });
