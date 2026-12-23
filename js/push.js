/* ConvertFiles bell (Web Push) — the floating bell on every page.
   Click: ask permission, subscribe via the API Worker, store the
   subscription server-side (D1). Click again when subscribed: topic
   choices (new exams / last-date reminders / results) + switch off.
   The VAPID public key below is a placeholder until deploy time; see
   api/PUSH_SETUP.md. While it is a placeholder the bell explains that
   alerts are starting soon instead of failing. */
(function () {
  var VAPID_PUBLIC_KEY = 'BMCEhpBzxBBxnCNNAgA7KND8XnctyIh_N7inW18f4DLLuFl8cBIFnmXnnEulewRHxwwjZaIZ-mG_RbfQIdWpk4I';
  var wrap = document.getElementById('cfBellWrap');
  if (!wrap) return;
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
    wrap.style.display = 'none';           // e.g. iOS Safari before home-screen install
    return;
  }
  var API = (window.SITE && window.SITE.api_base) || 'https://convertfiles-api.convertfiles.workers.dev';
  var btn = document.getElementById('cfBellBtn');
  var dot = document.getElementById('cfBellDot');
  var panel = document.getElementById('cfBellPanel');
  var msg = document.getElementById('cfBellMsg');
  var offBtn = document.getElementById('cfBellOff');
  var boxes = panel.querySelectorAll('input[data-topic]');
  var HI = location.pathname.indexOf('/hi/') === 0;
  var L = HI ? {
    soon: 'Alerts abhi shuru ho rahe hain — jald hi ghanti bajegi!',
    wait: 'Ek second… phir se dabao.',
    allow: 'Notification allow karne par hi alert milega. Browser settings se allow karke phir dabao.',
    done: 'Ho gaya! Ab naye exams, last-date aur result ke alerts milenge.',
    err: 'Kuch gadbad ho gayi — thodi der baad phir koshish karo.',
    off: 'Alerts band kar diye. Phir chahiye to ghanti dabao.'
  } : {
    soon: 'Alerts are starting soon — the bell will ring shortly!',
    wait: 'One second… tap again.',
    allow: 'Alerts need notification permission. Allow notifications in your browser settings, then tap again.',
    done: 'Done! You will now get new-exam, last-date and result alerts.',
    err: 'Something went wrong — please try again in a little while.',
    off: 'Alerts turned off. Tap the bell any time to turn them back on.'
  };
  if (HI) {  // Hindi pages keep Hindi bell text
    var bt = wrap.querySelector('.cf-bell-txt'); if (bt) bt.textContent = 'Exam alerts ke liye ghanti dabao — free hai';
    btn.setAttribute('aria-label', 'Exam alerts on karo');
    if (msg) msg.textContent = 'Kaun se alerts chahiye?';
    if (offBtn) offBtn.textContent = 'Alerts band karo';
  }
  var reg = null, sub = null;

  function topics() {
    var t = {};
    boxes.forEach(function (b) { t[b.getAttribute('data-topic')] = b.checked; });
    return t;
  }
  function setTopics(t) {
    boxes.forEach(function (b) { b.checked = !t || t[b.getAttribute('data-topic')] !== false; });
  }
  function post(path, body) {
    return fetch(API + path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  }
  function saveTopics() {
    if (!sub) return;
    var j = sub.toJSON();
    post('/push/subscribe', { endpoint: sub.endpoint, keys: j.keys, topics: topics() }).catch(function () {});
    try { localStorage.setItem('cf-push-topics', JSON.stringify(topics())); } catch (e) {}
  }
  function refresh() {
    dot.hidden = !sub;
    offBtn.style.display = sub ? '' : 'none';
  }
  function urlB64ToUint8(s) {
    var pad = '='.repeat((4 - (s.length % 4)) % 4);
    var raw = atob((s + pad).replace(/-/g, '+').replace(/_/g, '/'));
    var out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }

  navigator.serviceWorker.register('/sw.js').then(function (r) {
    reg = r;
    return reg.pushManager.getSubscription();
  }).then(function (s) {
    sub = s;
    try { setTopics(JSON.parse(localStorage.getItem('cf-push-topics') || 'null')); } catch (e) { setTopics(null); }
    refresh();
  }).catch(function () { /* bell stays a subscribe button */ });

  btn.addEventListener('click', function () {
    if (sub) { panel.hidden = !panel.hidden; return; }
    if (VAPID_PUBLIC_KEY.indexOf('__CF_') === 0) {
      msg.textContent = L.soon;
      panel.hidden = false;
      return;
    }
    if (!reg) { msg.textContent = L.wait; panel.hidden = false; return; }
    Notification.requestPermission().then(function (perm) {
      if (perm !== 'granted') {
        msg.textContent = L.allow;
        panel.hidden = false;
        return;
      }
      return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlB64ToUint8(VAPID_PUBLIC_KEY) });
    }).then(function (s) {
      if (!s) return;
      sub = s;
      var j = sub.toJSON();
      return post('/push/subscribe', { endpoint: sub.endpoint, keys: j.keys, topics: topics() }).then(function () {
        msg.textContent = L.done;
        panel.hidden = false;
        refresh();
      });
    }).catch(function () {
      msg.textContent = L.err;
      panel.hidden = false;
    });
  });

  boxes.forEach(function (b) { b.addEventListener('change', saveTopics); });
  offBtn.addEventListener('click', function () {
    if (!sub) return;
    var ep = sub.endpoint;
    sub.unsubscribe().catch(function () {}).then(function () {
      sub = null;
      post('/push/unsubscribe', { endpoint: ep }).catch(function () {});
      msg.textContent = L.off;
      refresh();
    });
  });
})();
