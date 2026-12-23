/* age-eligibility.js — Age & Category Eligibility Calculator on every
   exam page (24 Dec 2026). DOB + category (UR/EWS +0, OBC +3, SC/ST +5,
   PwBD +10 on the maximum age, the standard central pattern) against the
   exam's own age limit when exams.json states one, else a generic
   min/max + cutoff-date calculator. Browser-only: the date of birth is
   never sent or stored. */
(function () {
  'use strict';
  var box = document.querySelector('[data-age-calc]');
  if (!box) return;
  var hi = box.getAttribute('data-lang') === 'hi';
  var $ = function (sel) { return box.querySelector(sel); };
  var dobEl = $('.ac-dob'), cutEl = $('.ac-cutoff'), minEl = $('.ac-min'),
      maxEl = $('.ac-max'), catEl = $('.ac-cat'), rangeEl = $('.ac-range'),
      out = $('.ac-out'), go = $('.ac-go');
  if (!dobEl || !cutEl || !minEl || !maxEl || !catEl || !out || !go) return;

  var T = hi ? {
    fill: 'Pehle date of birth, cutoff date, minimum aur maximum age bharo.',
    badDob: 'Date of birth cutoff date ke baad ki hai — dates check karo.',
    age: function (d, a) { return d + ' ko tumhari umar ' + a.y + ' saal, ' + a.m + ' mahine, ' + a.d + ' din hogi. '; },
    young: function (mn, when) { return '❌ Abhi eligible nahi. Is exam ke liye kam se kam ' + mn + ' saal chahiye — tum ' + mn + ' saal ke ' + when + ' ko hoge. '; },
    over: function (eff, relax, mx) { return '❌ Umar zyada hai. Tumhari category ke liye maximum ' + eff + ' saal hai' + (relax ? ' (' + mx + ' + ' + relax + ' saal relaxation)' : '') + '. '; },
    ok: function (mn, eff, relax, mx) { return '✅ Umar ke hisaab se eligible ho. Tumhari category ki limit ' + mn + '–' + eff + ' saal hai' + (relax ? ' (maximum ' + mx + ' + ' + relax + ' saal relaxation)' : '') + '. '; },
    noRelax: function (mx) { return 'Category relaxation ke bina (limit ' + mx + ') tum over-age hote. '; },
    window: function (from, to) { return 'Is limit ke liye date of birth ' + from + ' se ' + to + ' ke beech honi chahiye. '; },
    final: 'Umar sirf ek shart hai — qualification aur baaki niyam official notification me zaroor check karo, wahi final hai.'
  } : {
    fill: 'Please fill the date of birth, cutoff date, minimum age and maximum age.',
    badDob: 'The date of birth is after the cutoff date — please check the dates.',
    age: function (d, a) { return 'Your age on ' + d + ' will be ' + a.y + ' years, ' + a.m + ' months, ' + a.d + ' days. '; },
    young: function (mn, when) { return '❌ Not eligible yet. This exam needs at least ' + mn + ' years — you complete ' + mn + ' years on ' + when + '. '; },
    over: function (eff, relax, mx) { return '❌ Over the age limit. The maximum for your category is ' + eff + ' years' + (relax ? ' (' + mx + ' + ' + relax + ' years relaxation)' : '') + '. '; },
    ok: function (mn, eff, relax, mx) { return '✅ Eligible on age. The limit for your category is ' + mn + '–' + eff + ' years' + (relax ? ' (maximum ' + mx + ' + ' + relax + ' years relaxation)' : '') + '. '; },
    noRelax: function (mx) { return 'Without your category relaxation (limit ' + mx + ') you would have been over age. '; },
    window: function (from, to) { return 'For this limit your date of birth must fall between ' + from + ' and ' + to + '. '; },
    final: 'Age is only one condition — also check the qualification and other rules in the official notification, which is always final.'
  };

  function parse(v) {
    var p = String(v || '').split('-');
    if (p.length !== 3) return null;
    var d = new Date(+p[0], +p[1] - 1, +p[2]);
    return isNaN(d.getTime()) ? null : d;
  }
  function fmt(d) {
    var months = hi
      ? ['जनवरी', 'फ़रवरी', 'मार्च', 'अप्रैल', 'मई', 'जून', 'जुलाई', 'अगस्त', 'सितंबर', 'अक्टूबर', 'नवंबर', 'दिसंबर']
      : ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    return d.getDate() + ' ' + months[d.getMonth()] + ' ' + d.getFullYear();
  }
  function ageOn(dob, on) {
    var y = on.getFullYear() - dob.getFullYear(),
        m = on.getMonth() - dob.getMonth(),
        d = on.getDate() - dob.getDate();
    if (d < 0) { m--; d += new Date(on.getFullYear(), on.getMonth(), 0).getDate(); }
    if (m < 0) { y--; m += 12; }
    return { y: y, m: m, d: d };
  }
  function shiftYears(d, years, extraDays) {
    var out = new Date(d.getFullYear() + years, d.getMonth(), d.getDate());
    if (extraDays) out.setDate(out.getDate() + extraDays);
    return out;
  }

  if (rangeEl) {
    rangeEl.addEventListener('change', function () {
      var p = rangeEl.value.split('-');
      if (p.length === 2) { minEl.value = p[0]; maxEl.value = p[1]; }
    });
  }
  dobEl.max = new Date().toISOString().slice(0, 10);

  function check() {
    out.className = 'ac-out';
    out.hidden = false;
    var dob = parse(dobEl.value), cut = parse(cutEl.value);
    var mn = parseInt(minEl.value, 10), mx = parseInt(maxEl.value, 10);
    var relax = parseInt(catEl.value, 10) || 0;
    if (!dob || !cut || isNaN(mn) || isNaN(mx) || mn < 0 || mx < mn) {
      out.classList.add('bad'); out.textContent = T.fill; return;
    }
    if (cut < dob) {
      out.classList.add('bad'); out.textContent = T.badDob; return;
    }
    var a = ageOn(dob, cut), eff = mx + relax;
    var msg = T.age(fmt(cut), a);
    /* DOB window for this limit: at least mn on the cutoff, and not yet
       eff+1 (the standard "not exceeding eff years" reading). */
    var win = T.window(fmt(shiftYears(cut, -(eff + 1), 1)), fmt(shiftYears(cut, -mn, 0)));
    if (a.y < mn) {
      out.classList.add('bad');
      msg = T.young(mn, fmt(shiftYears(dob, mn, 0))) + msg + win;
    } else if (a.y > eff) {
      out.classList.add('bad');
      msg = T.over(eff, relax, mx) + msg + win;
    } else {
      out.classList.add('ok');
      msg = T.ok(mn, eff, relax, mx) + msg;
      if (relax && a.y > mx) msg += T.noRelax(mx);
      msg += win;
    }
    out.textContent = msg + T.final;
  }
  go.addEventListener('click', check);
  [dobEl, cutEl, minEl, maxEl, catEl].forEach(function (el) {
    el.addEventListener('change', function () { if (dobEl.value) check(); });
  });
})();
