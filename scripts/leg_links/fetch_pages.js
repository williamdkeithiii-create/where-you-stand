// Test branch (leg-links): open official legislature pages and save what they show, for matching state lawmakers to their official pages.
// Polite: one page at a time, 1.5 s between pages. Stops a host after a block (403/429 or a bot check).
const { chromium } = require(process.env.PW); const fs = require('fs'); const path = require('path');
const [, , listFile, outDir] = process.argv; fs.mkdirSync(outDir, { recursive: true });
const targets = JSON.parse(fs.readFileSync(listFile, 'utf8'));
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext(); const blocked = new Set(); const summary = [];
  for (const t of targets) {
    const host = new URL(t.url).host; if (blocked.has(host)) { summary.push({ id: t.id, url: t.url, skipped: 'host blocked earlier' }); continue; }
    const p = await ctx.newPage(); let rec = { id: t.id, url: t.url };
    try {
      const r = await p.goto(t.url, { waitUntil: 'domcontentloaded', timeout: 45000 });
      try { await p.waitForLoadState('networkidle', { timeout: 12000 }); } catch (e) {}
      await p.waitForTimeout(t.wait || 1500);
      rec.status = r ? r.status() : 0; rec.final = p.url(); rec.title = await p.title();
      rec.text = (await p.evaluate(() => document.body ? document.body.innerText : '')).slice(0, 400000);
      rec.links = await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(a => [a.href, (a.innerText || a.title || a.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 200), (a.closest('tr,li,article,.card,div') || a).innerText.trim().replace(/\s+/g, ' ').slice(0, 300)]));
      if (t.html) rec.html = (await p.content()).slice(0, 3000000);
      rec.botcheck = /captcha|are you a robot|verify you are human|access denied|attention required|just a moment/i.test(rec.title + ' ' + rec.text.slice(0, 2000));
      if (rec.status === 403 || rec.status === 429 || rec.botcheck) blocked.add(host);
    } catch (e) { rec.error = String(e).slice(0, 300); }
    await p.close(); fs.writeFileSync(path.join(outDir, t.id + '.json'), JSON.stringify(rec));
    summary.push({ id: t.id, url: t.url, status: rec.status, final: rec.final, title: rec.title, links: (rec.links || []).length, textlen: (rec.text || '').length, botcheck: rec.botcheck, error: rec.error });
    console.log(JSON.stringify(summary[summary.length - 1]));
    await new Promise(r => setTimeout(r, 1500));
  }
  fs.writeFileSync(path.join(outDir, '_summary.json'), JSON.stringify(summary, null, 1)); await b.close();
})().catch(e => { console.log('CRASH', e); process.exit(1); });
