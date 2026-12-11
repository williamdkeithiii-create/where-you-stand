// Quiz check (test branch): walks the 10-question quiz both ways, the first-visit sheet and the older pop-up,
// and confirms every question shows both sides, the answers are saved and officials get a match. Changes nothing.
const { chromium } = require('playwright');
const base = process.argv[2] || 'http://127.0.0.1:8000/';
(async () => {
  const b = await chromium.launch(); let fails = 0;
  const ok = (c, m, x) => { console.log((c ? 'PASS ' : 'FAIL ') + m + (x ? ' :: ' + x : '')); if (!c) fails++; };
  const page = await b.newPage({ viewport: { width: 390, height: 844 } }); const errs = [];
  page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await page.goto(base + '?quiz=1', { waitUntil: 'load' }); await page.waitForTimeout(2500);
  const n = await page.evaluate(() => ISSUES.length);
  ok(n === 10, 'Quiz has 10 questions', n);
  ok(await page.evaluate(() => ISSUES.every(i => i.w && i.w.length === 2 && i.s.length < 150)), 'Every question has both sides and a short statement');
  ok(await page.evaluate(() => ISSUES.every(i => (KEYV[i.k] || []).length > 0)), 'Every question still maps to real roll-call votes');
  await page.evaluate(() => { const d = document.getElementById('wysOnb'); if (d) d.hidden = true; window.WYS_ME.open(2); }); await page.waitForTimeout(400);
  const first = await page.evaluate(() => document.querySelector('#wysOnb').innerText);
  ok(/No right or wrong answers/.test(first), 'Question 1 shows the welcome line');
  const seen = [];
  for (let q = 0; q < n; q++) {
    const t = await page.evaluate(() => document.querySelector('#wysOnb').innerText);
    seen.push(/Supporters say:/.test(t) && /Opponents say:/.test(t) && new RegExp('Question ' + (seen.length + 1) + ' of 10').test(t));
    await page.click('#wysOnb [data-qa="' + (q % 2 ? '-1' : '2') + '"]'); await page.waitForTimeout(150);
  }
  ok(seen.every(Boolean), 'Sheet: each of 10 questions shows its number and both sides', JSON.stringify(seen));
  const done = await page.evaluate(() => { const x = document.querySelector('#wysOnb .onb-next'); if (!x || x.disabled) return false; x.click(); return true; });
  ok(done, 'Last step has a working Done button');
  await page.waitForTimeout(500);
  const got = await page.evaluate(() => { const a = (JSON.parse(localStorage.getItem('wys2') || '{}') || {}).a || answers || {}; return ISSUES.filter(i => typeof a[i.k] === 'number' || typeof answers[i.k] === 'number').length; });
  ok(got === 10, 'All 10 answers saved', got);
  const m = await page.evaluate(() => { try { return CONGO.filter(o => match(o) != null).length; } catch (e) { return 'err ' + e; } });
  ok(typeof m === 'number' && m > 400, 'Members of Congress get a match score', m);
  // older pop-up quiz
  const p2 = await b.newPage(); p2.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await p2.goto(base, { waitUntil: 'load' }); await p2.waitForTimeout(2000);
  await p2.evaluate(() => { try { document.getElementById('wysOnb').hidden = true; } catch (e) {} delete window.WYS_ME; document.getElementById('quizBtn').click(); });
  await p2.waitForTimeout(300);
  const pop = await p2.evaluate(() => ({ s: document.getElementById('qstmt').textContent, w: document.getElementById('qwhy').textContent, p: document.getElementById('qprog').textContent }));
  ok(/of 10/.test(pop.p) && /Supporters say/.test(pop.w) && pop.s.length > 10, 'Pop-up quiz shows question and both sides', JSON.stringify(pop).slice(0, 200));
  ok(errs.length === 0, 'No page errors', errs.join(' | '));
  await b.close(); console.log(fails ? fails + ' FAILED' : 'ALL PASSED'); process.exit(fails ? 1 : 0);
})();
