// Makes dist/public/grades/data.js: officials' grades only, for the free Grades page.
// Will, Dec 9, 2026: officials' grades are free; votes, Said vs. Done details, money
// and news stay for members. So this file holds, per official: the letter grade, the
// two numbers it is made from (share of votes missed, lawmaking rating), and one
// sign per quiz issue (+1, -1) so a visitor's personal match grade can be worked out
// on their device. No bill names, roll calls, quotes, promises, donors or headlines.
import fs from 'node:fs';
import vm from 'node:vm';

const [, , srcPath, outPath, livePath] = process.argv;
const lines = fs.readFileSync(srcPath, 'utf8').split('\n');
const strip = l => l.replace(/^\/\*[^*]*\*\//, '').replace(/^\s+/, '');
function at(prefix) { const i = lines.findIndex(l => strip(l).startsWith(prefix)); if (i < 0) throw new Error('not found: ' + prefix); return i; }
const one = p => strip(lines[at(p)]);
function until(prefix, end) { const i = at(prefix); for (let j = i; j < lines.length; j++) if (end(lines[j], j)) return lines.slice(i, j + 1).join('\n'); throw new Error('no end: ' + prefix); }

const ctx = {}; vm.createContext(ctx);
const run = (code, names) => vm.runInContext(code + '\n;' + names.map(n => `globalThis.${n}=${n};`).join(''), ctx);
run(until('const ISSUES = [', l => l.trim() === '];'), ['ISSUES']);
run(one('const RETIRED_ISSUES='), ['RETIRED_ISSUES']);
run(one('const KEYV = '), ['KEYV']);
run(one('Object.assign(KEYV,'), []);
run(one('const CONG = '), ['CONG']);
{ const i = at('const CONG_ADD='); run(lines.slice(i, i + 3).join('\n'), ['CONG_ADD']); }
run(one('const CG=JSON.parse('), ['CG']);
run(one('window.CG_GRADES=').replace('window.CG_GRADES', 'var CG_GRADES'), ['CG_GRADES']);
run(one('var G=JSON.parse('), ['G']);

// Newest attendance and party from the hourly public data file, when it is there.
if (livePath && fs.existsSync(livePath)) {
  const live = JSON.parse(fs.readFileSync(livePath, 'utf8'));
  for (const id of ['att_H', 'att_S', 'party']) { const d = live.docs && live.docs[id]; if (d) ctx.CG[id] = d.data || d; }
  if (live.exported) ctx.CG.updated = live.exported;
}

const letter = pct => pct >= 90 ? 'A' : pct >= 80 ? 'B' : pct >= 70 ? 'C' : pct >= 60 ? 'D' : 'F';
const issues = ctx.ISSUES.map(i => ({ k: i.k, n: i.n }));
const people = ctx.CONG.map(r => {
  // Record grade, same formula as the site: attendance (100 - 4 x % missed) and lawmaking.
  const A = (ctx.CG['att_' + r.c] || {}).m || {}; const a = A[r.b];
  const miss = a && a[1] ? Math.round(1000 * a[0] / a[1]) / 10 : null;
  const G = (ctx.CG_GRADES || {})[r.b]; const law = G ? G.label.split(' ')[0] : null;
  const att = miss == null ? null : Math.max(0, Math.min(100, 100 - 4 * miss));
  const parts = [att, { Above: 100, Meets: 75, Below: 40 }[law]].filter(x => typeof x === 'number');
  const pct = parts.length ? Math.round(parts.reduce((s, x) => s + x, 0) / parts.length) : null;
  const pos = {};
  for (const i of issues) { const v = (r.p || {})[i.k]; if (typeof v === 'number' && v !== 0) pos[i.k] = Math.sign(v); }
  return { key: r.b, name: r.n, party: (ctx.CG.party || {})[r.b] || null, chamber: r.c, st: r.st, g: r.g,
    rec: pct == null ? null : { g: letter(pct), pct, miss, law }, pos };
});
const HOLD = ['Kansas'];
const govs = ctx.G.map(g => HOLD.includes(g.st) ? { st: g.st, name: g.name, party: g.party, hold: true }
  : { st: g.st, name: g.name, party: g.party, grade: g.grade, pct: g.pct });

const data = { built: new Date().toISOString().slice(0, 10), issues, people, govs,
  lawPeriod: (Object.values(ctx.CG_GRADES || {})[0] || {}).period || null,
  attUpdated: ctx.CG.updated || null };
const js = '/* Where You Stand free Grades page data (grades only). Built by scripts/build_grades.mjs. */\nwindow.WYS_FREE_GRADES=' + JSON.stringify(data) + ';\n';
for (const bad of ['"speech"', '"p":[', 'KEYV', '"src"', 'promise', 'roll', '"t":"H.R']) if (js.includes(bad)) throw new Error('members-only data in grades file: ' + bad);
fs.writeFileSync(outPath, js);
const graded = people.filter(p => p.rec).length;
console.log(`grades/data.js: ${people.length} members (${graded} with a record grade), ${govs.length} governors, ${Math.round(js.length / 1024)} KB`);
