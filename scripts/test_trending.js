// Trending stories (data/trending.json): shown to everyone in every ZIP, marked for people whose officials are in the
// story, added to "Your officials", never changing a grade, gone after their end date, and safe when the file is missing.
// Run: PW=<path to playwright> node scripts/test_trending.js
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8766);
const TR = JSON.parse(fs.readFileSync('data/trending.json', 'utf8'));
const S = TR.stories.find(x => x.zips && x.votes && x.votes.length); const C = TR.stories.find(x => x.rolls && x.rolls.length);
(async () => {
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  // The vote behind the headline is a paid feature: tests act as a member unless member: false
  const mem = (p, opts) => opts.member === false ? null : p.evaluate(() => localStorage.setItem('wysMember', 'test'));
  async function page(vp, opts = {}) {
    const p = await b.newPage({ viewport: vp }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8766'), r => r.abort());
    if (opts.trending !== undefined) await p.route('**/data/trending.json', r => opts.trending === null ? r.fulfill({ status: 404, body: '' }) : r.fulfill({ status: 200, contentType: 'application/json', body: opts.trending }));
    await p.goto('http://localhost:8766/' + (opts.q || ''), { waitUntil: 'load' });
    if (opts.prof) { await p.evaluate(P => { localStorage.clear(); localStorage.setItem('wys_zip', P.zip); localStorage.setItem('wysProfile', JSON.stringify(P)); localStorage.setItem('wysOnbSeen', '1'); }, opts.prof); await mem(p, opts); await p.reload({ waitUntil: 'load' }); }
    else if (opts.zip) { await p.evaluate(z => { localStorage.clear(); localStorage.setItem('wys_zip', z); localStorage.setItem('wysOnbSeen', '1'); }, opts.zip); await mem(p, opts); await p.reload({ waitUntil: 'load' }); }
    else { await p.evaluate(() => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); }); await mem(p, opts); await p.reload({ waitUntil: 'load' }); }
    await p.waitForTimeout(2500); p.errs = errs; return p;
  }
  const info = p => p.evaluate(SID => { const t = document.getElementById('wysTrending'); const L = document.getElementById('trList');
    return { exists: !!t, visible: !!t && t.offsetParent !== null, stories: L ? L.querySelectorAll('.tr-s').length : 0, text: L ? L.textContent.replace(/\s+/g, ' ') : '',
      votes: L ? [...L.querySelectorAll('.tr-s[data-id="' + SID + '"] ul:not(.tr-rolls):not(.tr-yours) li strong')].map(x => x.textContent) : [], tag: !!document.querySelector('#trList .tr-s[data-id="' + SID + '"] .tr-you'),
      links: L ? [...L.querySelectorAll('a')].map(a => a.href) : [], cards: [...document.querySelectorAll('#officials .tr-add')].length,
      lines: [...document.querySelectorAll('#officials .meta')].map(m => m.textContent).filter(t => /^The vote behind the headline/.test(t) && !/Story:/.test(t)),
      clines: [...document.querySelectorAll('#officials .meta')].map(m => m.textContent).filter(t => /^The vote behind the headline/.test(t) && /Story:/.test(t)),
      pct: [...document.querySelectorAll('#officials .card:not(.tr-add) .pct, .gov-rc .grade, .rc-grade')].map(x => x.textContent.trim()) }; }, S.id);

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
    ok(r.stories === TR.stories.length && !r.tag && r.lines.length === 0, 'ZIP 10001 sees the county story, unmarked, nothing from it added to its officials' + w); await p.close();

    // 5. A story past its end date never shows, even if the hourly refresh stopped
    const old = JSON.parse(JSON.stringify(TR)); old.stories.forEach(s => { s.until = '2026-01-01'; });
    p = await page(vp, { trending: JSON.stringify(old) }); r = await info(p);
    ok(r.stories === 0 && /No trending stories right now/.test(r.text), 'a story past its end date is hidden' + w); await p.close();

    // 6. Broken file: no crash
    p = await page(vp, { trending: '{not json' }); r = await info(p);
    ok(p.errs.length === 0 && /could not load/i.test(r.text), 'a broken file shows the "could not load" note with no script errors' + w); await p.close();

    // 8. The vote behind the headline: a Congress story shows every official roll call, your own members, every name
    if (C) {
      const P = { v: 1, zip: '92626', g: '0647', st: 'CA', issues: [], follows: [], alerts: false, seen: {}, done: true };
      p = await page(vp, { prof: P });
      const c = await p.evaluate(id => { const el = document.querySelector('.tr-s[data-id="' + id + '"]'); if (!el) return null;
        return { rolls: el.querySelectorAll('.tr-rolls > li').length, links: [...el.querySelectorAll('.tr-rolls a')].map(a => a.href),
          yours: [...el.querySelectorAll('.tr-yours li')].map(x => x.textContent), text: el.textContent }; }, C.id);
      ok(c && c.rolls === C.rolls.length, `all ${C.rolls.length} official roll calls show on "${C.t}"` + w);
      ok(c && C.rolls.every(x => c.links.includes(x.u)) && c.links.every(h => /^https:\/\/(clerk\.house\.gov|www\.senate\.gov)\//.test(h)), 'every roll call links to its official House or Senate record' + w);
      const mine = Object.keys(C.mem).filter(k => { const m = C.mem[k]; return (m[3] === 'H' && m[4] === P.g) || (m[3] === 'S' && m[2] === P.st); });
      const words = { Y: 'Yes', N: 'No', P: 'Present', NV: 'Did not vote' };
      ok(c && c.yours.length === mine.length && mine.every(k => c.yours.some(t => t.startsWith(C.mem[k][0]) && C.rolls.every((r, i) => !C.cv[k][i] || r.ch !== C.mem[k][3] || t.includes(words[C.cv[k][i]])))),
        `"Your members of Congress" shows ${mine.length} members with each vote as recorded` + w);
      const cnt = await p.evaluate(id => { const d = document.querySelector('.tr-s[data-id="' + id + '"] details.tr-all'); d.open = true; return new Promise(res => setTimeout(() => res([...d.querySelectorAll('strong')].map(x => x.textContent)), 300)); }, C.id);
      const t0 = C.rolls[0].tot, want = [['Yes', t0.Y], ['No', t0.N], ['Present', t0.P], ['Did not vote', t0.V]].filter(x => x[1]).map(x => x[0] + ' (' + x[1] + ')');
      ok(JSON.stringify(cnt) === JSON.stringify(want), 'every member\'s vote lists ' + cnt.join(', ') + ' = the official total' + w);
      ok(/never count toward any grade/i.test(await p.evaluate(() => document.getElementById('trList').textContent)), 'it says trending never counts toward a grade' + w);
      const withP = (await info(p)).pct; const cl = (await info(p)).clines;
      ok(cl.length >= 1 && cl.every(t => /Not part of any grade/.test(t)), `"The vote behind the headline" is on ${cl.length} of your members' cards, each "Not part of any grade"` + w);
      ok(p.errs.length === 0, 'no script errors on the Congress story (' + p.errs.join(' | ') + ')' + w); await p.close();
      p = await page(vp, { prof: P, trending: null }); r = await info(p);
      ok(JSON.stringify(r.pct) === JSON.stringify(withP) && withP.length > 0, `grades on ${withP.length} cards are the same with and without the vote behind the headline` + w); await p.close();
    }
    // 9. A story with no vote (court ruling, executive order) says "No recorded vote"; state and local votes say they can post late
    { const x = JSON.parse(JSON.stringify(TR)); const k = JSON.parse(JSON.stringify(S)); Object.assign(k, { id: 't-court', kind: 'court', votes: [], novote: 'This was a court ruling, not a vote by elected officials.' }); x.stories.push(k);
      p = await page(vp, { trending: JSON.stringify(x) });
      const z = await p.evaluate(() => ({ nv: !!document.querySelector('.tr-s[data-id="t-court"] .tr-novote'), t: (document.querySelector('.tr-s[data-id="t-court"] .tr-novote') || {}).textContent || '',
        late: !!document.querySelector('.tr-s .tr-late') }));
      ok(z.nv && /No recorded vote/.test(z.t), 'a court ruling shows "No recorded vote" and why' + w);
      ok(z.late, 'state and local stories note their votes can post days late' + w);
      ok(p.errs.length === 0, 'no script errors with a no-vote story' + w); await p.close(); }

    // 10. Paid feature: a visitor who isn't a member sees the stories but not the votes, and no vote lines on cards
    if (C) {
      const P = { v: 1, zip: '92626', g: '0647', st: 'CA', issues: [], follows: [], alerts: false, seen: {}, done: true };
      p = await page(vp, { prof: P, member: false });
      const q = await p.evaluate(() => { const L = document.getElementById('trList'); return { stories: L.querySelectorAll('.tr-s').length, locks: L.querySelectorAll('.tr-s .tr-lock').length,
        rolls: L.querySelectorAll('.tr-rolls, .tr-yours, [data-paid="vote"]').length, cards: [...document.querySelectorAll('#officials .meta')].filter(m => /^The vote behind the headline/.test(m.textContent)).length }; });
      ok(q.stories >= 2 && q.locks === q.stories, `a visitor who isn't a member still sees all ${q.stories} stories, each with the vote behind the headline locked` + w);
      ok(q.rolls === 0 && q.cards === 0, 'no votes, no member lists and no card lines show without membership' + w);
      await p.click('.tr-s .tr-try'); await p.waitForTimeout(500);
      const u = await p.evaluate(() => ({ rolls: document.querySelectorAll('#trList .tr-rolls').length, cards: [...document.querySelectorAll('#officials .meta')].filter(m => /^The vote behind the headline/.test(m.textContent)).length }));
      ok(u.rolls >= 1 && u.cards >= 1, 'trying membership on the test version shows the votes and the card lines' + w);
      ok(p.errs.length === 0, 'no script errors on the locked view (' + p.errs.join(' | ') + ')' + w); await p.close();
    }
    // 11. In their own words: next to the vote, each member's statement or video from their own official site; reps you follow get the same
    if (C) {
      const x = JSON.parse(JSON.stringify(TR)); const c = x.stories.find(y => y.id === C.id);
      const other = Object.keys(c.mem).find(k => c.mem[k][3] === 'H' && c.mem[k][4] !== '0647');
      c.said = { M001241: [{ t: 'Min statement on the funding bill', u: 'https://min.house.gov/media/press-releases/funding', d: '2026-12-11T18:00:00Z', k: 'Statement' },
                           { t: 'Video: Min on the floor', u: 'https://min.house.gov/media/videos/floor', d: '2026-12-11T19:00:00Z', k: 'Video' }], P000145: [] };
      c.said[other] = [{ t: 'Their statement on the bill', u: 'https://example.house.gov/news/1', d: '2026-12-11T18:00:00Z', k: 'Statement' }];
      const P = { v: 1, zip: '92626', g: '0647', st: 'CA', issues: [], follows: ['M001241', other], alerts: false, seen: {}, done: true };
      p = await page(vp, { prof: P, trending: JSON.stringify(x) });
      const q = await p.evaluate(([id, other]) => { const el = document.querySelector('.tr-s[data-id="' + id + '"]'); const row = b => el.querySelector('li[data-b="' + b + '"]');
        const w = b => [...(row(b) || document.createElement('i')).querySelectorAll('.tr-words')].map(z => ({ k: z.dataset.w, t: z.textContent, a: (z.querySelector('a') || {}).href || '' }));
        return { min: w('M001241'), pad: w('P000145'), sch: w('S001150'), fol: !!el.querySelector('.tr-fol li[data-b="' + other + '"]'), folw: w(other) }; }, [C.id, other]);
      ok(q.min.length === 2 && q.min.every(z => z.k === 'said' && /^https:\/\/min\.house\.gov\//.test(z.a)) && /Video, Said/.test(q.min[1].t) && /Statement, Said/.test(q.min[0].t),
        'your member\'s statement and video show next to their vote, each marked and linked to their own official site' + w);
      ok(q.pad.length === 1 && q.pad[0].k === 'none', 'a member who said nothing on it shows "no statement on this on their official site yet"' + w);
      ok(q.sch.length === 1 && q.sch[0].k === 'unchecked', 'a member whose site hasn\'t been read shows as not checked, not as silent' + w);
      ok(q.fol && q.folw.length === 1 && q.folw[0].k === 'said', 'a rep you follow outside your district shows under "How members you follow voted on this" with their vote and their own words' + w);
      ok(p.errs.length === 0, 'no script errors with statements (' + p.errs.join(' | ') + ')' + w); await p.close();
      p = await page(vp, { prof: P, trending: JSON.stringify(x), member: false });
      ok(await p.evaluate(() => document.querySelectorAll('.tr-words, .tr-fol').length === 0), 'statements and followed reps\' votes are members only' + w); await p.close();
    }
    // 7. Phone app opens the site with ?source=app: same stories
    p = await page(vp, { q: '?source=app' }); r = await info(p);
    ok(r.stories === TR.stories.length, 'the phone app address shows the same stories' + w); await p.close();
  }
  console.log(`\n${n - bad} of ${n} passed`);
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
