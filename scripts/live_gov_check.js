// Checks the live site after the governor switch went out: today nothing visible changes.
const { chromium } = require(process.env.PW);
const fs = require('fs');
const list = JSON.parse(fs.readFileSync('data/gov_next.json', 'utf8')).governors;
(async () => {
  const b = await chromium.launch(); const p = await b.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await p.goto('https://whereyoustand.app/?gv=' + Date.now(), { waitUntil: 'load' }); await p.waitForTimeout(2500);
  const r = await p.evaluate(sts => {
    const out = {};
    sts.forEach(st => { const g = GOVS.find(x => x.st === st); const s = STATES.find(x => x.n === NAME_BY_ABBR[st]);
      out[st] = { gov: g && g.governor, map: s && BY[s.id].list[0] && BY[s.id].list[0].name }; });
    return { out, slot: typeof GOV_NEXT !== 'undefined' ? GOV_NEXT.length : -1, ready: typeof GOV_NEXT !== 'undefined' ? GOV_NEXT.filter(x => x.certified).length : -1,
             switched: typeof GOV_NOW !== 'undefined' ? Object.keys(GOV_NOW).length : -1, graded: (window.WYS_GOV || []).length, now: new Date().toISOString() };
  }, list.map(x => x.st));
  let bad = 0;
  const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  ok(r.slot === list.length && r.ready === list.filter(x => x.switch_ready).length, 'live page has the switch list (' + r.slot + ' states, ' + r.ready + ' ready)');
  ok(r.switched === 0, 'nothing has switched yet today (' + r.now + ')');
  ok(errs.length === 0, 'no script errors (' + errs.join(' | ') + ')');
  list.forEach(x => ok(r.out[x.st].gov === x.outgoing && r.out[x.st].map === x.outgoing, x.st + ': still shows ' + x.outgoing));
  ok(r.graded === 46, 'report cards shown: ' + r.graded + ' (46 before the change)');
  await b.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
