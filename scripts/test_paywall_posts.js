// Reps' posts are paid (Will, Dec 15, 2026): a public visitor sees no rep's posts anywhere on the page (no live-posts
// ticker in the Congress section, no newest post on a member's Votecard). A paid test member (localStorage
// wysMember=test) still sees them. The administration bar with its grade stays free for testers either way.
// Run locally: PW=<playwright> node scripts/test_paywall_posts.js     Live: BASE=https://whereyoustand.app/ PW=... node ...
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const LIVE = !!process.env.BASE; const PORT = 8771; let srv = null;
if (!LIVE) srv = http.createServer((q, s) => { let f = path.join(process.cwd(), decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(PORT);
const BASE = process.env.BASE || ('http://localhost:' + PORT + '/');
const S = JSON.parse(fs.readFileSync('data/social.json', 'utf8')); const URLS = new Set();
Object.entries(S.docs || {}).forEach(([id, d]) => { if (!/^posts_/.test(id)) return; Object.values((d && d.m) || {}).forEach(L => (L || []).forEach(p => p && p.u && URLS.add(p.u))); });
(async () => {
  if (LIVE) { let live = false; for (let i = 0; i < 30 && !live; i++) { try { live = (await (await fetch(BASE + '?nc=' + Date.now())).text()).includes('paidX'); } catch (_) {} if (!live) await new Promise(r => setTimeout(r, 20000)); }
    if (!live) { console.log('  FAIL live page does not have the new version yet'); process.exit(1); } console.log('  ok   live page has the new version'); }
  const b = await chromium.launch(); let bad = 0, n = 0; const ok = (c, w) => { n++; if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const look = async (vp, paid, tester) => {
    const c = await b.newContext({ viewport: vp }); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 160)));
    if (!LIVE) await p.route(u => !u.href.startsWith(BASE), r => r.abort());
    await p.goto(BASE, { waitUntil: 'load' });
    await p.evaluate(([paid, tester]) => { localStorage.clear(); localStorage.setItem('wysOnbSeen', '1'); localStorage.setItem('wys_zip', '90012'); if (paid) localStorage.setItem('wysMember', 'test'); if (tester) localStorage.setItem('wysTester', '1'); }, [paid, tester]);
    await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(LIVE ? 9000 : 5000);
    await p.evaluate(() => { const tab = document.querySelector('#mapTabs [data-tab="congress"], [data-tab="congress"]'); if (tab) tab.dispatchEvent(new MouseEvent('click', { bubbles: true })); }); await p.waitForTimeout(3000);
    await p.evaluate(() => { const t = document.getElementById('cgTick'); if (t) t.scrollIntoView(); }); await p.waitForTimeout(2500);
    // open the first member's Votecard from the Congress list, where the newest post used to show
    await p.evaluate(() => { const k = document.querySelector('#congWrap .cg-list [data-k], #congWrap button[data-k], #congWrap [data-k]') || document.querySelector('[data-k]'); if (k) k.dispatchEvent(new MouseEvent('click', { bubbles: true })); }); await p.waitForTimeout(1500);
    const r = await p.evaluate(U => { const hrefs = [...document.querySelectorAll('a[href]')].map(a => a.href); const T = document.getElementById('cgTick');
      return { postLinks: hrefs.filter(h => U.includes(h)).length, tick: !!T && !T.hidden && T.offsetParent !== null, tickItems: T ? T.querySelectorAll('.cg-ti').length : 0,
        cardPosts: document.querySelectorAll('.cm-x, .cm-xl').length, bar: !!document.getElementById('wysAdminBar'), grade: ((document.getElementById('abG') || {}).textContent || '').trim(),
        oldCopy: /see their posts first|Their posts come first/.test(document.documentElement.innerHTML) }; }, [...URLS]);
    await p.screenshot({ path: `test-shots/posts-${paid ? 'paid' : 'public'}-${vp.width}.png` }); await c.close(); r.errs = errs; return r;
  };
  fs.mkdirSync('test-shots', { recursive: true });
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const w = ' at ' + vp.width;
    let r = await look(vp, false, false);
    ok(r.postLinks === 0 && r.cardPosts === 0, `public visitor sees no rep's posts (${r.postLinks} post links, ${r.cardPosts} card posts)` + w);
    ok(!r.tick, 'public visitor sees no live-posts ticker in the Congress section' + w);
    ok(!r.oldCopy, 'follow copy no longer promises posts' + w);
    ok(r.errs.length === 0, 'no script errors for the public' + (r.errs[0] ? ' (' + r.errs[0] + ')' : '') + w);
    r = await look(vp, false, true);
    ok(r.postLinks === 0 && r.bar && /^[A-F]$|Grade coming/.test(r.grade), `free tester: administration bar and grade show (${r.grade}), no rep posts` + w);
    r = await look(vp, true, false);
    ok(r.postLinks > 0 && (r.tickItems > 0 || r.cardPosts > 0), `paid test member still sees reps' posts (${r.postLinks} post links, ${r.tickItems} ticker items, ${r.cardPosts} card posts)` + w);
    ok(r.errs.length === 0, 'no script errors for the paid member' + (r.errs[0] ? ' (' + r.errs[0] + ')' : '') + w);
  }
  console.log(`PAYWALL POSTS: ${n - bad} of ${n} checks passed`); await b.close(); if (srv) srv.close(); process.exit(bad ? 1 : 0);
})();
