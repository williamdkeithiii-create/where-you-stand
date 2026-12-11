// Test branch (leg-links): open official legislature pages and save what they show, for matching state lawmakers to their official pages.
// Polite: one page at a time per host, 1.5 s between pages on a host (up to 4 different hosts side by side). Stops a host after a block (403/429 or a bot check).
const { chromium } = require(process.env.PW); const fs = require('fs'); const path = require('path');
const [, , listFile, outDir] = process.argv; fs.mkdirSync(outDir, { recursive: true });
const targets = JSON.parse(fs.readFileSync(listFile, 'utf8'));
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext(); const blocked = new Set(); const summary = [];
  const groups = {}; for (const t of targets) (groups[new URL(t.url).host] = groups[new URL(t.url).host] || []).push(t);
  const queue = Object.values(groups);
  const worker = async () => { while (queue.length) { const g = queue.shift(); for (const t of g) await one(t); } };
  const one = async (t) => {
    const host = new URL(t.url).host; if (blocked.has(host)) { summary.push({ id: t.id, url: t.url, skipped: 'host blocked earlier' }); return; }
    const p = await ctx.newPage(); let rec = { id: t.id, url: t.url }; const bad = [];
    p.on('response', x => { if (x.status() >= 400 && bad.length < 20) bad.push(x.status() + ' ' + x.url().slice(0, 150)); }); p.on('requestfailed', x => { if (bad.length < 20) bad.push('failed ' + x.url().slice(0, 150)); }); p.on('pageerror', e => { if (bad.length < 20) bad.push('pageerror ' + String(e).slice(0, 150)); }); if (t.netlog) { rec.net = []; p.on('response', x => { if (rec.net.length < 60) rec.net.push(x.status() + ' ' + x.url().slice(0, 150)); }); }
    p.on('console', m => { if (m.type() === 'error' && bad.length < 20) bad.push('console ' + m.text().slice(0, 150)); });
    try {
      const r = await p.goto(t.url, { waitUntil: 'domcontentloaded', timeout: 45000 });
      if (!t.fast) { try { await p.waitForLoadState('networkidle', { timeout: 12000 }); } catch (e) {} }
      await p.waitForTimeout(t.wait || (t.fast ? 400 : 1500));
      rec.status = r ? r.status() : 0; rec.final = p.url(); rec.title = await p.title();
      rec.text = (await p.evaluate(() => document.body ? document.body.innerText : '')).slice(0, 400000);
      rec.botcheck = /captcha|are you a robot|verify you are human|access denied|attention required|just a moment/i.test(rec.title + ' ' + rec.text.slice(0, 2000));
      rec.links = await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(a => { const lt = (a.innerText || a.title || a.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 200);
        let ctx = '', el = a; for (let i = 0; i < 8 && el.parentElement; i++) { el = el.parentElement; const t = (el.innerText || '').trim().replace(/\s+/g, ' '); if (t.length > 700) break; if (/\d/.test(t) && t.length > lt.length + 3) { ctx = t; break; } }
        return [a.href, lt, ctx]; }));
      if (t.checks) { const fold = x => x.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); const body = fold(t.full ? await p.evaluate(() => document.body ? document.body.textContent : '') : (rec.text || ''));
        rec.checks = t.checks.map(([id, lasts, dre]) => { const hit = lasts.find(l => body.includes(fold(l))); const i = hit ? body.indexOf(fold(hit)) : -1;
          return [id, !!hit, dre ? new RegExp(dre, 'i').test(body) : null, i >= 0 ? (rec.text || '').slice(Math.max(0, i - 60), i + 90).replace(/\s+/g, ' ') : '']; });
        delete rec.text; delete rec.links; }
      if (t.last) { const body = rec.text; const low = body.toLowerCase(); rec.hasLast = low.includes(t.last.toLowerCase());
        rec.distHit = t.dist ? new RegExp(t.dist, 'i').test(body) : null; const i = low.indexOf(t.last.toLowerCase()); rec.snip = i >= 0 ? body.slice(Math.max(0, i - 80), i + 120).replace(/\s+/g, ' ') : '';
        delete rec.text; delete rec.links; }
      if (t.rowsel) { rec.clicks = []; const n = await p.locator(t.rowsel).count(); rec.nrows = n;
        for (let i = 0; i < Math.min(n, t.maxrows || 3); i++) { const row = p.locator(t.rowsel).nth(i); const txt = (await row.innerText()).replace(/\s+/g, ' ').slice(0, 200);
          try { await row.click({ timeout: 8000 }); await p.waitForTimeout(2500); rec.clicks.push([txt, p.url(), (await p.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ').slice(0, 300)]); } catch (e) { rec.clicks.push([txt, 'ERR ' + String(e).slice(0, 120)]); }
          if (p.url() !== t.url && !p.url().startsWith(t.url + '#/?')) { await p.goBack(); await p.waitForTimeout(2500); } await new Promise(r => setTimeout(r, 1500)); } }
      if (t.raw && r) { try { rec.raw = (await r.text()).slice(0, 3000000); } catch (e) { rec.raw = 'ERR ' + e; } }
      if (t.html) rec.html = (await p.content()).slice(0, 3000000);
      if (rec.status === 403 || rec.status === 429 || rec.botcheck) blocked.add(host);
    } catch (e) { rec.error = String(e).slice(0, 300); if (/ERR_CONNECTION_REFUSED|ERR_CONNECTION_RESET/.test(rec.error)) blocked.add(host); }
    rec.bad = bad; await p.close(); fs.writeFileSync(path.join(outDir, t.id + '.json'), JSON.stringify(rec));
    summary.push({ id: t.id, url: t.url, net: rec.net, status: rec.status, final: rec.final, title: rec.title, links: (rec.links || []).length, textlen: (rec.text || '').length, botcheck: rec.botcheck, error: rec.error, bad: (rec.bad || []).slice(0, 6), hasLast: rec.hasLast, distHit: rec.distHit, checks: (rec.checks || []).map(c => c[0] + ':' + (c[1] ? 'name' : 'NONAME') + (c[2] === null ? '' : c[2] ? '+dist' : ' NODIST')).join(' ') });
    console.log(JSON.stringify(summary[summary.length - 1]));
    await new Promise(r => setTimeout(r, 1500));
  };
  await Promise.all([worker(), worker(), worker(), worker()]);
  fs.writeFileSync(path.join(outDir, '_summary.json'), JSON.stringify(summary, null, 1)); await b.close();
})().catch(e => { console.log('CRASH', e); process.exit(1); });
