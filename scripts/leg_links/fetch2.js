// Test branch (leg-links-2): open official legislature pages in a real headless browser and save what they show
// (text, links, and any JSON the page itself loaded), for matching state lawmakers to their official pages.
// Polite: one page at a time, 2 s apart. Stops at a block (403/429) or a bot check and never works around it.
const { chromium } = require(process.env.PW); const fs = require('fs'); const path = require('path');
const [, , listFile, outDir] = process.argv; fs.mkdirSync(outDir, { recursive: true });
const targets = JSON.parse(fs.readFileSync(listFile, 'utf8'));
const BOT = /captcha|are you a robot|verify you are human|access denied|attention required|just a moment|checking your browser|you have been blocked/i;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext(); const blocked = new Set(); const summary = [];
  for (const t of targets) {
    const host = new URL(t.url).host;
    if (blocked.has(host)) { summary.push({ id: t.id, url: t.url, skipped: 'host blocked earlier' }); continue; }
    const p = await ctx.newPage(); const rec = { id: t.id, url: t.url, net: [], json: [] };
    p.on('response', async x => {
      if (rec.net.length < 120) rec.net.push(x.status() + ' ' + x.request().resourceType() + ' ' + x.url().slice(0, 200));
      const ct = (x.headers()['content-type'] || '');
      if (t.peek && x.request().resourceType() === 'script') { try { rec.net.push('PEEK ' + ct + ' ' + (await x.text()).slice(0, 600)); } catch (e) {} }
      if (t.json && /json/.test(ct) && rec.json.length < 40) { try { rec.json.push({ url: x.url(), body: (await x.text()).slice(0, 2000000) }); } catch (e) {} }
    });
    p.on('pageerror', e => rec.net.push('pageerror ' + String(e).slice(0, 200)));
    try {
      const r = await p.goto(t.url, { waitUntil: 'domcontentloaded', timeout: 60000 });
      try { await p.waitForLoadState('networkidle', { timeout: t.idle || 20000 }); } catch (e) {}
      if (t.waitfor) { try { await p.waitForSelector(t.waitfor, { timeout: 30000 }); } catch (e) { rec.waitfor = 'not found'; } }
      await p.waitForTimeout(t.wait || 2000);
      if (t.scroll) { for (let i = 0; i < t.scroll; i++) { await p.mouse.wheel(0, 4000); await p.waitForTimeout(700); } }
      rec.status = r ? r.status() : 0; rec.final = p.url(); rec.title = await p.title();
      rec.text = (await p.evaluate(() => document.body ? document.body.innerText : '')).slice(0, 600000);
      rec.botcheck = BOT.test(rec.title + ' ' + rec.text.slice(0, 1500));
      rec.links = await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(a => [a.href, (a.innerText || a.title || a.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 200)]));
      if (t.html) rec.html = (await p.content()).slice(0, 3000000);
      if (rec.status === 403 || rec.status === 429 || rec.botcheck) blocked.add(host);
    } catch (e) { rec.error = String(e).slice(0, 300); }
    await p.close(); fs.writeFileSync(path.join(outDir, t.id + '.json'), JSON.stringify(rec));
    const s = { id: t.id, url: t.url, status: rec.status, final: rec.final, title: rec.title, textlen: (rec.text || '').length, links: (rec.links || []).length, json: rec.json.length, botcheck: rec.botcheck, error: rec.error };
    summary.push(s); console.log(JSON.stringify(s));
    if (t.log) { console.log('NET ' + t.id + ' ' + JSON.stringify(rec.net)); console.log('JSONURLS ' + t.id + ' ' + JSON.stringify(rec.json.map(j => j.url + ' ' + j.body.length)));
      console.log('TEXT ' + t.id + ' ' + JSON.stringify((rec.text || '').slice(0, t.log)));
      const re = t.linkre ? new RegExp(t.linkre, 'i') : null; console.log('LINKS ' + t.id + ' ' + JSON.stringify((rec.links || []).filter(l => !re || re.test(l[0])).slice(0, 400)));
      if (t.jsonlog) for (const j of rec.json) console.log('JSON ' + t.id + ' ' + j.url + ' ' + j.body.slice(0, t.jsonlog)); if (t.html) { const h = rec.html; const i = t.htmlat ? Math.max(0, h.indexOf(t.htmlat) - 1500) : 0; console.log('HTML ' + t.id + ' ' + JSON.stringify(h.slice(i, i + 3000))); } }
    await new Promise(r => setTimeout(r, t.gap || 2000));
  }
  fs.writeFileSync(path.join(outDir, '_summary.json'), JSON.stringify(summary, null, 1)); await b.close();
})().catch(e => { console.log('CRASH', e); process.exit(1); });
