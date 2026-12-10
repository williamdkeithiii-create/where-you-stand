// Checks the live site after the Dec 10 roster fixes: new names, vacancies, no script errors.
const { chromium } = require(process.env.PW);
const want = {"L32001":"Alexis E. Esparza","L32015":"Miguel Dávila","L32023":"Denise Daniels Fanning","U32020":"Danielle Gallant","U32006":"Vacant","U23029":"Vacant","L05008":"Kara Armas","L35037":"Lori Martinez","L35041":"Yolanda Jaramillo","U12039":"Vacant","L2721A":"Vacant","U48022":"Vacant"};
(async () => {
  const b = await chromium.launch(); const p = await b.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await p.goto('https://whereyoustand.app/?rc=' + Date.now(), { waitUntil: 'load' }); await p.waitForTimeout(2500);
  const r = await p.evaluate(k => ({ got: Object.fromEntries(Object.keys(k).map(x => [x, LEGN[x]])), nvac: Object.values(LEGN).filter(v => /^vacant$/i.test(v)).length,
    cov: (document.getElementById('cov-state') || {}).textContent || '', grp: (() => { try { const d = legCardGroup({ SU: ['32006'], SL: ['32015'] }, 'NV'); return d.textContent; } catch (e) { return 'ERR ' + e; } })() }), want);
  let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  Object.keys(want).forEach(k => ok(r.got[k] === want[k], k + ': ' + r.got[k]));
  ok(r.nvac === 16, 'vacant seats: ' + r.nvac);
  ok(errs.length === 0, 'no script errors (' + errs.join(' | ') + ')');
  console.log('  coverage line: ' + r.cov); console.log('  NV group text: ' + r.grp.slice(0, 300));
  await b.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
