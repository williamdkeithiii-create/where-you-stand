/* Where You Stand free Grades page (Dec 2026: officials' grades are free for everyone).
   Shows letter grades only. How officials voted, Said vs. Done details, money and news
   are for members. Needs /help/base.js (names, seats, ZIP lookup) and /grades/data.js. */
(function(){
var D=window.WYS_FREE_GRADES; if(!D) return;
var GC={A:'#1f9d6b',B:'#5aa832',C:'#d9a400',D:'#e07b24',F:'#d64541'};
var LAW={Above:'Above expectations',Meets:'Meets expectations',Below:'Below expectations'};
var PARTY={D:'Democrat',R:'Republican',I:'Independent'};
var BY={}; D.people.forEach(function(p){ BY[p.key]=p; });
var letter=function(pct){ return pct>=90?'A':pct>=80?'B':pct>=70?'C':pct>=60?'D':'F'; };
function E(t,c,x){ var e=document.createElement(t); if(c) e.className=c; if(x!=null) e.textContent=x; return e; }
function A(h,x){ var a=E('a',null,x); a.href=h; return a; }
/* base.js declares these with const, so they are globals but not window properties. */
var NB=typeof NAME_BY_ABBR!=='undefined'?NAME_BY_ABBR:{}, FB=typeof FIPS_BY_ABBR!=='undefined'?FIPS_BY_ABBR:{}, RG=typeof REP_BY_G!=='undefined'?REP_BY_G:{};
var stName=function(ab){ return NB[ab]||ab; };
var abOfFips=function(f){ for(var k in FB) if(FB[k]===f) return k; return null; };

function answers(){ try{ var s=JSON.parse(localStorage.getItem('wys2')||'null'); if(!s||s.sample||!s.a) return null; var o={},n=0; D.issues.forEach(function(i){ var v=s.a[i.k]; if(typeof v==='number'&&v!==0){ o[i.k]=Math.sign(v); n++; } }); return n?o:null; }catch(e){ return null; } }
function match(p,me){ if(!me) return null; var rec=0,ok=0; for(var k in me){ var v=p.pos&&p.pos[k]; if(v){ rec++; if(v===me[k]) ok++; } } if(rec<2) return {none:true}; return {g:letter(Math.round(100*ok/rec)),n:ok,of:rec}; }

function badge(g,title){ var b=E('span','gr-badge',g||'?'); b.style.background=g&&GC[g]?GC[g]:'#8a94a3'; if(title) b.title=title; return b; }
function office(p){ if(p.chamber==='S') return 'U.S. Senator, '+stName(p.st); if(!p.g) return 'Delegate, '+stName(p.st); var d=String(p.g).slice(2); return 'U.S. Representative, '+stName(p.st)+(d==='00'||d==='98'?' (at large)':', District '+(+d)); }
function memberCard(p,me){
  var c=E('div','gr-card'); var R=p.rec;
  c.appendChild(badge(R&&R.g,R?'Record grade: '+R.pct+' of 100':'Not enough record yet'));
  var b=E('div','gr-body'); b.appendChild(E('b',null,p.name)); b.appendChild(E('span','gr-sub',office(p)+(p.party?' · '+(PARTY[p.party]||p.party):'')));
  var why=[]; if(R&&R.miss!=null) why.push('Missed '+R.miss+'% of votes'); if(R&&R.law) why.push('Lawmaking: '+LAW[R.law]);
  b.appendChild(E('span','gr-why',R?'Record grade '+R.g+' ('+R.pct+'/100). '+why.join(' · '):'Not enough record yet for a grade.'));
  var M=match(p,me);
  if(M&&!M.none){ var m=E('span','gr-me'); m.appendChild(badge(M.g,'Your personal grade')); m.appendChild(document.createTextNode(' Your grade: agrees with you on '+M.n+' of '+M.of+' of your issues')); b.appendChild(m); }
  else if(M&&M.none) b.appendChild(E('span','gr-why','Not enough votes on your issues for a personal grade.'));
  c.appendChild(b); return c;
}
function govCard(ab){
  var st=stName(ab), g=(D.govs||[]).find(function(x){ return x.st===st; }); if(!g) return null;
  var c=E('div','gr-card'); c.appendChild(badge(g.hold?null:g.grade,g.hold?'Grade coming':'Said vs. Done score '+g.pct+' of 100'));
  var b=E('div','gr-body'); b.appendChild(E('b',null,g.name)); b.appendChild(E('span','gr-sub','Governor, '+st+(g.party?' · '+g.party:'')));
  b.appendChild(E('span','gr-why',g.hold?'Said vs. Done grade coming.':'Said vs. Done grade '+g.grade+' ('+g.pct+'/100): what they promised, checked against what they did.'));
  c.appendChild(b); return c;
}

var wrap=document.querySelector('.wrap')||document.body;
var S=E('section','wys-re gr'); S.id='wysGrades';
S.appendChild(E('h2',null,'Grades for every official'));
S.appendChild(E('p',null,'Free for everyone. Members of Congress get a record grade from attendance and lawmaking. Governors get a Said vs. Done grade. Take the free quiz to see your personal grade for each one.'));
var form=E('form','re-find'); form.setAttribute('novalidate','');
var fz=E('div'); var lz=E('label',null,'Your ZIP'); lz.setAttribute('for','grZip'); var iz=E('input'); iz.id='grZip'; iz.inputMode='numeric'; iz.maxLength=5; iz.autocomplete='postal-code'; iz.placeholder='e.g. 90012'; fz.appendChild(lz); fz.appendChild(iz);
var fs=E('div'); var ls=E('label',null,'or state'); ls.setAttribute('for','grSt'); var ss=E('select'); ss.id='grSt'; ss.appendChild(E('option',null,'Pick a state')).value='';
Object.keys(NB).sort(function(a,b){ return stName(a).localeCompare(stName(b)); }).forEach(function(ab){ var o=E('option',null,stName(ab)); o.value=ab; ss.appendChild(o); });
fs.appendChild(ls); fs.appendChild(ss);
var go=E('button',null,'Show grades'); go.type='submit';
form.appendChild(fz); form.appendChild(fs); form.appendChild(go); S.appendChild(form);
var msg=E('p','re-note'); msg.setAttribute('aria-live','polite'); S.appendChild(msg);
var out=E('div','gr-out'); S.appendChild(out);
try{ var P=JSON.parse(localStorage.getItem('wysProfile')||'null'); if(P&&/^\d{5}$/.test(P.zip||'')) iz.value=P.zip; }catch(e){}

function render(ab,h){
  out.textContent=''; var me=answers();
  var mine=[]; if(h&&h.CD) h.CD.forEach(function(gc){ var r=RG[gc]; var p=r&&BY[r.key]; if(p&&mine.indexOf(p)<0) mine.push(p); });
  var sen=D.people.filter(function(p){ return p.chamber==='S'&&p.st===ab; });
  var house=h?mine:D.people.filter(function(p){ return p.chamber==='H'&&p.st===ab; }).sort(function(a,b){ return String(a.g).localeCompare(String(b.g)); });
  out.appendChild(E('h3',null,h?'Your officials':'Everyone in '+stName(ab)));
  var gc=govCard(ab); if(gc) out.appendChild(gc);
  sen.concat(house).forEach(function(p){ out.appendChild(memberCard(p,me)); });
  if(!me){ var q=E('p','re-note'); q.appendChild(document.createTextNode('Want your personal grade for each one? ')); q.appendChild(A('/','Take the free 13-question quiz')); out.appendChild(q); }
  var mv=E('p','re-note'); mv.appendChild(document.createTextNode('Members also see how each one voted, the Said vs. Done details, campaign money and news. ')); mv.appendChild(A('/','Become a member')); out.appendChild(mv);
  var src=E('p','re-note','Attendance: official House and Senate roll calls'+(D.attUpdated?', updated '+D.attUpdated.slice(0,10):'')+'. Lawmaking: Center for Effective Lawmaking'+(D.lawPeriod?', '+D.lawPeriod:'')+'. '); src.appendChild(A('/about.html','How grades work')); out.appendChild(src);
}
form.addEventListener('submit',async function(e){ e.preventDefault();
  var z=iz.value.trim();
  if(!z){ if(ss.value){ msg.textContent=''; render(ss.value,null); } else msg.textContent='Enter a 5-digit ZIP or pick a state.'; return; }
  if(!/^\d{5}$/.test(z)){ msg.textContent='Enter a 5-digit ZIP code.'; return; }
  msg.textContent='Looking up '+z+'…';
  var X,h; try{ X=await loadZip(); h=zipLook(X,z); }catch(err){ msg.textContent='ZIP lookup isn’t available in this browser. Pick a state instead.'; return; }
  if(!h||!h.CD){ msg.textContent='No match for '+z+'. It may be a PO box or business ZIP. Try another ZIP or pick a state.'; return; }
  var ab=abOfFips(h.CD[0].slice(0,2)); if(!ab){ msg.textContent='No match for '+z+'. Pick a state instead.'; return; }
  ss.value=ab; msg.textContent='ZIP '+z+' · '+stName(ab)+(h.CD.length>1?' · this ZIP crosses more than one district, so you may see extra names':'');
  render(ab,h);
});
ss.addEventListener('change',function(){ if(ss.value){ iz.value=''; msg.textContent=''; render(ss.value,null); } });
wrap.appendChild(S);
})();
