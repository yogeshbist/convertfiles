/* site-search.js — universal instant search (24 Dec 2026).
   One lazy JSON index (exams + tools + blog + portal kits, built by
   build.py) fetched only when the visitor first touches the search box,
   so pages without a search — and visitors who never search — pay
   nothing. Zero server: matching and ranking happen here. */
(function () {
  'use strict';
  var boxes = document.querySelectorAll('[data-uni-search]');
  if (!boxes.length) return;

  function norm(s) {
    return String(s || '').toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  }

  boxes.forEach(function (box) {
    var input = box.querySelector('input[type="search"], input[type="text"]');
    var out = box.querySelector('.uni-results');
    if (!input || !out) return;
    var hi = box.getAttribute('data-lang') === 'hi';
    var index = null, loading = null, active = -1, items = [];

    function load() {
      if (index) return Promise.resolve(index);
      if (!loading) {
        loading = fetch(box.getAttribute('data-index'), { credentials: 'same-origin' })
          .then(function (r) { return r.ok ? r.json() : []; })
          .then(function (data) { index = data || []; return index; })
          .catch(function () { index = []; return index; });
      }
      return loading;
    }

    function score(entry, tokens, phrase) {
      var title = norm(entry.t), hay = entry.q || '';
      var s = entry.p || 0;
      if (title.indexOf(phrase) === 0) s += 60;
      else if (title.indexOf(phrase) > -1) s += 40;
      for (var i = 0; i < tokens.length; i++) {
        var tok = tokens[i];
        if (title.indexOf(tok) === 0) s += 18;
        else if (title.indexOf(tok) > -1) s += 12;
        else if (hay.indexOf(tok) > -1) s += 4;
        else return -1; /* every word must match somewhere */
      }
      return s;
    }

    function close() {
      out.hidden = true;
      out.textContent = '';
      items = []; active = -1;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
    }

    function render(list, query) {
      out.textContent = '';
      items = list; active = list.length ? 0 : -1;
      if (!query) { close(); return; }
      if (!list.length) {
        var none = document.createElement('p');
        none.className = 'uni-none';
        none.textContent = hi
          ? 'Kuch nahi mila — exam, tool ya blog ka naam dusre shabdon me try karo.'
          : 'Nothing found — try the exam, tool or blog name in other words.';
        out.appendChild(none);
      }
      list.forEach(function (entry, i) {
        var a = document.createElement('a');
        a.className = 'uni-item' + (i === active ? ' on' : '');
        a.href = entry.u;
        a.id = out.id + '-' + i;
        a.setAttribute('role', 'option');
        a.setAttribute('aria-selected', i === active ? 'true' : 'false');
        var kind = document.createElement('span');
        kind.className = 'uni-kind';
        kind.textContent = entry.k;
        var main = document.createElement('span');
        main.className = 'uni-main';
        var t = document.createElement('b');
        t.textContent = entry.t;
        main.appendChild(t);
        if (entry.s) {
          var sub = document.createElement('small');
          sub.textContent = entry.s;
          main.appendChild(sub);
        }
        a.appendChild(kind);
        a.appendChild(main);
        a.addEventListener('mouseenter', function () { setActive(i); });
        out.appendChild(a);
      });
      out.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      if (active >= 0) input.setAttribute('aria-activedescendant', out.id + '-' + active);
    }

    function setActive(i) {
      if (!items.length) return;
      active = (i + items.length) % items.length;
      Array.prototype.forEach.call(out.querySelectorAll('.uni-item'), function (el, j) {
        el.classList.toggle('on', j === active);
        el.setAttribute('aria-selected', j === active ? 'true' : 'false');
      });
      input.setAttribute('aria-activedescendant', out.id + '-' + active);
    }

    var timer = null;
    function run() {
      var query = norm(input.value);
      if (query.length < 2) { close(); return; }
      load().then(function (data) {
        if (norm(input.value) !== query) return; /* stale keystroke */
        var tokens = query.split(' ');
        var hits = [];
        data.forEach(function (entry) {
          var s = score(entry, tokens, query);
          if (s >= 0) hits.push({ e: entry, s: s });
        });
        hits.sort(function (a, b) { return b.s - a.s; });
        render(hits.slice(0, 8).map(function (h) { return h.e; }), query);
      });
    }

    input.addEventListener('focus', load);
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(run, 60);
    });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'ArrowDown' && items.length) { ev.preventDefault(); setActive(active + 1); }
      else if (ev.key === 'ArrowUp' && items.length) { ev.preventDefault(); setActive(active - 1); }
      else if (ev.key === 'Enter' && active >= 0 && items[active]) {
        ev.preventDefault();
        window.location.href = items[active].u;
      } else if (ev.key === 'Escape') { close(); }
    });
    document.addEventListener('click', function (ev) {
      if (!box.contains(ev.target)) close();
    });
  });
})();
