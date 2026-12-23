/* app.js — UI: pick a file, choose from/to, convert, download, browse My files. */
(function (root) {
  'use strict';
  var F = root.Formats, C = root.Convert, DB = root.DB;
  var $ = function (s) { return document.querySelector(s); };
  var state = { files: [], from: 'png', to: 'jpg', last: null, fresh: null, batch: null };
  var TOUCH = matchMedia('(pointer: coarse)').matches || 'ontouchstart' in window;
  var uid = 0;
  var FAM_VAR = { image: 'var(--f-image)', doc: 'var(--f-doc)', table: 'var(--f-table)', data: 'var(--f-data)',
                  audio: 'var(--f-audio)', video: 'var(--f-video)', archive: 'var(--f-archive)', model3d: 'var(--f-model3d)', any: 'var(--f-any)' };
  var IMG_PREVIEW = /^(png|jpg|jpeg|jfif|webp|gif|bmp|svg|ico|avif)$/;
  /* Low-memory devices (navigator.deviceMemory <= 4 — mostly budget Android
     phones): a 600 MB video or an 800 MB archive cannot be held in one tab,
     so the effective cap for those two families drops to 150 MB and the
     visitor is warned up front, instead of the tab dying out-of-memory
     mid-conversion. Other families keep their normal caps. */
  var LOWMEM = navigator.deviceMemory !== undefined && navigator.deviceMemory <= 4;
  var LOWMEM_CAP = 150 * 1024 * 1024;
  function effCap(f) {
    var cap = F.capFor(fileExt(f)), fam = famOf(fileExt(f));
    if (LOWMEM && (fam === 'video' || fam === 'archive')) cap = Math.min(cap, LOWMEM_CAP);
    return cap;
  }

  /* ------------------------------------------------------------- helpers */
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function icon(name) {
    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    var use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
    use.setAttribute('href', '#i-' + name);
    svg.appendChild(use);
    return svg;
  }
  function btn(label, cls, ic) {
    var b = el('button', 'btn' + (cls ? ' ' + cls : ''));
    b.type = 'button';
    if (ic) b.appendChild(icon(ic));
    b.appendChild(el('span', null, label));
    return b;
  }
  function toast(msg, ic) {
    var t = $('#toast');
    t.innerHTML = '';
    if (ic) t.appendChild(icon(ic));
    t.appendChild(el('span', null, msg));
    t.classList.add('on');
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove('on'); }, 2400);
  }
  /* Last-resort error surface: a failure that escapes its local handler (a
     WASM, worker or CDN load dying mid-conversion) should tell the visitor
     something instead of leaving a silently dead button. Throttled, so a
     cascade of errors shows one toast rather than twenty. */
  var _errToastAt = 0;
  function globalFail() {
    var now = Date.now();
    if (now - _errToastAt < 5000) return;
    _errToastAt = now;
    try { toast('Something went wrong — please try again', 'lock'); } catch (e) {}
  }
  window.addEventListener('error', globalFail);
  window.addEventListener('unhandledrejection', globalFail);
  function when(ts) {
    var diff = (Date.now() - ts) / 1000;
    if (diff < 60) return 'just now';
    if (diff < 3600) return Math.floor(diff / 60) + ' min ago';
    if (diff < 86400) return Math.floor(diff / 3600) + ' h ago';
    var d = new Date(ts);
    return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  }
  function download(blob, name) {
    var url = URL.createObjectURL(blob), a = el('a');
    a.href = url; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
    toast('Downloading ' + name, 'download');
  }
  function famOf(ext) { return ext === '*' ? 'any' : F.meta(ext).family; }
  function chip(ext) {
    var c = el('span', 'chip', '.' + ext);
    c.style.setProperty('--fam', FAM_VAR[famOf(ext)]);
    return c;
  }
  function badge(ext, small) {
    var b = el('div', 'badge' + (small ? ' sm' : ''), '.' + ext);
    b.style.setProperty('--fam', FAM_VAR[famOf(ext)]);
    return b;
  }
  var liveUrls = [];
  function preview(rec, small) {
    var ext = rec.targetExt;
    if (IMG_PREVIEW.test(ext)) {
      var url = URL.createObjectURL(rec.blob);
      liveUrls.push(url);
      var img = el('img');
      img.src = url; img.alt = rec.name;
      return img;
    }
    return badge(ext, small);
  }
  function revokeAll() { liveUrls.forEach(function (u) { URL.revokeObjectURL(u); }); liveUrls = []; }

  /* --------------------------------------------------------------- views */
  function isHome() {
    return location.pathname === '/' || /index\.html$/.test(location.pathname);
  }
  function show(name, keepScroll) {
    ['convert', 'files', 'formats', 'guides'].forEach(function (v) {
      if (v === name) $('#nav-' + v).setAttribute('aria-current', 'page'); else $('#nav-' + v).removeAttribute('aria-current');
      $('#view-' + v).hidden = v !== name;
    });
    if (name === 'files') renderFiles();
    if (name === 'formats') renderFormats();
    if (name === 'guides') renderGuides();
    if (name === 'convert') renderHome();
    if (!keepScroll) window.scrollTo({ top: 0 });
  }
  // Preset the converter to a pair (from a popular tile or a guide) and ask for a file.
  function preset(from, to) {
    if (!C.rule(from, to)) return;
    state.from = from; state.to = to;
    refreshTargets();
    show('convert');
    closeGuide();
    $('#file').click();
  }

  /* ---------------------------------------------------- format pickers */
  // Search terms people actually type, beyond the extension and format name.
  var ALIAS = {
    docx: 'word microsoft office', doc: 'word', xlsx: 'excel spreadsheet', xls: 'excel', xlsm: 'excel macro', xlsb: 'excel binary',
    csv: 'comma excel table', tsv: 'tab table', ods: 'libreoffice openoffice calc', odt: 'libreoffice openoffice writer',
    pdf: 'acrobat document print', jpg: 'jpeg photo picture', jpeg: 'photo picture', png: 'picture transparent',
    heic: 'iphone apple photo', heif: 'apple photo', webp: 'google web picture', avif: 'av1 picture', jxl: 'jpeg xl picture',
    gif: 'animated animation', svg: 'vector', ico: 'icon favicon windows', icns: 'icon mac apple app', bmp: 'bitmap windows',
    tga: 'targa game texture', ppm: 'netpbm', pgm: 'netpbm grey', pbm: 'netpbm bitmap', tif: 'scan', tiff: 'scan',
    md: 'markdown readme', markdown: 'readme', html: 'web page website', htm: 'web page', txt: 'plain text notes',
    rtf: 'rich text wordpad', epub: 'ebook kindle reader', tex: 'latex', json: 'javascript api data', yaml: 'config',
    yml: 'config', toml: 'config rust', xml: 'data markup', sql: 'database mysql postgres sqlite insert',
    mp3: 'music song audio', wav: 'audio lossless', m4a: 'apple itunes aac audio', aac: 'audio', ogg: 'opus vorbis audio',
    opus: 'ogg voice audio', flac: 'lossless audio', mp4: 'video movie h264', mov: 'quicktime apple video', webm: 'video vp9 web',
    m4v: 'apple video', ogv: 'ogg video', zip: 'archive compress', tar: 'archive unix', gz: 'gzip compress', tgz: 'gzip tar',
    obj: '3d model mesh', stl: '3d print mesh', ply: '3d mesh point cloud', glb: '3d ar model android scene viewer', gltf: '3d ar model',
    ttf: 'font truetype', otf: 'font opentype', woff: 'font web'
  };
  var picker = { open: null, items: [], active: -1 };

  function famOfExt(e) { return e === '*' ? 'any' : F.meta(e).family; }
  function sourceItems() {
    return C.sourcesList().map(function (e) {
      var n = C.targetsFor(e).filter(function (t) { return t !== '*'; }).length;
      return { ext: e, fam: famOfExt(e), name: e === '*' ? 'Any other file' : F.meta(e).name, extra: n + ' target' + (n === 1 ? '' : 's'), count: n };
    }).filter(function (it) { return it.count > 0; });
  }
  function targetItems() {
    var src = state.files.length > 1 ? sourceExts()[0] : state.from;
    return currentTargets().map(function (t) {
      var r = C.rule(src, t);
      return { ext: t, fam: famOfExt(t), name: F.meta(t).name, extra: r && r.note ? r.note : '' };
    });
  }
  function haystack(it) { return (it.ext + ' ' + it.name + ' ' + F.FAMILY[it.fam].label + ' ' + (ALIAS[it.ext] || '')).toLowerCase(); }

  function openPicker(which) {
    var tile = $('#tile-' + which);
    if (tile.classList.contains('locked')) { if (which === 'from') toast('Each file keeps its own type — remove files to change this'); return; }
    closePicker();
    picker.open = which;
    picker.items = which === 'from' ? sourceItems() : targetItems();
    tile.setAttribute('aria-expanded', 'true');
    var box = $('#picker'), r = tile.getBoundingClientRect();
    box.hidden = false;
    if (sheetMode()) { box.style.left = box.style.width = box.style.top = box.style.bottom = ''; }
    else {
      var w = Math.min(440, window.innerWidth - 32), left = Math.min(Math.max(16, r.left), window.innerWidth - w - 16);
      var below = r.bottom + 8, spaceBelow = window.innerHeight - below;
      box.style.left = left + 'px';
      box.style.width = w + 'px';
      if (spaceBelow < 320 && r.top > 360) { box.style.top = 'auto'; box.style.bottom = (window.innerHeight - r.top + 8) + 'px'; }
      else { box.style.bottom = 'auto'; box.style.top = below + 'px'; }
    }
    $('#picker-q').value = '';
    $('#picker-q').placeholder = which === 'from' ? 'Search ' + picker.items.length + ' source formats' : 'Search ' + picker.items.length + ' targets for .' + state.from;
    paintPicker();
    if (!TOUCH) $('#picker-q').focus();
  }
  function closePicker() {
    if (!picker.open) return;
    $('#tile-' + picker.open).setAttribute('aria-expanded', 'false');
    picker.open = null; picker.active = -1;
    $('#picker').hidden = true;
  }
  function paintPicker() {
    var q = $('#picker-q').value.trim().toLowerCase(), list = $('#picker-list');
    var terms = q.split(/\s+/).filter(Boolean);
    var current = picker.open === 'from' ? state.from : state.to;
    if (picker.open === 'to') picker.items = targetItems();
    var shown = picker.items.filter(function (it) {
      if (!terms.length) return true;
      var h = haystack(it);
      return terms.every(function (t) { return h.indexOf(t.replace(/^\./, '')) > -1; });
    });
    // exact extension match floats to the top
    shown.sort(function (a, b) {
      var ea = a.ext === q.replace(/^\./, '') ? -1 : 0, eb = b.ext === q.replace(/^\./, '') ? -1 : 0;
      return ea - eb;
    });
    picker.visible = shown;
    picker.active = shown.length ? Math.max(0, shown.findIndex(function (it) { return it.ext === current; })) : -1;
    if (terms.length && shown.length) picker.active = 0;
    list.innerHTML = '';
    $('#picker-hint').textContent = shown.length ? shown.length + ' of ' + picker.items.length : '';
    if (!shown.length) {
      var e = el('div', 'picker-empty');
      e.appendChild(el('b', null, 'No format matches "' + q + '"'));
      e.appendChild(el('div', null, picker.open === 'to' ? 'Not every pair is possible — see the Formats tab for what .' + state.from + ' can become.' : 'Try the extension, e.g. "docx", or a word like "photo" or "excel".'));
      list.appendChild(e);
      return;
    }
    var lastFam = null;
    shown.forEach(function (it, i) {
      if (!terms.length && it.fam !== lastFam) { list.appendChild(el('div', 'picker-g', F.FAMILY[it.fam].label)); lastFam = it.fam; }
      var row = el('div', 'picker-i' + (i === picker.active ? ' active' : '') + (it.ext === current ? ' selected' : ''));
      row.setAttribute('role', 'option'); row.dataset.i = i;
      row.appendChild(chip(it.ext));
      row.appendChild(el('span', 'pname', it.name));
      if (it.extra) row.appendChild(el('span', 'pn', it.extra));
      row.onmousedown = function (e) { e.preventDefault(); choose(it.ext); };
      row.onmouseenter = function () { setActive(i); };
      list.appendChild(row);
    });
    scrollActiveIntoView();
  }
  function setActive(i) {
    picker.active = i;
    Array.prototype.forEach.call($('#picker-list').querySelectorAll('.picker-i'), function (r) { r.classList.toggle('active', +r.dataset.i === i); });
  }
  // scroll the list itself, never the page (scrolling the page would close the picker)
  function scrollActiveIntoView() {
    var list = $('#picker-list'), r = list.querySelector('.picker-i.active');
    if (!r) return;
    var top = r.offsetTop - list.offsetTop, bottom = top + r.offsetHeight;
    if (top < list.scrollTop) list.scrollTop = top - 6;
    else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight + 6;
  }
  function sheetMode() { return window.innerWidth <= 600; }
  function choose(ext) {
    var which = picker.open;
    closePicker();
    state.preset = null;
    if (which === 'from') {
      state.from = ext;
      state.to = C.defaultTarget(ext);
      refreshTargets();
      } else {
      state.to = ext;
      paintTiles();
      syncOptions();
    }
    $('#tile-' + which).focus();
  }
  function fileExt(f) { var e = F.extOf(f.name); return C.targetsFor(e).length ? e : '*'; }
  function sourceExts() {
    var seen = {}, out = [];
    state.files.forEach(function (f) { var e = fileExt(f); if (!seen[e]) { seen[e] = 1; out.push(e); } });
    return out;
  }
  // With one file the From tile can be overridden; with several, each file uses its own type
  // and only targets every type can reach are offered.
  function currentTargets() {
    if (state.files.length < 2) return C.targetsFor(state.from).filter(function (t) { return t !== '*'; });
    return sourceExts().map(function (e) { return C.targetsFor(e).filter(function (t) { return t !== '*'; }); })
      .reduce(function (a, b) { return a.filter(function (t) { return b.indexOf(t) > -1; }); });
  }
  function refreshTargets() {
    var targets = currentTargets();
    var tile = $('#tile-to');
    tile.classList.toggle('locked', !targets.length);
    $('#tile-from').classList.toggle('locked', state.files.length > 1);
    if (!targets.length) state.to = '';
    else if (targets.indexOf(state.to) < 0) state.to = C.defaultTarget(state.files.length > 1 ? sourceExts()[0] : state.from) || targets[0];
    if (state.to && targets.indexOf(state.to) < 0) state.to = targets[0];
    $('#target-count').textContent = targets.length ? targets.length + ' possible target' + (targets.length === 1 ? '' : 's') : (state.files.length > 1 ? 'no format all these files can become' : 'no targets');
    paintTiles();
    syncOptions();
  }
  function paintTiles() {
    var exts = sourceExts(), n = state.files.length;
    if (n > 1) {
      $('#from-ext').textContent = exts.map(function (e) { return e === '*' ? 'other' : '.' + e; }).slice(0, 3).join(' + ') + (exts.length > 3 ? ' …' : '');
      $('#from-name').textContent = n + ' files' + (exts.length > 1 ? ', ' + exts.length + ' types' : '');
    } else {
      $('#from-ext').textContent = state.from === '*' ? 'Any' : '.' + state.from;
      $('#from-name').textContent = state.from === '*' ? 'any other file type' : F.meta(state.from).name;
    }
    $('#to-ext').textContent = state.to ? '.' + state.to : '—';
    $('#to-name').textContent = state.to ? F.meta(state.to).name : (n > 1 ? 'no common format' : 'nothing available');
    var label = !n ? (TOUCH ? 'Choose files to start' : 'Choose a file to start')
      : !state.to ? 'These files share no target format'
      : (n === 1 ? 'Convert to .' + state.to : 'Convert ' + n + ' files to .' + state.to);
    $('#go-label').textContent = label;
    $('#sticky-label').textContent = label;
    $('#go').disabled = !n || !state.to || state.files.some(function (f) { return f.size > effCap(f); });
    $('#sticky').hidden = !(n && TOUCH);
  }

  /* ------------------------------------------------------------- options */
  var OPT_IDS = ['width', 'quality', 'scale', 'fps', 'maxSeconds', 'time', 'bitrate', 'pageSize', 'dither', 'allPages', 'svgMode'];
  function syncOptions() {
    var r = C.rule(state.from, state.to), ui = (r && r.ui) || [], shown = 0;
    var videoOut = /^(mp4|webm)$/.test(state.to);
    OPT_IDS.forEach(function (id) {
      var on = ui.indexOf(id) > -1;
      if (id === 'quality') on = on && (/^(jpg|jpeg|webp|avif|jxl)$/.test(state.to) || videoOut);
      if (id === 'dither') on = on && state.to === 'gif';
      if (id === 'pageSize') on = on && state.to === 'pdf';
      if (id === 'svgMode') on = on && state.to === 'svg';
      $('#opt-' + id).hidden = !on;
      if (on) shown++;
    });
    // the frame-rate box serves both GIF sampling (few fps) and video re-encoding (real fps)
    var fps = $('#o-fps');
    if (videoOut && fps.dataset.mode !== 'video') { fps.dataset.mode = 'video'; fps.max = 60; fps.value = 30; }
    if (!videoOut && fps.dataset.mode !== 'gif') { fps.dataset.mode = 'gif'; fps.max = 24; fps.value = 10; }
    $('#o-width-hint').textContent = videoOut ? 'px · 0 keeps original, up to 1920 · never enlarges' : 'px · 0 keeps original · never enlarges';
    // Opus — the .ogg/.opus targets, and the sound inside a .webm — is
    // encoded at 256 kbps at most by the engine, so a 320 choice would be
    // silently cut. Disable it for those targets instead.
    var brSel = $('#o-bitrate'), br320 = brSel.querySelector('option[value="320"]');
    var opusOut = /^(ogg|opus|webm)$/.test(state.to);
    if (br320) br320.disabled = opusOut;
    if (opusOut && brSel.value === '320') brSel.value = '256';
    $('#opts').hidden = shown === 0;
    var note = $('#rulenote');
    note.hidden = !(r && r.note);
    note.textContent = r && r.note ? 'This ' + r.note + '.' : '';
  }
  function readOptions() {
    return {
      width: parseInt($('#o-width').value, 10) || 0,
      quality: parseInt($('#o-quality').value, 10) / 100,
      dither: $('#o-dither').checked,
      fps: parseInt($('#o-fps').value, 10) || 10,
      maxSeconds: parseFloat($('#o-maxSeconds').value) || 5,
      time: parseFloat($('#o-time').value) || 0,
      bitrate: parseInt($('#o-bitrate').value, 10) || 192,
      pageSize: $('#o-pageSize').value,
      svgMode: $('#o-svgMode').value,
      scale: parseFloat($('#o-scale').value) || 2,
      allPages: $('#o-allPages').checked
    };
  }

  /* ---------------------------------------------------------- the files */
  function addFiles(list, replace) {
    var incoming = Array.prototype.slice.call(list || []);
    if (!incoming.length) return;
    if (replace) state.files = [];
    incoming.forEach(function (f) {
      if (state.files.some(function (g) { return g.name === f.name && g.size === f.size && g.lastModified === f.lastModified; })) return;
      f._id = ++uid;
      state.files.push(f);
    });
    if (state.files.length > 200) { state.files = state.files.slice(0, 200); toast('Up to 200 files at a time'); }
    if (state.files.length === 1) {
      state.from = fileExt(state.files[0]);
      // On a /x-to-y/ page, picking an .x file should keep .y as the target
      // rather than snapping back to that format's usual default.
      var pre = state.preset;
      state.to = (pre && pre.from === state.from && C.rule(state.from, pre.to)) ? pre.to : C.defaultTarget(state.from);
    }
    else if (state.files.length > 1 && !state.to) state.to = C.defaultTarget(sourceExts()[0]);
    refreshTargets();
    paintPicked();
    $('#done').hidden = true;
    $('#progress').hidden = true;
  }
  function removeFile(id) {
    state.files = state.files.filter(function (f) { return f._id !== id; });
    if (state.files.length === 1) { state.from = fileExt(state.files[0]); }
    refreshTargets();
    paintPicked();
  }
  function paintPicked() {
    var box = $('#picked');
    box.innerHTML = '';
    box.hidden = !state.files.length;
    $('#warn').hidden = true;
    if (!state.files.length) { paintTiles(); return; }
    var over = [], big = 0;
    state.files.forEach(function (f) { var cap = effCap(f); if (f.size > cap) over.push(f); else if (f.size > 100 * 1024 * 1024) big++; });
    var list = el('div', 'picked-list' + (state.files.length > 4 ? ' many' : ''));
    state.files.forEach(function (f) {
      var row = el('div', 'picked-row');
      var th = el('div', 'thumb');
      if (/^image\//.test(f.type) && !/svg|hei[cf]/.test(f.type) && !/\.hei[cf]$/i.test(f.name)) {
        var img = el('img'); img.src = URL.createObjectURL(f); img.onload = function () { URL.revokeObjectURL(img.src); }; th.appendChild(img);
      } else th.appendChild(badge(fileExt(f) === '*' ? 'file' : fileExt(f), true));
      row.appendChild(th);
      var info = el('div', 'info');
      info.appendChild(el('div', 'name', f.name));
      var bad = f.size > effCap(f);
      var meta = el('div', 'meta' + (bad ? ' bad' : ''), F.bytes(f.size) + (bad ? '  —  over the ' + F.bytes(effCap(f)) + ' limit' : ''));
      info.appendChild(meta);
      row.appendChild(info);
      var rm = el('button', 'btn icon'); rm.type = 'button'; rm.setAttribute('aria-label', 'Remove ' + f.name); rm.title = 'Remove'; rm.appendChild(icon('trash'));
      rm.onclick = function () { removeFile(f._id); };
      row.appendChild(rm);
      list.appendChild(row);
    });
    box.appendChild(list);
    var foot = el('div', 'picked-foot');
    foot.appendChild(el('span', 'meta', state.files.length + ' file' + (state.files.length === 1 ? '' : 's') + ' · ' + F.bytes(state.files.reduce(function (a, f) { return a + f.size; }, 0))));
    var add = btn('Add more', 'sm'); add.onclick = function () { $('#file').click(); };
    var clear = btn('Clear', 'sm'); clear.onclick = function () { state.files = []; refreshTargets(); paintPicked(); };
    foot.appendChild(add); foot.appendChild(clear);
    box.appendChild(foot);
    var warn = $('#warn');
    if (over.length) {
      warn.hidden = false; warn.className = 'warn';
      warn.textContent = (over.length === 1 ? over[0].name + ' is' : over.length + ' files are') + ' over the size limit — remove ' + (over.length === 1 ? 'it' : 'them') + ' to continue. Everything runs inside this browser tab, so very large files cannot be held in memory.';
    } else if (big) {
      warn.hidden = false; warn.className = 'warn soft';
      warn.textContent = big + ' large file' + (big === 1 ? '' : 's') + ' — this will work, but it may take a while since everything runs in your browser.';
    } else if (LOWMEM && state.files.some(function (f) { var fam = famOf(fileExt(f)); return fam === 'video' || fam === 'archive'; })) {
      warn.hidden = false; warn.className = 'warn soft';
      warn.textContent = 'This device has limited memory, so video and archive files are capped at ' + F.bytes(LOWMEM_CAP) + ' here — everything is converted inside this browser tab, and a bigger file could crash it. Other file types keep their usual limits.';
    }
    paintTiles();
  }

  /* ------------------------------------------------------------- convert */
  function setStatus(msg) { $('#status').textContent = msg; }
  function convertOne(file, from, to, opts, onProgress) {
    var started = Date.now(), warnings = [];
    return C.run(file, from, to, opts, { log: onProgress, warn: function (m) { warnings.push(m); }, progress: function (p, m) { if (m) onProgress(m); } }).then(function (res) {
      var rec = {
        name: res.name, sourceName: file.name, sourceExt: from, targetExt: res.ext,
        sourceSize: file.size, size: res.blob.size, mime: res.blob.type || F.meta(res.ext).mime,
        durationMs: Date.now() - started, options: opts, createdAt: Date.now(), blob: res.blob,
        warnings: warnings
      };
      return DB.put(rec).then(function (id) { rec.id = id; return rec; }, function () { return rec; });
    });
  }
  function convert() {
    if (!state.files.length || !state.to) return;
    var opts = readOptions(), to = state.to, files = state.files.slice(), total = files.length, results = [];
    $('#go').disabled = true; $('#sticky-go').disabled = true;
    $('#done').hidden = true;
    $('#progress').hidden = false;
    $('#bar').style.width = '4%';
    var i = 0;
    function step() {
      if (i >= total) return finish();
      var f = files[i], from = total === 1 ? state.from : fileExt(f), n = i + 1;
      var prefix = total > 1 ? n + ' of ' + total + ' — ' : '';
      setStatus(prefix + 'Converting ' + f.name + ' to .' + to + '…');
      $('#bar').style.width = Math.max(4, Math.round((i / total) * 100)) + '%';
      return convertOne(f, from, to, opts, function (m) { setStatus(prefix + m); }).then(function (rec) {
        results.push({ file: f, rec: rec });
        track({ t: 'convert', from: from, to: rec.targetExt, ms: rec.durationMs });
        bumpCounter();
        if (globalTotals) globalTotals.conv++;
      }, function (e) {
        results.push({ file: f, error: e.message || String(e) });
        track({ t: 'fail', from: from, to: to });
      }).then(function () { i++; return step(); });
    }
    function finish() {
      $('#bar').style.width = '100%';
      var ok = results.filter(function (r) { return r.rec; });
      // GA4 conversion event (Master Fix Plan, 6 Dec 2026): exactly ONE
      // event per completed conversion job — single or batch — and only
      // when at least one file actually converted. Guarded like the
      // mock-test track() so analytics can never break a conversion.
      if (ok.length) {
        try {
          if (typeof window.gtag === 'function') {
            var toolSlug = (window.location.pathname || '').replace(/^\/+|\/+$/g, '');
            window.gtag('event', 'file_convert_complete', {
              tool_name: toolSlug || ((state.from ? state.from + '-to-' : '') + to),
              page_path: window.location.pathname
            });
          }
        } catch (e) {}
      }
      state.fresh = ok.length ? ok[ok.length - 1].rec.id || null : null;
      if (total === 1) {
        if (ok.length) { state.last = ok[0].rec; paintDone(ok[0].rec); adUnit('ad-result', 'result'); toast(ok[0].rec.id ? 'Saved to My files' : 'Converted', 'check'); }
        else paintError(results[0].error);
      } else {
        state.batch = results;
        paintDoneMulti(results, to);
        adUnit('ad-result', 'result');
        toast(ok.length + ' of ' + total + ' converted', 'check');
      }
      refreshCount();
      renderHome();
      $('#go').disabled = false; $('#sticky-go').disabled = false;
      setTimeout(function () { $('#progress').hidden = true; $('#bar').style.width = '0'; }, 400);
    }
    step();
  }

  // Share the tool, never the file: only the page link leaves the device.
  // Sits beside the tip link on the result card — the one moment a happy
  // user might actually tell someone.
  function shareToolLink() {
    var s = el('a', 'tip-link'); s.href = '#share';
    s.appendChild(icon('share'));
    s.appendChild(el('span', null, 'Share this tool'));
    s.onclick = function (e) {
      e.preventDefault();
      var data = { title: 'Convert Files', text: 'Free file converter that never uploads your files - no signup, no watermark:', url: location.href };
      if (navigator.share) { navigator.share(data).catch(function () {}); }
      else if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(data.text + ' ' + data.url).then(function () { toast('Link copied - share it anywhere', 'check'); }, function () { toast(data.url); });
      } else { toast(data.url); }
    };
    return s;
  }

  // An .svg can be two very different files — real traced shapes, or the
  // original picture wrapped in an SVG shell. convert.js tags which one it
  // made (blob.svgKind); the result card says so plainly, in the page's
  // language, so nobody mistakes an embedded copy for a vector.
  var HI_PAGE = (document.documentElement.lang || 'en').toLowerCase().indexOf('hi') === 0;
  function svgKindNote(blob) {
    if (!blob || !blob.svgKind) return null;
    if (blob.svgKind === 'trace') return HI_PAGE
      ? 'Asal vector: ' + blob.svgShapes + ' shapes — har size par saaf rahega.'
      : 'Real vector: ' + blob.svgShapes + ' shapes — stays sharp at any size.';
    return HI_PAGE
      ? "Exact copy: andar asal tasveer hi hai, zoom par waisi hi dikhegi. Asal vector ke liye options me 'Asal vector' chunein."
      : "Exact copy: the original picture is embedded, so it zooms like the original. For a real vector, choose 'Real vector' in options.";
  }

  // Every result in one card, each with its own Download, plus one zip of them all.
  function paintDoneMulti(results, to) {
    revokeAll();
    var box = $('#done'), ok = results.filter(function (r) { return r.rec; }), failed = results.length - ok.length;
    box.className = 'done multi'; box.hidden = false; box.innerHTML = '';
    var body = el('div', 'done-body');
    var k = el('span', 'done-k' + (ok.length ? '' : ' bad'));
    k.appendChild(icon(ok.length ? 'check' : 'bolt'));
    k.appendChild(el('span', null, ok.length === results.length ? 'All done' : (ok.length ? 'Done, with ' + failed + ' failed' : 'Could not convert')));
    body.appendChild(k);
    body.appendChild(el('div', 'done-name', ok.length + ' of ' + results.length + ' files converted to .' + to));
    var meta = el('div', 'done-meta');
    meta.appendChild(el('span', null, F.bytes(ok.reduce(function (a, r) { return a + r.rec.size; }, 0)) + ' in total  ·  ' + (ok.reduce(function (a, r) { return a + r.rec.durationMs; }, 0) / 1000).toFixed(1) + ' s'));
    body.appendChild(meta);
    var acts = el('div', 'done-acts');
    if (ok.length > 1) {
      var zipBtn = btn('Download all as .zip', 'primary lg', 'download');
      zipBtn.onclick = function () {
        zipBtn.disabled = true; zipBtn.querySelector('span').textContent = 'Zipping…';
        F.need('jszip').then(function (JSZip) {
          var z = new JSZip(), names = {};
          ok.forEach(function (r) { var nm = r.rec.name; if (names[nm]) nm = nm.replace(/(\.[^.]+)$/, '-' + (++names[r.rec.name]) + '$1'); else names[nm] = 1; z.file(nm, r.rec.blob); });
          return z.generateAsync({ type: 'blob', compression: 'DEFLATE' });
        }).then(function (blob) { download(blob, 'converted-' + to + '-' + ok.length + '-files.zip'); })
          .catch(function (e) { toast('Could not build the zip: ' + e.message); })
          .then(function () { zipBtn.disabled = false; zipBtn.querySelector('span').textContent = 'Download all as .zip'; });
      };
      acts.appendChild(zipBtn);
    } else if (ok.length === 1) {
      var one = btn('Download ' + ok[0].rec.name, 'primary lg', 'download'); one.onclick = function () { download(ok[0].rec.blob, ok[0].rec.name); }; acts.appendChild(one);
    }
    var again = btn('Convert more', 'lg'); again.onclick = function () { $('#file').click(); }; acts.appendChild(again);
    body.appendChild(acts);
    var list = el('div', 'done-list');
    results.forEach(function (r) {
      var row = el('div', 'done-row' + (r.rec ? '' : ' failed'));
      var th = el('div', 'thumb');
      th.appendChild(r.rec ? preview(r.rec, true) : badge(fileExt(r.file) === '*' ? 'file' : fileExt(r.file), true));
      row.appendChild(th);
      var info = el('div', 'info');
      info.appendChild(el('div', 'name', r.rec ? r.rec.name : r.file.name));
      info.appendChild(el('div', 'meta' + (r.rec ? '' : ' bad'), r.rec ? F.bytes(r.rec.size) + ' · from ' + r.file.name : r.error));
      var rowNote = r.rec && r.rec.targetExt === 'svg' ? svgKindNote(r.rec.blob) : null;
      if (rowNote) info.appendChild(el('div', 'meta', rowNote));
      if (r.rec) (r.rec.warnings || []).forEach(function (w) { info.appendChild(el('div', 'meta', w)); });
      row.appendChild(info);
      if (r.rec) { var d = btn('Download', 'sm primary', 'download'); d.onclick = function () { download(r.rec.blob, r.rec.name); }; row.appendChild(d); }
      list.appendChild(row);
    });
    body.appendChild(list);
    var saved = el('div', 'done-saved');
    saved.appendChild(document.createTextNode('Also kept in '));
    var a = el('a', null, 'My files'); a.href = '#'; a.onclick = function (e) { e.preventDefault(); show('files'); }; saved.appendChild(a);
    saved.appendChild(document.createTextNode(' so you can download them again later. '));
    var tip = el('a', 'tip-link'); tip.href = '#support'; tip.appendChild(icon('heart')); tip.appendChild(el('span', null, 'Found it useful? Leave a tip'));
    tip.onclick = function (e) { e.preventDefault(); goSupport(); }; saved.appendChild(tip); saved.appendChild(document.createTextNode('  ')); saved.appendChild(shareToolLink());
    body.appendChild(saved);
    if (feedbackDue()) body.appendChild(feedbackForm({ compact: true, page: location.pathname }));
    box.appendChild(body);
    box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function paintDone(rec) {
    revokeAll();
    var box = $('#done');
    box.className = 'done'; box.hidden = false; box.innerHTML = '';
    var prev = el('div', 'done-prev');
    prev.appendChild(preview(rec));
    box.appendChild(prev);

    var body = el('div', 'done-body');
    var k = el('span', 'done-k'); k.appendChild(icon('check')); k.appendChild(el('span', null, 'Ready'));
    body.appendChild(k);
    body.appendChild(el('div', 'done-name', rec.name));
    var meta = el('div', 'done-meta');
    meta.appendChild(chip(rec.sourceExt)); meta.appendChild(el('span', null, '→')); meta.appendChild(chip(rec.targetExt));
    meta.appendChild(el('span', null, '·  ' + F.bytes(rec.size) + '  ·  ' + (rec.durationMs / 1000).toFixed(1) + ' s'));
    body.appendChild(meta);
    var svgNote = rec.targetExt === 'svg' ? svgKindNote(rec.blob) : null;
    if (svgNote) body.appendChild(el('p', 'hint', svgNote));
    // Warnings the engine raised (a cap hit, a track dropped, a downmix) stay
    // on the card — as progress text they vanished the moment this rendered.
    (rec.warnings || []).forEach(function (w) { body.appendChild(el('p', 'hint', w)); });

    var acts = el('div', 'done-acts');
    var dl = btn('Download ' + rec.name, 'primary lg', 'download');
    dl.onclick = function () { download(rec.blob, rec.name); };
    var again = btn('Convert another', 'lg');
    again.onclick = function () { $('#file').click(); };
    acts.appendChild(dl); acts.appendChild(again);
    body.appendChild(acts);
    /* Chain buttons (23 Dec 2026): result ke baad agla kadam wahi se —
       photo bana to signature, PDF bana to compress/merge. Sirf link
       hain, conversion flow nahi badla. */
    var chain = el('div', 'done-chain');
    var imgExt = ['jpg','jpeg','png','webp','avif','heic','bmp','gif','tiff'];
    var links = [];
    if (imgExt.indexOf(rec.targetExt) !== -1) {
      links = [['/compress-image/', 'Photo exact KB me resize karo'],
               ['/resize-image/', 'Signature size banao'],
               ['/exam-forms/', 'Exam form dekho']];
    } else if (rec.targetExt === 'pdf') {
      links = [['/compress-pdf/', 'PDF compress karo'],
               ['/merge-pdf/', 'PDF merge karo'],
               ['/exam-forms/', 'Exam form dekho']];
    } else {
      links = [['/tools/', 'Aur tools dekho'], ['/exam-forms/', 'Exam form dekho']];
    }
    links.forEach(function (l) {
      var a = el('a', 'btn sm', l[1]); a.href = l[0]; chain.appendChild(a);
    });
    body.appendChild(chain);

    var saved = el('div', 'done-saved');
    if (rec.id) {
      saved.appendChild(document.createTextNode('Also kept in '));
      var a = el('a', null, 'My files'); a.href = '#';
      a.onclick = function (e) { e.preventDefault(); show('files'); };
      saved.appendChild(a);
      saved.appendChild(document.createTextNode(' so you can download it again later. '));
      var tip = el('a', 'tip-link'); tip.href = '#support'; tip.appendChild(icon('heart')); tip.appendChild(el('span', null, 'Found it useful? Leave a tip'));
      tip.onclick = function (e) { e.preventDefault(); goSupport(); };
      saved.appendChild(tip); saved.appendChild(document.createTextNode('  ')); saved.appendChild(shareToolLink());
    } else {
      saved.textContent = 'Download it now — this browser could not keep a copy.';
    }
    body.appendChild(saved);
    if (feedbackDue()) body.appendChild(feedbackForm({ compact: true, page: location.pathname }));
    box.appendChild(body);
    box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  function paintError(msg) {
    var box = $('#done');
    box.className = 'done bad'; box.hidden = false; box.innerHTML = '';
    var body = el('div', 'done-body');
    var k = el('span', 'done-k', 'Could not convert');
    body.appendChild(k);
    body.appendChild(el('div', 'done-name', msg));
    var acts = el('div', 'done-acts');
    var again = btn('Try another file', 'lg');
    again.onclick = function () { $('#file').click(); };
    acts.appendChild(again);
    body.appendChild(acts);
    box.appendChild(body);
  }

  /* ---------------------------------------------------------- your files */
  var cache = [];
  function refreshCount() {
    DB.all().then(function (rows) { $('#files-count').textContent = rows.length ? String(rows.length) : ''; }, function () {});
  }
  function renderFiles() {
    DB.estimate().then(function (est) {
      $('#files-usage').textContent = est.usage == null ? '' : F.bytes(est.usage) + ' used of ' + F.bytes(est.quota) + ' available';
    });
    return DB.all().then(function (rows) {
      cache = rows;
      $('#files-count').textContent = rows.length ? String(rows.length) : '';
      paintCards();
    }, function (e) {
      cache = [];
      paintCards();
      toast('Could not open storage: ' + e.message);
    });
  }
  function paintCards() {
    revokeAll();
    var q = $('#files-q').value.trim().toLowerCase();
    var rows = cache.filter(function (r) {
      return !q || (r.name + ' ' + r.sourceName + ' ' + r.sourceExt + ' ' + r.targetExt).toLowerCase().indexOf(q) > -1;
    });
    var grid = $('#files-grid');
    grid.innerHTML = '';
    $('#files-empty').hidden = cache.length > 0;
    $('#files-clear').hidden = cache.length === 0;
    if (cache.length && !rows.length) {
      var none = el('p', 'usage', 'Nothing matches "' + q + '".');
      none.style.gridColumn = '1 / -1';
      grid.appendChild(none);
    }
    rows.forEach(function (r) {
      var card = el('article', 'card' + (r.id === state.fresh ? ' fresh' : ''));
      var pv = el('div', 'card-prev');
      pv.appendChild(preview(r));
      // every card opens a preview; what it can show depends on the format
      pv.classList.add('openable');
      pv.title = 'Preview ' + r.name;
      pv.setAttribute('role', 'button');
      pv.tabIndex = 0;
      pv.onclick = function () { openPreview(r); };
      pv.onkeydown = function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openPreview(r); } };
      card.appendChild(pv);

      var body = el('div', 'card-body');
      body.appendChild(el('div', 'card-name', r.name));
      var meta = el('div', 'card-meta');
      meta.appendChild(chip(r.sourceExt)); meta.appendChild(el('span', null, '→')); meta.appendChild(chip(r.targetExt));
      meta.appendChild(el('span', 'sep', '·')); meta.appendChild(el('span', null, F.bytes(r.size)));
      meta.appendChild(el('span', 'sep', '·')); meta.appendChild(el('span', null, when(r.createdAt)));
      body.appendChild(meta);

      var acts = el('div', 'card-acts');
      var dl = btn('Download', 'primary sm', 'download');
      dl.onclick = function () { download(r.blob, r.name); };
      var del = el('button', 'btn icon');
      del.type = 'button'; del.setAttribute('aria-label', 'Delete ' + r.name); del.title = 'Delete';
      del.appendChild(icon('trash'));
      del.onclick = function () {
        DB.remove(r.id).then(function () {
          if (state.fresh === r.id) state.fresh = null;
          toast('Deleted ' + r.name, 'trash');
          renderFiles();
        });
      };
      acts.appendChild(dl); acts.appendChild(del);
      body.appendChild(acts);
      card.appendChild(body);
      grid.appendChild(card);
    });
  }

  /* ------------------------------------------------------------- formats */
  var formatsBuilt = false;
  function renderFormats() {
    if (formatsBuilt) return;
    formatsBuilt = true;
    var sources = C.sourcesList(), allTargets = {};
    sources.forEach(function (f) { C.targetsFor(f).forEach(function (t) { if (t !== '*') allTargets[t] = 1; }); });
    // The static HTML carries build-stamped site stats — the conversion
    // pages that actually exist, the same numbers /formats/ prints. Prefer
    // those so the count matches everywhere; fall back to this browser's
    // own graph only if the stamp is somehow missing.
    var stampedPairs = parseInt($('#m-pairs').textContent, 10),
        stampedSources = parseInt($('#m-sources').textContent, 10),
        stampedTargets = parseInt($('#m-targets').textContent, 10);
    $('#m-pairs').textContent = stampedPairs > 0 ? stampedPairs : C.pairCount();
    $('#m-sources').textContent = stampedSources > 0 ? stampedSources : sources.length;
    $('#m-targets').textContent = stampedTargets > 0 ? stampedTargets : Object.keys(allTargets).length;
    var wrap = $('#matrix');
    wrap.innerHTML = '';
    sources.forEach(function (f) {
      var targets = C.targetsFor(f).filter(function (t) { return t !== '*'; });
      if (!targets.length) return;
      var row = el('div', 'mx-row');
      row.dataset.k = (f + ' ' + (f === '*' ? 'any' : F.meta(f).name) + ' ' + targets.join(' ')).toLowerCase();
      var top = el('div', 'top');
      top.appendChild(el('span', 'ext', f === '*' ? 'Any other file' : '.' + f));
      var fam = el('span', 'fam', F.FAMILY[famOf(f)].label);
      fam.style.setProperty('--fam', FAM_VAR[famOf(f)]);
      top.appendChild(fam);
      row.appendChild(top);
      var tos = el('div', 'tos');
      targets.forEach(function (t) { tos.appendChild(chip(t)); });
      row.appendChild(tos);
      wrap.appendChild(row);
    });
  }
  function filterFormats() {
    var q = $('#formats-q').value.trim().toLowerCase();
    Array.prototype.forEach.call($('#matrix').children, function (row) {
      row.hidden = !!q && row.dataset.k.indexOf(q) < 0;
    });
  }

  /* ---------------------------------------------------- preview overlay */
  // Browsers block window.open on blob: URLs, so previews open in the page.
  var TEXTY = /^(txt|md|markdown|html|htm|json|jsonl|ndjson|yaml|yml|xml|toml|sql|csv|tsv|prn|dif|slk|svg|obj|ply|stl|gltf|tex|rtf|log)$/;
  var modalUrls = [];
  function closePreview() {
    $('#modal').hidden = true;
    $('#modal-body').innerHTML = '';
    modalUrls.forEach(function (u) { URL.revokeObjectURL(u); });
    modalUrls = [];
    document.body.style.overflow = '';
  }
  function objectUrl(blob) { var u = URL.createObjectURL(blob); modalUrls.push(u); return u; }
  function note(title, text) {
    var n = el('div', 'modal-note');
    n.appendChild(el('b', null, title));
    n.appendChild(el('span', null, text));
    return n;
  }
  function openPreview(rec) {
    var box = $('#modal'), body = $('#modal-body');
    modalUrls.forEach(function (u) { URL.revokeObjectURL(u); });
    modalUrls = [];
    box.hidden = false;
    document.body.style.overflow = 'hidden';
    $('#modal-name').textContent = rec.name;
    $('#modal-meta').textContent = F.bytes(rec.size) + '  ·  ' + (rec.mime || F.meta(rec.targetExt).mime) + '  ·  from ' + rec.sourceName;
    $('#modal-dl').onclick = function () { download(rec.blob, rec.name); };
    body.innerHTML = '';
    var ext = rec.targetExt;

    if (IMG_PREVIEW.test(ext) || ext === 'tif' || ext === 'tiff' || ext === 'jxl') {
      var img = el('img');
      img.alt = rec.name;
      img.onerror = function () { body.innerHTML = ''; body.appendChild(note('This browser cannot display ' + ext.toUpperCase(), 'The file is fine — your browser just has no decoder for it. Download it to open in an image app.')); };
      img.src = objectUrl(rec.blob);
      body.appendChild(img);
      return;
    }
    if (ext === 'pdf') {
      var f = el('iframe');
      f.title = rec.name;
      f.src = objectUrl(rec.blob);
      body.appendChild(f);
      return;
    }
    if (/^(mp3|wav|m4a|aac|ogg|opus|flac|weba)$/.test(ext)) {
      var a = document.createElement('audio');
      a.controls = true; a.src = objectUrl(rec.blob);
      body.appendChild(a);
      return;
    }
    if (/^(mp4|webm|m4v|mov|ogv)$/.test(ext)) {
      var v = document.createElement('video');
      v.controls = true; v.src = objectUrl(rec.blob);
      body.appendChild(v);
      return;
    }
    if (ext === 'html' || ext === 'htm') { showHtml(body, rec.blob); return; }
    if (TEXTY.test(ext)) {
      var pre = el('pre', null, 'Reading…');
      body.appendChild(pre);
      rec.blob.slice(0, 300000).text().then(function (t) {
        pre.textContent = t + (rec.blob.size > 300000 ? '\n\n… truncated at 300 KB' : '');
      });
      return;
    }
    // Word, Excel, EPUB and friends: no browser viewer, but this app can render
    // them as HTML with the same engine it uses to convert them.
    if (C.rule(ext, 'html')) {
      var spin = el('div', 'modal-spin');
      spin.appendChild(el('i'));
      spin.appendChild(el('span', null, 'Building a preview of this ' + ext.toUpperCase() + '…'));
      body.appendChild(spin);
      var file = new File([rec.blob], rec.name, { type: rec.mime || F.meta(ext).mime });
      C.run(file, ext, 'html', {}, { log: function () {}, progress: function () {} }).then(function (res) {
        if (box.hidden) return;
        body.innerHTML = '';
        showHtml(body, res.blob);
      }, function (e) {
        if (box.hidden) return;
        body.innerHTML = '';
        body.appendChild(note('No preview for .' + ext, 'This format has no viewer in the browser, and the preview could not be built (' + e.message + '). Download it to open in its own app.'));
      });
      return;
    }
    body.appendChild(note('No preview for .' + ext, 'Browsers cannot display this format. Download it to open in the app it belongs to.'));
  }
  // Rendered in a sandboxed frame: no scripts, no navigation away from the page.
  function showHtml(body, blob) {
    blob.text().then(function (html) {
      var f = el('iframe');
      f.setAttribute('sandbox', '');
      f.title = 'Preview';
      f.srcdoc = html;
      body.appendChild(f);
    });
  }

  /* -------------------------------------------- editorial: home sections */
  var K = root.Content;
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function bumpCounter() {
    lsSet('cf.converted', String((parseInt(lsGet('cf.converted'), 10) || 0) + 1));
    if (!lsGet('cf.since')) lsSet('cf.since', String(Date.now()));
  }
  function fmtInt(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  // A real link, so a search engine can follow it to that conversion's own page.
  function popTile(from, to, label, count) {
    var b = el('a');
    b.href = '/' + from + '-to-' + to + '/';
    b.appendChild(chip(from));
    var arr = el('span', null, '→'); arr.style.color = 'var(--pop)'; b.appendChild(arr);
    b.appendChild(chip(to));
    b.appendChild(el('span', 'lbl', label));
    if (count) b.appendChild(el('span', 'cnt', count + '×'));
    return b;
  }
  function guideCard(gd) {
    var c = el('a', 'gcard');
    c.href = (gd.lang === 'hi' ? '/hi/blog/' : '/blog/') + gd.slug + '/';
    var cat = el('span', 'cat', gd.cat); cat.style.setProperty('--fam', FAM_VAR[gd.fam] || 'var(--accent)');
    c.appendChild(cat);
    c.appendChild(el('h3', null, gd.title));
    c.appendChild(el('p', null, gd.teaser));
    c.appendChild(el('span', 'rt', readTime(gd) + ' min read'));
    return c;
  }
  function readTime(gd) {
    var words = gd.body.join(' ').replace(/<[^>]+>/g, '').split(/\s+/).length;
    return Math.max(2, Math.round(words / 200));
  }
  var homeStatic = false, globalTotals = null, askedTotals = false;
  // The public counter: how many files everyone has converted, from the API.
  function loadTotals() {
    if (askedTotals || !SITE.api) return;
    askedTotals = true;
    fetch(SITE.api + '/public', { credentials: 'omit' })
      .then(function (r) { return r.json(); })
      .then(function (t) { if (t && typeof t.conv === 'number') { globalTotals = t; renderHome(); orderRail(t.tools); } })
      .catch(function () {});
  }
  // The tools list beside the converter: most used first, by the site's own
  // counters. Ties keep the built-in order, so nothing jumps around on a new site.
  function orderRail(counts) {
    var list = $('#tools-rail .rail-list');
    if (!list || !counts) return;
    var items = Array.prototype.slice.call(list.children);
    items.forEach(function (li, i) { li._n = counts[li.firstElementChild.getAttribute('data-tool')] || 0; li._i = i; });
    items.sort(function (a, b) { return (b._n - a._n) || (a._i - b._i); });
    items.forEach(function (li) {
      var c = li.querySelector('.cnt');
      if (c) { c.hidden = !li._n; c.textContent = li._n ? ' \u00b7 ' + fmtInt(li._n) + ' uses' : ''; }
      list.appendChild(li);
    });
  }
  // The banner rotates through the site's services — one every two seconds,
  // paused while the pointer is over it, still when reduced motion is on.
  function promo() {
    var box = $('#promo');
    if (!box) return;
    var slides = box.querySelectorAll('.promo-slide'), count = $('#promo-count'), bar = $('#promo-bar'), i = 0, timer = null;
    var still = matchMedia('(prefers-reduced-motion: reduce)').matches, STEP = 2000;
    // Every slide starts hidden and out of the tab order; only the one on
    // screen is put back. Doing this once, and then touching just the two
    // slides that change, keeps a tick at two DOM writes instead of a
    // hundred and ten — this runs every two seconds for as long as the page
    // is open.
    slides.forEach(function (s) { s.setAttribute('aria-hidden', 'true'); s.setAttribute('tabindex', '-1'); });
    function go(n) {
      var prev = slides[i];
      i = (n + slides.length) % slides.length;
      var now = slides[i];
      if (prev && prev !== now) {
        prev.classList.remove('on');
        prev.setAttribute('aria-hidden', 'true');
        prev.setAttribute('tabindex', '-1');
      }
      if (now) {
        now.classList.add('on');
        now.setAttribute('aria-hidden', 'false');
        now.removeAttribute('tabindex');
      }
      if (count) count.textContent = (i + 1) + ' / ' + slides.length;
      if (bar) { bar.style.animation = 'none'; void bar.offsetWidth; bar.style.animation = still ? 'none' : 'promo-fill ' + STEP + 'ms linear'; }
    }
    function restart() { clearInterval(timer); if (!still) timer = setInterval(function () { go(i + 1); }, STEP); }
    box.addEventListener('mouseenter', function () { clearInterval(timer); if (bar) bar.style.animationPlayState = 'paused'; });
    box.addEventListener('mouseleave', function () { if (bar) bar.style.animationPlayState = 'running'; restart(); });
    var next = $('#promo-next');
    if (next) next.onclick = function () { go(i + 1); restart(); };
    go(0); restart();
    var more = $('#rail-more');
    if (more) more.onclick = function () {
      var open = $('#tools-rail').classList.toggle('open');
      more.setAttribute('aria-expanded', String(open));
      more.textContent = open ? 'Show fewer' : 'View all ' + $('#tools-rail .rail-list').children.length + ' tools';
    };
  }
  function renderHome() {
    // Generated landing and guide pages carry the converter but not the home
    // page's editorial blocks, so there is nothing here to paint.
    var kp = $('#kpis');
    if (!kp) return;
    kp.innerHTML = '';
    var here = parseInt(lsGet('cf.converted'), 10) || 0, since = parseInt(lsGet('cf.since'), 10);
    var sources = C.sourcesList(), targets = {};
    sources.forEach(function (f) { C.targetsFor(f).forEach(function (t) { if (t !== '*') targets[t] = 1; }); });
    // Prefer the real worldwide total; fall back to this device's count offline.
    var convTile = globalTotals
      ? [fmtInt(globalTotals.conv), 'files converted', here ? fmtInt(here) + ' of them by you on this device' : 'by everyone using Convert Files']
      : (here > 0 ? [fmtInt(here), 'files converted here', since ? 'on this device since ' + new Date(since).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : 'on this device']
                  : ['0', 'files uploaded', 'processed locally on your device']);
    var stampedEl = document.getElementById('m-pairs'), stampedN = stampedEl ? parseInt(stampedEl.textContent, 10) : 0;
    [[fmtInt(stampedN > 0 ? stampedN : C.pairCount()), 'conversions available', 'every one free — nothing is uploaded'],
     [(function(){var s=document.getElementById('m-sources'),t=document.getElementById('m-targets'),sn=s?parseInt(s.textContent,10):0,tn=t?parseInt(t.textContent,10):0;return (sn>0?sn:sources.length-1)+' / '+(tn>0?tn:Object.keys(targets).length);})(), 'formats in / out', 'primary formats — plus any file to zip, tar or gz'],
     convTile,
     ['0', 'files uploaded', 'everything runs on your computer']
    ].forEach(function (k) {
      var d = el('div', 'kpi');
      d.appendChild(el('b', null, k[0])); d.appendChild(el('span', null, k[1])); d.appendChild(el('small', null, k[2]));
      kp.appendChild(d);
    });
    // most used, from the stored records
    DB.all().then(function (rows) {
      var counts = {};
      rows.forEach(function (r) { var k = r.sourceExt + '>' + r.targetExt; counts[k] = (counts[k] || 0) + 1; });
      var top = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; }).slice(0, 8);
      var box = $('#recent'); box.innerHTML = '';
      $('#home-recent').hidden = top.length === 0;
      top.forEach(function (k) {
        var pr = k.split('>');
        if (C.rule(pr[0], pr[1])) box.appendChild(popTile(pr[0], pr[1], F.meta(pr[0]).name.split(' ')[0] + ' to ' + pr[1].toUpperCase(), counts[k]));
      });
    }, function () {});
    if (homeStatic) return;
    homeStatic = true;
    var st = $('#steps');
    K.STEPS.forEach(function (sd, i) {
      var d = el('div', 'stepc');
      d.appendChild(el('div', 'num', String(i + 1))); d.appendChild(el('h3', null, sd[0])); d.appendChild(el('p', null, sd[1]));
      st.appendChild(d);
    });
    var pop = $('#popular');
    if (!pop.children.length) K.POPULAR.forEach(function (pr) { if (C.rule(pr[0], pr[1])) pop.appendChild(popTile(pr[0], pr[1], pr[2])); });
    var hg = $('#home-guides');
    if (!hg.children.length) K.GUIDES.filter(function (g) { return g.lang !== 'hi'; }).slice(0, 3).forEach(function (gd) { hg.appendChild(guideCard(gd)); });
    var ab = $('#about-box'), left = el('div'), right = el('ul');
    K.ABOUT.intro.forEach(function (t) { left.appendChild(el('p', null, t)); });
    K.ABOUT.points.forEach(function (t) { var li = el('li'); li.appendChild(icon('check')); li.appendChild(el('span', null, t)); right.appendChild(li); });
    ab.appendChild(left); ab.appendChild(right);
    renderSupport();
    var fq = $('#faq');
    if (fq && !fq.children.length) K.FAQ.forEach(function (qa) {
      var d = el('details'); d.appendChild(el('summary', null, qa[0])); d.appendChild(el('p', null, qa[1])); fq.appendChild(d);
    });
  }

  /* ------------------------------------------------- support & sponsor */
  function renderSupport() {
    var S = K.SUPPORT, box = $('#support-box');
    box.innerHTML = '';
    var left = el('div');
    S.blurb.forEach(function (t) { left.appendChild(el('p', null, t)); });
    // The UPI details themselves live only on the standalone support page,
    // so the personal VPA is not shipped in the JS every visitor downloads.
    var go = el('a', 'btn primary', 'Support Convert Files');
    go.href = '/support.html';
    left.appendChild(go);
    left.appendChild(el('div', 'apps', 'Leave a small tip with any UPI app — the UPI ID and QR code are on the support page.'));
    box.appendChild(left);

    var SP = K.SPONSOR, sp = $('#sponsor-box');
    sp.innerHTML = '';
    if (SP.name) {
      sp.classList.add('live');
      sp.appendChild(el('span', 'sk', 'Sponsored by'));
      var nm = SP.url ? el('a', 'sn', SP.name) : el('span', 'sn', SP.name);
      if (SP.url) { nm.href = SP.url; nm.rel = 'sponsored noopener'; nm.target = '_blank'; }
      sp.appendChild(nm);
      if (SP.tagline) sp.appendChild(el('span', 'st', SP.tagline));
    } else {
      sp.appendChild(el('span', 'sk', 'Sponsor slot'));
      sp.appendChild(el('span', 'st', 'One sponsor, one line, seen by every visitor. No tracking, no pop-ups \u2014 just a name and a link here.'));
      if (SP.contact) { var c = el('a', 'tip-link', 'Get in touch'); c.href = 'mailto:' + SP.contact; sp.appendChild(c); }
    }
  }
  function goSupport() {
    var t = $('#support');
    if (!t) { location.href = '/#support'; return; }
    show('convert', true);
    closeGuide();
    t.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }

  /* ------------------------------------------------------------- guides */
  var guidesBuilt = false;
  function renderGuides() {
    if (guidesBuilt) return;
    guidesBuilt = true;
    var grid = $('#guides-grid');
    K.GUIDES.filter(function (g) { return g.lang !== 'hi'; }).forEach(function (gd) { grid.appendChild(guideCard(gd)); });
  }
  function openGuide(slug) {
    var gd = K.GUIDES.filter(function (g) { return g.slug === slug; })[0];
    if (!gd) return;
    show('guides');
    $('#guides-list').hidden = true;
    var a = $('#article'); a.hidden = false; a.innerHTML = '';
    var hindi = gd.lang === 'hi';
    var back = el('a', 'btn sm nav-back'); back.href = hindi ? '/hi/blog/' : '/blog/'; back.appendChild(el('span', null, hindi ? 'सभी लेख' : 'All articles')); a.appendChild(back);
    var cat = el('div', 'cat', gd.cat); cat.style.setProperty('--fam', FAM_VAR[gd.fam] || 'var(--accent)'); a.appendChild(cat);
    a.appendChild(el('h1', null, gd.title));
    a.appendChild(el('div', 'meta', hindi ? (readTime(gd) + ' मिनट में पढ़ें · Convert Files') : (readTime(gd) + ' min read · ConvertFiles Blog')));
    var body = el('div', 'body');
    gd.body.forEach(function (line) {
      var kind = line.slice(0, 1), text = line.slice(2);
      if (kind === 'h') body.appendChild(el('h2', null, text));
      else if (kind === 't') { var tb = el('table', 'dates wide'); text.split('||').forEach(function (row, ri) { var tr = el('tr'); row.split('|').forEach(function (c) { tr.appendChild(el(ri ? 'td' : 'th', null, c)); }); tb.appendChild(tr); }); body.appendChild(tb); }
      else if (kind === 'ul') { var ul = el('ul'); text.split('|').forEach(function (t) { var li = el('li'); li.innerHTML = t; ul.appendChild(li); }); body.appendChild(ul); }
      else { var pp = el('p'); pp.innerHTML = text; body.appendChild(pp); }
    });
    a.appendChild(body);
    if (ADS && ADS.slots && ADS.slots.article) {
      var paras = body.querySelectorAll('p');
      if (paras.length > 1) {
        var slot = el('div', 'ad'); slot.id = 'ad-article'; slot.hidden = true;
        paras[1].insertAdjacentElement('afterend', slot);
        adUnit('ad-article', 'article');
      }
    }
    if (gd.faq && gd.faq.length) {
      a.appendChild(el('h2', null, hindi ? 'आम सवाल' : 'Questions'));
      var dl = el('dl', 'faq-list');
      gd.faq.forEach(function (qa) { dl.appendChild(el('dt', null, qa[0])); dl.appendChild(el('dd', null, qa[1])); });
      a.appendChild(dl);
    }
    if (gd.tryTool) {
      var tt = el('div', 'try');
      tt.appendChild(el('span', 't', gd.tryLabel || 'Try it — free, in your browser.'));
      var tgo = el('a', 'btn primary'); tgo.href = gd.tryUrl || ('/' + gd.tryTool + '/'); tgo.appendChild(icon('bolt')); tgo.appendChild(el('span', null, gd.tryLabel || gd.tryTool)); tt.appendChild(tgo);
      a.appendChild(tt);
    } else if (gd.tryFrom && C.rule(gd.tryFrom, gd.tryTo)) {
      var t = el('div', 'try');
      t.appendChild(el('span', 't', gd.tryLabel || ('Try it: convert a .' + gd.tryFrom + ' to .' + gd.tryTo + ' — free, in your browser.')));
      var go = btn('Convert .' + gd.tryFrom + ' to .' + gd.tryTo, 'primary', 'bolt');
      go.onclick = function () { preset(gd.tryFrom, gd.tryTo); };
      t.appendChild(go);
      a.appendChild(t);
    }
    if (location.hash !== '#guide:' + slug) history.replaceState(null, '', '#guide:' + slug);
    window.scrollTo({ top: 0 });
  }
  function closeGuide() {
    $('#article').hidden = true;
    $('#guides-list').hidden = false;
    if (/^#guide:/.test(location.hash)) history.replaceState(null, '', '#guides');
  }
  function route() {
    var h = location.hash;
    if (/^#guide:/.test(h)) openGuide(h.slice(7));
    else if (h === '#files') show('files');
    else if (h === '#about') { show('convert', true); var t = $('#about'); if (t) t.scrollIntoView({ block: 'start' }); }
    else if (h === '#support') goSupport();
    else if (h === '#feedback') { show('convert', true); var fbt = $('#feedback'); if (fbt) fbt.scrollIntoView({ block: 'start' }); }
  }

  /* ------------------------------------------------ ads (site.json) */
  var SITE = root.SITE || {};
  var ADS = (SITE.ads && SITE.ads.client) ? SITE.ads : null;
  // Render one responsive AdSense unit into a container, if a slot id is configured.
  function adUnit(containerId, slotKey) {
    var box = $('#' + containerId);
    if (!box || !ADS || !ADS.slots || !ADS.slots[slotKey] || box.dataset.filled) return;
    box.dataset.filled = '1';
    // The container stays hidden until Google reports the unit filled, so
    // an empty "Advertisement" box never shows. If no fill status arrives
    // within ~4 s, it stays hidden for good.
    box.innerHTML = '';
    box.appendChild(el('span', 'ad-label', 'Advertisement'));
    var ins = document.createElement('ins');
    ins.className = 'adsbygoogle';
    ins.setAttribute('data-ad-client', ADS.client);
    ins.setAttribute('data-ad-slot', ADS.slots[slotKey]);
    ins.setAttribute('data-ad-format', 'auto');
    ins.setAttribute('data-full-width-responsive', 'true');
    box.appendChild(ins);
    var settled = false, watch = null;
    var timer = setTimeout(function () { settle(false); }, 4000);
    function settle(filled) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (watch) watch.disconnect();
      box.hidden = !filled;
      if (!filled) box.classList.add('ad-empty');
    }
    if (root.MutationObserver) {
      watch = new MutationObserver(function () {
        var st = ins.getAttribute('data-ad-status');
        if (st === 'filled') settle(true);
        else if (st === 'unfilled') settle(false);
      });
      watch.observe(ins, { attributes: true, attributeFilter: ['data-ad-status'] });
    }
    try { (root.adsbygoogle = root.adsbygoogle || []).push({}); } catch (e) {}
  }
  // Static landing pages and guide pages tell the app what to open.
  function pagePreset() {
    var m = document.querySelector('meta[name="cf-preset"]');
    if (m && /^[a-z0-9]+>[a-z0-9]+$/.test(m.content)) {
      var pr = m.content.split('>');
      // Remember the page's intended pair even when this browser cannot encode
      // the target, so the formats-changed handler below can explain the switch.
      state.preset = { from: pr[0], to: pr[1] };
      if (C.rule(pr[0], pr[1])) { state.from = pr[0]; state.to = pr[1]; refreshTargets(); }
    }
    var g = document.querySelector('meta[name="cf-guide"]');
    if (g && g.content) openGuide(g.content);
  }

  /* ------------------------------------------- anonymous usage counts */
  // Two events, both without file names, contents, sizes or anything personal:
  // a page was viewed, and a conversion from X to Y finished (or failed).
  // Sent only when site.json has an api_base; skipped when Do Not Track is on.
  function trackingOff() {
    return !SITE.api || navigator.doNotTrack === '1' || root.doNotTrack === '1' || navigator.globalPrivacyControl === true;
  }
  // A device that has signed into the admin panel (or opened /?stats=off) is
  // one of the owner's; its traffic is counted apart from real visitors.
  function ownerDevice() { return lsGet('cf.owner') === '1'; }
  function track(ev) {
    if (trackingOff()) return;
    if (ownerDevice()) ev.own = 1;
    try {
      // text/plain keeps it a "simple" request (no CORS preflight, works with keepalive)
      fetch(SITE.api + '/event', { method: 'POST', headers: { 'content-type': 'text/plain' }, body: JSON.stringify(ev), keepalive: true, credentials: 'omit' }).catch(function () {});
    } catch (e) {}
  }
  // Time the page is actually visible, reported in increments. Nothing identifies
  // the visitor: the server only adds the seconds up and counts sessions.
  var seenSince = Date.now(), pending = 0, reportedOnce = false;
  function flushTime() {
    if (!document.hidden) { pending += Date.now() - seenSince; seenSince = Date.now(); }
    if (pending < 1000 || trackingOff()) { pending = 0; return; }
    var body = JSON.stringify(ownerDevice() ? { t: 'time', ms: pending, first: !reportedOnce, own: 1 } : { t: 'time', ms: pending, first: !reportedOnce });
    pending = 0; reportedOnce = true;
    try {
      // sendBeacon survives the page being closed; fetch is the fallback
      if (navigator.sendBeacon) navigator.sendBeacon(SITE.api + '/event', new Blob([body], { type: 'text/plain' }));
      else fetch(SITE.api + '/event', { method: 'POST', headers: { 'content-type': 'text/plain' }, body: body, keepalive: true, credentials: 'omit' }).catch(function () {});
    } catch (e) {}
  }
  function watchTime() {
    if (trackingOff()) return;
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) flushTime();
      else seenSince = Date.now();
    });
    window.addEventListener('pagehide', flushTime);
    // long reads still get counted, in case the tab is never hidden or closed cleanly
    setInterval(function () { if (!document.hidden) flushTime(); }, 60000);
  }

  function trackView() {
    var today = new Date().toISOString().slice(0, 10), first = lsGet('cf.lastVisit') !== today;
    lsSet('cf.lastVisit', today);
    var ref = '';
    try { ref = document.referrer ? new URL(document.referrer).hostname.replace(/^www\./, '') : ''; } catch (e) {}
    if (ref === location.hostname.replace(/^www\./, '')) ref = '';
    track({ t: 'view', p: location.pathname, first: first, ref: ref, d: /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) ? 'mobile' : 'desktop' });
  }

  /* ---------------------------------------------------------------- wire */
  /* ------------------------------------------------------------ feedback */
  // Ratings go to the site's own API: the stars, optional words, an optional
  // name and the page. The home page shows them as they come in.
  var FB = { data: null };
  function feedbackDue() { var last = parseInt(lsGet('cf.fb.t'), 10) || 0; return Date.now() - last > 7 * 86400000; }
  function starRow(n, cls) {
    var w = el('span', 'stars' + (cls ? ' ' + cls : ''));
    w.setAttribute('role', 'img');
    w.setAttribute('aria-label', n + ' out of 5');
    for (var i = 1; i <= 5; i++) { var s = icon('star'); if (i <= Math.round(n)) s.classList.add('on'); w.appendChild(s); }
    return w;
  }
  function feedbackForm(ctx) {
    ctx = ctx || {};
    var box = el('div', 'fb-form' + (ctx.compact ? ' compact' : ''));
    var head = el('div', 'fb-q', ctx.compact ? 'How did it go?' : 'Rate Convert Files');
    box.appendChild(head);
    var picker = el('div', 'fb-pick'); picker.setAttribute('role', 'group'); picker.setAttribute('aria-label', 'Your rating');
    var chosen = 0, labels = ['', 'Poor', 'Not great', 'Okay', 'Good', 'Excellent'], btns = [];
    var hint = el('span', 'fb-hint', '');
    function paint(n) { btns.forEach(function (b, k) { b.classList.toggle('on', k < n); }); }
    for (var i = 1; i <= 5; i++) (function (i) {
      var b = el('button', 'fb-star'); b.type = 'button'; b.setAttribute('aria-label', i + (i === 1 ? ' star' : ' stars')); b.appendChild(icon('star'));
      b.onmouseenter = function () { paint(i); hint.textContent = labels[i]; };
      b.onmouseleave = function () { paint(chosen); hint.textContent = labels[chosen]; };
      b.onclick = function () { chosen = i; paint(i); hint.textContent = labels[i]; more.hidden = false; send.disabled = false; if (!TOUCH) ta.focus(); };
      btns.push(b); picker.appendChild(b);
    })(i);
    picker.appendChild(hint);
    box.appendChild(picker);
    var more = el('div', 'fb-more'); more.hidden = true;
    var ta = el('textarea', 'fb-text'); ta.maxLength = 300; ta.placeholder = 'What worked, what did not? (optional)'; ta.rows = ctx.compact ? 2 : 3; ta.setAttribute('aria-label', 'Your comment');
    var name = el('input', 'fb-name'); name.type = 'text'; name.maxLength = 40; name.placeholder = 'Your name (optional)'; name.setAttribute('aria-label', 'Your name');
    var hp = el('input', 'fb-hp'); hp.type = 'text'; hp.name = 'website'; hp.tabIndex = -1; hp.autocomplete = 'off'; hp.setAttribute('aria-hidden', 'true');
    var send = btn('Send', 'primary sm', 'check'); send.disabled = true;
    more.appendChild(ta);
    var row = el('div', 'fb-row'); row.appendChild(name); row.appendChild(hp); row.appendChild(send); more.appendChild(row);
    box.appendChild(more);
    var thanks = el('div', 'fb-thanks'); thanks.hidden = true; box.appendChild(thanks);
    send.onclick = function () {
      if (!chosen || !SITE.api) return;
      send.disabled = true;
      var payload = { stars: chosen, text: ta.value, name: name.value, page: ctx.page || location.pathname, website: hp.value };
      fetch(SITE.api + '/feedback', { method: 'POST', headers: { 'content-type': 'text/plain' }, body: JSON.stringify(payload), credentials: 'omit' })
        .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(j.error || 'could not send'); return j; }); })
        .then(function (j) {
          lsSet('cf.fb.t', String(Date.now()));
          head.hidden = true; picker.hidden = true; more.hidden = true;
          thanks.hidden = false;
          thanks.textContent = j.hidden ? 'Thank you. Comments with links are checked before they appear.' : 'Thank you — that helps.';
          if (FB.data && !j.hidden) {
            FB.data.count++; FB.data.dist[chosen] = (FB.data.dist[chosen] || 0) + 1;
            FB.data.avg = Math.round(((FB.data.avg * (FB.data.count - 1)) + chosen) / FB.data.count * 10) / 10;
            if (ta.value.trim()) FB.data.recent.unshift({ stars: chosen, text: ta.value.trim(), name: name.value.trim(), ts: Date.now(), page: payload.page });
            renderFeedback();
          }
        }, function (e) { send.disabled = false; toast(e.message, 'lock'); });
    };
    return box;
  }
  function pageLabel(p) { return (p || '').replace(/^\/|\/$/g, '').replace(/-/g, ' ') || 'home page'; }
  function hideFeedbackSection() {
    var sec = $('#feedback');
    if (sec) sec.hidden = true;
  }
  function loadFeedback() {
    var box = $('#fb-summary');
    if (!box || !SITE.api) { hideFeedbackSection(); return; }
    $('#fb-form').appendChild(feedbackForm({ page: '/' }));
    // Any failure — network, a non-OK status, a non-JSON or wrong-shaped
    // body — hides the whole section. An error message in a visible
    // "What people say" block helps nobody.
    fetch(SITE.api + '/feedback', { credentials: 'omit', signal: (window.AbortSignal && AbortSignal.timeout) ? AbortSignal.timeout(4000) : undefined })
      .then(function (r) {
        if (!r.ok) throw new Error('feedback ' + r.status);
        return r.json();
      })
      .then(function (d) {
        if (!d || typeof d.count !== 'number') throw new Error('bad feedback payload');
        FB.data = d; renderFeedback();
      })
      .catch(hideFeedbackSection);
  }
  function renderFeedback() {
    var d = FB.data, box = $('#fb-summary'), list = $('#fb-list'), cnt = $('#fb-count');
    if (!d || !box) return;
    var sec = $('#feedback'); if (sec) sec.hidden = false;  // section ships hidden so crawlers never see a stuck loader
    box.innerHTML = ''; list.innerHTML = '';
    if (!d.count) { box.appendChild(el('p', 'fb-empty', 'No ratings yet — be the first.')); cnt.textContent = ''; return; }
    var big = el('div', 'fb-big');
    big.appendChild(el('b', null, d.avg.toFixed(1)));
    var side = el('div', 'fb-side'); side.appendChild(starRow(d.avg, 'lg')); side.appendChild(el('span', 'u', 'from ' + fmtInt(d.count) + ' rating' + (d.count === 1 ? '' : 's'))); big.appendChild(side);
    box.appendChild(big);
    var bars = el('div', 'fb-bars');
    for (var st = 5; st >= 1; st--) {
      var row = el('div', 'fb-bar'); row.appendChild(el('span', 'k', st + '★'));
      var track = el('span', 'track'), fill = el('i'); fill.style.width = Math.round((d.dist[st] || 0) / d.count * 100) + '%'; track.appendChild(fill);
      row.appendChild(track); row.appendChild(el('span', 'n', fmtInt(d.dist[st] || 0))); bars.appendChild(row);
    }
    box.appendChild(bars);
    cnt.textContent = d.avg.toFixed(1) + ' ★ · ' + fmtInt(d.count) + ' rating' + (d.count === 1 ? '' : 's');
    (d.recent || []).forEach(function (r) {
      var card = el('article', 'fb-card'); card.appendChild(starRow(r.stars));
      card.appendChild(el('p', null, r.text));
      var meta = el('div', 'fb-meta'); meta.appendChild(el('b', null, r.name || 'Anonymous'));
      meta.appendChild(el('span', null, when(r.ts) + (r.page && r.page !== '/' ? ' · ' + pageLabel(r.page) : '')));
      card.appendChild(meta); list.appendChild(card);
    });
    // the average joins the page's structured data, so search results can show it
    var scripts = document.querySelectorAll('script[type="application/ld+json"]');
    for (var i = 0; i < scripts.length; i++) {
      if (scripts[i].textContent.indexOf('"WebApplication"') < 0) continue;
      try {
        var ld = JSON.parse(scripts[i].textContent);
        ld.aggregateRating = { '@type': 'AggregateRating', ratingValue: d.avg, ratingCount: d.count, bestRating: 5, worstRating: 1 };
        scripts[i].textContent = JSON.stringify(ld);
      } catch (e) {}
      break;
    }
  }

  /* ------------------------------------------------ install as an app */
  // The service worker caches the shell and the libraries a format needed, so
  // the converter keeps working with no connection; the manifest lets Chrome
  // and Safari install it, and puts it in Android's share sheet.
  function installApp() {
    if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol) && !/^(localhost|127\.0\.0\.1)$/.test(location.hostname) || location.search.indexOf('sw=1') > -1) {
      navigator.serviceWorker.register('/sw.js').catch(function () {});
    }
    // No install button on the site. Swallowing the browser's own prompt also
    // keeps Android's "add to home screen" bar from popping up on its own.
    window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); });
  }
  function takeSharedFiles() {
    if (location.search.indexOf('shared=1') < 0 || !root.indexedDB) return;
    var r = indexedDB.open('cf-share', 1);
    r.onupgradeneeded = function () { r.result.createObjectStore('files', { autoIncrement: true }); };
    r.onsuccess = function () {
      var db = r.result, tx = db.transaction('files', 'readwrite'), st = tx.objectStore('files'), got = st.getAll();
      got.onsuccess = function () {
        var files = (got.result || []).filter(function (f) { return f && f.size !== undefined; });
        st.clear();
        if (files.length && !document.querySelector('meta[name="cf-tool"]')) { show('convert'); addFiles(files, false); toast(files.length + ' file' + (files.length === 1 ? '' : 's') + ' received', 'check'); }
      };
      tx.oncomplete = function () { history.replaceState(null, '', location.pathname); };
    };
  }

  function init() {
    state.to = C.defaultTarget(state.from);
    refreshTargets();
    // Capability probes can drop a landing page's own target when this browser
    // has no encoder for it. Say so once instead of silently switching it.
    var presetDropNoted = false;
    document.addEventListener('formats-changed', function () {
      refreshTargets();
      var pre = state.preset;
      if (!presetDropNoted && pre && state.to && C.targetsFor(pre.from).indexOf(pre.to) < 0) {
        presetDropNoted = true;
        toast('This browser cannot encode .' + pre.to + ' — .' + state.to + ' is selected instead.');
      }
      if (picker.open === 'to') { picker.items = targetItems(); paintPicker(); }
    });

    // Convert goes to the converter itself. On the home page that is just a
    // view switch; from a hub, guide or landing page it is a real navigation.
    $('#nav-convert').onclick = function (e) {
      if (!isHome()) return;
      e.preventDefault(); show('convert');
    };
    $('#nav-files').onclick = function () { show('files'); };
    $('#brand').onclick = function (e) { if (isHome()) { e.preventDefault(); show('convert'); } };
    // The footer's About link goes to the standalone /about.html on every page,
    // so nothing intercepts it here. The #about summary on the home page is
    // still reached by scrolling, and by the /#about route handled above.
    $('#f-support').onclick = function (e) { e.preventDefault(); goSupport(); };
    $('#f-feedback').onclick = function (e) {
      var t = $('#feedback');
      if (!t) return;                       // not the home page: the href goes to /#feedback
      e.preventDefault(); show('convert', true); t.scrollIntoView({ block: 'start', behavior: 'smooth' });
    };
    window.addEventListener('hashchange', route);
    // seed the on-device counter for people who converted before it existed
    if (lsGet('cf.converted') === null) DB.all().then(function (rows) { if (rows.length && lsGet('cf.converted') === null) { lsSet('cf.converted', String(rows.length)); lsSet('cf.since', String(rows[rows.length - 1].createdAt || Date.now())); renderHome(); } }, function () {});
    C.ready.then(renderHome);
    renderHome();
    loadTotals();
    adUnit('ad-home', 'home');
    route();
    pagePreset();
    // /?stats=off marks this device as the owner's, /?stats=on undoes it
    if (/[?&]stats=off\b/.test(location.search)) { lsSet('cf.owner', '1'); toast('This device is now left out of the statistics', 'check'); history.replaceState(null, '', location.pathname); }
    else if (/[?&]stats=on\b/.test(location.search)) { try { localStorage.removeItem('cf.owner'); } catch (e) {} toast('This device counts as a visitor again', 'check'); history.replaceState(null, '', location.pathname); }
    trackView();
    watchTime();
    installApp();
    takeSharedFiles();
    loadFeedback();
    promo();
    $('#files-go').onclick = function () { if (!isHome() && document.querySelector('meta[name="cf-tool"]')) { location.href = '/'; return; } show('convert'); $('#file').click(); };

    // On a tool page (/compress-image/ and friends) tools.js owns the drop
    // zone and the file input; the converter's own wiring must stay out.
    if (!document.querySelector('meta[name="cf-tool"]')) {
    var drop = $('#drop');
    drop.onclick = function () { $('#file').click(); };
    drop.onkeydown = function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('#file').click(); } };
    ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (e) { if (e.dataTransfer.files && e.dataTransfer.files.length) addFiles(e.dataTransfer.files, false); });
    document.addEventListener('dragover', function (e) { e.preventDefault(); });
    document.addEventListener('drop', function (e) { e.preventDefault(); });
    $('#file').onchange = function (e) { addFiles(e.target.files, false); e.target.value = ''; };
    $('#sticky-go').onclick = function () { $('#go').scrollIntoView({ block: 'center' }); convert(); };
    if (TOUCH) { $('#drop h2').textContent = 'Choose files'; $('#drop p').innerHTML = 'Tap to pick one or more files &mdash; images, documents, spreadsheets, audio, video, archives, 3D models'; }

    $('#tile-from').onclick = function () { picker.open === 'from' ? closePicker() : openPicker('from'); };
    $('#tile-to').onclick = function () { picker.open === 'to' ? closePicker() : openPicker('to'); };
    ['from', 'to'].forEach(function (w) {
      $('#tile-' + w).onkeydown = function (e) { if (e.key === 'ArrowDown') { e.preventDefault(); openPicker(w); } };
    });
    var q = $('#picker-q');
    q.oninput = paintPicker;
    q.onkeydown = function (e) {
      var n = (picker.visible || []).length;
      if (e.key === 'ArrowDown') { e.preventDefault(); if (n) { setActive((picker.active + 1) % n); scrollActiveIntoView(); } }
      else if (e.key === 'ArrowUp') { e.preventDefault(); if (n) { setActive((picker.active - 1 + n) % n); scrollActiveIntoView(); } }
      else if (e.key === 'Enter') { e.preventDefault(); if (n && picker.active >= 0) choose(picker.visible[picker.active].ext); }
      else if (e.key === 'Escape') { e.preventDefault(); var w = picker.open; closePicker(); if (w) $('#tile-' + w).focus(); }
      else if (e.key === 'Tab') { closePicker(); }
    };
    document.addEventListener('mousedown', function (e) {
      if (!picker.open) return;
      if ($('#picker').contains(e.target) || $('#tile-' + picker.open).contains(e.target)) return;
      closePicker();
    });
    // Only a width change (rotation, or a resized desktop window) invalidates the
    // picker's position. Opening the on-screen keyboard changes the height only,
    // and must not close it.
    var lastW = window.innerWidth;
    window.addEventListener('resize', function () {
      if (window.innerWidth === lastW) return;
      lastW = window.innerWidth;
      closePicker();
    });
    // on desktop the popover is anchored to the tile, so page scroll closes it; on phones it is a fixed bottom sheet
    window.addEventListener('scroll', function () { if (picker.open && !sheetMode()) closePicker(); }, { passive: true });
    $('#o-quality').oninput = function (e) { $('#o-quality-v').textContent = e.target.value + '%'; };
    $('#o-scale').oninput = function (e) { $('#o-scale-v').textContent = e.target.value + 'x'; };
    $('#go').onclick = convert;
    }

    $('#modal-close').onclick = closePreview;
    $('#modal').onclick = function (e) { if (e.target === $('#modal')) closePreview(); };
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !$('#modal').hidden) closePreview(); });
    $('#files-q').oninput = paintCards;
    $('#files-clear').onclick = function () {
      if (!cache.length) return;
      if (!confirm('Remove all ' + cache.length + ' converted files from this browser?')) return;
      DB.clear().then(function () { state.fresh = null; renderFiles(); toast('Cleared', 'trash'); });
    };
    $('#formats-q').oninput = filterFormats;
    refreshCount();
  }

  root.UI = { el: el, icon: icon, btn: btn, toast: toast, download: download, chip: chip, when: when, show: show, track: track, feedbackForm: feedbackForm, feedbackDue: feedbackDue };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})(window);

/* ---------------- design polish: sticky-nav shadow + scroll reveal --------
   Standalone on purpose: it only decorates. The pre-reveal state lives
   behind html.js-rv in app.css, and js-rv is added solely when
   IntersectionObserver exists and reduced motion is off — otherwise every
   element simply stays visible. Converter panels are never targets. */
(function () {
  var nav = document.querySelector('.nav');
  if (nav) {
    var ticking = false;
    var paintNav = function () {
      ticking = false;
      if (window.pageYOffset > 8) nav.classList.add('scrolled');
      else nav.classList.remove('scrolled');
    };
    window.addEventListener('scroll', function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(paintNav); }
    }, { passive: true });
    paintNav();
  }
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce || !('IntersectionObserver' in window)) return;
  document.documentElement.classList.add('js-rv');
  var io = new IntersectionObserver(function (entries) {
    for (var i = 0; i < entries.length; i++) {
      if (!entries[i].isIntersecting) continue;
      var el = entries[i].target;
      io.unobserve(el);
      reveal(el);
    }
  }, { threshold: 0.12, rootMargin: '0px 0px -3% 0px' });
  function reveal(el) {
    var d = parseInt(el.getAttribute('data-rvd') || '0', 10) || 0;
    el.classList.add('rv-in');
    setTimeout(function () {
      el.classList.remove('rv');
      el.classList.remove('rv-in');
      el.removeAttribute('data-rvd');
      el.style.transitionDelay = '';
    }, d + 700);
  }
  function scan() {
    var nodes = document.querySelectorAll('section.home:not([data-rv]), .gcard:not([data-rv]), .tcard:not([data-rv]), .ecard:not([data-rv]), .trust-strip:not([data-rv]), .facts:not([data-rv]), .timeline:not([data-rv]), .kit:not([data-rv]), .dd:not([data-rv]), table.dates:not([data-rv])');
    var list = [];
    var i, el, p, nested;
    for (i = 0; i < nodes.length; i++) list.push(nodes[i]);
    // A card inside a section that is itself revealing rides with the section.
    list = list.filter(function (node) {
      p = node.parentNode;
      while (p && p !== document.body) {
        if (list.indexOf(p) !== -1) return false;
        p = p.parentNode;
      }
      return true;
    });
    var parents = [], counts = [];
    for (i = 0; i < list.length; i++) {
      el = list[i];
      var pi = parents.indexOf(el.parentNode);
      if (pi === -1) { parents.push(el.parentNode); counts.push(0); pi = parents.length - 1; }
      var d = Math.min(counts[pi]++ * 70, 300);
      el.setAttribute('data-rv', '1');
      if (!el.classList.contains('rv')) el.classList.add('rv');
      el.setAttribute('data-rvd', String(d));
      el.style.transitionDelay = d + 'ms';
      io.observe(el);
    }
  }
  scan();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', scan);
  // Hub grids (guides, exams) are rendered by the app during init and after
  // its first fetch — watch briefly so those cards join the reveal too.
  if (window.MutationObserver && document.body) {
    var moTimer = null;
    var mo = new MutationObserver(function () {
      if (moTimer) return;
      moTimer = setTimeout(function () { moTimer = null; scan(); }, 150);
    });
    mo.observe(document.body, { childList: true, subtree: true });
    setTimeout(function () { mo.disconnect(); }, 20000);
  }
})();

/* ---------------- exam centre: live countdown chips ----------------
   Decorative only: each .cd-chip carries data-deadlines, a JSON list of
   {t, l, n} events written by build.py (t = ISO target, l = the event
   label, n = exam name, hub chips only). The chip counts down to the
   soonest future event and rolls over to the next when one passes; it
   hides only when no future events remain. The static text already says
   the days left / date, so no-JS visitors lose nothing. */
(function () {
  var chips = document.querySelectorAll('[data-deadlines]');
  if (!chips.length) return;
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function setLabel(chip, ev) {
    var lab = chip.querySelector('.cd-label');
    if (!lab) return;
    lab.textContent = '';
    if (ev.n) {
      var b = document.createElement('b');
      b.textContent = ev.n;
      lab.appendChild(b);
      lab.appendChild(document.createTextNode(' \u00B7 ' + ev.l));
    } else {
      lab.appendChild(document.createTextNode(ev.l));
    }
  }
  var states = [];
  for (var i = 0; i < chips.length; i++) {
    var evs = null;
    try { evs = JSON.parse(chips[i].getAttribute('data-deadlines')); } catch (e) { evs = null; }
    if (evs && evs.length) states.push({ chip: chips[i], evs: evs, cur: null });
  }
  if (!states.length) return;
  function tick() {
    var now = Date.now();
    for (var i = 0; i < states.length; i++) {
      var st = states[i], chip = st.chip;
      if (chip.hidden) continue;
      var ev = null, t = Infinity;
      for (var j = 0; j < st.evs.length; j++) {
        var tt = Date.parse(st.evs[j].t);
        if (!isNaN(tt) && tt > now && tt < t) { ev = st.evs[j]; t = tt; }
      }
      if (!ev) { chip.hidden = true; continue; }
      if (st.cur !== ev.t) { st.cur = ev.t; setLabel(chip, ev); }
      var out = chip.querySelector('.cd-time');
      if (!out) continue;
      var ms = t - now;
      var s = Math.floor(ms / 1000), d = Math.floor(s / 86400);
      out.textContent = (d > 0 ? d + 'd ' : '') + pad(Math.floor(s % 86400 / 3600)) + ':' +
        pad(Math.floor(s % 3600 / 60)) + ':' + pad(s % 60);
    }
  }
  tick();
  setInterval(tick, 1000);
})();

/* ---------------- exam centre hub: live search filter ----------------
   Only the two hub pages carry #examSearch; this block no-ops everywhere
   else. Each card's data-search text is written by build.py (name, advt,
   board, slug words, tagline, portal). A card stays visible only when
   EVERY word of the query appears in its data-search; the count line and
   the empty-state panel update on every keystroke. */
(function () {
  var input = document.getElementById('examSearch');
  if (!input) return;
  var grid = document.querySelector('.exam-hub .exam-grid');
  if (!grid) return;
  var count = document.getElementById('examCount');
  var none = document.getElementById('examNone');
  var clear = document.getElementById('examClear');
  var go = document.getElementById('examGo');
  var cards = grid.querySelectorAll('.ecard');
  /* Mock Tests hub only: a second grid of exam cards (#mtExamGrid) sits
     below the ready-test cards; the one search filters both together. */
  var egrid = document.getElementById('mtExamGrid');
  var ecards = egrid ? egrid.querySelectorAll('.ecard') : [];
  /* The same hub page also carries an Exam Results block (closed exams);
     the one search filters both groups, each with its own count line and
     empty state. Absent on pages without the block. */
  var rblock = document.getElementById('exam-results');
  var rcards = rblock ? rblock.querySelectorAll('.ecard') : [];
  var rcount = document.getElementById('examCountR');
  var rnone = document.getElementById('examNoneR');
  var words = [];
  var qualSel = document.getElementById('qualFilter');
  var stateSel = document.getElementById('stateFilter');
  function paint(list, countEl, noneEl) {
    var shown = 0;
    for (var i = 0; i < list.length; i++) {
      var hay = list[i].getAttribute('data-search') || '';
      var ok = true;
      if (qualSel && qualSel.value !== 'all') {
        var qv = (list[i].getAttribute('data-qual') || '').split(' ');
        if (qv.indexOf(qualSel.value) === -1) ok = false;
      }
      if (ok && stateSel && stateSel.value !== 'all') {
        if ((list[i].getAttribute('data-state') || '') !== stateSel.value) ok = false;
      }
      for (var j = 0; j < words.length; j++) {
        if (hay.indexOf(words[j]) === -1) { ok = false; break; }
      }
      list[i].style.display = ok ? '' : 'none';
      if (ok) shown++;
    }
    if (countEl) {
      var tpl = countEl.getAttribute('data-showing') || '';
      countEl.textContent = tpl.replace('{x}', shown).replace('{n}', list.length);
    }
    if (noneEl) noneEl.hidden = shown !== 0;
    return shown;
  }
  function apply() {
    var q = input.value.toLowerCase().replace(/^\s+|\s+$/g, '');
    words = q ? q.split(/\s+/) : [];
    if (ecards.length) {
      var s1 = paint(cards, null, null);
      var s2 = paint(ecards, null, null);
      if (count) {
        var tpl = count.getAttribute('data-showing') || '';
        count.textContent = tpl.replace('{x}', s1 + s2).replace('{n}', cards.length + ecards.length);
      }
      if (none) none.hidden = (s1 + s2) !== 0;
    } else {
      paint(cards, count, none);
    }
    if (rcards.length) paint(rcards, rcount, rnone);
  }
  input.addEventListener('input', apply);
  if (qualSel) qualSel.addEventListener('change', apply);
  if (stateSel) stateSel.addEventListener('change', apply);
  input.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') { ev.preventDefault(); apply(); grid.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  });
  if (clear) clear.addEventListener('click', function () {
    input.value = '';
    if (qualSel) qualSel.value = 'all';
    if (stateSel) stateSel.value = 'all';
    apply();
    input.focus();
  });
  if (go) go.addEventListener('click', function () {
    apply();
    grid.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  apply();
})();

/* ---------------- share ginati: GA4 share_click ----------------
   Yogesh (21 Dec 2026): share ki ginati SIRF owner ko dikhni chahiye,
   website par aane wale users ko NAHI. Isliye public page par koi
   count nahi hai — har share click par sirf GA4 event jata hai
   (share_click: share_kind exam/mock, share_slug, share_channel),
   ginati GA4/daily report me milegi. Koi private data nahi jata. */
(function () {
  document.addEventListener('click', function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest('[data-share-channel]') : null;
    if (!a) return;
    try {
      if (typeof window.gtag === 'function') {
        window.gtag('event', 'share_click', {
          share_kind: a.getAttribute('data-share-kind') || '',
          share_slug: a.getAttribute('data-share-slug') || '',
          share_channel: a.getAttribute('data-share-channel') || '',
          page_path: window.location.pathname,
          transport_type: 'beacon'
        });
      }
    } catch (e) {}
  });
})();

/* ---------------- mock tests: timed PYQ test engine ----------------
   Only /mock-tests/<slug>/ pages carry #mt-data; this block no-ops
   everywhere else. The whole test runs in the browser: countdown timer,
   auto-submit at zero, instant scoring with negative marking, per-
   question timing, section/topic analysis and Hinglish feedback.
   Questions and the answer key are baked into the page by build.py
   from content/mock/*.json (parsed from the board's official print). */
(function () {
  var dataEl = document.getElementById('mt-data');
  if (!dataEl) return;
  var DATA = JSON.parse(dataEl.textContent);
  var QUESTIONS = DATA.questions;
  var TOTAL_TIME = (DATA.minutes || 90) * 60;
  var NEG = (function () { var n = String(DATA.neg == null ? '0' : DATA.neg); if (n.indexOf('/') > -1) { var p = n.split('/'); return parseFloat(p[0]) / parseFloat(p[1]); } return parseFloat(n) || 0; })();
  var cur = 0, done = false, left = TOTAL_TIME, timerId = null, lastTs = null;
  var answers = [], marked = {}, visited = {}, qtime = [];
  for (var i = 0; i < QUESTIONS.length; i++) { answers.push(null); qtime.push(0); }
  visited[0] = true;

  function $(id) { return document.getElementById(id); }
  function fmt(s) { s = Math.max(0, Math.floor(s)); var m = Math.floor(s / 60), ss = s % 60; return (m < 10 ? '0' : '') + m + ':' + (ss < 10 ? '0' : '') + ss; }
  function esc(s) { return (s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;'); }
  function attCount() { return answers.filter(function (a) { return a !== null; }).length; }

  /* GA4 events + share (3 Dec 2026): events go through the page's existing
     gtag (dataLayer queues them until gtag.js loads). Share uses the Web
     Share API where available, with WhatsApp/Telegram fallback links. */
  var started = false, bgSent = false, dropSent = false;
  function track(name, params) {
    try {
      if (typeof window.gtag === 'function') {
        var p = { test_slug: DATA.slug, test_kind: DATA.kind || 'pyq' };
        if (params) for (var k in params) p[k] = params[k];
        window.gtag('event', name, p);
      }
    } catch (e) {}
  }
  function pageUrl() { return location.origin + '/mock-tests/' + DATA.slug + '/'; }
  function bindWebShare(btn, text) {
    if (!btn) return;
    if (navigator.share) {
      btn.hidden = false;
      btn.onclick = function () {
        track('share_click', { share_kind: 'mock', share_slug: DATA.slug,
          share_channel: 'web', transport_type: 'beacon' });
        navigator.share({ title: DATA.title, text: text, url: pageUrl() }).catch(function () {});
      };
    }
  }
  function shareRowHtml(label, text) {
    return '<div class="mt-share"><span class="mt-small"><b>' + label + '</b></span>' +
      '<button class="btn sm" id="mt-share-res" hidden>Share karo</button>' +
      '<a class="btn sm" target="_blank" rel="noopener" data-share-kind="mock" data-share-slug="' + DATA.slug + '" data-share-channel="whatsapp" href="https://wa.me/?text=' + encodeURIComponent(text + ' ' + pageUrl()) + '">WhatsApp</a>' +
      '<a class="btn sm" target="_blank" rel="noopener" data-share-kind="mock" data-share-slug="' + DATA.slug + '" data-share-channel="telegram" href="https://t.me/share/url?url=' + encodeURIComponent(pageUrl()) + '&text=' + encodeURIComponent(text) + '">Telegram</a></div>';
  }
  /* Drop-off ginati fix (21 Dec 2026): pehle visibilitychange-hidden
     (tab badla / phone lock) bhi test_drop_off bhejta tha, isliye
     drop_off (130) start-complete (85) se zyada gin raha tha.
     Ab test_drop_off sirf page band/navigation (pagehide/beforeunload)
     par, test adhoora ho tab, aur ek session me zyada se zyada ek
     baar. Tab badalna alag test_backgrounded event hai. */
  function dropOff(via) {
    if (!started || done || dropSent) return;
    dropSent = true;
    track('test_drop_off', { questions_attempted: attCount(), current_question: cur + 1,
      questions_total: QUESTIONS.length, via: via, transport_type: 'beacon' });
  }
  function backgrounded() {
    if (!started || done || bgSent) return;
    bgSent = true;
    track('test_backgrounded', { questions_attempted: attCount(), current_question: cur + 1,
      questions_total: QUESTIONS.length, transport_type: 'beacon' });
  }

  function startTest() {
    $('mt-screen-start').hidden = true;
    $('mt-screen-test').hidden = false;
    started = true;
    track('test_start', { questions_total: QUESTIONS.length });
    lastTs = Date.now();
    timerId = setInterval(tick, 1000);
    renderQ(); renderPalette();
    window.scrollTo(0, 0);
  }
  function tick() {
    left--;
    var t = $('mt-timer');
    t.textContent = fmt(left);
    if (left <= 300) t.classList.add('low');
    if (left <= 0) finish(true);
  }
  function stamp() { var now = Date.now(); qtime[cur] += (now - lastTs) / 1000; lastTs = now; }
  function go(n) {
    if (n < 0 || n >= QUESTIONS.length) return;
    stamp(); cur = n; visited[n] = true;
    renderQ(); renderPalette();
  }
  function optLabel(q, i) {
    return (q.options && q.options.every(function (o) { return (o || '').trim(); })) ? esc(q.options[i]) : 'Option ' + (i + 1);
  }
  function renderQ() {
    var q = QUESTIONS[cur];
    $('mt-att').textContent = 'Answered: ' + attCount() + ' / ' + QUESTIONS.length;
    $('mt-prog').style.width = (attCount() / QUESTIONS.length * 100) + '%';
    var h = '<div class="mt-qhead"><span class="mt-qno">Question ' + (cur + 1) + ' of ' + QUESTIONS.length + '</span>' +
      '<span class="mt-tag subj">' + esc(q.subject) + '</span><span class="mt-tag">' + esc(q.topic) + '</span>' +
      (marked[cur] ? '<span class="mt-pill mark">Marked for review</span>' : '') + '</div>';
    if (q.img) h += '<img class="mt-qimg" src="/assets/mock/' + q.img + '" alt="Question ' + (cur + 1) + ' — original paper print">';
    else h += '<div class="mt-qtext">' + esc(q.q) + '</div>';
    if (q.img) h += '<p class="mt-small" style="margin-bottom:6px">Upar original paper ka print hai — options wahi se padh kar neeche number chunein.</p>';
    for (var i = 0; i < 4; i++)
      h += '<div class="mt-opt' + (answers[cur] === i + 1 ? ' sel' : '') + '" data-i="' + i + '"><span class="mt-bub">' + (i + 1) + '</span><span>' + optLabel(q, i) + '</span></div>';
    h += '<div class="mt-btnrow">' +
      '<button class="btn" id="mt-prev"' + (cur === 0 ? ' disabled' : '') + '>&larr; Previous</button>' +
      '<button class="btn" id="mt-clear">Clear</button>' +
      '<button class="btn" id="mt-mark">' + (marked[cur] ? 'Unmark' : 'Mark for Review') + '</button>' +
      '<button class="btn primary" id="mt-next">' + (cur === QUESTIONS.length - 1 ? 'Save' : 'Save &amp; Next &rarr;') + '</button></div>';
    $('mt-qcard').innerHTML = h;
    var opts = $('mt-qcard').querySelectorAll('.mt-opt');
    for (var k = 0; k < opts.length; k++) opts[k].onclick = function () { answers[cur] = +this.getAttribute('data-i') + 1; renderQ(); renderPalette(); };
    $('mt-prev').onclick = function () { go(cur - 1); };
    $('mt-next').onclick = function () { if (cur < QUESTIONS.length - 1) go(cur + 1); else { stamp(); renderQ(); renderPalette(); } };
    $('mt-clear').onclick = function () { answers[cur] = null; renderQ(); renderPalette(); };
    $('mt-mark').onclick = function () { if (marked[cur]) delete marked[cur]; else marked[cur] = true; renderQ(); renderPalette(); };
  }
  function renderPalette() {
    var h = '';
    for (var i = 0; i < QUESTIONS.length; i++) {
      var cls = 'mt-pal';
      if (answers[i] !== null && marked[i]) cls += ' ansmarked';
      else if (answers[i] !== null) cls += ' answered';
      else if (marked[i]) cls += ' marked';
      else if (visited[i]) cls += ' seen';
      if (i === cur) cls += ' cur';
      h += '<button class="' + cls + '" data-i="' + i + '">' + (i + 1) + '</button>';
    }
    $('mt-palette').innerHTML = h;
    var pals = $('mt-palette').querySelectorAll('.mt-pal');
    for (var k = 0; k < pals.length; k++) pals[k].onclick = function () { go(+this.getAttribute('data-i')); };
  }
  function askSubmit() {
    $('mt-modal-text').innerHTML = 'Aapne <b>' + attCount() + ' / ' + QUESTIONS.length + '</b> questions attempt kiye hain.<br>Submit karne ke baad jawab badle nahi ja sakenge.';
    $('mt-modal').classList.add('open');
  }
  function finish(auto) {
    if (done) return; done = true;
    stamp(); clearInterval(timerId);
    $('mt-modal').classList.remove('open');
    $('mt-screen-test').hidden = true;
    showResult(auto);
    window.scrollTo(0, 0);
  }
  function statsFor(list) {
    var att = 0, cor = 0, time = 0;
    list.forEach(function (i) { time += qtime[i]; if (answers[i] !== null) { att++; if (answers[i] === QUESTIONS[i].correct) cor++; } });
    return { n: list.length, att: att, cor: cor, wrong: att - cor, skip: list.length - att,
             score: cor - (att - cor) * NEG, acc: att ? Math.round(cor / att * 100) : 0,
             avg: att ? Math.round(time / att) : 0 };
  }
  function stat(v, l) { return '<div class="mt-stat"><b>' + v + '</b><span>' + l + '</span></div>'; }
  function verdict(S) {
    var p = S.score / QUESTIONS.length * 100;
    if (p >= 65) return 'Bahut strong performance! Is level par consistency banaye rakho — roz ek PYQ test aur galtiyon ki review hi aage ka kaam hai.';
    if (p >= 40) return 'Taiyaari sahi raaste par hai. Neeche diye topic-wise sudhaar par kaam karne se score tezi se badhega.';
    if (p >= 20) return 'Base ban raha hai, par abhi kai topics me pakad kamzor hai. Neeche wali feedback ko ek-ek karke follow karo.';
    return 'Abhi shuruaat ki stage hai — pehle topic-wise basics mazboot karo, phir full tests ki speed badhao. Neeche ka plan madad karega.';
  }
  function feedback(S, bySubj, topics) {
    var F = [];
    var subjStats = Object.keys(bySubj).map(function (s) { return { s: s, st: statsFor(bySubj[s]) }; });
    var attempted = subjStats.filter(function (x) { return x.st.att >= 4; });
    if (attempted.length) {
      var weak = attempted.slice().sort(function (a, b) { return a.st.acc - b.st.acc; })[0];
      var strong = attempted.slice().sort(function (a, b) { return b.st.acc - a.st.acc; })[0];
      if (weak.st.acc < 55) F.push('<b>' + weak.s + '</b> sabse kamzor section raha — accuracy sirf ' + weak.st.acc + '%. Is section ke neeche diye kamzor topics pehle revise karo, phir unhi ke topic-wise questions lagao.');
      if (strong.st.acc >= 70 && strong.s !== weak.s) F.push('<b>' + strong.s + '</b> aapki taqat hai (' + strong.st.acc + '% accuracy) — ise banaye rakhne ke liye roz thodi practice kaafi hai.');
    }
    topics.filter(function (x) { return x.st.att >= 2 && x.st.acc < 50; }).slice(0, 3).forEach(function (x) {
      F.push('<b>' + x.t + '</b> (' + x.s + ') me ' + x.st.att + ' me se ' + (x.st.att - x.st.cor) + ' galat. Is topic ke basic concepts dobara padho, phir kam se kam 20 practice questions lagao — seedha full test mat do.');
    });
    if (S.wrong >= 5) F.push('Galat jawabon se kul <b>&minus;' + (Math.round(S.wrong * NEG * 100) / 100) + ' marks</b> kate. Jin sawalon me do options ke beech confuse ho, wahi attempt karo; bilkul andaza-nahi wale sawal chhodna is paper me faydemand hai' + (Math.abs(NEG - 1 / 3) < 0.001 ? ' — har 3 galat, 1 sahi ka number kha jate hain.' : '.') );
    subjStats.forEach(function (x) {
      if (x.st.att >= 5 && x.st.avg >= 80 && x.st.acc < 65) F.push('<b>' + x.s + '</b> me per question avg ' + x.st.avg + ' sec laga — time zyada, accuracy kam. Pehle bina timer ke accuracy lao, phir dheere-dheere speed badhao; lambey sawalo ko pehle mark karke chhodo, aakhir me laut kar karo.');
      if (x.st.skip >= 6) {
        var sk = bySubj[x.s].filter(function (i) { return answers[i] === null; }).map(function (i) { return QUESTIONS[i].topic; });
        var uniq = []; sk.forEach(function (t) { if (uniq.indexOf(t) === -1) uniq.push(t); });
        F.push('<b>' + x.s + '</b> me ' + x.st.skip + ' sawal chhode gaye — khaaskar: ' + uniq.slice(0, 3).join(', ') + '. Ye topics alag se padhne ki list me daal lo.');
      }
    });
    var fastWrong = 0;
    QUESTIONS.forEach(function (q, i) { if (answers[i] !== null && answers[i] !== q.correct && qtime[i] < 8) fastWrong++; });
    if (fastWrong >= 4) F.push(fastWrong + ' sawal 8 second se kam me galat hue — ye jaldbazi/andaze ke jawab lagte hain. Sawal poora padhne ki aadat dalo; pehli nazar wala option aksar trap hota hai.');
    if (!F.length) F.push('Koi badi kamzori nahi dikhi — aise hi roz ek test aur galat sawalo ki review chalate raho.');
    F.push('Agla kadam: upar ke sabse kamzor 2 topics pehle theek karo, phir yehi paper 3-4 din baad dobara do aur score compare karo.');
    return F;
  }
  function optText(q, n) { return (q.options && q.options.every(function (o) { return (o || '').trim(); })) ? q.options[n - 1] : ''; }
  function showResult(auto) {
    var all = QUESTIONS.map(function (_, i) { return i; });
    var S = statsFor(all);
    var used = TOTAL_TIME - left;
    var bySubj = {}, byTopic = {};
    QUESTIONS.forEach(function (q, i) {
      (bySubj[q.subject] = bySubj[q.subject] || []).push(i);
      var k = q.subject + '||' + q.topic;
      (byTopic[k] = byTopic[k] || []).push(i);
    });
    var h = '<div class="mt-card"><h2 class="mt-h">Test Result ' + (auto ? '<span class="mt-pill bad">Samay khatm — auto-submitted</span>' : '') + '</h2>' +
      '<div class="mt-scorewrap"><div><div class="mt-score">' + (Math.round(S.score * 100) / 100) + '</div><div class="mt-small">Score / ' + QUESTIONS.length + ' marks</div></div>' +
      '<p class="mt-small" style="max-width:430px">' + verdict(S) + '</p></div>' +
      '<div class="mt-stats">' +
      stat(S.cor, 'Sahi jawab') + stat(S.wrong, 'Galat jawab') + stat(S.skip, 'Chhode gaye') +
      stat(S.acc + '%', 'Accuracy') + stat(fmt(used), 'Time laga') +
      stat(Math.round(used / Math.max(S.att, 1)) + 's', 'Avg / question') +
      stat('&minus;' + (Math.round(S.wrong * NEG * 100) / 100), 'Negative se kata') + '</div>';
    h += '<h3 class="mt-h3">Section-wise performance</h3><div class="mt-tablewrap"><table class="mt-table"><tr><th>Section</th><th>Attempt</th><th>Sahi</th><th>Accuracy</th><th></th><th>Score</th><th>Avg time</th></tr>';
    Object.keys(bySubj).forEach(function (s) {
      var st = statsFor(bySubj[s]);
      h += '<tr><td><b>' + esc(s) + '</b></td><td>' + st.att + '/' + st.n + '</td><td>' + st.cor + '</td><td>' + st.acc + '%</td>' +
        '<td><div class="mt-bar"><i style="width:' + st.acc + '%"></i></div></td><td>' + (Math.round(st.score * 100) / 100) + '</td><td>' + st.avg + 's/q</td></tr>';
    });
    h += '</table></div>';
    var topics = Object.keys(byTopic).map(function (k) { var p = k.split('||'); return { s: p[0], t: p[1], st: statsFor(byTopic[k]) }; })
      .filter(function (x) { return x.st.att > 0; })
      .sort(function (a, b) { return a.st.acc - b.st.acc || b.st.n - a.st.n; });
    h += '<h3 class="mt-h3">Topic-wise performance <span class="mt-small">(sabse kamzor pehle)</span></h3><div class="mt-tablewrap"><table class="mt-table"><tr><th>Topic</th><th>Section</th><th>Attempt</th><th>Sahi</th><th>Accuracy</th><th></th></tr>';
    topics.forEach(function (x) {
      var col = x.st.acc < 40 ? 'var(--err)' : x.st.acc < 70 ? '#D98F1F' : 'var(--ok)';
      h += '<tr><td>' + esc(x.t) + '</td><td>' + esc(x.s) + '</td><td>' + x.st.att + '/' + x.st.n + '</td><td>' + x.st.cor + '</td><td>' + x.st.acc + '%</td>' +
        '<td><div class="mt-bar"><i style="width:' + x.st.acc + '%;background:' + col + '"></i></div></td></tr>';
    });
    h += '</table></div>';
    h += '<h3 class="mt-h3">Aapki Feedback — kahan sudhaar chahiye</h3><div class="mt-feedback"><ul>' +
      feedback(S, bySubj, topics).map(function (f) { return '<li>' + f + '</li>'; }).join('') + '</ul></div>';
    track('test_complete', { score: Math.round(S.score * 100) / 100, questions_total: QUESTIONS.length,
      attempted: S.att, correct: S.cor, accuracy: S.acc, auto_submit: auto ? 1 : 0 });
    track('result_view', { score: Math.round(S.score * 100) / 100 });
    h += shareRowHtml('Apna result share karo:',
      'Maine ' + DATA.title + ' me ' + (Math.round(S.score * 100) / 100) + '/' + QUESTIONS.length + ' score kiya! Tum kitne laoge? Wahi free mock test do aur apna score batao:');
    h += '<div class="mt-btnrow"><button class="btn primary" onclick="location.reload()">Dobara Test Do</button>' +
      '<a class="btn" href="/mock-tests/">Saare Mock Tests</a></div></div>';
    // Tool strip (Master Fix Plan, 6 Dec 2026): result screen only —
    // this exam's form help + the admit-card merge tool.
    h += '<div class="mt-card"><h3 class="mt-h3" style="margin-top:0">Form ki taiyaari — kaam ke tools</h3><div class="mt-btnrow" style="margin-top:0">' +
      '<a class="btn primary" href="' + (DATA.exam ? '/exam-forms/' + DATA.exam + '/' : '/exam-forms/') + '">Applying for this exam? Resize Photo/Sign to Exact KB</a>' +
      '<a class="btn" href="/merge-pdf/">Merge Admit Card + ID Proof into 1 PDF</a></div></div>';
    if (DATA.more && DATA.more.length) {
      h += '<div class="mt-card"><h3 class="mt-h3" style="margin-top:0">Aur tests do — taiyaari jaari rakho</h3><div class="mt-more">';
      DATA.more.forEach(function (t) {
        h += '<a class="mt-morecard" href="/mock-tests/' + t.slug + '/">' +
          '<span class="mt-tag">' + (t.kind === 'model' ? 'Sample Paper' : 'PYQ Paper') + (DATA.sibling === t.slug ? ' · Isi exam ka dusra test' : '') + '</span>' +
          '<b>' + esc(t.title) + '</b>' +
          '<span class="mt-small">' + t.nq + ' questions · ' + t.minutes + ' min · Free</span>' +
          '<span class="btn primary sm">Start Test</span></a>';
      });
      h += '</div></div>';
    }
    h += '<div class="mt-card"><h3 class="mt-h3" style="margin-top:0">Answers Review</h3><div class="mt-filters">' +
      '<button class="btn primary" data-f="all">Saare (' + QUESTIONS.length + ')</button>' +
      '<button class="btn" data-f="bad">Galat (' + S.wrong + ')</button>' +
      '<button class="btn" data-f="skip">Chhode (' + S.skip + ')</button>' +
      '<button class="btn" data-f="ok">Sahi (' + S.cor + ')</button></div><div id="mt-revlist"></div></div>';
    var res = $('mt-result');
    res.innerHTML = h;
    res.hidden = false;
    bindWebShare($('mt-share-res'),
      'Maine ' + DATA.title + ' me ' + (Math.round(S.score * 100) / 100) + '/' + QUESTIONS.length + ' score kiya! Tum kitne laoge? Wahi free mock test do aur apna score batao:');
    function draw(f) {
      var r = '';
      QUESTIONS.forEach(function (q, i) {
        var a = answers[i], ok = a !== null && a === q.correct, bad = a !== null && !ok, sk = a === null;
        if (f === 'bad' && !bad) return; if (f === 'skip' && !sk) return; if (f === 'ok' && !ok) return;
        r += '<div class="mt-rev ' + (ok ? 'ok' : bad ? 'bad' : 'skip') + '"><div class="mt-qhead"><b>Q.' + (i + 1) + '</b>' +
          '<span class="mt-tag subj">' + esc(q.subject) + '</span><span class="mt-tag">' + esc(q.topic) + '</span>' +
          (ok ? '<span class="mt-pill ok">Sahi +1</span>' : bad ? '<span class="mt-pill bad">Galat &minus;1/3</span>' : '<span class="mt-pill skip">Chhoda</span>') +
          '<span class="mt-small">Time: ' + Math.round(qtime[i]) + 's</span></div>';
        if (q.img) r += '<img class="mt-qimg" src="/assets/mock/' + q.img + '" alt="">';
        else r += '<div class="mt-rq">' + esc(q.q) + '</div>';
        r += '<div class="mt-ans">Aapka jawab: <b>' + (sk ? '—' : 'Option ' + a + (optText(q, a) ? ' · ' + esc(optText(q, a)) : '')) + '</b></div>' +
          '<div class="mt-ans">Sahi jawab: <b style="color:var(--ok)">Option ' + q.correct + (optText(q, q.correct) ? ' · ' + esc(optText(q, q.correct)) : '') + '</b></div></div>';
      });
      $('mt-revlist').innerHTML = r || '<p class="mt-small">Is filter me koi question nahi.</p>';
    }
    draw('all');
    var fbtns = res.querySelectorAll('.mt-filters .btn');
    for (var k = 0; k < fbtns.length; k++) fbtns[k].onclick = function () {
      for (var j = 0; j < fbtns.length; j++) fbtns[j].classList.remove('primary');
      this.classList.add('primary'); draw(this.getAttribute('data-f'));
    };
  }
  $('mt-start').onclick = startTest;
  bindWebShare($('mt-share-web'),
    'Main ye free mock test de raha hoon — ' + DATA.title + '. Tum kitne score laoge? Challenge accept karo!');
  window.addEventListener('beforeunload', function () { dropOff('unload'); });
  window.addEventListener('pagehide', function (e) {
    /* persisted = page bfcache me gaya, user back aakar test poora kar
       sakta hai — use drop-off mat gino. */
    if (!e.persisted) dropOff('pagehide');
  });
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') backgrounded();
  });
  $('mt-submit-top').onclick = askSubmit;
  $('mt-submit2').onclick = askSubmit;
  $('mt-modal-no').onclick = function () { $('mt-modal').classList.remove('open'); };
  $('mt-modal-yes').onclick = function () { finish(false); };
  document.addEventListener('contextmenu', function (e) { if (!$('mt-screen-test').hidden) e.preventDefault(); });
})();

/* Result-PDF search (4 Dec 2026): only exam pages carrying #rpdf run
   this; it no-ops everywhere else. pdf.js is lazy-loaded from cdnjs on
   the first search. The PDF comes from the box's data-pdf URL (an
   official PDF or a site-hosted copy); a cross-origin failure falls
   back to telling the user to open the PDF directly. */
(function () {
  var box = document.getElementById('rpdf');
  if (!box) return;
  var btn = document.getElementById('rpdf-go');
  if (!btn) return; /* standby box — no PDF yet */
  var input = document.getElementById('rpdf-q');
  var out = document.getElementById('rpdf-out');
  var HI = box.getAttribute('data-hi') === '1';
  var url = box.getAttribute('data-pdf');
  var T = HI ? {
    empty: 'Pehle apna naam, roll number ya application number likho।',
    loading: 'PDF load ho raha hai…',
    searching: 'Dhoondh raha hoon… page %P% / %N%',
    found: '%C% jagah mila:',
    page: 'Page',
    miss: '<b>Nahi mila।</b> Spelling aur number dobara check karke phir try karo — naam waisa hi likho jaisa form me bhara tha, ya sirf roll number se khojo।',
    fail: 'PDF is page ke andar load nahi ho paya (board ki site ne rok diya hoga)। Neeche wale link se PDF seedha kholkar Ctrl+F se khoj lo।',
    searchingBtn: 'Dhoondh raha hoon…', searchBtn: 'खोजो'
  } : {
    empty: 'Type your name, roll number or application number first.',
    loading: 'Loading the PDF…',
    searching: 'Searching… page %P% of %N%',
    found: 'Found in %C% place(s):',
    page: 'Page',
    miss: '<b>Not found.</b> Check the spelling and number and try again — type the name exactly as on your form, or search by roll number alone.',
    fail: 'The PDF could not be loaded inside this page (the board\u2019s site may have blocked it). Open the PDF from the link below and search with Ctrl+F instead.',
    searchingBtn: 'Searching…', searchBtn: 'Search'
  };
  function norm(s) { return (s || '').toUpperCase().replace(/[^A-Z0-9]+/g, ' ').replace(/\s+/g, ' ').trim(); }
  function loadLib(cb) {
    if (window.pdfjsLib) return cb();
    var s = document.createElement('script');
    s.src = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';
    s.onload = function () {
      window.pdfjsLib.GlobalWorkerOptions.workerSrc =
        'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
      cb();
    };
    s.onerror = function () { out.innerHTML = '<div class="rpdf-miss">' + T.fail + '</div>'; done(); };
    document.head.appendChild(s);
  }
  function done() { btn.disabled = false; btn.textContent = T.searchBtn; }
  btn.addEventListener('click', function () {
    var q = norm(input.value);
    if (!q) { out.innerHTML = '<div class="rpdf-miss">' + T.empty + '</div>'; return; }
    var tokens = q.split(' ').filter(Boolean);
    btn.disabled = true; btn.textContent = T.searchingBtn;
    out.innerHTML = '<p>' + T.loading + '</p>';
    loadLib(function () {
      window.pdfjsLib.getDocument(url).promise.then(function (pdf) {
        var hits = [], pageNo = 0;
        function next() {
          pageNo++;
          if (pageNo > pdf.numPages) {
            if (hits.length) {
              out.innerHTML = '<p><b>' + T.found.replace('%C%', hits.length) + '</b></p>' +
                hits.slice(0, 50).map(function (h) {
                  return '<div class="rpdf-hit"><b>' + T.page + ' ' + h.p + '</b> — ' +
                    h.t.replace(/</g, '&lt;') + '</div>';
                }).join('');
            } else {
              out.innerHTML = '<div class="rpdf-miss">' + T.miss + '</div>';
            }
            return done();
          }
          if (pageNo % 25 === 1) {
            out.innerHTML = '<p>' + T.searching.replace('%P%', pageNo).replace('%N%', pdf.numPages) + '</p>';
          }
          pdf.getPage(pageNo).then(function (page) {
            return page.getTextContent();
          }).then(function (tc) {
            var raw = tc.items.map(function (i) { return i.str; }).join(' ');
            var n = ' ' + norm(raw) + ' ';
            var ok = tokens.every(function (t) {
              /* numbers (roll / application no.) match as substrings;
                 name words must match as whole words */
              return /\d/.test(t) ? n.indexOf(t) >= 0 : n.indexOf(' ' + t + ' ') >= 0;
            });
            if (ok) {
              var idx = raw.toUpperCase().indexOf(tokens[0]);
              var snip = idx >= 0 ? raw.slice(Math.max(0, idx - 50), idx + 90) : raw.slice(0, 140);
              hits.push({ p: pageNo, t: snip });
            }
            next();
          }).catch(function () { next(); });
        }
        next();
      }).catch(function () {
        out.innerHTML = '<div class="rpdf-miss">' + T.fail + '</div>'; done();
      });
    });
  });
  input.addEventListener('keydown', function (e) { if (e.key === 'Enter') btn.click(); });
})();
