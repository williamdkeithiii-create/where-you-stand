// Live check of trending stories on https://whereyoustand.app (site and ?source=app). Changes nothing.
const { chromium } = require(process.env.PW);
const BASE = 'https://whereyoustand.app/';
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const TR = await (await fetch(BASE + 'data/trending.json?x=' + Date.now())).json();
  const S = TR.stories[0];
  ok(S && S.votes.length === 5, 'live trending file has the story with 5 votes');
  async function page(q, zip) {
    const p = await b.newPage({ viewport: { width: 390, height: 844 } }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.goto(BASE + q, { waitUntil: 'load' });
    await p.evaluate(z => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); if (z) localStorage.setItem('wys_zip', z); }, zip);
    await p.reload({ waitUntil: 'load' }); await p.waitForTimeout(5000); p.errs = errs; return p;
  }
  for (const q of ['', '?source=app']) {
    const p = await page(q, null);
    const t = await p.evaluate(() => { const e = document.getElementById('wysTrending'); return e ? { vis: e.offsetParent !== null, txt: e.innerText } : null; });
    ok(t && t.vis, (q || 'site') + ': Trending section shows with no ZIP');
    ok(t && t.txt.includes('John Wayne'), (q || 'site') + ': John Wayne Airport story shows');
    ok(t && S.votes.every(v => t.txt.includes(v.n)), (q || 'site') + ': all 5 supervisors listed');
    ok(t && /never/i.test(t.txt) && /grade/i.test(t.txt), (q || 'site') + ': says it is never part of a grade');
    ok(p.errs.length === 0, (q || 'site') + ': no script errors ' + p.errs.join(' | '));
    await p.close();
  }
  const oc = await page('', '92626');
  const m = await oc.evaluate(() => ({ you: !!document.querySelector('#wysTrending .tr-you'), lines: [...document.querySelectorAll('.tr-add')].map(e => e.textContent) }));
  console.log('LINES:\n' + m.lines.map(l => '   ' + l).join('\n'));
  console.log('CARDS:\n' + (await oc.evaluate(() => [...document.querySelectorAll('.tr-add')].map(e => { const c = e.closest('.card,[class*=card]'); return '   ' + (c ? c.className + ' | ' + c.innerText.replace(/\s+/g,' ').slice(0,160) : 'no card'); }).join('\n'))));
  ok(m.you, 'ZIP 92626 (Costa Mesa): story marked as your officials');
  ok(m.lines.length === 5 && m.lines.every(l => /Not part of any grade/.test(l)), 'ZIP 92626: 5 supervisor card lines, each "Not part of any grade" (' + m.lines.length + ')');
  ok(oc.errs.length === 0, 'ZIP 92626: no script errors ' + oc.errs.join(' | '));
  const ny = await page('', '10001');
  const k = await ny.evaluate(() => ({ you: !!document.querySelector('#wysTrending .tr-you'), shown: !!document.querySelector('#wysTrending .tr-s'), lines: document.querySelectorAll('.tr-add').length }));
  ok(k.shown && !k.you && k.lines === 0, 'ZIP 10001 (New York): sees the story, not marked, nothing added to cards');
  console.log('\n' + (n - bad) + ' of ' + n + ' passed'); await b.close(); process.exit(bad ? 1 : 0);
})();
