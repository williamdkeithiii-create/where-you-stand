// Trending stories (data/trending.json): shown to everyone in every ZIP, marked for people whose officials are in the
// story, added to "Your officials", never changing a grade, gone after their end date, and safe when the file is missing.
// Run: PW=<path to playwright> node scripts/test_trending.js
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8766);
const TR = JSON.parse(fs.readFileSync('data/trending.json', 'utf8'));
const S = TR.stories[0];
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  async function page(vp, opts = {}) {
    const p = await b.newPage({ viewport: vp }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8766'), r => r.abort());
    if (opts.trending !== undefined) await p.route('**/data/trending.json', r => opts.trending === null ? r.fulfill({ status: 404, body: '' }) : r.fulfill({ status: 200, contentType: 'application/json', body: opts.trending }));
    await p.goto('http://localhost:8766/' + (opts.q || ''), { waitUntil: 'load' });
    const m = opts.member !== false; // members see the votes (test flag); opts.member === false is a visitor
    await p.evaluate(([z, m]) => { localStorage.clear(); if (z) localStorage.setItem('wys_zip', z); localStorage.setItem('wysOnbSeen', '1'); if (m) localStorage.setItem('wysMember', 'test'); }, [opts.zip || '', m]); await p.reload({ waitUntil: 'load' });
    await p.waitForTimeout(2500); p.errs = errs; return p;
  }
  const info = p => p.evaluate(() => { const t = document.getElementById('wysTrending'); const L = document.getElementById('trList');
    return { exists: !!t, visible: !!t && t.offsetParent !== null, stories: L ? L.querySelectorAll('.tr-s').length : 0, text: L ? L.textContent.replace(/\s+/g, ' ') : '',
      votes: L ? [...L.querySelectorAll('.tr-s li strong')].map(x => x.textContent) : [], tag: !!document.querySelector('#trList .tr-you'),
      links: L ? [...L.querySelectorAll('a')].map(a => a.href) : [], cards: [...document.querySelectorAll('#officials .tr-add')].length,
      lines: [...document.querySelectorAll('#officials .meta')].map(m => m.textContent).filter(t => /In trending news/.test(t)),
      pct: [...document.querySelectorAll('#officials .card:not(.tr-add) .pct, .gov-rc .grade, .rc-grade')].map(x => x.textContent.trim()) }; });

  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width;
    // 1. New visitor, no ZIP: story shows for everyone, no "your officials" mark
    let p = await page(vp); let r = await info(p);
    ok(r.exists && r.visible, 'Trending shows on the home screen' + w);
    ok(r.stories === TR.stories.length, `all ${TR.stories.length} live stories show with no ZIP` + w);
    ok(r.votes.join(',') === S.votes.map(v => v.v).join(','), 'each official\'s vote matches the checked record (' + r.votes.join(',') + ')' + w);
    ok(/never count toward any grade/i.test(r.text), 'the page says trending never counts toward a grade' + w);
    ok(!r.tag, 'no "Your officials" mark without a ZIP' + w);
    ok(r.links.length > 0 && r.links.every(h => h.startsWith('https://')), `all ${r.links.length} links are https` + w);
    ok(r.links.includes(S.action.u), 'the official record link is shown' + w);
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'no sideways scroll' + w);
    ok(p.errs.length === 0, 'no script errors (' + p.errs.join(' | ') + ')' + w); await p.close();

    // 2. ZIP inside the story's area (Costa Mesa 92626, Orange County): marked, listed first, officials added
    const inZip = (S.zips || []).includes('92626') ? '92626' : (S.zips || [])[0];
    ok(!!inZip, 'the story has a ZIP list (' + (S.zips || []).length + ' ZIPs)');
    if (inZip) {
      p = await page(vp, { zip: inZip }); r = await info(p);
      ok(r.tag, 'ZIP ' + inZip + ' sees "Your officials" on the story' + w);
      ok(r.stories === TR.stories.length, 'the same stories show in ZIP ' + inZip + w);
      ok(r.lines.length === S.votes.length, `"Your officials" shows ${r.lines.length} of ${S.votes.length} votes, each "Not part of any grade"` + w);
      ok(r.lines.every(t => /Not part of any grade/.test(t)), 'every added line says it is not part of any grade' + w);
      const withP = r.pct;
      ok(p.errs.length === 0, 'no script errors in ZIP ' + inZip + ' (' + p.errs.join(' | ') + ')' + w); await p.close();
      // 3. Grades are the same with or without trending stories
      p = await page(vp, { zip: inZip, trending: null }); r = await info(p);
      ok(JSON.stringify(r.pct) === JSON.stringify(withP) && withP.length > 0, `grades on ${withP.length} cards are the same with and without trending` + w);
      ok(/could not load/i.test(r.text), 'a missing file shows a plain "could not load" note' + w);
      ok(p.errs.length === 0, 'no script errors when the file is missing' + w); await p.close();
    }
    // 4. ZIP outside the area (New York 10001): story still shows, no mark, nothing added
    p = await page(vp, { zip: '10001' }); r = await info(p);
    ok(r.stories === TR.stories.length && !r.tag && r.cards === 0, 'ZIP 10001 sees the story, unmarked, nothing added to its officials' + w); await p.close();

    // 5. A story past its end date never shows, even if the hourly refresh stopped
    const old = JSON.parse(JSON.stringify(TR)); old.stories.forEach(s => { s.until = '2026-01-01'; });
    p = await page(vp, { trending: JSON.stringify(old) }); r = await info(p);
    ok(r.stories === 0 && /No trending stories right now/.test(r.text), 'a story past its end date is hidden' + w); await p.close();

    // 6. Broken file: no crash
    p = await page(vp, { trending: '{not json' }); r = await info(p);
    ok(p.errs.length === 0 && /could not load/i.test(r.text), 'a broken file shows the "could not load" note with no script errors' + w); await p.close();

    // 7. Phone app opens the site with ?source=app: same stories
    p = await page(vp, { q: '?source=app' }); r = await info(p);
    ok(r.stories === TR.stories.length, 'the phone app address shows the same stories' + w); await p.close();

    // 8. Paywall (Will, Dec 15): a visitor who is not a member sees the stories but not how anyone voted
    for (const z of ['', inZip].filter((x, i) => i === 0 || x)) {
      p = await page(vp, { zip: z, member: false }); r = await info(p);
      const lk = await p.evaluate(() => document.querySelectorAll('#trList [data-paid="lock"]').length);
      ok(r.stories === TR.stories.length && r.votes.length === 0 && lk === r.stories, 'a non-member sees every story locked, with no votes' + (z ? ' in ZIP ' + z : '') + w);
      ok(r.lines.length === 0 && r.cards === 0, 'a non-member gets no vote lines or vote cards under their officials' + (z ? ' in ZIP ' + z : '') + w);
      ok(!r.links.includes(S.action.u) || (S.facts || []).some(f => f.u === S.action.u), 'the vote record is behind the lock' + w);
      ok(p.errs.length === 0, 'no script errors for a non-member (' + p.errs.join(' | ') + ')' + w);
      await p.click('#trList .tr-try'); await p.waitForTimeout(400); r = await info(p);
      ok(r.votes.join(',') === S.votes.map(v => v.v).join(','), 'trying the test version shows the votes' + w); await p.close();
    }
  }
  console.log(`\n${n - bad} of ${n} passed`);
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
