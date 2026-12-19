/* Where You Stand phone app: the first screen.
   Works with no signal: a copy of the grades ships inside the app (app-data.json) and the newest copy
   is kept on the phone. Shows only the free parts (grades and contact details), at every level the
   site covers: Congress, the governor, state lawmakers for the ZIP, and the mayor of a big city.
   Vote alerts: one Firebase topic per member, "m_<member id>", same as the site and scripts/send_vote_alerts.py. */
(function () {
  'use strict';
  var SITE = 'https://whereyoustand.app';
  var LIVE = SITE + '/data/app.json';
  var TALLY = SITE + '/data/tally.json';
  var K = { data: 'wysAppData', tally: 'wysTally', zip: 'wys_zip', follows: 'wysAppFollows', topics: 'wysAlertTopics', city: 'wysAppCity' };
  var GC = { A: '#1f9d6b', B: '#5aa832', C: '#d9a400', D: '#e07b24', F: '#d64541' };
  var PARTY = { D: 'Democrat', R: 'Republican', I: 'Independent', ID: 'Independent' };
  var ABBR = { '01': 'AL', '02': 'AK', '04': 'AZ', '05': 'AR', '06': 'CA', '08': 'CO', '09': 'CT', '10': 'DE', '11': 'DC', '12': 'FL', '13': 'GA', '15': 'HI', '16': 'ID', '17': 'IL', '18': 'IN', '19': 'IA', '20': 'KS', '21': 'KY', '22': 'LA', '23': 'ME', '24': 'MD', '25': 'MA', '26': 'MI', '27': 'MN', '28': 'MS', '29': 'MO', '30': 'MT', '31': 'NE', '32': 'NV', '33': 'NH', '34': 'NJ', '35': 'NM', '36': 'NY', '37': 'NC', '38': 'ND', '39': 'OH', '40': 'OK', '41': 'OR', '42': 'PA', '44': 'RI', '45': 'SC', '46': 'SD', '47': 'TN', '48': 'TX', '49': 'UT', '50': 'VT', '51': 'VA', '53': 'WA', '54': 'WV', '55': 'WI', '56': 'WY', '60': 'AS', '66': 'GU', '69': 'MP', '72': 'PR', '78': 'VI' };
  var TER = { '11': 1, '60': 1, '66': 1, '69': 1, '72': 1, '78': 1 };

  var D = null, ZIPX = null, ZPFX = null, lastZip = null;
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function put(k, v) { try { localStorage.setItem(k, v); } catch (e) { } }

  /* ---------- data: saved copy, then bundled copy, then refresh from the site ---------- */
  function okData(x) { return x && x.v === 1 && x.members && x.zip; }
  async function loadData() {
    try { var s = get(K.data); if (s) { var x = JSON.parse(s); if (okData(x)) D = x; } } catch (e) { }
    if (!D) { try { var r = await fetch('app-data.json'); D = await r.json(); } catch (e) { } }
  }
  async function refreshData() {
    try {
      var r = await fetch(LIVE, { cache: 'no-cache' });
      setOffline(false); if (!r.ok) return false; /* reached the site, but no newer file: keep the saved copy */
      var txt = await r.text(), x = JSON.parse(txt);
      if (!okData(x)) return false;
      var newer = !D || x.built > D.built, zipChanged = !D || x.zip !== D.zip;
      if (newer) { D = x; if (zipChanged) ZIPX = null; put(K.data, txt); }
      return newer;
    } catch (e) { setOffline(true); return false; }
  }
  function setOffline(on) { $('off').hidden = !on; }

  /* ---------- ZIP to district (same table and checks as the site) ---------- */
  async function loadZip() {
    if (ZIPX) return ZIPX;
    var bin = Uint8Array.from(atob(D.zip), function (c) { return c.charCodeAt(0); });
    var txt = await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
    var m = {};
    txt.split('\n').forEach(function (line) {
      if (!line) return;
      var k = line.slice(0, 2), Ks = [], Vs = [], z = 0;
      line.slice(3).split(',').forEach(function (e) { var i = e.indexOf('='); z += +e.slice(0, i); Ks.push(z); Vs.push(e.slice(i + 1).split('/')); });
      m[k] = { K: Ks, V: Vs };
    });
    ZPFX = null;
    return (ZIPX = m);
  }
  function zipLook(X, z) {
    var n = +z, o = {}; if (n < 501 || n > 99950) return null;
    for (var k in X) { var K_ = X[k].K, V = X[k].V, lo = 0, hi = K_.length - 1, f = -1; while (lo <= hi) { var mid = (lo + hi) >> 1; if (K_[mid] <= n) { f = mid; lo = mid + 1; } else hi = mid - 1; } if (f >= 0) o[k] = V[f]; }
    if (!o.CD) return null; var st = o.CD[0].slice(0, 2);
    if (!ZPFX) { ZPFX = {}; D.zpfx.split(',').forEach(function (e) { var a = []; for (var i = 3; i < e.length; i += 2) a.push(e.slice(i, i + 2)); ZPFX[e.slice(0, 3)] = a; }); }
    var okp = ZPFX[String(z).slice(0, 3)]; if (!okp || okp.indexOf(st) < 0) return null;
    return o;
  }

  /* ---------- who represents a ZIP ---------- */
  function repsFor(cds) {
    /* the ZIP table marks at-large seats and delegates with "98"; the roster uses "00" */
    cds = cds.map(function (g) { return /98$/.test(g) ? g.slice(0, 2) + '00' : g; }).filter(function (g, i, a) { return a.indexOf(g) === i; });
    var M = D.members, byG = {}, out = { house: [], sens: [], vac: [], st: ABBR[cds[0].slice(0, 2)] };
    for (var k in M) if (M[k].c === 'H' && M[k].g) byG[M[k].g] = k;
    cds.forEach(function (g) { if (byG[g]) out.house.push(byG[g]); else if (D.vacant && D.vacant[g]) out.vac.push(D.vacant[g]); });
    if (!TER[cds[0].slice(0, 2)]) for (var k2 in M) if (M[k2].c === 'S' && M[k2].st === out.st) out.sens.push(k2);
    return out;
  }

  function office(m) {
    if (m.c === 'S') return 'Senator, ' + m.st;
    var f = (m.g || '').slice(0, 2);
    if (TER[f]) return 'Delegate, ' + m.st + ' (non-voting)';
    var n = +String(m.g).slice(2);
    return 'House, ' + m.st + (n ? '-' + n : ' at-large');
  }

  function lastName(n) { var p = n.split(' ').filter(function (w) { return !/^(Jr\.?|Sr\.?|II|III|IV|V)$/.test(w.replace(/,$/, '')); }); return (p[p.length - 1] || n).replace(/,$/, ''); }
  function follows() { try { return JSON.parse(get(K.follows) || '[]'); } catch (e) { return []; } }

  function card(k) {
    var m = D.members[k], G = m.gr, on = follows().indexOf(k) >= 0;
    var badge = G ? '<div class="grade" style="background:' + GC[G.g] + '" aria-label="Record grade ' + G.g + '">' + G.g + '</div>'
      : '<div class="grade none">No grade yet</div>';
    var facts = [];
    if (G && G.m != null) facts.push('Missed ' + G.m + '% of votes');
    if (G && G.lg) facts.push('Lawmaking: ' + G.lg + ' expectations');
    if (G && G.f != null) facts.push('Funding: ' + G.f + ' of 100');
    if (!G && m.fs != null) facts.push('Funding: ' + m.fs + ' of 100');
    if (!G) facts.push(TER[(m.g || '').slice(0, 2)] ? 'Delegates can\'t vote on final passage, so there is no record grade.' : 'Not enough record yet for a grade.');
    var who = [PARTY[m.p] || m.p, office(m), m.y ? m.y + (m.since ? ' since ' + m.since : '') : ''].filter(Boolean).join(' · ');
    var tel = m.ph ? m.ph.replace(/[^0-9]/g, '') : '';
    /* official portrait from the site (same file the full site shows); removed if it can't load, e.g. offline */
    var pic = /^[A-Z]\d{6}$/.test(k) ? '<img class="pic" src="' + SITE + '/ph/' + k + '.webp" alt="" width="56" height="56" loading="lazy" onerror="this.remove()">' : '';
    return '<article class="card" data-k="' + esc(k) + '">' +
      '<div class="head">' + pic + badge + '<div class="who"><b>' + esc(m.n) + '</b><span>' + esc(who) + '</span></div></div>' +
      '<p class="facts">' + esc(facts.join(' · ')) + '</p>' +
      (m.gone ? '<p class="gone">' + esc(m.gone) + '</p>' : '') +
      '<div class="acts">' +
      (tel ? '<a class="btn ghost" href="tel:+1' + tel + '">Call</a>' : '') +
      (m.w ? '<a class="btn ghost" href="' + esc(m.w) + '" data-ext>Website</a>' : '') +
      '<a class="btn ghost" href="' + SITE + '/?source=app#congress?ch=' + m.c + '&amp;m=' + esc(k) + '">Full record</a>' +
      '</div>' +
      (m.gone ? '' : '<label class="alert"><span>Alert me when ' + esc(lastName(m.n)) + ' votes</span>' +
        '<span class="sw"><input type="checkbox" data-follow="' + esc(k) + '"' + (on ? ' checked' : '') + ' aria-label="Vote alerts for ' + esc(m.n) + '"><i></i></span></label>') +
      '</article>';
  }

  /* ---------- state and local ---------- */
  function badge(G, label) {
    return G ? '<div class="grade" style="background:' + GC[G.g] + '" aria-label="' + esc(label) + ' ' + G.g + '">' + G.g + '</div>'
      : '<div class="grade none">Grade coming</div>';
  }
  /* one card for a governor, state lawmaker or mayor: o = {n, role, p, gr, gl, u, ul, note} */
  function scard(o) {
    var who = [PARTY[o.p] || o.p, o.role].filter(Boolean).join(' · ');
    var facts = o.gr ? (o.gl + (o.gr.pct != null ? ': ' + o.gr.pct + ' of 100' : '')) : (o.note || 'Not graded yet. Grades for this office are being built.');
    return '<article class="card">' +
      '<div class="head">' + (o.gs && !o.gr ? '<div class="grade none">' + esc(o.gs) + '</div>' : badge(o.gr, o.gl || 'Grade')) + '<div class="who"><b>' + esc(o.n) + '</b><span>' + esc(who) + '</span></div></div>' +
      '<p class="facts">' + esc(facts) + '</p>' +
      (o.u ? '<div class="acts"><a class="btn ghost" href="' + esc(o.u) + '" data-ext>' + esc(o.ul || 'Official page') + '</a></div>' : '') +
      '</article>';
  }
  function dnum(g) { return String(g).slice(2).replace(/^0+(?=.)/, ''); }
  function stateHTML(h, ab, fips) {
    var html = '', g = D.gov && D.gov[ab], seen = {}, n = 0;
    if (g) html += scard({ n: g.n, role: 'Governor, ' + ab, p: g.p, gr: g.gr, gl: 'Said vs. Done score', note: 'Said vs. Done grade coming.' });
    ['SU', 'SL'].forEach(function (k) {
      (h[k] || []).forEach(function (gc) {
        if (gc.slice(0, 2) !== fips) return; /* the ZIP table can carry a neighboring state's district at a border; skip it */
        var rows = D.leg && D.leg[k[1] + gc]; if (!rows) return;
        var role = (k === 'SU' ? (fips === '31' ? 'State Senator (unicameral)' : 'State Senator') : ((D.low || {})[fips] || 'State Representative')) + ', District ' + dnum(gc);
        rows.forEach(function (r) {
          var nm = r[0]; if (!nm || seen[nm]) return; seen[nm] = 1; n++;
          if (/^vacant$/i.test(nm)) { html += '<div class="card vac">' + esc(role) + ': seat vacant</div>'; return; }
          html += scard({ n: nm, role: role, p: r[1], u: r[2], gr: r[3], gl: 'Lawmaker grade' });
        });
      });
    });
    if (!n && fips !== '11') html += '<p class="note">State lawmakers for this ZIP are being added.</p>';
    if (!html) return '';
    var inSt = function (k) { return (h[k] || []).filter(function (g) { return g.slice(0, 2) === fips && D.leg && D.leg[k[1] + g]; }).length; };
    var spans = inSt('SU') > 1 || inSt('SL') > 1;
    return '<h2>Your state</h2>' + (spans ? '<p class="note">Your ZIP crosses more than one state district, so you may see extra lawmakers.</p>' : '') + html;
  }
  function cityHTML(ab) {
    var list = (D.cities || []).filter(function (c) { return c.st === ab; });
    var pick = get(K.city), c = list.filter(function (x) { return x.c + '|' + x.st === pick; })[0];
    var html = '<h2>Your city</h2>';
    if (list.length) {
      html += '<label class="pick"><span>Do you live in one of these cities?</span><select id="city"><option value="">Choose your city</option>' +
        list.map(function (x) { var v = x.c + '|' + x.st; return '<option value="' + esc(v) + '"' + (v === pick ? ' selected' : '') + '>' + esc(x.c) + '</option>'; }).join('') +
        '<option value="-"' + (pick === '-' ? ' selected' : '') + '>Somewhere else</option></select></label>';
    }
    if (c) html += scard({ n: c.m || 'Mayor', role: 'Mayor of ' + c.c, gr: c.gr, gs: c.gs, gl: 'Said vs. Done score', note: c.gs ? 'Not enough record yet for a Said vs. Done grade.' : 'Said vs. Done grade coming.', u: c.u, ul: 'City council' });
    else html += '<p class="note">City and county officials are being added, starting with the 50 largest cities.</p>';
    return html;
  }

  async function show(z, quiet) {
    var err = $('ziperr'); err.hidden = true;
    if (!/^\d{5}$/.test(z)) { err.textContent = 'Enter a 5-digit ZIP code.'; err.hidden = false; if (!quiet) $('reps').innerHTML = ''; return; }
    var X; try { X = await loadZip(); } catch (e) { err.textContent = 'ZIP lookup isn\'t working on this phone. Open the full Where You Stand to pick your district on the map.'; err.hidden = false; return; }
    var h = zipLook(X, z);
    if (!h) { if (!quiet) { err.textContent = 'No district found for ' + z + '. It may be a PO box or business ZIP. Try your home ZIP.'; err.hidden = false; $('reps').innerHTML = ''; /* don't leave the last ZIP's reps under the error */ } return; }
    lastZip = z; put(K.zip, z);
    var r = repsFor(h.CD), html = '';
    html += '<h2>' + (r.house.length || r.vac.length ? 'Your House member' : '') + '</h2>';
    if (r.house.length > 1) html += '<p class="note">ZIP ' + esc(z) + ' covers ' + r.house.length + ' House districts. Yours is one of these.</p>';
    r.house.forEach(function (k) { html += card(k); });
    r.vac.forEach(function (t) { html += '<div class="card vac">' + esc(t) + '</div>'; });
    if (r.sens.length) { html += '<h2>Your senators</h2>'; r.sens.forEach(function (k) { html += card(k); }); }
    var fips = h.CD[0].slice(0, 2);
    html += stateHTML(h, r.st, fips);
    if (!TER[fips] || fips === '11') html += cityHTML(r.st);
    $('reps').innerHTML = html;
  }

  /* ---------- latest votes ---------- */
  function paintVotes(t) {
    if (!t || !t.rolls || !t.rolls.length) return;
    var day = function (d) { var p = String(d || '').split('-'); return p.length === 3 ? ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][p[1] - 1] + ' ' + (+p[2]) : ''; };
    var what = function (v) { return /^PN/.test(v.bill || '') ? String(v.title || '').replace(/^PN\S+;\s*/, '').split(',')[0] : v.bill; };   // a nomination shows the person, not its number
    $('vlist').innerHTML = t.rolls.slice().sort(function (a, b) { return String(b.date).localeCompare(String(a.date)); }).slice(0, 2).map(function (v) {
      /* each vote opens the live Tally for that chamber (tap a seat there to see how each member voted) */
      return '<a class="v" href="' + SITE + '/?source=app#congress?ch=' + (v.ch === 'S' ? 'S' : 'H') + '&amp;c=vote" aria-label="Open the live Tally for this vote"><span class="ch">' + (v.ch === 'S' ? 'SENATE' : 'HOUSE') + ' · ' + esc(day(v.date)) + '</span>' +
        '<span class="t">' + esc(what(v) ? what(v) + ': ' : '') + esc(String(v.res || '').replace(/\s*\(.*$/, '')) + '</span>' +
        '<span class="y">Yes ' + esc(v.y) + '</span><span class="n">No ' + esc(v.n) + '</span><span class="go">See every seat ›</span></a>';
    }).join('') + '<a class="btn wide" href="' + SITE + '/?source=app#congress?ch=H">Open the live Tally</a>';
    $('votes').hidden = false;
  }
  async function loadVotes() {
    try { paintVotes(JSON.parse(get(K.tally) || 'null')); } catch (e) { }
    try { var r = await fetch(TALLY, { cache: 'no-cache' }); if (!r.ok) return; var t = await r.json(); put(K.tally, JSON.stringify(t)); paintVotes(t); } catch (e) { }
  }

  /* ---------- vote alerts (phone app only) ---------- */
  var FM = (window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform() && window.Capacitor.Plugins) ? window.Capacitor.Plugins.FirebaseMessaging : null;
  var alertsOK = null;
  async function askAlerts() {
    if (!FM) return false; if (alertsOK !== null) return alertsOK;
    try { var p = await FM.requestPermissions(); alertsOK = !!(p && p.receive === 'granted'); } catch (e) { alertsOK = false; }
    return alertsOK;
  }
  async function syncTopics() {
    if (!FM) return; var want = follows(); if (!want.length && !get(K.topics)) return;
    if (!(await askAlerts())) return;
    var have; try { have = JSON.parse(get(K.topics) || '[]'); } catch (e) { have = []; }
    for (var i = 0; i < want.length; i++) { try { await FM.subscribeToTopic({ topic: 'm_' + want[i] }); if (have.indexOf(want[i]) < 0) have.push(want[i]); } catch (e) { } }
    for (var j = have.length - 1; j >= 0; j--) if (want.indexOf(have[j]) < 0) { try { await FM.unsubscribeFromTopic({ topic: 'm_' + have[j] }); have.splice(j, 1); } catch (e) { } }
    put(K.topics, JSON.stringify(have));
  }
  async function toggle(k, on, box) {
    var f = follows().filter(function (x) { return x !== k; }); if (on) f.push(k);
    if (on && FM && !(await askAlerts())) { box.checked = false; alert('Alerts are off for Where You Stand. You can turn them on in Settings, Notifications.'); return; }
    put(K.follows, JSON.stringify(f)); syncTopics();
    if (on && !FM) { $('ziperr').textContent = 'Vote alerts work in the iPhone app.'; $('ziperr').hidden = false; }
  }
  if (FM) {
    try {
      FM.addListener('notificationActionPerformed', function (ev) {
        var d = ev && ev.notification && ev.notification.data;
        if (d && /^[A-Z][0-9]{6}$/.test(d.member || '')) location.href = SITE + '/?source=app#congress?ch=' + (d.ch === 'S' ? 'S' : 'H') + '&m=' + d.member;
      });
    } catch (e) { }
  }

  /* ---------- wiring ---------- */
  document.addEventListener('change', function (e) {
    var b = e.target; if (b && b.dataset && b.dataset.follow) toggle(b.dataset.follow, b.checked, b);
    if (b && b.id === 'city') { put(K.city, b.value); if (lastZip) show(lastZip, true); }
  });
  $('zipf').addEventListener('submit', function (e) { e.preventDefault(); $('zip').blur(); show($('zip').value.trim()); });
  function stamp() {
    if (!D) return;
    $('rule').textContent = D.grade_rule + ' Lawmaking from the Center for Effective Lawmaking (thelawmakers.org). Attendance from House and Senate roll calls. ' + (D.gov_rule || '') + (D.local_rule ? ' ' + D.local_rule : '');
    var a = D.att && (D.att.H || D.att.S); $('stamp').textContent = 'Grades updated ' + String(D.built).slice(0, 10) + (a && a.from ? ' · votes since ' + a.from : '') + '.';
  }
  document.addEventListener('resume', function () { refreshData().then(function (n) { if (n && lastZip) show(lastZip, true); stamp(); }); loadVotes(); syncTopics(); });

  /* First launch: ask once to take the issue quiz (it runs on the site inside the app). Not asked again after either button. */
  function quizAsk() {
    if (get('wysAppQuizAsked')) return;
    put('wysAppQuizAsked', new Date().toISOString().slice(0, 10));
    var d = $('quizAsk'); if (!d) return;
    d.hidden = false; $('quizGo').focus();
    $('quizLater').onclick = function () { d.hidden = true; };
    d.addEventListener('keydown', function (e) { if (e.key === 'Escape') d.hidden = true; });
  }

  (async function start() {
    quizAsk();
    await loadData();
    if (!D) { $('reps').innerHTML = '<p class="note">Couldn\'t load the grades. Check your connection and reopen the app.</p>'; return; }
    stamp();
    var z = get(K.zip); if (z) { $('zip').value = z; show(z, true); }
    loadVotes(); syncTopics();
    if (await refreshData()) { stamp(); if (lastZip) show(lastZip, true); }
  })();
})();
