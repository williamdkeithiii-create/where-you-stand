// State lawmaker cards show an https official link (one card per state that got new links), and the link is the one in data/app.json.
const { chromium } = require(process.env.PW); const http = require('http'); const fs = require('fs'); const path = require('path');
const root = process.cwd();
// One fixed state lawmaker per state that got official links (Michigan's is a member-list link); KY, IA and NH Senate picks added in round 2.
const picks = {"AL": ["L01002", "Ben Harrison"], "AK": ["L02001", "Jeremy Bynum"], "AR": ["L05030", "Fran Cavenaugh"], "CO": ["L08035", "Lorena García"], "DE": ["L10001", "Nnamdi Chukwuocha"], "GA": ["L13113", "Sharon Henderson"], "IL": ["U17007", "Mike Simmons-Gessesse"], "KS": ["L20002", "Ken Collins"], "LA": ["L22012", "Chris Turner"], "MD": ["L24003", "Ken Kerr"], "MI": ["L26004", "Karen Whitsett"], "MT": ["L30001", "Neil Duram"], "NE": ["U31001", "Bob Hallstrom"], "NV": ["L32005", "Brittney Miller"], "NM": ["L35001", "Rod Montoya"], "NY": ["L36004", "Rebecca Kassay"], "ND": ["L38002", "Bert Anderson"], "OR": ["L41001", "Court Boice"], "PR": ["L72001", "Eddie Charbonier"], "RI": ["L44001", "Edith Ajello"], "SD": ["L46001", "Logan Manhart"], "UT": ["L49001", "Tom Peterson"], "WV": ["L54001", "Pat McGeehan"], "WY": ["L56001", "Chip Neiman"], "KY": ["U21038", "Mike Nemes"], "IA": ["U19014", "Sarah Garriott"], "NH": ["U33005", "Sue Prentiss"]};
const ROSTER = new Set(['MI']);
// Roster changes (data/leg_roster_changes.json): seat, new member, old member, party tag the card should show ('' = default tag), official page.
const changed = [
  ['L01001', 'Maurice McCaney', 'Phillip Pettus', 'Republican', 'https://alaleg.gov/house/leaders-and-members/maurice-mccaney'],
  ['U01010', 'Jesse Battles', 'Andrew Jones', 'Independent', 'https://alaleg.gov/senate/leaders-and-members/jesse-battles'],
  ['L10023', 'Dave Redlawsk', 'Mara Gorman', 'Democratic', 'https://housedems.delaware.gov/members/house-district-23/'],
  ['U10008', 'Mara Gorman', 'Dave Sokola', '', 'https://senatedems.delaware.gov/members/senate-district-8/']];
const srv = http.createServer((q, s) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html';
  fs.readFile(f, (e, b) => { if (e) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : f.endsWith('.json') ? 'application/json' : 'text/plain' }); s.end(b); }); }).listen(8765);
(async () => {
  const b = await chromium.launch(); let bad = 0; const ok = (c, w) => { if (!c) bad++; console.log((c ? '  ok   ' : '  FAIL ') + w); };
  const app = JSON.parse(fs.readFileSync(path.join(root, 'data', 'app.json'), 'utf8')).leg;
  for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const p = await b.newPage({ viewport: vp }); const errs = [];
    p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
    await p.route(u => !u.href.startsWith('http://localhost:8765'), r => r.abort());
    await p.goto('http://localhost:8765/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    for (const [st, [k, nm]] of Object.entries(picks)) {
      const r = await p.evaluate(([k, nm]) => { const d = legCard(k, nm, 'State lawmaker', ''); document.body.appendChild(d);
        const a = [...d.querySelectorAll('a')].find(x => /Official (page|member list)/.test(x.textContent)); const w = d.scrollWidth <= d.clientWidth + 1 && d.getBoundingClientRect().right <= innerWidth + 1;
        const o = { href: a ? a.href : '', txt: a ? a.textContent : '', fits: w, tag: (d.querySelector('.tag') || {}).textContent }; d.remove(); return o; }, [k, nm]);
      const row = (app[k] || []).find(x => x[0] === nm) || [];
      ok(/^https:\/\//.test(r.href) && r.href === row[2] && r.fits && (ROSTER.has(st) ? /member list/.test(r.txt) : /Official page/.test(r.txt)), st + ' ' + k + ' ' + nm + ': ' + r.txt + ' ' + r.href + ' (app.json same: ' + (r.href === row[2]) + ', party tag "' + r.tag + '")');
    }
    for (const [k, nm, old, party, url] of changed) {
      const r = await p.evaluate(([k, nm]) => { const names = (LEGN[k] || '').split(';').map(x => x.trim()); const d = legCard(k, nm, 'State lawmaker', ''); document.body.appendChild(d);
        const a = [...d.querySelectorAll('a')].find(x => /Official page/.test(x.textContent)); const fits = d.scrollWidth <= d.clientWidth + 1 && d.getBoundingClientRect().right <= innerWidth + 1;
        const o = { names, href: a ? a.href : '', tag: (d.querySelector('.tag') || {}).textContent, name: (d.querySelector('.cname') || {}).textContent, fits }; d.remove(); return o; }, [k, nm]);
      const row = (app[k] || []).find(x => x[0] === nm) || [];
      const tag = party || 'Records coming';
      ok(r.names.includes(nm) && !r.names.includes(old) && r.href === url && row[2] === url && (row[1] || '') === (party ? party[0] : '') && r.tag === tag && r.name.startsWith(nm) && r.fits && !(app[k] || []).some(x => x[0] === old),
        'changed seat ' + k + ': ' + old + ' -> ' + nm + ', tag "' + r.tag + '" (want "' + tag + '"), link ' + r.href + ' (app.json row ' + JSON.stringify(row) + ')');
    }
    const ov = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1); ok(ov, 'no sideways scroll at ' + vp.width);
    ok(errs.length === 0, 'no script errors at ' + vp.width + ' (' + errs.join(' | ') + ')');
    await p.close();
  }
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(1); });
