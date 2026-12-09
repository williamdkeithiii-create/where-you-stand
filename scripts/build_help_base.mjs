// Makes dist/public/help/base.js: only what the free Help page needs from index.html
// (state names, ZIP lookup, officials' names and office contacts). No grades, positions,
// votes or money. Run by scripts/build_paywall.py.
import fs from 'node:fs';
import vm from 'node:vm';

const [, , srcPath, outPath] = process.argv;
const lines = fs.readFileSync(srcPath, 'utf8').split('\n');

function line(prefix) {
  const i = lines.findIndex(l => l.replace(/^\/\*[^*]*\*\//, '').startsWith(prefix));
  if (i < 0) throw new Error('not found: ' + prefix);
  return i;
}
function one(prefix) { return lines[line(prefix)]; }
function block(prefix, endTest) {
  const i = line(prefix);
  for (let j = i; j < lines.length; j++) if (endTest(lines[j], j === i)) return lines.slice(i, j + 1).join('\n');
  throw new Error('no end for: ' + prefix);
}
const fnEnd = (l, first) => !first && l === '}';

// Officials: names and seats only.
const ctx = {};
vm.createContext(ctx);
vm.runInContext(one('const CONG = ').replace(/^\/\*[^*]*\*\//, '').replace('const CONG', 'globalThis.CONG'), ctx);
const people = ctx.CONG.map(r => ({ key: r.b, name: r.n, chamber: r.c, st: r.st, g: r.g }));
const dc = people.find(o => o.st === 'DC');

// State FIPS codes from the map data.
vm.runInContext(one('const GEO = ').replace('const GEO', 'globalThis.GEO'), ctx);
vm.runInContext(one('const NAME_BY_ABBR = ').replace('const NAME_BY_ABBR', 'globalThis.NAME_BY_ABBR'), ctx);
const fips = {};
for (const s of ctx.GEO.states) {
  const ab = Object.keys(ctx.NAME_BY_ABBR).find(k => ctx.NAME_BY_ABBR[k] === s.n) || (s.n === 'District of Columbia' ? 'DC' : null);
  if (ab) fips[ab] = s.id;
}

const out = [
  '/* Where You Stand free Help page: shared data. Built from index.html by scripts/build_help_base.mjs. */',
  one('const NAME_BY_ABBR = '),
  one('const GOVS = '),
  one('const VACANT = '),
  'const FIPS_BY_ABBR=' + JSON.stringify(fips) + ';',
  'const CONGO=' + JSON.stringify(people) + ';',
  "const REP_BY_G={}; CONGO.filter(o=>o.chamber==='H'&&o.g).forEach(o=>REP_BY_G[o.g]=o);",
  dc ? "REP_BY_G['1198']=CONGO.find(o=>o.st==='DC');" : '',
  one('const CT=JSON.parse('),
  block('const CONTACT=(()=>{', l => l.trim().endsWith('})();')),
  one('const GONE='),
  'try{ window.__CONTACT=CONTACT; window.__GONE=GONE; }catch(e){}',
  one('const ZIPB64='),
  one('const LEGP=JSON.parse('),
  one('const LEGN=JSON.parse('),
  one('let ZIPX=null'),
  block('async function loadZip(){', fnEnd),
  one('let ZPFX=null;'),
  block('function zipLook(X,z){', fnEnd)
].join('\n');

// Guard: nothing graded may leak into the free page.
for (const bad of ['"p":{', 'recGrade', 'myGrade', 'KEYV', '"f":[', 'CG_GRADES'])
  if (out.includes(bad)) throw new Error('Help base would include ' + bad);
fs.writeFileSync(outPath, out);
console.log('help/base.js: ' + people.length + ' officials, ' + Object.keys(fips).length + ' states, ' + Math.round(out.length / 1024) + ' KB');
