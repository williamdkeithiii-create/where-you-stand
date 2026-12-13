/* CI test build only (never shipped): fills in a test ZIP and city, shows any script error on screen,
   and steps through the first screen on a timer so the cloud Mac can take App Store screenshots.
   Times are seconds after the page loads; the workflow takes each screenshot 5 seconds after a step. */
(function () {
  var q = (window.WYS_TEST || {}), zip = q.zip || '90012', city = q.city || 'Los Angeles|CA';
  try { localStorage.setItem('wys_zip', zip); localStorage.setItem('wysAppCity', city); } catch (e) { }
  function bar(t) {
    var d = document.createElement('pre');
    d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;margin:0;padding:6px;background:#b00020;color:#fff;font:11px monospace;z-index:99;white-space:pre-wrap';
    d.textContent = t; (document.body || document.documentElement).appendChild(d);
  }
  window.addEventListener('error', function (e) { bar('Script error: ' + e.message + ' (line ' + e.lineno + ')'); });
  window.addEventListener('unhandledrejection', function (e) { bar('Promise error: ' + (e.reason && e.reason.message || e.reason)); });
  function h2(text) { var a = document.querySelectorAll('h2'); for (var i = 0; i < a.length; i++) if (a[i].textContent.trim().toLowerCase().indexOf(text) === 0) return a[i]; return null; }
  function to(el) { if (!el) return; var y = el.getBoundingClientRect().top + window.scrollY - 70; window.scrollTo(0, Math.max(0, y)); }
  var steps = [
    [0, function () { var b = document.getElementById('quizLater'); if (b) b.click(); window.scrollTo(0, 0); }],   // shot 2: top of the first screen
    [20, function () { to(h2('your state')); }],                                                                    // shot 3: governor and state lawmakers
    [40, function () { to(h2('your city')); }],                                                                     // shot 4: mayor and latest votes
    [60, function () { to(document.getElementById('votes')); }],                                                    // shot 5: latest votes
    [80, function () { window.scrollTo(0, 0); }],
    [100, function () { var a = document.getElementById('full'); if (a) a.click(); }]                                // full site inside the app
  ];
  // The workflow writes window.WYS_START (a clock time in seconds) into the installed app, so the steps happen at
  // known clock times however slow the cloud Mac is. Without it, steps run that many seconds after load.
  var start = window.WYS_START || 0;
  steps.forEach(function (s) {
    var wait = start ? (start + s[0]) * 1000 - Date.now() : (s[0] + 10) * 1000;
    setTimeout(s[1], Math.max(0, wait));
  });
})();
