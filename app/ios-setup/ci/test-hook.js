/* CI test build only (never shipped): fills in a test ZIP and city, shows any script error on screen,
   and scrolls through the first screen on a timer so the cloud Mac can take screenshots. */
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
  setTimeout(function () { var b = document.getElementById('quizLater'); if (b && !b.closest('[hidden]')) b.click(); }, 9000);   // first shot shows the quiz sheet, then close it
  var at = [16, 24, 32, 40];   // seconds after start: scroll one screen each time (shots are taken at 6, 14, 22, 30, 38, 46)
  at.forEach(function (s, i) { setTimeout(function () { window.scrollTo(0, (i + 1) * window.innerHeight * 0.85); }, s * 1000); });
  setTimeout(function () { window.scrollTo(0, 0); }, 46500);
  setTimeout(function () { var a = document.getElementById('full'); if (a) a.click(); }, 50000);   // open the full site inside the app
})();
