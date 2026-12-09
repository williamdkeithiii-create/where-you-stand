/* Where You Stand paywall (client side).
   Free: the 13-question issue quiz (answers stay on this device, same storage as the full app).
   Members: everything else. The site's own scripts live in /locked/ and are only served by the
   worker to a member's browser, so nothing paid is in this page's source.
   Sign-in: Firebase (Apple, Google, email link). Payment: Stripe Checkout (web; in the iPhone app
   the checkout opens in the browser, which Apple allows on the U.S. App Store). */
(function () {
  'use strict';
  var CFG = window.WYS_PAY || {};
  var QS = new URLSearchParams(location.search);
  var NATIVE = !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());
  var auth = null, user = null, state = { paywall: true, signedIn: false, paid: false }, plan = 'year';

  // ---------- tiny DOM helper ----------
  function h(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'on') Object.keys(attrs.on).forEach(function (ev) { e.addEventListener(ev, attrs.on[ev]); });
      else if (k === 'text') e.textContent = attrs.text;
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  var gate = null;
  function screen(kids) {
    if (!gate) { gate = h('div', { id: 'wysGate', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Where You Stand' }); document.body.appendChild(gate); }
    gate.innerHTML = '';
    var wrap = h('div', { class: 'g-wrap' }, [
      h('div', { class: 'g-brand' }, [h('img', { src: '/icons/icon-192.png', alt: '' }), 'Where You Stand']),
      h('div', { class: 'g-tag', text: 'Grades, not sides.' })
    ].concat(kids));
    gate.appendChild(wrap);
    gate.scrollTop = 0;
  }

  // ---------- API ----------
  function token() { return user ? user.getIdToken() : Promise.resolve(null); }
  function api(path, body) {
    return token().then(function (t) {
      return fetch(path, { method: 'POST', credentials: 'same-origin',
        headers: Object.assign({ 'content-type': 'application/json' }, t ? { authorization: 'Bearer ' + t } : {}),
        body: JSON.stringify(body || {}) });
    }).then(function (r) { return r.json(); });
  }
  function refresh() { return api('/api/session').then(function (s) { state = s; return s; }); }

  // ---------- quiz (free) ----------
  var LABELS = ['Strongly disagree', 'Disagree', 'Neutral', 'Agree', 'Strongly agree'];
  function saved() { try { return JSON.parse(localStorage.getItem('wys2') || 'null') || null; } catch (e) { return null; } }
  function answered() { var s = saved(); return s && s.a ? Object.keys(s.a).filter(function (k) { return s.a[k] != null; }).length : 0; }
  function quiz() {
    fetch('/quiz.json').then(function (r) { return r.json(); }).then(function (issues) {
      var s = saved() || {}; var a = Object.assign({}, s.a || {}); var i = 0;
      function show() {
        var it = issues[i];
        screen([h('div', { class: 'g-card' }, [
          h('div', { class: 'g-prog', text: (i + 1) + ' of ' + issues.length + ' · ' + it.n }),
          h('div', { class: 'g-q', text: it.s }),
          h('div', { class: 'g-opts' }, [2, 1, 0, -1, -2, 'skip'].map(function (v) {
            return h('button', { type: 'button', text: v === 'skip' ? 'Skip this one' : LABELS[v + 2], on: { click: function () {
              a[it.k] = v === 'skip' ? null : v;
              try { localStorage.setItem('wys2', JSON.stringify({ a: a, w: s.w || {}, sample: false })); } catch (e) {}
              if (i < issues.length - 1) { i++; show(); } else home(true);
            } } });
          })),
          h('div', { style: 'display:flex;justify-content:space-between' }, [
            h('button', { type: 'button', class: 'g-link', text: 'Back', on: { click: function () { if (i > 0) { i--; show(); } } } }),
            h('button', { type: 'button', class: 'g-link', text: 'Save and close', on: { click: function () { home(); } } })
          ])
        ])]);
      }
      show();
    });
  }

  // ---------- screens ----------
  function home(justFinished) {
    var n = answered();
    var plans = h('div', { class: 'g-plans' }, (CFG.plans || []).map(function (p) {
      return h('button', { type: 'button', class: 'g-plan', 'aria-pressed': String(p.id === plan), on: { click: function () { plan = p.id; home(justFinished); } } }, [
        h('span', { text: p.name }), h('b', { text: p.price }), h('span', { text: p.per }), p.note ? h('em', { text: p.note }) : null ]);
    }));
    screen([
      h('h1', { text: justFinished ? 'Your answers are saved.' : 'See what your officials say, and what they actually do.' }),
      h('p', { text: justFinished ? 'Your personal grade for each of your officials is free. Open the grades below.' : 'Grades for every member of Congress and every governor are free, from official records. Members see the votes, money and news behind them.' }),
      h('div', { class: 'g-card' }, [
        h('b', { text: n ? 'Your quiz: ' + n + ' of 13 answered' : 'Free: the 13-question issue quiz' }),
        h('p', { class: 'g-small', text: 'Your answers stay on this device.' }),
        h('button', { type: 'button', class: 'g-btn ghost', text: n ? 'Change my answers' : 'Take the quiz', on: { click: quiz } })
      ]),
      h('div', { class: 'g-card' }, [
        h('b', { text: 'Free: grades for every official' }),
        h('p', { class: 'g-small', text: 'Record grades for every member of Congress, Said vs. Done grades for governors, and your personal grade from the quiz.' }),
        h('a', { class: 'g-btn' + (justFinished ? '' : ' ghost'), href: '/grades', text: 'See grades' })
      ]),
      h('div', { class: 'g-card' }, [
        h('b', { text: 'Free: help near you' }),
        h('p', { class: 'g-small', text: 'Hotlines, help after prison, and food, housing and health help by ZIP. No account needed.' }),
        h('a', { class: 'g-btn ghost', href: '/help', text: 'Find help' })
      ]),
      h('div', { class: 'g-card' }, [
        h('b', { text: 'Members get' }),
        h('ul', { class: 'g-list' }, [
          h('li', { text: 'How each official voted, issue by issue' }),
          h('li', { text: 'Tally: every House and Senate vote, live' }),
          h('li', { text: 'Your reps, the map, campaign money and lobbying' }),
          h('li', { text: 'Governors: the details behind each Said vs. Done grade' }),
          h('li', { text: 'Your issues in the news, vote alerts and members’ posts' })
        ]),
        plans,
        h('button', { type: 'button', class: 'g-btn', text: user ? 'Continue to payment' : 'Become a member', on: { click: join } }),
        h('p', { class: 'g-small', text: 'Cancel anytime. Paying never changes a grade.' })
      ]),
      h('p', { class: 'g-small' }, user
        ? ['Signed in as ' + (user.email || 'member') + '. ', h('button', { type: 'button', class: 'g-link', text: 'Account', on: { click: account } })]
        : ['Already a member? ', h('button', { type: 'button', class: 'g-link', text: 'Sign in', on: { click: function () { signIn(null); } } })]),
      h('p', { class: 'g-small' }, [h('a', { href: '/about.html', text: 'How grades work' }), ' · ', h('a', { href: '/privacy.html', text: 'Privacy' }), ' · ', h('a', { href: '/terms.html', text: 'Terms' })])
    ]);
  }

  function join() { if (!user) return signIn(pay); pay(); }

  function pay() {
    screen([h('p', { text: 'Opening checkout…' })]);
    api('/api/checkout', { plan: plan }).then(function (r) {
      if (!r.url) throw new Error(r.error || 'no url');
      if (NATIVE && window.Capacitor.Plugins && window.Capacitor.Plugins.Browser) {
        window.Capacitor.Plugins.Browser.open({ url: r.url });
        screen([h('h1', { text: 'Finish in your browser' }),
          h('p', { text: 'When you’re done, come back here.' }),
          h('button', { type: 'button', class: 'g-btn', text: 'I’m done', on: { click: start } })]);
      } else location.href = r.url;
    }).catch(function () { error('Checkout didn’t open. Please try again.'); });
  }

  function signIn(then) {
    var methods = (CFG.signIn || ['apple', 'google', 'email']).filter(function (m) { return !(NATIVE && m === 'email'); }); // email links open in Safari, not the app
    var kids = [h('h1', { text: 'Sign in' }), h('p', { class: 'g-small', text: 'So your membership works on the website and the app.' })];
    if (methods.indexOf('apple') >= 0) kids.push(h('button', { type: 'button', class: 'g-btn ghost', text: 'Continue with Apple', on: { click: function () { provider('apple', then); } } }));
    if (methods.indexOf('google') >= 0) kids.push(h('button', { type: 'button', class: 'g-btn ghost', text: 'Continue with Google', on: { click: function () { provider('google', then); } } }));
    if (methods.indexOf('email') >= 0) {
      var inp = h('input', { type: 'email', placeholder: 'you@example.com', autocomplete: 'email' });
      kids.push(h('div', { class: 'g-card' }, [inp, h('button', { type: 'button', class: 'g-btn ghost', text: 'Email me a sign-in link', on: { click: function () { emailLink(inp.value, then); } } })]));
    }
    kids.push(h('button', { type: 'button', class: 'g-link', text: 'Back', on: { click: function () { home(); } } }));
    screen(kids);
  }

  function provider(kind, then) {
    var fb = window.firebase, p;
    var done = function () { return refresh().then(function () { state.paid ? boot() : (then ? then() : home()); }); };
    var fail = function () { error('Sign-in didn’t finish. Please try again.'); };
    var native = NATIVE && window.Capacitor.Plugins && window.Capacitor.Plugins.FirebaseAuthentication;
    if (native) {
      var N = window.Capacitor.Plugins.FirebaseAuthentication;
      var call = kind === 'apple' ? N.signInWithApple({ skipNativeAuth: true }) : N.signInWithGoogle({ skipNativeAuth: true });
      call.then(function (res) {
        var c = res.credential || {};
        var cred = kind === 'apple'
          ? new fb.auth.OAuthProvider('apple.com').credential({ idToken: c.idToken, rawNonce: c.nonce })
          : fb.auth.GoogleAuthProvider.credential(c.idToken);
        return auth.signInWithCredential(cred);
      }).then(function (r) { user = r.user; return done(); }).catch(fail);
      return;
    }
    p = kind === 'apple' ? new fb.auth.OAuthProvider('apple.com') : new fb.auth.GoogleAuthProvider();
    if (kind === 'apple') { p.addScope('email'); }
    auth.signInWithPopup(p).then(function (r) { user = r.user; return done(); }).catch(fail);
  }

  function emailLink(email, then) {
    email = (email || '').trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return error('Please enter your email address.');
    try { localStorage.setItem('wysEmail', email); localStorage.setItem('wysAfter', then === pay ? 'pay:' + plan : ''); } catch (e) {}
    auth.sendSignInLinkToEmail(email, { url: location.origin + '/?finishSignIn=1', handleCodeInApp: true })
      .then(function () { screen([h('h1', { text: 'Check your email' }), h('p', { text: 'We sent a sign-in link to ' + email + '. Open it on this device.' }),
        h('button', { type: 'button', class: 'g-link', text: 'Back', on: { click: function () { home(); } } })]); })
      .catch(function () { error('We couldn’t send the link. Please check the address.'); });
  }

  function account() {
    screen([
      h('h1', { text: 'Account' }),
      h('p', { text: user ? (user.email || 'Signed in') : 'Not signed in' }),
      state.paid ? h('p', { class: 'g-small', text: 'Member' + (state.plan ? ' · ' + (state.plan === 'year' ? 'yearly' : 'monthly') : '') }) : null,
      h('button', { type: 'button', class: 'g-btn ghost', text: 'Manage subscription', on: { click: function () {
        api('/api/portal').then(function (r) { if (r.url) location.href = r.url; else error('No subscription found on this account.'); }); } } }),
      h('button', { type: 'button', class: 'g-btn ghost', text: 'Sign out', on: { click: function () {
        fetch('/api/logout', { method: 'POST' }).then(function () { return auth.signOut(); }).then(function () { location.href = '/'; }); } } }),
      h('button', { type: 'button', class: 'g-btn ghost', text: 'Delete my account', on: { click: deleteAcct } }),
      h('button', { type: 'button', class: 'g-link', text: 'Back', on: { click: function () { state.paid ? (gate.remove(), gate = null) : home(); } } })
    ]);
  }

  function deleteAcct() {
    screen([h('h1', { text: 'Delete your account?' }),
      h('p', { text: 'This ends your membership and deletes your sign-in. Your quiz answers on this device stay unless you clear them.' }),
      h('button', { type: 'button', class: 'g-btn', text: 'Delete my account', on: { click: function () {
        api('/api/delete-account').then(function () { return user.delete(); })
          .then(function () { location.href = '/'; })
          .catch(function () { error('Please sign in again, then delete your account.'); }); } } }),
      h('button', { type: 'button', class: 'g-link', text: 'Back', on: { click: account } })]);
  }

  function error(msg) {
    screen([h('p', { class: 'g-err', text: msg }), h('button', { type: 'button', class: 'g-btn ghost', text: 'Back', on: { click: function () { home(); } } })]);
  }

  // ---------- unlock: load the site's own scripts in order ----------
  function boot() {
    if (gate) { gate.remove(); gate = null; }
    fetch('/locked/manifest.json', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('locked'); return r.json(); })
      .then(function (list) {
        var i = 0;
        (function next() {
          if (i >= list.length) { window.dispatchEvent(new Event('load')); addAcct(); return; }
          var it = list[i++], s = document.createElement('script');
          s.src = it.src; s.async = false; if (it.id) s.id = it.id;
          s.onload = next; s.onerror = next;
          document.body.appendChild(s);
        })();
      })
      .catch(function () { state.paid = false; home(); });
  }
  function addAcct() {
    if (!state.paywall || document.getElementById('wysAcct')) return;
    document.body.appendChild(h('button', { id: 'wysAcct', type: 'button', text: 'Account', on: { click: account } }));
  }

  // ---------- start ----------
  function start() {
    // Right after checkout Stripe may take a few seconds to confirm, so check a few times.
    var tries = QS.get('welcome') ? 6 : 1;
    if (tries > 1) screen([h('h1', { text: 'Welcome. Setting up your membership…' })]);
    (function go() {
      refresh().then(function (s) {
        if (s.paid) { if (QS.get('welcome')) history.replaceState(null, '', '/'); return boot(); }
        if (--tries > 0 && user) return setTimeout(go, 2500);
        home();
      }).catch(function () { home(); });
    })();
  }
  function init() {
    var fb = window.firebase;
    if (!fb || !CFG.firebase || CFG.firebase.apiKey === 'REPLACE') {
      // No sign-in set up yet: the worker decides (open when the paywall switch is off).
      return refresh().then(function (s) { s.paid ? boot() : home(); }).catch(home);
    }
    fb.initializeApp(CFG.firebase); auth = fb.auth();
    if (auth.isSignInWithEmailLink(location.href)) {
      var email = localStorage.getItem('wysEmail') || window.prompt('Please confirm your email');
      var after = localStorage.getItem('wysAfter') || '';
      return auth.signInWithEmailLink(email, location.href).then(function (r) {
        user = r.user; history.replaceState(null, '', '/');
        try { localStorage.removeItem('wysEmail'); localStorage.removeItem('wysAfter'); } catch (e) {}
        return refresh().then(function (s) { if (s.paid) return boot(); if (after.indexOf('pay:') === 0) { plan = after.slice(4); return pay(); } home(); });
      }).catch(function () { error('That sign-in link didn’t work. Please ask for a new one.'); });
    }
    var first = true;
    auth.onAuthStateChanged(function (u) { user = u; if (first) { first = false; start(); } });
  }
  if (QS.get('checkout') === 'cancel') history.replaceState(null, '', '/');
  init();
})();
