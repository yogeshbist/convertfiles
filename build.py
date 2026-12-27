#!/usr/bin/env python3
"""Build the production site in place.

    python3 build.py

Reads site.json and:
  - generates js/content.js from content/*.json
  - stamps the AdSense / analytics tags and window.SITE into index.html and admin/ (site:head block)
  - versions the CSS/JS URLs with a content hash
  - writes privacy.html, terms.html, contact.html, 404.html from pages/
  - writes one static page per popular conversion (/heic-to-jpg/) and per blog article (/blog/<slug>/)
  - writes sitemap.xml, robots.txt, ads.txt and CNAME
Everything is idempotent: run it again after any edit, then commit.

    python3 build.py --minify <dir>

Minifies the JS/CSS of an assembled site copy (the deploy pipeline's _site
folder) with esbuild and exits — the readable sources in js/ and css/ are
never minified in place.
"""
import datetime, hashlib, json, os, re, sys, html
from urllib.parse import quote as _urlquote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seo'))
import formats as SEO          # noqa: E402
import pages as PAGES          # noqa: E402
import keywords as KW          # noqa: E402
import toolpages as TOOLPAGES  # noqa: E402
import lastmod as LASTMOD        # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)


# --------------------------------------------------------------- minify
# `python3 build.py --minify <dir>` minifies the JS/CSS of an ASSEMBLED site
# copy (the GitHub Actions _site folder) with esbuild, then exits. The
# readable sources in js/ and css/ are never touched — only the shipped
# copies are. JS gets whitespace+syntax minification only, never identifier
# renaming: the app files are classic scripts that share globals across
# files, so renaming would break cross-file references. --charset=utf8
# keeps the Hindi text as UTF-8 instead of \uXXXX escapes, which would
# inflate the files. Set CF_ESBUILD to the esbuild binary path if it is
# not on PATH.
def minify_site(site_dir):
    import subprocess
    esbuild = os.environ.get('CF_ESBUILD', 'esbuild')
    targets = []
    for sub, ext, flags in (('js', '.js', ['--minify-whitespace', '--minify-syntax']),
                            ('css', '.css', ['--minify']),
                            ('admin', '.css', ['--minify'])):
        d = os.path.join(site_dir, sub)
        if os.path.isdir(d):
            targets += [(os.path.join(d, f), flags) for f in sorted(os.listdir(d)) if f.endswith(ext)]
    for path, flags in targets:
        tmp = path + '.min.tmp'
        subprocess.run([esbuild, path, '--charset=utf8', '--outfile=' + tmp] + flags, check=True)
        os.replace(tmp, path)
    print('minified %d files in %s' % (len(targets), site_dir))


if '--minify' in sys.argv:
    _i = sys.argv.index('--minify')
    if _i + 1 >= len(sys.argv):
        sys.exit('usage: python3 build.py --minify <assembled-site-dir>')
    minify_site(sys.argv[_i + 1])
    sys.exit(0)

SITE = json.load(open('site.json'))
DOMAIN = SITE['domain'].rstrip('/')
HOST = re.sub(r'^https?://', '', DOMAIN)
def _ist_today():
    # Build runners are UTC; exam dates are IST. Between 00:00-05:30 IST a
    # UTC date is still 'yesterday', which froze countdowns a day behind.
    return (datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=5, minutes=30)).date()


TODAY = _ist_today().strftime('%d %B %Y')
GENERATED = []                                           # (path, lastmod) for the sitemap


def esc(s):
    return html.escape(str(s), quote=True)


def _clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[:n - 1].rsplit(' ', 1)[0] + '\u2026'


# --------------------------------------------------------------- content
# Editorial content lives in content/*.json (what the admin panel edits).
# build.py turns it into js/content.js for the app and uses it for the pages.
def load_json(name):
    return json.load(open(os.path.join('content', name + '.json')))


CONTENT = {
    'POPULAR': [[p['from'], p['to'], p['label']] for p in load_json('popular')],
    'STEPS': [[s['title'], s['text']] for s in load_json('steps')],
    'FAQ': [[f['q'], f['a']] for f in load_json('faq')],
    'ABOUT': load_json('about'),
    'GUIDES': load_json('guides'),
    'SUPPORT': load_json('support'),
    'SPONSOR': load_json('sponsor'),
}
# Seasonal exam guides (hot) always list first — on the homepage rail, the
# guides indexes (EN + HI) and in the app — because they expire with their
# exam's correction window. A guide with "pin": true in guides.json jumps
# ahead of even the hot ones (temporary editorial pin — remove the field to
# unpin). Stable sort: everything else keeps its order.
CONTENT['GUIDES'].sort(key=lambda g: 0 if g.get('pin') else (1 if g.get('hot') else 2))
# Mock Tests (online timed PYQ tests): metadata in content/mocktests.json,
# questions per test in content/mock/*.json. Loaded here because both the
# exam detail pages (a "take this paper as a mock test" card) and the
# /mock-tests/ section builder further down read it.
MOCKTESTS = load_json('mocktests')
MOCK_BY_SLUG = {m['slug']: m for m in MOCKTESTS}
open('js/content.js', 'w').write(
    '/* content.js — GENERATED by build.py from content/*.json. Edit the JSON (or use /admin), not this file. */\n'
    '(function (root) { root.Content = ' + json.dumps(CONTENT, ensure_ascii=False, indent=1) + '; })(window);\n')


def parse_ext_table():
    """Format metadata from js/formats.js (the app's single source of truth)."""
    src = open('js/formats.js').read()
    body = src[src.index('var EXT = {'):src.index('};', src.index('var EXT = {'))]
    out = {}
    for m in re.finditer(r"(\w+):\['(\w+)','((?:[^'\\]|\\.)*)','([^']*)'\]", body):
        out[m.group(1)] = [m.group(2), m.group(3).replace("\\'", "'"), m.group(4)]
    if len(out) < 60:
        sys.exit('could not parse the EXT table in js/formats.js')
    return out


EXT = parse_ext_table()


def fmt_name(ext):
    return EXT.get(ext, [None, ext.upper()])[1]


def family(ext):
    return EXT.get(ext, ['any'])[0]


# ------------------------------------------------------------- asset version
def asset_version():
    h = hashlib.sha1()
    for f in sorted(os.listdir('js')) + ['app.css', 'tools.css']:
        p = os.path.join('js', f) if f.endswith('.js') else os.path.join('css', f)
        h.update(open(p, 'rb').read())
    return h.hexdigest()[:8]


VER = asset_version()


# ------------------------------------------------------------------ site head
def site_head():
    ads = SITE.get('adsense_client', '').strip()
    ga = SITE.get('ga4_measurement_id', '').strip()
    cfg = {'domain': DOMAIN, 'contact': SITE.get('contact_email', ''), 'api': SITE.get('api_base', '').rstrip('/'),
           'ads': {'client': ads, 'slots': SITE.get('adsense_slots', {})} if ads else None}
    lines = ['<script>window.SITE = ' + json.dumps(cfg) + ';</script>']
    # Theme: set <html data-theme> from localStorage before first paint
    # (default 'liquid' — Liquid Glass, the light theme, per Yogesh 14 Nov).
    # js/theme.js owns the picker; css/app.css the looks.
    lines.insert(0, '<script>try{var _t=localStorage.getItem("cf-theme");'
                    'if(["aurora","neon","liquid","ocean","candy","mono","sunset","forest","cyber","starfield"].indexOf(_t)<0)_t="liquid";'
                    'document.documentElement.setAttribute("data-theme",_t)}catch(e){document.documentElement.setAttribute("data-theme","liquid")}</script>')
    # Search Console / Bing Webmaster verification. Paste the content value of
    # the <meta> tag they give you into site.json and rebuild.
    gsv = SITE.get('google_site_verification', '').strip()
    if gsv:
        lines.insert(0, '<meta name="google-site-verification" content="%s">' % esc(gsv))
    bsv = SITE.get('bing_site_verification', '').strip()
    if bsv:
        lines.insert(0, '<meta name="msvalidate.01" content="%s">' % esc(bsv))
    psv = SITE.get('pinterest_site_verification', '').strip()
    if psv:
        lines.insert(0, '<meta name="p:domain_verify" content="%s">' % esc(psv))
    # Third-party scripts (AdSense + GA4) load LATE — on the first user
    # interaction, or 3s after window load, or an 8s fallback, whichever
    # comes first (PageSpeed fix, Yogesh 25 Nov 2026: Google's own scripts
    # were swinging the mobile lab score 68-100 run to run while the page
    # itself is light; field/CrUX data already passes). The gtag stub stays
    # inline so the config call queues and fires the moment gtag.js arrives;
    # ad slots queue on window.adsbygoogle the same way (js/app.js pushes
    # into the array) and fill when the library lands.
    if ga:
        # GA4 standard async (23 Dec 2026): short mobile visits were going
        # untracked while gtag.js waited for interaction/3-8s. AdSense stays
        # lazy below for CWV.
        lines.append('<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>' % ga)
        lines.append("<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}gtag('js',new Date());gtag('config','%s',{anonymize_ip:true});</script>" % ga)
    if ads:
        inject = []
        inject.append("s('https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=%s',1);" % ads)
        lines.append('<script>(function(){var d=false;'
                     'function s(u,x){var e=document.createElement("script");e.async=true;e.src=u;if(x)e.crossOrigin="anonymous";document.head.appendChild(e)}'
                     'function go(){if(d)return;d=true;' + ''.join(inject) + '}'
                     '["scroll","click","keydown","touchstart","pointerdown","mousemove"].forEach(function(v){window.addEventListener(v,go,{once:true,passive:true})});'
                     'window.addEventListener("load",function(){setTimeout(go,3000)});setTimeout(go,8000);})();</script>')
    return '\n'.join(lines)


def replace_block(text, name, inner):
    start, end = '<!-- %s -->' % name, '<!-- /%s -->' % name
    a, b = text.index(start), text.index(end)
    return text[:a + len(start)] + '\n' + inner + '\n' + text[b:]


def page_meta(title, description, path, kind='website', extra_meta='', jsonld=None):
    url = DOMAIN + '/' + path
    m = ['<title>%s</title>' % esc(title),
         '<meta name="description" content="%s">' % esc(description),
         '<link rel="canonical" href="%s">' % esc(url),
         '<meta property="og:title" content="%s">' % esc(title),
         '<meta property="og:description" content="%s">' % esc(description),
         '<meta property="og:url" content="%s">' % esc(url),
         '<meta property="og:image" content="%s/assets/og.png">' % DOMAIN,
         '<meta property="og:type" content="%s">' % kind,
         '<meta property="og:site_name" content="Convert Files">',
         '<meta name="twitter:card" content="summary_large_image">',
         '<meta name="twitter:title" content="%s">' % esc(title),
         '<meta name="twitter:description" content="%s">' % esc(description),
         '<meta name="twitter:image" content="%s/assets/og.png">' % DOMAIN,
         '<meta name="twitter:image:alt" content="Convert Files — free file converter that runs in your browser">']
    if extra_meta:
        m.append(extra_meta)
    for block in (jsonld if isinstance(jsonld, list) else [jsonld] if jsonld else []):
        m.append('<script type="application/ld+json">' + json.dumps(block, ensure_ascii=False) + '</script>')
    return '\n'.join(m)


def clip(text, budget):
    """Trim to `budget` characters on a word boundary — never mid-word."""
    text = ' '.join(text.split())
    if len(text) <= budget:
        return text
    cut = text[:budget + 1]
    sp = cut.rfind(' ')
    return cut[:sp].rstrip(' ,;:-\u2014') if sp > 0 else ''


def meta_desc(F, T, why, what):
    """A unique <=158-char description per pair: fixed promise + a whole
    sentence of pair-specific copy that fits, rather than a truncated one."""
    head = 'Convert %s to %s free in your browser. Nothing is uploaded. ' % (F, T)
    budget = 157 - len(head)
    cands = []
    for sentence in re.split(r'(?<=[.!?])\s+', why):
        sentence = sentence.strip()
        if not sentence:
            continue
        cands.append(sentence)
        # ...and the halves of a two-clause "because A, while B." sentence,
        # either of which stands on its own in a search snippet.
        for part in re.split(r',\s+while\s+', sentence):
            part = part.strip().rstrip('.')
            part = re.sub(r'^People convert \S+ to \S+ because ', '', part)
            if part:
                cands.append(part[0].upper() + part[1:] + '.')
    cands.sort(key=lambda c: -len(c))
    # `what` is shared by every pair in the family, so it is only a last resort
    cands += sorted((x.strip() for x in re.split(r'(?<=[.!?])\s+', what) if x.strip()), key=lambda c: -len(c))
    tail = next((c for c in cands if len(c) <= budget), '')
    if not tail and cands:
        tail = (clip(cands[0].split(',')[0], budget - 1) + '.').strip()
    return (head + tail).strip()


def hide_converter(page):
    """A hub page lists what you can convert; it is not itself a converter.
    The markup stays (app.js expects every one of these elements to exist) but
    the file picker and the format chooser are not shown."""
    out = page.replace('<div class="drop" id="drop"', '<div class="drop" id="drop" hidden')
    out = out.replace('<div class="section">', '<div class="section" hidden>', 1)
    assert out != page, 'converter markup not found'
    return out


def strip_home(page):
    """Generated pages keep the converter and their own content, not the home
    page's editorial blocks — 400 copies of the same FAQ helps nobody. The
    tools rail beside the converter is the home page's too."""
    for start, end in (('<!-- home:only -->', '<!-- /home:only -->'), ('<!-- rail:only -->', '<!-- /rail:only -->'), ('<!-- promo:only -->', '<!-- /promo:only -->'), ('<!-- fb:only -->', '<!-- /fb:only -->')):
        a, b = page.find(start), page.find(end)
        if a >= 0 and b >= 0:
            page = page[:a] + page[b + len(end):]
    return page.replace('<div class="convert-grid two">', '<div class="convert-grid">', 1)


def lazy_content(page):
    """Skip js/content.js (~310 KB of editorial data, mostly guide bodies) on
    pages that never read it at load. app.js touches Content in exactly two
    places: renderHome (which returns at once when #kpis is absent — only
    the home page carries it) and openGuide, reachable solely through a
    #guide:<slug> URL hash (route()). So on exam pages, the hubs, mock
    tests and the stories index the deferred tag is swapped for a guard
    that pulls content.js in synchronously — before the deferred app.js
    executes — only when such a hash is present; every other visit skips
    the download and the parse entirely. Guide detail pages keep the plain
    tag: pagePreset() opens their guide from Content on every load (the
    cf-guide meta). The home page keeps it too (renderHome paints the
    editorial sections from Content). Converter pair pages, tool pages and
    the tools/formats hubs joined the lazy set on 21 Dec 2026 (speed
    audit: 356 KB parsed on ~600 pages that never read it — renderHome
    returns at once without #kpis, which only the home page carries, the
    nav tabs are real links to /guides/ etc., and goSupport() redirects
    home when #support is absent; the #guide: hash is the only Content
    route left and the guard below covers it)."""
    tag = '<script defer src="/js/content.js?v=%s"></script>' % VER
    stub = ('<script>if(/^#guide:/.test(location.hash))document.write('
            "'<script src=\"/js/content.js?v=%s\"><\\/script>')</script>") % VER
    assert tag in page, 'content.js script tag not found'
    return page.replace(tag, stub, 1)


# ------------------------------------------------------- active nav tab
# The shared header is stamped from the home page, where Convert carries
# aria-current="page". Without this, EVERY page would show Convert as the
# current tab (Yogesh's bug report, 14 Nov 2026). write() re-marks the tab
# for the section the page actually belongs to; the home page itself never
# passes through write() and keeps its JS-driven marking exactly as-is.
NAV_SECTIONS = (('exam-forms/', 'exams'), ('exam-results/', 'exams'), ('admit-cards/', 'exams'),
                ('mock-tests/', 'mock'),
                ('blog/', 'guides'), ('guides/', 'guides'), ('formats/', 'formats'), ('tools/', 'tools'))

def nav_section(path):
    if path == 'index.html':
        return 'convert'
    for pre, sec in NAV_SECTIONS:
        if path.startswith(pre) or path.startswith('hi/' + pre):
            return sec
    # Converter and preset pages live at the root (/jpg-to-pdf/,
    # /compress-pdf-to-300kb/, ...): a single-segment directory is a tool.
    if path.count('/') == 1 and path.endswith('/index.html') and path != 'widget/index.html':
        return 'tools'
    return None

def mark_nav(path, text):
    if 'class="tab" id="nav-' not in text:
        return text
    sec = nav_section(path)

    def repl(m):
        attrs = m.group(2).replace(' aria-current="page"', '')
        if m.group(1) == sec:
            attrs += ' aria-current="page"'
        return '<a class="tab" id="nav-%s"%s>' % (m.group(1), attrs)

    return re.sub(r'<a class="tab" id="nav-([a-z]+)"([^>]*?)>', repl, text)


# Floating push-notification bell (Yogesh, 3 Dec): injected into every
# generated page except the AMP story pages, the 404 and the admin (which
# build.py does not generate). js/push.js drives it; the subscription lives
# server-side via the API Worker. Text under the bell as asked.
BELL_HTML = ('<div class="cf-bell-wrap" id="cfBellWrap">'
             '<button type="button" class="cf-bell" id="cfBellBtn" aria-label="Turn on exam alerts">🔔'
             '<span class="cf-bell-dot" id="cfBellDot" hidden></span></button>'
             '<span class="cf-bell-txt">Tap the bell for free exam alerts</span>'
             '<div class="cf-bell-panel" id="cfBellPanel" hidden>'
             '<p class="cf-bell-msg" id="cfBellMsg">Which alerts do you want?</p>'
             '<label><input type="checkbox" data-topic="new" checked> New exams</label>'
             '<label><input type="checkbox" data-topic="lastdate" checked> Last-date reminders</label>'
             '<label><input type="checkbox" data-topic="results" checked> Results</label>'
             '<button type="button" class="cf-bell-off" id="cfBellOff">Turn alerts off</button>'
             '</div></div><script src="/js/push.js?v=%s" defer></script>') % VER


# A URL whose path contains a bare null/undefined/None segment is always a
# bug: some null data field got stringified into a link (this is how
# /exam-forms/<slug>/null 404s showed up in Cloudflare's data). No page may
# ever ship one — write() refuses, so the build fails at the generation
# point instead of the bad URL reaching a crawler.
_BAD_URL_SEG = re.compile(
    r'(?:href|src|action|data-pdf)\s*=\s*"[^"]*/(null|undefined|None)(?:[/?#"]|$)')

def write(path, text):
    if path.endswith('.html'):
        _bad = _BAD_URL_SEG.search(text)
        if _bad:
            sys.exit('build aborted: %s would ship a URL with a %r path '
                     'segment (%s...) — a null/empty field was stringified '
                     'into a link; fix the data or guard the template'
                     % (path, _bad.group(1), _bad.group(0)[:100]))
    text = mark_nav(path, text)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    open(path, 'w').write(text)
    GENERATED.append(path)


# ------------------------------------------------------- Exam Form Centre
# content/exams.json: one entry per live exam. The hub pages (/exam-forms/,
# /hi/exam-forms/) list cards sorted by last date; every exam gets a detail
# page with dates, eligibility, specs, a form kit and the official links.
EXAMS = load_json('exams')


def exam_stage(e):
    """Lifecycle stage: 'open' while the form runs; 'result-awaited' /
    'result-out' once it closes. A closed exam is NOT deleted — its page
    stays and it is listed in the Exam Results block of the hub until the
    whole result cycle ends. Absent stage means open."""
    return e.get('stage') or 'open'


def jobposting_ld(e, lang):
    """JobPosting JSON-LD for an OPEN exam page (Indexing API requirement:
    the API only accepts pages carrying JobPosting structured data).
    Only fields taken straight from exams.json — nothing invented:
    no employmentType / baseSalary / region, because exams.json holds
    those only as free text, never as structured fields. jobLocation is
    country-only (IN) for the same reason. Called only for open exams;
    closed pages must NEVER carry a JobPosting (expired posting).

    validThrough must NEVER be in the past (audit 22 Dec 2026, P0-1):
    while applying is open it is apply_end; once apply_end has passed
    but a correction window is still to run / running, it is
    correction_end; once both have passed there is no JobPosting at
    all (returns None) — an expired validThrough is worse than none."""
    c, d = e[lang], e['dates']
    today = _ist_today().isoformat()
    if today <= d['apply_end']:
        valid_through = d['apply_end']
    elif d.get('correction_end') and today <= d['correction_end']:
        valid_through = d['correction_end']
    else:
        return None
    jp = {
        '@context': 'https://schema.org',
        '@type': 'JobPosting',
        'title': c['name'],
        'description': c['tagline'],
        'identifier': {
            '@type': 'PropertyValue',
            'name': e['board_en'],
            'value': e['advt'],
        },
        'datePosted': d['apply_start'],
        'validThrough': valid_through,
        'hiringOrganization': {
            '@type': 'Organization',
            'name': e['board_en'],
            'sameAs': e['links']['site'],
        },
        'jobLocation': [{
            '@type': 'Place',
            'address': {'@type': 'PostalAddress', 'addressCountry': 'IN'},
        }],
        'url': DOMAIN + '/' + exam_path(e, lang),
        'directApply': False,
    }
    if e.get('posts'):
        jp['totalJobOpenings'] = e['posts']
    return jp


def exam_closed_date(e):
    """The day the form fully closed: correction end when there was one."""
    return e['dates'].get('correction_end') or e['dates']['apply_end']


# ------------------------------------------------- Sarkari-scan notices
# content/notices.json holds result / admit-card entries found by scanning
# boards and aggregators (fields: name, type, official_url, date, exam_slug,
# link_status). An entry whose exam_slug matches one of our exams is NOT
# rendered separately — its official link attaches to that exam (a result
# link promotes the exam to result-out; an admit-card link marks its admit
# card out). Entries with no matching exam render as their own rows, always
# linking straight to the official page. Entries without a verified
# official_url never render.
NOTICES = load_json('notices') if os.path.exists('content/notices.json') else []
EXT_NOTICES = {'result': [], 'admit-card': []}
_EXAM_BY_SLUG = {e['slug']: e for e in EXAMS}
for _n in NOTICES:
    if not _n.get('official_url') or _n.get('link_status') == 'unverified-link':
        continue
    _e = _EXAM_BY_SLUG.get(_n.get('exam_slug') or '')
    if _e is None:
        if _n.get('type') in EXT_NOTICES:
            EXT_NOTICES[_n['type']].append(_n)
        continue
    if _n.get('type') == 'result' and exam_stage(_e) != 'result-out':
        _e['links']['result'] = _n['official_url']
        if _n.get('date'):
            _e['dates']['result'] = _n['date']
        _e['stage'] = 'result-out'
    elif _n.get('type') == 'admit-card' and (_e.get('admit') or {}).get('status') != 'out':
        _e['admit'] = {'status': 'out', 'date': _n.get('date'), 'link': _n['official_url']}


def _item_sort_out(item):
    """Declared items: newest date first; a missing date sinks."""
    return item.get('date') or ''


# One rendering model for the sidebar panels and the /exam-results/ +
# /admit-cards/ pages: declared items first (date desc), then the
# awaited/expected ones. Each item is {'exam': e} or {'notice': n}.
RESULT_ITEMS = (
    sorted(({'exam': e, 'date': e['dates'].get('result')} for e in EXAMS if exam_stage(e) == 'result-out'),
           key=_item_sort_out, reverse=True) +
    sorted(({'notice': n, 'date': n.get('date')} for n in EXT_NOTICES['result']),
           key=_item_sort_out, reverse=True) +
    [{'exam': e} for e in sorted((e for e in EXAMS if exam_stage(e) == 'result-awaited'),
                                 key=exam_closed_date, reverse=True)])
ADMIT_ITEMS = (
    sorted(({'exam': e, 'date': (e.get('admit') or {}).get('date')} for e in EXAMS
            if (e.get('admit') or {}).get('status') == 'out'),
           key=_item_sort_out, reverse=True) +
    sorted(({'notice': n, 'date': n.get('date')} for n in EXT_NOTICES['admit-card']),
           key=_item_sort_out, reverse=True) +
    sorted(({'exam': e, 'date': (e.get('admit') or {}).get('date')} for e in EXAMS
            if (e.get('admit') or {}).get('status') == 'expected'),
           key=lambda it: it['date'] or '9999'))

# Spotlight pin (SEO blueprint 7.1, 6 Dec 2026): during the UGC NET
# admit-card rush the exam's page is pinned first on /admit-cards/ and as
# a strip above the homepage exam cards. Build-date guarded — a build
# after SPOTLIGHT_UNTIL simply stops pinning, no data edit needed.
SPOTLIGHT_SLUG = 'ugc-net-december-2026'
SPOTLIGHT_UNTIL = datetime.date(2026, 12, 14)
SPOTLIGHT_ACTIVE = _ist_today() <= SPOTLIGHT_UNTIL

OPEN_EXAMS = [e for e in EXAMS if exam_stage(e) == 'open']
RESULT_EXAMS = sorted((e for e in EXAMS if exam_stage(e) != 'open'),
                      key=exam_closed_date, reverse=True)
EXAMS_SORTED = sorted(OPEN_EXAMS, key=lambda e: e['dates']['apply_end'])

# ------------------------------------------------- related exams (auto)
# Internal-linking fix (crawling audit, 21 Dec 2026): the only peer links
# an exam page had were the 3 nearest-deadline mini cards, so 12 open exams
# (EN) / 15 (HI) were linked from the hub alone and 48/56 from just two
# places — the newest exams, the ones that most need crawling, were the
# weakest linked (see_also is hand-written and empty for all but 5 exams).
# Every exam page now also carries a compact related list, generated here:
# same board first, then shared qualification, then deadline proximity —
# plus a "ring" guarantee: in deadline order every exam links to the next
# 3 exams cyclically, so every exam is guaranteed inbound links from 3
# peer pages (plus the hub, its language twin and any guide/mock/homepage
# link), however obscure its board is. Closed exams ring among themselves
# and score against every exam, so a result page still points at the same
# board's next cycle. Deterministic: same data -> same links, every build.
_QUAL_KEYS = ('10th', '12th', '10+2', 'matric', 'graduate', 'bachelor',
              'diploma', 'iti', 'b.tech', 'm.tech', 'master', 'phd',
              'nursing', 'mbbs', 'llb', 'b.ed', 'd.el.ed')


def _qual_keys(e):
    q = (e['en'].get('qual') or '').lower()
    return {k for k in _QUAL_KEYS if k in q}


def _nearest_open(e):
    """The 3 open exams with the closest last dates (the mini cards)."""
    others = [x for x in OPEN_EXAMS if x['slug'] != e['slug']]
    my_end = datetime.date.fromisoformat(e['dates']['apply_end'])
    others.sort(key=lambda x: (abs((datetime.date.fromisoformat(
        x['dates']['apply_end']) - my_end).days), x['slug']))
    return sorted(others[:3], key=lambda x: x['dates']['apply_end'])


NEAREST_OPEN = {e['slug']: _nearest_open(e) for e in EXAMS}
RELATED_EXAMS = {}
for _e in EXAMS:
    _stage_list = EXAMS_SORTED if exam_stage(_e) == 'open' else RESULT_EXAMS
    _i = next(i for i, x in enumerate(_stage_list) if x['slug'] == _e['slug'])
    _ring = [_stage_list[(_i + k) % len(_stage_list)] for k in (1, 2, 3)
             if len(_stage_list) > k]
    _exclude = {_e['slug']} | {x['slug'] for x in NEAREST_OPEN[_e['slug']]}
    _my_end = datetime.date.fromisoformat(_e['dates']['apply_end'])
    _my_qual = _qual_keys(_e)

    def _score(x, _e=_e, _my_end=_my_end, _my_qual=_my_qual):
        s = 0
        if x['board_en'] == _e['board_en']:
            s += 40
        s += 10 * min(2, len(_my_qual & _qual_keys(x)))
        if exam_stage(x) == 'open':
            s += 5
        gap = abs((datetime.date.fromisoformat(x['dates']['apply_end'])
                   - _my_end).days)
        s += max(0, 10 - gap // 15)
        return s

    _pool = [x for x in EXAMS if x['slug'] not in _exclude]
    _pool.sort(key=lambda x: (-_score(x), x['dates']['apply_end'], x['slug']))
    _picked, _seen = [], set()
    for x in _pool[:5] + _ring:
        if x['slug'] not in _exclude and x['slug'] not in _seen:
            _seen.add(x['slug'])
            _picked.append(x)
    RELATED_EXAMS[_e['slug']] = _picked[:8]

# ------------------------------------------------------- Web Stories (AMP)
# One story per exam listed in content/stories.json, generated data-first:
# posts + last date come from exams.json itself; stories.json carries only
# short presentation strings, and every number printed in the fee/photo/
# signature slides must literally appear in that exam's fees/specs text
# (build-time guard below). A story is built only while its exam is open.
# Slides are PIL renders (storygen.py, the approved Liquid Glass demo
# design); they regenerate only when a source file is newer than them.
STORIES = load_json('stories') if os.path.exists('content/stories.json') else []
STORY_MAP = {}
for _s in STORIES:
    _e = next((x for x in EXAMS if x['slug'] == _s['slug']), None)
    if _e is not None and exam_stage(_e) == 'open':
        STORY_MAP[_s['slug']] = (_e, _s)
if STORY_MAP:
    import re as _re_st
    try:
        import storygen as _storygen
    except ImportError:
        # CI (GitHub Actions) has no Pillow: the slides are committed
        # artifacts, so a build there must reuse them, never fail on them.
        _storygen = None
    _src_mtime = max(os.path.getmtime('content/stories.json'),
                     os.path.getmtime('content/exams.json'),
                     os.path.getmtime(os.path.join(ROOT, 'storygen.py')))
    _drop = []
    for _slug, (_e, _s) in STORY_MAP.items():
        _facts_txt = ' '.join(_e['en'].get('fees', []) + _e['en'].get('specs', []))
        for _fld in ('fee_big', 'photo_big', 'sign_big', 'photo_sub', 'sign_sub'):
            for _num in _re_st.findall(r'\d+', _s.get(_fld, '')):
                assert _num in _facts_txt, \
                    'story %s: number %s in %s not found in exams.json fees/specs' % (_slug, _num, _fld)
        _outdir = os.path.join(ROOT, 'assets', 'stories', _slug)
        _slides_ok = all(os.path.exists(os.path.join(_outdir, 'p%d.jpg' % _i)) for _i in range(1, 6))
        _end = datetime.date.fromisoformat(_e['dates']['apply_end'])
        # The date slide's wording changes daily inside the last 2 days
        # (e.g. "2 DIN" -> "KAL" -> "AAJ"), so urgent stories re-render on
        # every build; the rest re-render only when a source file is newer.
        _urgent = (_end - _ist_today()).days <= 2
        _fresh = _slides_ok and os.path.getmtime(os.path.join(_outdir, 'p1.jpg')) > _src_mtime
        if _urgent or not _fresh:
            if _storygen is not None:
                _storygen.make_slides(
                    {'posts': _e['posts'], 'apply_end': _end,
                     'today': _ist_today()},
                    _s, _outdir)
            elif not _slides_ok:
                print('WARNING: story %s has no committed slides and Pillow is unavailable — story skipped' % _slug)
                _drop.append(_slug)
    for _slug in _drop:
        del STORY_MAP[_slug]

GUIDE_TO_EXAMS = {}
for _e in EXAMS:
    for _lang in ('en', 'hi'):
        if _e['guide'].get(_lang):
            GUIDE_TO_EXAMS.setdefault(_e['guide'][_lang], []).append(_e)

MONTHS_EN = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
             'August', 'September', 'October', 'November', 'December']
MONTHS_HI = ['\u091c\u0928\u0935\u0930\u0940', '\u092b\u0930\u0935\u0930\u0940', '\u092e\u093e\u0930\u094d\u091a', '\u0905\u092a\u094d\u0930\u0948\u0932', '\u092e\u0908', '\u091c\u0942\u0928',
             '\u091c\u0941\u0932\u093e\u0908', '\u0905\u0917\u0938\u094d\u0924', '\u0938\u093f\u0924\u0902\u092c\u0930', '\u0905\u0915\u094d\u091f\u0942\u092c\u0930', '\u0928\u0935\u0902\u092c\u0930', '\u0926\u093f\u0938\u0902\u092c\u0930']


def dstr(iso, lang='en'):
    """'2026-11-25' -> '25 November 2026' / '25 \u0928\u0935\u0902\u092c\u0930 2026'."""
    y, m, d = (int(x) for x in iso.split('-'))
    months = MONTHS_HI if lang == 'hi' else MONTHS_EN
    return '%d %s %d' % (d, months[m - 1], y)


def exam_status(e):
    """(css class, EN label, HI label) from the exam's dates, at build time."""
    today = _ist_today()
    d = e['dates']
    start = datetime.date.fromisoformat(d['apply_start'])
    end = datetime.date.fromisoformat(d['apply_end'])
    if today < start:
        return ('soon', 'Starting soon', '\u091c\u0932\u094d\u0926 \u0936\u0941\u0930\u0942')
    if today <= end:
        return ('open', 'Form open', '\u092b\u0949\u0930\u094d\u092e \u0916\u0941\u0932\u093e \u0939\u0948')
    if d.get('correction_start') and today < datetime.date.fromisoformat(d['correction_start']):
        return ('soon', 'Correction soon', 'Correction \u091c\u0932\u094d\u0926')
    if d.get('correction_end') and today <= datetime.date.fromisoformat(d['correction_end']):
        return ('soon', 'Correction open', 'Correction \u091a\u093e\u0932\u0942')
    return ('closed', 'Form closed', '\u092b\u0949\u0930\u094d\u092e \u092c\u0902\u0926')


def days_left_text(iso, lang='en'):
    """'6 days left' / '1 day left' / 'Last day today' / 'Closed' (+ Hindi)."""
    hi = lang == 'hi'
    dl = (datetime.date.fromisoformat(iso) - _ist_today()).days
    if dl > 1:
        return '%d \u0926\u093f\u0928 \u092c\u093e\u0915\u0940' % dl if hi else '%d days left' % dl
    if dl == 1:
        return '1 \u0926\u093f\u0928 \u092c\u093e\u0915\u0940' if hi else '1 day left'
    if dl == 0:
        return '\u0906\u091c \u0906\u0916\u093f\u0930\u0940 \u0926\u093f\u0928' if hi else 'Last day today'
    return '\u092c\u0902\u0926 \u0939\u094b \u0917\u092f\u093e' if hi else 'Closed'


def next_deadline(e=None):
    """Soonest upcoming form deadline as (exam, date, kind, target) or None.
    kind is 'apply_end', 'correction_start' or 'correction_end'; target is
    the ISO datetime the countdown runs to (IST). With no exam given, every
    exam in EXAMS is searched."""
    today = _ist_today()
    best = None
    for x in ([e] if e else EXAMS):
        d = x['dates']
        cands = [('apply_end', d['apply_end'], 'T23:59:59+05:30')]
        if not x.get('no_correction'):
            if d.get('correction_start'):
                cands.append(('correction_start', d['correction_start'], 'T00:00:00+05:30'))
            if d.get('correction_end'):
                cands.append(('correction_end', d['correction_end'], 'T23:59:59+05:30'))
        for kind, iso, tod in cands:
            day = datetime.date.fromisoformat(iso)
            if day < today:
                continue
            if best is None or day < best[1]:
                best = (x, day, kind, iso + tod)
    return best


def deadline_events(e=None):
    """Every countdown event for the chips as (exam, day, kind, target),
    soonest first — the full list next_deadline() picks its single winner
    from. cd_chip() embeds it as JSON on the chip so js/app.js can roll
    from one event to the next long after build time."""
    out = []
    for x in ([e] if e else EXAMS):
        d = x['dates']
        cands = [('apply_end', d['apply_end'], 'T23:59:59+05:30')]
        if not x.get('no_correction'):
            if d.get('correction_start'):
                cands.append(('correction_start', d['correction_start'], 'T00:00:00+05:30'))
            if d.get('correction_end'):
                cands.append(('correction_end', d['correction_end'], 'T23:59:59+05:30'))
        for kind, iso, tod in cands:
            out.append((x, datetime.date.fromisoformat(iso), kind, iso + tod))
    out.sort(key=lambda ev: ev[3])
    return out


_CD_LABELS = {
    'apply_end': ('Last date', '\u0905\u0902\u0924\u093f\u092e \u0924\u093f\u0925\u093f'),
    'correction_start': ('Correction opens', 'Correction \u0936\u0941\u0930\u0942'),
    'correction_end': ('Correction last date', 'Correction \u0905\u0902\u0924\u093f\u092e \u0924\u093f\u0925\u093f'),
}


def cd_chip(e, lang):
    """Live countdown chip for an exam hero: the hub (e=None) counts to the
    nearest deadline across all exams, a detail page to that exam's own next
    deadline. The chip carries every deadline event as JSON in
    data-deadlines; js/app.js ticks to the soonest future one, rolls over
    to the next when it passes, and hides the chip only when none remain.
    Static text is the existing days-left / date wording (no-JS fallback).
    Empty string when nothing is upcoming."""
    events = deadline_events(e)
    today = _ist_today()
    upcoming = [ev for ev in events if ev[1] >= today]
    if not upcoming:
        return ''
    hi = lang == 'hi'
    data = []
    for x, day, kind, target in events:
        item = {'t': target, 'l': _CD_LABELS[kind][1 if hi else 0]}
        if e is None:
            item['n'] = x[lang]['name']
        data.append(item)
    blob = json.dumps(data, ensure_ascii=False)
    blob = blob.replace('&', '&amp;').replace("'", '&#39;').replace('<', '&lt;')
    x, day, kind, target = upcoming[0]
    label = _CD_LABELS[kind][1 if hi else 0]
    static = (days_left_text(x['dates']['apply_end'], lang) if kind == 'apply_end'
              else dstr(x['dates'][kind], lang))
    if e is None:
        label = '<b>%s</b> \u00b7 %s' % (esc(x[lang]['name']), label)
    return ('<div class="cd-chip" data-deadlines=\'%s\'><span class="cd-dot"></span>'
            '<span class="cd-txt"><span class="cd-label">%s</span>: '
            '<span class="cd-time">%s</span></span></div>'
            % (blob, label, static))


def exam_path(e, lang):
    return ('hi/exam-forms/%s/' if lang == 'hi' else 'exam-forms/%s/') % e['slug']


# ------------------------------------------------- Phase B (24 Dec 2026)
# Homepage prime slots (closing strip, exam cards, Latest Exams, Latest
# Jobs box) carry major exams only: a known vacancy of 100+ posts. A tiny
# or unknown vacancy still gets its hub card and detail page — it just
# never leads the homepage. (Before this, the closing strip led with a
# 13-post form purely because its last date was nearest.)
PRIME_MIN_POSTS = 100


def _is_prime(e):
    return bool(e.get('posts')) and e['posts'] >= PRIME_MIN_POSTS


# Status tags: only what the data itself proves today — a result/admit
# card actually out, a correction window actually running, or the exam's
# own note/tagline saying the last date was extended (and still ahead).
_EXTENDED_RE = re.compile(
    r'(last date|date|applications?|apply online|registration)'
    r'[^.;]{0,50}?\bextended\b|\bextended to \d|\(extended\)', re.I)


def status_tags(e, lang):
    hi = lang == 'hi'
    today = _ist_today().isoformat()
    d = e['dates']
    tags = []
    if exam_stage(e) == 'result-out':
        tags.append(('result', 'Result आ गया' if hi else 'Result Out'))
    if (e.get('answer_key') or {}).get('status') == 'out' and exam_stage(e) != 'result-out':
        tags.append(('result', 'Answer Key आ गई' if hi else 'Answer Key Out'))
    if (e.get('admit') or {}).get('status') == 'out':
        tags.append(('admit', 'Admit Card आ गया' if hi else 'Admit Card Out'))
    if (not e.get('no_correction') and d.get('correction_start')
            and d.get('correction_end')
            and d['correction_start'] <= today <= d['correction_end']):
        tags.append(('corr', 'Correction खुला है' if hi else 'Correction Open'))
    if d['apply_end'] >= today and _EXTENDED_RE.search(
            (e.get('note_en') or '') + ' ' + (e['en'].get('tagline') or '')):
        tags.append(('ext', 'Date बढ़ गई' if hi else 'Date Extended'))
    return tags


def tags_html(e, lang):
    tags = status_tags(e, lang)
    if not tags:
        return ''
    return '<span class="xtags">%s</span>' % ''.join(
        '<span class="xtag %s">%s</span>' % (cls, esc(label))
        for cls, label in tags)


# Age & category eligibility: the age limit lives in free-text eligibility
# lines ("Age 18-33 years as on 1 January 2027"). Parse it when it is
# stated plainly (post-wise ranges become a picker, never a guess); when
# no range is stated the calculator is generic — the visitor types the
# notification's min/max and the cutoff defaults to the last date.
_AGE_RANGE_RE = re.compile(r'(?<!\d)(\d{1,2})\s*[-–—]\s*(\d{1,2})(?!\d)\s*(?:years|yrs)?\b')
_AGE_WORD_RE = re.compile(r'\bage\b', re.I)
_AGE_NOT_RE = re.compile(r'^\s*(%|January|February|March|April|May|June|July|'
                         r'August|September|October|November|December)\b', re.I)
_AGE_ASON_RE = re.compile(
    r'as on\s+(\d{1,2})\s+(January|February|March|April|May|June|July|'
    r'August|September|October|November|December)\s+(\d{4})', re.I)
_AGE_ASON_NUM_RE = re.compile(r'as on\s+(\d{1,2})[./-](\d{1,2})[./-](\d{4})', re.I)


def _age_limits(e):
    """(ranges, cutoff_iso or None): distinct (min, max) age ranges from
    the exam's own eligibility text, plus its stated 'as on' date."""
    ranges, cutoff = [], None
    for line in e['en'].get('eligibility', []):
        if not _AGE_WORD_RE.search(line):
            continue
        for m in _AGE_RANGE_RE.finditer(line):
            if _AGE_NOT_RE.match(line[m.end():]):
                continue  # marks % or a date range, not an age range
            mn, mx = int(m.group(1)), int(m.group(2))
            if 14 <= mn < mx <= 70 and (mn, mx) not in ranges:
                ranges.append((mn, mx))
        if cutoff is None:
            m = _AGE_ASON_RE.search(line)
            if m:
                cutoff = '%04d-%02d-%02d' % (
                    int(m.group(3)), MONTHS_EN.index(m.group(2).title()) + 1,
                    int(m.group(1)))
            else:
                m = _AGE_ASON_NUM_RE.search(line)
                if m and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(1)) <= 31:
                    cutoff = '%04d-%02d-%02d' % (
                        int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return ranges, cutoff


def age_calc_html(e, lang):
    """Embedded Age & Category Eligibility Calculator for the exam page
    (js/age-eligibility.js drives it; DOB never leaves the browser)."""
    hi = lang == 'hi'
    ranges, cutoff = _age_limits(e)
    mn, mx = ranges[0] if ranges else ('', '')
    cut = cutoff or e['dates']['apply_end']
    if ranges and cutoff:
        intro = ('Is exam ki age limit %s saal hai, %s par ginni jayegi — '
                 'notification se liya gaya hai. Apni date of birth aur '
                 'category chuno, jawab turant milega.' % (
                     ' / '.join('%d–%d' % r for r in ranges), dstr(cut, 'hi'))
                 if hi else
                 'This exam\u2019s age limit is %s years, counted as on %s '
                 '— taken from the notification. Pick your date of birth '
                 'and category for an instant answer.' % (
                     ' / '.join('%d–%d' % r for r in ranges), dstr(cut)))
    elif ranges:
        intro = ('Is exam ki age limit %s saal hai (notification se). '
                 'Cutoff date last date rakhi hai — notification me '
                 '\u201cas on\u201d date alag ho to badal do.' % (
                     ' / '.join('%d–%d' % r for r in ranges))
                 if hi else
                 'This exam\u2019s age limit is %s years (from the '
                 'notification). The cutoff is set to the last date — '
                 'change it if the notification counts age as on another '
                 'date.' % (' / '.join('%d–%d' % r for r in ranges)))
    else:
        intro = ('Notification ki eligibility me minimum–maximum age aur '
                 '\u201cas on\u201d date dekho aur yahan bharo — category '
                 'relaxation apne aap jud jayega. Cutoff abhi last date '
                 'rakhi hai.'
                 if hi else
                 'Copy the minimum–maximum age and the \u201cas on\u201d '
                 'date from the notification\u2019s eligibility section — '
                 'category relaxation is added for you. The cutoff is '
                 'preset to the last date.')
    range_sel = ''
    if len(ranges) > 1:
        range_sel = ('<label>%s<select class="ac-range">%s</select></label>' % (
            'Post ke hisaab se age limit' if hi else 'Age limit (post-wise)',
            ''.join('<option value="%d-%d">%d–%d %s</option>' % (
                a, b, a, b, 'saal' if hi else 'years') for a, b in ranges)))
    cats = [(0, 'UR — koi relaxation nahi' if hi else 'UR — no relaxation'),
            (0, 'EWS — koi relaxation nahi' if hi else 'EWS — no relaxation'),
            (3, 'OBC — +3 saal' if hi else 'OBC — +3 years'),
            (5, 'SC — +5 saal' if hi else 'SC — +5 years'),
            (5, 'ST — +5 saal' if hi else 'ST — +5 years'),
            (10, 'PwBD — +10 saal' if hi else 'PwBD — +10 years')]
    return (
        '<div class="agecalc-box rv" data-age-calc data-lang="%s">'
        '<h2>📅 %s</h2><p>%s</p>'
        '<div class="agecalc-grid">%s'
        '<label>%s<input type="date" class="ac-dob"></label>'
        '<label>%s<input type="date" class="ac-cutoff" value="%s"></label>'
        '<label>%s<input type="number" class="ac-min" min="0" max="70" '
        'inputmode="numeric" value="%s" placeholder="18"></label>'
        '<label>%s<input type="number" class="ac-max" min="0" max="80" '
        'inputmode="numeric" value="%s" placeholder="27"></label>'
        '<label>%s<select class="ac-cat">%s</select></label></div>'
        '<p class="ac-actions"><button type="button" class="btn primary ac-go">%s</button></p>'
        '<div class="ac-out" aria-live="polite" hidden></div>'
        '<p class="ac-note">🔒 %s <a href="/age-calculator-for-govt-exams/">%s</a></p>'
        '</div><script src="/js/age-eligibility.js?v=%s" defer></script>' % (
            lang,
            'Umar aur Category Eligibility Calculator' if hi else
            'Age & Category Eligibility Calculator',
            esc(intro), range_sel,
            'Date of birth' if hi else 'Date of birth',
            'Umar kis date par ginni jayegi (cutoff)' if hi else
            'Age counted as on (cutoff date)', cut,
            'Minimum age (saal)' if hi else 'Minimum age (years)', mn,
            'Maximum age (saal)' if hi else 'Maximum age (years)', mx,
            'Category' if hi else 'Category',
            ''.join('<option value="%d">%s</option>' % c for c in cats),
            'Eligibility check karo' if hi else 'Check eligibility',
            ('Date of birth browser se bahar nahi jati — kuch upload ya '
             'save nahi hota. Relaxation standard pattern par hai: OBC +3, '
             'SC/ST +5, PwBD +10 (sirf maximum age par).' if hi else
             'Your date of birth never leaves your browser — nothing is '
             'uploaded or saved. Relaxation follows the standard pattern: '
             'OBC +3, SC/ST +5, PwBD +10 (maximum age only).'),
            'Poora Age Calculator kholo →' if hi else 'Open the full Age Calculator →',
            VER))


# Universal instant search: one JSON index per language (exams + tools +
# blog + portal kits), written at build time and fetched lazily by
# js/site-search.js only when the visitor touches the search box.
_SEARCH_INDEX = {}


def _search_q(*parts):
    seen, out = set(), []
    for w in ' '.join(str(p or '') for p in parts).lower().split():
        if w not in seen:
            seen.add(w)
            out.append(w)
    return ' '.join(out)[:170]


def search_index_url(lang):
    if lang not in _SEARCH_INDEX:
        hi = lang == 'hi'
        entries = []
        for e in EXAMS:
            stage = exam_stage(e)
            bits = []
            if e.get('posts'):
                bits.append('{:,} posts'.format(e['posts']))
            if stage == 'result-out':
                bits.append('Result आ गया' if hi else 'Result out')
            elif (e.get('admit') or {}).get('status') == 'out':
                bits.append('Admit Card आ गया' if hi else 'Admit card out')
            elif stage == 'open':
                bits.append(('आखिरी तिथि %s' if hi else 'Last date %s')
                            % dstr(e['dates']['apply_end'], lang))
            else:
                bits.append('Result का इंतज़ार' if hi else 'Result awaited')
            entries.append({
                't': e[lang]['name'], 'u': '/' + exam_path(e, lang),
                'k': 'परीक्षा' if hi else 'Exam', 's': ' · '.join(bits),
                'p': 6 if _is_prime(e) and stage == 'open' else
                     4 if stage == 'open' else 2,
                'q': _search_q(e['en']['name'], e['hi']['name'], e['board_en'],
                               e['board_hi'], e['advt'], e['slug'].replace('-', ' '),
                               e['en'].get('qual'), e['portal'])})
        portal_slugs = {p['slug'] for p in TOOLPAGES.PORTAL_PAGES}
        for t in TOOLPAGES.all_pages():
            is_portal = t['slug'] in portal_slugs
            entries.append({
                't': t['name'], 'u': '/%s/' % t['slug'],
                'k': 'Portal Kit' if is_portal else ('टूल' if hi else 'Tool'),
                's': _clip(t['desc'], 90), 'p': 5 if is_portal else 3,
                'q': _search_q(t['name'], t['h1'], t['slug'].replace('-', ' '),
                               t['desc'],
                               'photo signature resize kb size' if t.get('group') == 'image'
                               else 'pdf document' if t.get('group') == 'pdf' else '')})
        entries.append({
            't': 'Age & Eligibility Calculator for Govt Exams',
            'u': '/age-calculator-for-govt-exams/',
            'k': 'टूल' if hi else 'Tool',
            's': 'Date of birth aur category se umar ki eligibility check karo' if hi
                 else 'Check age eligibility from your date of birth and category',
            'p': 4,
            'q': _search_q('age calculator eligibility date of birth dob '
                           'category relaxation obc sc st ews umar')})
        for g in CONTENT['GUIDES']:
            entries.append({
                't': g['title'],
                'u': '/%sblog/%s/' % ('hi/' if g.get('lang') == 'hi' else '',
                                       g['slug']),
                'k': 'Blog', 's': _clip(g['teaser'], 90), 'p': 2,
                'q': _search_q(g['title'], g['cat'], g['slug'].replace('-', ' '),
                               g['teaser'])})
        blob = json.dumps(entries, ensure_ascii=False, separators=(',', ':'))
        path = 'assets/search-index-%s.json' % lang
        open(path, 'w').write(blob)
        _SEARCH_INDEX[lang] = '/%s?v=%s' % (
            path, hashlib.sha1(blob.encode()).hexdigest()[:8])
    return _SEARCH_INDEX[lang]


def uni_search_html(lang):
    """Homepage universal search box (the hub reuses its existing pill —
    see the hub builder). Results render in the dropdown below it."""
    hi = lang == 'hi'
    return (
        '<div class="uni-search" data-uni-search data-lang="%s" data-index="%s">'
        '<div class="uni-pill"><span class="uni-ic" aria-hidden="true">'
        '<svg><use href="#i-search"/></svg></span>'
        '<input type="search" id="uniSearch" autocomplete="off" '
        'placeholder="%s" aria-label="%s" role="combobox" '
        'aria-expanded="false" aria-controls="uniResults" aria-autocomplete="list">'
        '</div><div class="uni-results" id="uniResults" role="listbox" hidden></div>'
        '<p class="uni-hint">%s</p></div>'
        '<script src="/js/site-search.js?v=%s" defer></script>' % (
            lang, search_index_url(lang),
            esc('Exam, tool ya blog khojo — jaise SSC, photo resize, PAN card…' if hi
                else 'Search exams, tools and blog — try SSC, photo resize, PAN card…'),
            esc('Exam, tool ya blog khojo' if hi else 'Search exams, tools and blog'),
            ('Har exam, tool, blog guide aur portal kit — ek hi search me, turant.'
             if hi else
             'Every exam, tool, blog guide and portal kit — one instant search.'),
            VER))


# ------------------------------------------------------------ index.html base
# Real site stats, stamped into the static HTML below so crawlers (and
# visitors before JS runs) see true numbers instead of the placeholder 0 —
# one definition everywhere: the conversion pages that actually exist.
# js/app.js reads these stamped values back from the DOM at runtime.
_STATS_PAIR_LIST = SEO.seo_pairs(json.load(open('content/pairs.json'))['graph'])
STATS_PAIRS = len(_STATS_PAIR_LIST)
STATS_SOURCES = len({f for f, _t in _STATS_PAIR_LIST})
STATS_TARGETS = len({_t for _f, _t in _STATS_PAIR_LIST})
index = open('index.html').read()
index = re.sub(r'\?v=[0-9a-f]+', '?v=' + VER, index)
index = re.sub(r'<b id="m-pairs">[^<]*</b>', '<b id="m-pairs">%d</b>' % STATS_PAIRS, index)
index = re.sub(r'<b id="m-sources">[^<]*</b>', '<b id="m-sources">%d</b>' % STATS_SOURCES, index)
index = re.sub(r'<b id="m-targets">[^<]*</b>', '<b id="m-targets">%d</b>' % STATS_TARGETS, index)
# KPI dynamic stats (24 Dec 2026): stamp real open-form / mock-test counts
# on #kpis so js/app.js never shows '0 files uploaded' twice.
index = re.sub(r'<div class="kpis" id="kpis"[^>]*>',
               '<div class="kpis" id="kpis" data-open-exams="%d" data-mock-tests="%d">'
               % (len(OPEN_EXAMS), len(MOCKTESTS)), index)
index = replace_block(index, 'site:head', site_head())
home_jsonld = [{
    '@context': 'https://schema.org', '@type': 'WebApplication', 'name': 'Convert Files', 'url': DOMAIN + '/',
    'applicationCategory': 'UtilitiesApplication', 'operatingSystem': 'Any', 'browserRequirements': 'Requires a modern browser',
    'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'INR'},
    'description': 'Free online file converter that runs entirely in your browser. Images, PDF, Word, Excel, audio, video, fonts and 3D models. Nothing is uploaded.'
}, {
    '@context': 'https://schema.org', '@type': 'Organization', 'name': 'Convert Files', 'url': DOMAIN + '/',
    'logo': DOMAIN + '/assets/icon-512.png',
    'sameAs': ['https://www.pinterest.com/convertfilesin/', 'https://www.facebook.com/profile.php?id=61596553749762', 'https://t.me/convertfilesin', 'https://www.youtube.com/@ConvertFilesIn', 'https://whatsapp.com/channel/0029Vb9rTow9MF8uLafFiR0Q']
}, {
    '@context': 'https://schema.org', '@type': 'WebSite', 'name': 'Convert Files', 'url': DOMAIN + '/',
    'publisher': {'@type': 'Organization', 'name': 'Convert Files', 'url': DOMAIN + '/'}
}, {
    '@context': 'https://schema.org', '@type': 'FAQPage',
    'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in CONTENT['FAQ']]
}]
index = replace_block(index, 'page:meta', page_meta(
    'Free Online File Converter \u2014 No Upload | Convert Files',
    'Free online file converter for images, PDF, Word, Excel, audio, video, fonts and 3D models \u2014 converted in your browser in seconds. No upload, no account.',
    '', jsonld=home_jsonld))
index = replace_block(index, 'page:body', '')
# Pre-render the homepage FAQ (the app fills #faq itself only when it is
# still empty, so JS visitors see the same list exactly once). The regex
# replaces whatever a previous build left there, so faq.json edits flow
# through on the next build instead of going stale.
_home_faq = ''.join('<details><summary>%s</summary><p>%s</p></details>' % (esc(q), esc(a)) for q, a in CONTENT['FAQ'])
index = re.sub(r'<div class="faq" id="faq">.*?</div>',
               lambda m: '<div class="faq" id="faq">' + _home_faq + '</div>', index, count=1, flags=re.S)


def chip_html(ext):
    fam = family(ext)
    return '<span class="chip" style="--fam:var(--f-%s)">.%s</span>' % (fam, ext)


# Static, crawlable versions of the two link lists the app would otherwise build
# in JavaScript. The app leaves them alone when they are already filled.
_pop = []
for _p in load_json('popular')[:16]:
    _pop.append('<a href="/%s-to-%s/">%s<span style="color:var(--muted)">&rarr;</span>%s<span class="lbl">%s</span></a>'
                % (_p['from'], _p['to'], chip_html(_p['from']), chip_html(_p['to']), esc(_p['label'])))
index = replace_block(index, 'popular:tiles', ''.join(_pop))

# every tool, one per row, most wanted first; app.js reorders by real usage
_rail = ['<div class="rail-h"><h2>Free tools</h2><span class="rail-tag">Most used</span></div><ol class="rail-list">']
_by = {x['slug']: x for x in TOOLPAGES.TOOLS}
for _i, _slug in enumerate(TOOLPAGES.RAIL_ORDER):
    _t = _by[_slug]
    _hint, _icon = TOOLPAGES.RAIL_META[_slug]
    _rail.append('<li%s><a href="/%s/" data-tool="%s">'
                 '<span class="ic" style="--fam:var(--f-%s)"><svg><use href="#t-%s"/></svg></span>'
                 '<span class="tx"><b>%s</b><small>%s<i class="cnt" hidden></i></small></span><span class="rk">%02d</span></a></li>'
                 % (' class="more"' if _i >= 11 else '', _slug, _slug, TOOLPAGES.GROUP_FAM[_t['group']], _icon, esc(_t['name']), esc(_hint), _i + 1))
_rail.append('</ol><div class="rail-foot"><button type="button" class="rail-more" id="rail-more" aria-expanded="false">View all %d tools</button></div>' % len(TOOLPAGES.TOOLS))
index = replace_block(index, 'rail:list', ''.join(_rail))

# the banner rotates through what the site does: popular conversions and tools, interleaved
_conv = [(p['from'], p['to'], p['label']) for p in load_json('popular')]
_tools = [(sl, _by[sl]) for sl in TOOLPAGES.RAIL_ORDER]
_slides, _ci, _ti = [], 0, 0
while _ci < len(_conv) or _ti < len(_tools):
    if _ci < len(_conv):
        f, tt, lab = _conv[_ci]; _ci += 1
        _slides.append('<a class="promo-slide%s" href="/%s-to-%s/"><span class="promo-ic" style="--fam:var(--f-%s)"><svg><use href="#i-swap"/></svg></span>'
                       '<div><b>%s</b><p>Convert %s to %s free, in your browser &mdash; nothing uploaded</p></div></a>'
                       % (' on' if not _slides else '', f, tt, family(f), esc(lab), f.upper(), tt.upper()))
    if _ti < len(_tools):
        sl, tool = _tools[_ti]; _ti += 1
        _hint, _icon = TOOLPAGES.RAIL_META[sl]
        _slides.append('<a class="promo-slide%s" href="/%s/"><span class="promo-ic" style="--fam:var(--f-%s)"><svg><use href="#t-%s"/></svg></span>'
                       '<div><b>%s</b><p>%s &mdash; free, nothing uploaded</p></div></a>'
                       % (' on' if not _slides else '', sl, TOOLPAGES.GROUP_FAM[tool['group']], _icon, esc(tool['name']), esc(_hint)))
index = replace_block(index, 'promo:slides', ''.join(_slides))
# Homepage guides: skip a guide whose linked exam has closed (stage flipped
# or last date passed) so a finished form never leads the homepage; fall
# back to plain file order when fewer than three guides remain.
_EN_GUIDES = [g for g in CONTENT['GUIDES'] if g.get('lang') != 'hi']
_GUIDE_SLUGS_SUFFIXES = ('-photo-signature-size', '-photo-signature-hindi', '-photo-signature', '-form-guide')


def _guide_exams(g):
    """The exam(s) a guide belongs to: strip the guide slug's trailing
    '-photo-signature-size'-style suffix, then match exams by that base
    ('rrb-station-master-photo-signature-size' -> rrb-station-master;
    'jk-bank-po-...' -> jk-bank-po-banking-associate)."""
    base = g['slug']
    for _suf in _GUIDE_SLUGS_SUFFIXES:
        if base.endswith(_suf):
            base = base[:-len(_suf)]
            break
    return [e for e in EXAMS if e['slug'] == base or e['slug'].startswith(base + '-')]


_TODAY_ISO = _ist_today().isoformat()
_home_guides = []
for _g in _EN_GUIDES:
    _ges = _guide_exams(_g)
    if _ges and all(exam_stage(_ge) != 'open' or _ge['dates']['apply_end'] < _TODAY_ISO for _ge in _ges):
        continue
    _home_guides.append(_g)
_home_guides = _home_guides[:3]
# Rotate in the newest EN articles (guides.json is append-ordered, so the
# tail is newest — e.g. Watermark / Page Numbers, 23 Dec 2026) beside the
# evergreen three, so fresh posts get a homepage link (24 Dec 2026).
for _g in reversed(_EN_GUIDES):
    if len(_home_guides) >= 6:
        break
    if _g not in _home_guides:
        _home_guides.append(_g)
if len(_home_guides) < 3:
    for _g in _EN_GUIDES:
        if len(_home_guides) >= 3:
            break
        if _g not in _home_guides:
            _home_guides.append(_g)
_gc = []
for _g in _home_guides:
    _words = len(re.sub(r'<[^>]+>', '', ' '.join(_g['body'])).split())
    _gc.append('<a class="gcard rv" href="/blog/%s/"><span class="cat" style="--fam:var(--f-%s)">%s</span>'
               '<h3>%s</h3><p>%s</p><span class="rt">%d min read</span></a>'
               % (_g['slug'], _g['fam'], esc(_g['cat']), esc(_g['title']), esc(_g['teaser']), max(2, round(_words / 200))))
index = replace_block(index, 'home:guides', ''.join(_gc))
_ec = []
# Homepage cards only: never lead with a form whose last date has passed —
# the stage field can lag while a correction window runs, and EXAMS_SORTED
# is ascending by apply_end, so the most-overdue would otherwise come
# first. Filtering keeps the nearest upcoming deadlines; the hub listing
# is untouched.
for _e in [e for e in EXAMS_SORTED if e['dates']['apply_end'] >= _TODAY_ISO and _is_prime(e)][:4]:  # prime slot: 100+ posts only
    _c = _e['en']
    _cls, _status, _ = exam_status(_e)
    _facts = []
    if _e.get('posts'):
        _facts.append('{:,} posts'.format(_e['posts']))
    if _c.get('qual'):
        _facts.append(esc(_c['qual']))
    _facts.append('Last date %s \u00b7 %s' % (dstr(_e['dates']['apply_end']), days_left_text(_e['dates']['apply_end'])))
    _ec.append('<a class="gcard rv xmini" href="/exam-forms/%s/">'
               '<span class="hchips"><span class="advt-chip">%s</span><span class="status-chip %s">%s</span>%s</span>'
               '<span class="cat">Exam Form Centre</span>'
               '<h3>%s</h3><p>%s</p><span class="rt">%s</span></a>'
               % (_e['slug'], esc(_e['advt']), _cls, esc(_status), tags_html(_e, 'en'), esc(_c['name']), esc(_c['tagline']), ' \u00b7 '.join(_facts)))
index = replace_block(index, 'home:exams', ''.join(_ec))
# Homepage spotlight strip (SEO blueprint 7.1): the UGC NET admit page
# pinned directly above the exam cards during the admit-card rush. It is
# an addition beside the sorted cards — the A1 date filter and the card
# order above are untouched. Build-date guarded: after SPOTLIGHT_UNTIL
# the strip renders empty and disappears on its own. The copy flips with
# the exam's admit status, so the day the card releases (status 'out')
# the strip starts saying so without an edit here.
_spot_html = ''
if SPOTLIGHT_ACTIVE:
    _ugc = _EXAM_BY_SLUG.get(SPOTLIGHT_SLUG)
    if _ugc and (_ugc.get('admit') or {}).get('status') in ('expected', 'out'):
        if _ugc['admit'].get('status') == 'out':
            _spot_txt = 'Admit Card OUT: UGC NET December 2026 — download now · exam-day checklist'
        else:
            _spot_txt = 'Admit Card: UGC NET December 2026 — expected today, download link + exam-day checklist'
        _spot_html = ('<a class="spot-strip" href="/exam-forms/%s/">'
                      '<span class="spot-strip-tag">🎫 Admit Card</span><span>%s →</span></a>'
                      % (SPOTLIGHT_SLUG, _spot_txt))
index = replace_block(index, 'home:spot', _spot_html)
# Latest Exams strip (10 Dec 2026, SEO internal linking): the exam cards
# above show only the 4 nearest deadlines, so a form added today could
# wait weeks for its first homepage link — and the homepage is the most
# crawled page on the site. This section links the 10 most recently ADDED
# open exams (exams.json is append-ordered: the daily add appends, so the
# tail of the file is the newest), displayed soonest last date first.
# Selection is by recency on purpose — a pure apply_end sort would just
# repeat the cards above and never surface a new page (JK Bank Apprentice,
# added 10 Dec, ranks ~97th by last date). The section shell is inserted
# once right after the Exam Form Centre section (inside home:only, so
# strip_home keeps it homepage-only); the rows ride in a home:latest
# block so later builds refresh them exactly like home:exams above.
if '<!-- home:latest -->' not in index:
    index = index.replace('<!-- /home:exams --></div>\n    </section>',
        '<!-- /home:exams --></div>\n    </section>\n\n'
        '    <section class="home rv">\n'
        '      <div class="home-h"><h2>Latest Exams</h2><a class="btn sm" href="/exam-forms/">All exam forms</a></div>\n'
        '      <p class="lead">The newest sarkari exam forms just added to the Exam Form Centre \u2014 dates, posts and the official apply link on each exam\u2019s own page.</p>\n'
        '      <div class="lx-list" id="home-latest"><!-- home:latest -->\n<!-- /home:latest --></div>\n'
        '    </section>', 1)
_latest = [e for e in reversed(EXAMS)
           if exam_stage(e) == 'open' and e['dates']['apply_end'] >= _TODAY_ISO
           and _is_prime(e)][:10]  # prime slot: known 100+ posts only
_latest.sort(key=lambda e: e['dates']['apply_end'])
_lx = []
for _e in _latest:
    _meta = []
    if _e.get('posts'):
        _meta.append('{:,} posts'.format(_e['posts']))
    _meta.append('Last date %s' % dstr(_e['dates']['apply_end']))
    _meta.append(days_left_text(_e['dates']['apply_end']))
    _lx.append('<a class="lx-row" href="/exam-forms/%s/"><span class="lx-name">%s %s</span>'
               '<span class="lx-meta">%s</span></a>'
               % (_e['slug'], esc(_e['en']['name']), tags_html(_e, 'en'), ' \u00b7 '.join(_meta)))
index = replace_block(index, 'home:latest', ''.join(_lx))

# Homepage sangam (Yogesh, 23 Dec 2026): band hone wale forms ki live
# strip sabse upar (ascending last date), phir Latest Jobs / Results /
# Admit Card boxes, saaf tool categories aur channel CTA — ek hi jagah.
# Shell ek baar insert hota hai, rows home:sangam block se refresh.
if '<!-- home:search -->' not in index:
    index = index.replace('<!-- home:only -->\n',
        '<!-- home:only -->\n'
        '    <section class="home rv" id="home-search"><!-- home:search -->\n<!-- /home:search --></section>\n', 1)
index = replace_block(index, 'home:search', uni_search_html('en'))
if '<!-- home:sangam -->' not in index:
    index = index.replace('<!-- home:only -->\n',
        '<!-- home:only -->\n'
        '    <section class="home rv" id="home-sangam"><!-- home:sangam -->\n<!-- /home:sangam --></section>\n', 1)
_closing = [e for e in EXAMS_SORTED if e['dates']['apply_end'] >= _TODAY_ISO and _is_prime(e)][:8]  # prime slot: 100+ posts only
_strip = ['<div class="closing-strip"><div class="home-h"><h2>⏰ Forms closing soon</h2>'
          '<a class="btn sm" href="/exam-forms/">All exam forms</a></div>'
          '<p class="lead">The biggest sarkari forms (100+ posts) closing first, in last-date order. Every form is in the Exam Form Centre.</p>'
          '<div class="closing-list">']
for _e in _closing:
    _strip.append('<a class="closing-card" href="/exam-forms/%s/"><span class="days">%s</span>%s'
                  '<b>%s</b><span>%s%s</span></a>' % (
                      _e['slug'], esc(days_left_text(_e['dates']['apply_end'])),
                      tags_html(_e, 'en'),
                      esc(_e['en']['name']),
                      ('{:,} posts · '.format(_e['posts'])) if _e.get('posts') else '',
                      'Last date ' + dstr(_e['dates']['apply_end'])))
_strip.append('</div></div>')
def _home_box(title, icon, rows, foot_href, foot_label):
    return ('<div class="home-box"><h3>%s %s</h3>%s'
            '<p class="seo-more"><a href="%s">%s →</a></p></div>'
            % (icon, title, ''.join(rows), foot_href, foot_label))
_jobs_rows = ['<a class="prow" href="/exam-forms/%s/"><span><span class="nm">%s</span>'
              '<span class="sub">Last date %s · %s</span>%s</span></a>' % (
                  _e['slug'], esc(_e['en']['name']), dstr(_e['dates']['apply_end']),
                  days_left_text(_e['dates']['apply_end']), tags_html(_e, 'en'))
              for _e in _closing[:5]]
_res_rows = []
for _it in RESULT_ITEMS[:5]:
    _e = _it.get('exam')
    if _e is not None:
        _out = exam_stage(_e) == 'result-out'
        _href = _e['links']['result'] if _out and _e['links'].get('result') else '/exam-forms/%s/' % _e['slug']
        _ext = ' target="_blank" rel="noopener"' if _href.startswith('http') else ''
        _res_rows.append('<a class="prow" href="%s"%s><span><span class="nm">%s</span>'
                         '<span class="sub">%s</span></span></a>' % (
                             _href, _ext, esc(_e['en']['name']),
                             'Result out' if _out else 'Result awaited'))
    else:
        _n = _it['notice']
        _res_rows.append('<a class="prow" href="%s" target="_blank" rel="noopener"><span>'
                         '<span class="nm">%s</span><span class="sub">Result out</span></span></a>'
                         % (_n['official_url'], esc(_n['name'])))
_adm_rows = []
for _it in ADMIT_ITEMS[:5]:
    _e = _it.get('exam')
    if _e is not None:
        _a = _e.get('admit') or {}
        _out = _a.get('status') == 'out'
        _href = _a['link'] if _out and _a.get('link') else '/exam-forms/%s/' % _e['slug']
        _ext = ' target="_blank" rel="noopener"' if _href.startswith('http') else ''
        _adm_rows.append('<a class="prow" href="%s"%s><span><span class="nm">%s</span>'
                         '<span class="sub">%s</span></span></a>' % (
                             _href, _ext, esc(_e['en']['name']),
                             ((_a.get('chip_en') or 'Admit card out')
                              if _out else 'Admit card expected')))
    else:
        _n = _it['notice']
        _adm_rows.append('<a class="prow" href="%s" target="_blank" rel="noopener"><span>'
                         '<span class="nm">%s</span><span class="sub">Admit card out</span></span></a>'
                         % (_n['official_url'], esc(_n['name'])))
_boxes = ('<div class="home-boxes">'
          + _home_box('Latest Jobs', '📢', _jobs_rows, '/exam-forms/', 'All forms')
          + _home_box('Results', '🏆', _res_rows, '/exam-results/', 'All results')
          + _home_box('Admit Card', '🎫', _adm_rows, '/admit-cards/', 'All admit cards')
          + '</div>')
_cats = ('<div class="home-h"><h2>Tool categories</h2><a class="btn sm" href="/tools/">All tools</a></div>'
         '<div class="tool-cats">'
         '<a class="tool-cat" href="/compress-image/"><h3>🖼️ Photo &amp; Signature</h3><p>Resize photo and signature to the exact KB, crop, passport photo — set to the form\u2019s size.</p></a>'
         '<a class="tool-cat" href="/compress-pdf/"><h3>📄 PDF Tools</h3><p>Compress, merge, split, sign, PDF to Word — all in your browser, nothing uploaded.</p></a>'
         '<a class="tool-cat" href="/formats/"><h3>🔁 File Converter</h3><p>Image, document, audio, video, font and 3D — %d conversion pages.</p></a>'
         '<a class="tool-cat" href="/mock-tests/"><h3>🎯 Mock Tests</h3><p>%d free tests — PYQ and official-pattern model papers, with a timer.</p></a>'
         '<a class="tool-cat" href="/exam-forms/"><h3>📝 Exam Form Centre</h3><p>%d open sarkari forms — last date, fee, photo size, official apply link.</p></a>'
         '<a class="tool-cat" href="/blog/"><h3>📚 Blog</h3><p>How-to guides in Hindi and English — every article takes you straight to the tool.</p></a>'
         '</div>' % (STATS_PAIRS, len(MOCKTESTS), len(OPEN_EXAMS)))
_chan = ('<div class="chan-cta"><div><h2>Get daily exam updates on your phone</h2>'
         '<p>New forms, last dates, admit cards and results — on the channel every day. Free, no spam.</p></div>'
         '<div class="chan-btns">'
         '<a class="btn primary" href="https://whatsapp.com/channel/0029Vb9rTow9MF8uLafFiR0Q" target="_blank" rel="noopener">Join WhatsApp Channel</a>'
         '<a class="btn" href="https://t.me/convertfilesin" target="_blank" rel="noopener">Join Telegram Channel</a>'
         '<a class="btn" href="https://www.youtube.com/@ConvertFilesIn" target="_blank" rel="noopener">Watch Mock Tests on YouTube</a>'
         '</div></div>')
index = replace_block(index, 'home:sangam', ''.join(_strip) + _boxes + _cats + _chan)
# Evergreen Govt Portal Kits strip (SEO blueprint, 6 Dec 2026): five
# dedicated pre-set pages for the portals people use all year — PAN, EPFO,
# Sarathi DL, Passport Seva and Scholarships. The section shell is inserted
# once right after the Exam Form Centre section (inside home:only, so
# strip_home keeps it homepage-only); the cards are static, so they are
# written once with the shell and never refreshed.
if '<!-- home:kits -->' not in index:
    _kits = ''.join(
        '<a class="gcard rv xmini" href="/%s/"><span class="cat">Govt Portal Kit</span><h3>%s</h3><p>%s</p></a>' % k
        for k in [
            ('pan-card-photo-signature-size', 'PAN Card Photo & Signature',
             '213 \u00d7 213 px photo under 30 KB and 400 \u00d7 200 signature for Protean (NSDL) and UTIITSL.'),
            ('epfo-passbook-pdf', 'EPFO Passbook PDF under 500 KB',
             'Passbook or cancelled-cheque PDF for EPFO online claims (Form 19, 10C, 31), sized to the portal limit.'),
            ('driving-licence-photo-signature', 'Driving Licence Photo & Signature',
             'Sarathi Parivahan photo 420 \u00d7 525 px and signature 256 \u00d7 64 px, both 10\u201320 KB.'),
            ('passport-photo-india', 'Indian Passport Photo',
             '2 \u00d7 2 inch (51 \u00d7 51 mm) photo on a white background, to the MEA specification Passport Seva uses.'),
            ('scholarship-photo-documents', 'Scholarship Photo & Documents',
             'UP Scholarship photo under 20 KB and NSP documents under 200 KB each, ready to upload.'),
        ])
    index = index.replace('<!-- /home:exams --></div>\n    </section>',
        '<!-- /home:exams --></div>\n    </section>\n\n'
        '    <section class="home rv">\n'
        '      <div class="home-h"><h2>Evergreen Govt Portal Kits</h2></div>\n'
        '      <p class="lead">The portals that run all year, not just in exam season \u2014 each kit is the portal\u2019s own photo, signature and document sizes with the right tool already set.</p>\n'
        '      <div class="guides" id="home-kits"><!-- home:kits -->\n' + _kits + '\n<!-- /home:kits --></div>\n'
        '    </section>', 1)
# Mock Tests promo section on the homepage (added 1 Dec 2026, SEO internal
# linking — the hub was reachable from the body of no page, only the nav).
# The section shell is inserted once, right before the About section and
# inside the home:only region, so strip_home() keeps it homepage-only; the
# cards ride in a home:mock block so later builds refresh them exactly
# like home:exams above.
if '<!-- home:mock -->' not in index:
    index = index.replace('    <section class="home rv" id="about">',
        '    <section class="home rv">\n'
        '      <div class="home-h"><h2>Mock Tests</h2><a class="btn sm" href="/mock-tests/">All mock tests</a></div>\n'
        '      <p class="lead">Free online mock tests \u2014 real previous-year papers and official-pattern model (sample) papers, with a timer, auto-submit, instant results and topic-wise feedback. No sign-up.</p>\n'
        '      <div class="guides" id="home-mock"><!-- home:mock -->\n<!-- /home:mock --></div>\n'
        '    </section>\n\n'
        '    <section class="home rv" id="about">', 1)
# Crawler-clean homepage guards (23 Dec 2026): the ratings section ships
# hidden with no loader text (JS unhides it only after real data loads),
# and the English Mock Tests lead stays English — index.html is both the
# template and the output, so normalise every build.
index = index.replace('<p class="u">Loading ratings&hellip;</p>', '')
index = index.replace('<section class="home rv" id="feedback" aria-labelledby="fb-h">',
                      '<section class="home rv" id="feedback" aria-labelledby="fb-h" hidden>')
index = index.replace(
    'Free online mock tests \u2014 asal previous-year papers aur official pattern par bane model (sample) papers, timer, auto-submit, instant result aur topic-wise feedback ke saath. Koi sign-up nahi.',
    'Free online mock tests \u2014 real previous-year papers and official-pattern model (sample) papers, with a timer, auto-submit, instant results and topic-wise feedback. No sign-up.')
# Homepage cards are per-EXAM (Yogesh, 2 Dec): an exam that has both tests
# shows both start buttons on one card — Start PYQ Test + Start Mock Test
# (Sample); a model-only exam shows its one button. Both-test exams first,
# then the newest model papers; at most 6 cards on the homepage.
_mkc = []
_home_cards = []
_shown_pairs = set()
for _e in EXAMS:
    _p, _md = _e.get('mock'), _e.get('model')
    if _p in MOCK_BY_SLUG and _md in MOCK_BY_SLUG and (_p, _md) not in _shown_pairs:
        _shown_pairs.add((_p, _md))
        _home_cards.append((_e, _p, _md))
for _m in reversed(MOCKTESTS):
    if len(_home_cards) >= 6:
        break
    if _m.get('kind') != 'model':
        continue
    for _e in EXAMS:
        if _e.get('model') == _m['slug'] and not _e.get('mock'):
            _home_cards.append((_e, None, _m['slug']))
            break
for _e, _p, _md in _home_cards[:6]:
    _btns = ''
    if _p:
        _btns += '<a class="btn primary sm" href="/mock-tests/%s/">Start PYQ Test</a> ' % _p
    if _md:
        _btns += '<a class="btn sm" href="/mock-tests/%s/">Start Mock Test (Sample)</a>' % _md
    _mkc.append('<div class="gcard rv xmini"><span class="cat">%s</span>'
                '<h3>%s</h3><p>%s</p><p class="rt">%s</p></div>'
                % ('PYQ + Sample \u00b7 Free Mock Tests' if _p else 'Sample Paper \u00b7 Free Mock Test',
                   esc(_e['en']['name']), esc(_e['board_en']), _btns))
index = replace_block(index, 'home:mock', ''.join(_mkc))
index = re.sub(r'(<a class="btn sm" href="/exam-forms/">)(?:All exams|See all \d+ sarkari exam forms)(</a>)',
               r'\g<1>See all %d sarkari exam forms\g<2>' % len(OPEN_EXAMS), index)
# Sitewide footer discovery links for the Results / Admit Card pages (added
# 13 Nov 2026 for SEO). The anchor sequence includes the following Hindi
# link, which the inserted links displace — so re-running the build on its
# own output cannot insert them twice.
index = index.replace('<a href="/blog/">Blog</a><a href="/hi/blog/"',
                      '<a href="/blog/">Blog</a><a href="/exam-results/">Exam Results</a>'
                      '<a href="/admit-cards/">Admit Card</a><a href="/hi/blog/"', 1)
# Facebook Page link in the sitewide footer (added 20 Nov 2026 — Page
# "ConvertFiles", id 61596553749762, created on Yogesh's order). Telegram
# channel link added beside it 30 Nov 2026 (channel "ConvertFiles — Exam
# Form Help", t.me/convertfilesin, created the same day). Same
# idempotency trick as above: the inserted link displaces the anchor
# sequence, so re-running the build cannot insert it twice.
if '/security.html">Security</a>' not in index:
    index = index.replace('<a href="/privacy.html">Privacy</a>',
                          '<a href="/security.html">Security</a><a href="/privacy.html">Privacy</a>', 1)
# WhatsApp Channel link in the footer beside YouTube (24 Dec 2026), exact
# channel URL already live in the homepage strip + Organization sameAs.
index = index.replace('>YouTube</a></span>',
                      '>YouTube</a>'
                      '<a href="https://whatsapp.com/channel/0029Vb9rTow9MF8uLafFiR0Q" '
                      'target="_blank" rel="noopener">WhatsApp</a></span>', 1)
index = index.replace('>Facebook</a></span>',
                      '>Facebook</a>'
                      '<a href="https://t.me/convertfilesin" '
                      'target="_blank" rel="noopener">Telegram</a></span>', 1)
# The bell rides in the base template itself, so every BASE-derived page
# (home, tools, exams, tests, hubs) carries exactly one. The guard keeps
# re-runs idempotent (index.html on disk already contains it after the
# first build). The embed page strips it again below; AMP stories never
# use this template.
if 'cfBellWrap' in index:  # refresh bell text/version every build (23 Dec EN)
    index = re.sub(r'<div class="cf-bell-wrap".*?</body>',
                   lambda m: BELL_HTML + '</body>', index, count=1, flags=re.S)
else:
    index = index.replace('</body>', BELL_HTML + '</body>', 1)
# The on-disk template already carries the bell, so the guard above never
# re-injects it — normalize the push.js tag to the current asset version on
# every build, or browsers/SW/Cloudflare keep serving the first cached copy
# forever (this is why the placeholder-key push.js survived the key deploy).
index = re.sub(r'<script src="/js/push\.js(\?v=[0-9a-f]+)?" defer></script>',
               '<script src="/js/push.js?v=%s" defer></script>' % VER, index)
open('index.html', 'w').write(index)
GENERATED.append('index.html')
BASE = index



# ---------------------------------------------------------- landing pages
GRAPH = json.load(open('content/pairs.json'))['graph']
SEO_PAIRS = SEO.seo_pairs(GRAPH)
# Hand-written unique content for the top-searched converter pages
# (Yogesh, 21 Dec 2026: top-search pages get the full story of the pair).
# Keys are pair slugs; build merges the two part files if present.
PAIR_CONTENT = {}
for _part in ('content/pair-content-part1.json', 'content/pair-content-part2.json',
              'content/pair-content-part3.json', 'content/pair-content-part4.json',
              'content/pair-content-part5.json', 'content/pair-content-part6.json',
              'content/pair-content-part7.json', 'content/pair-content-part8.json',
              'content/pair-content-part9.json', 'content/pair-content-part10.json',
              'content/pair-content-part11.json', 'content/pair-content-part12.json',
              'content/pair-content-part13.json', 'content/pair-content-part14.json',
              'content/pair-content-part15.json', 'content/pair-content-part16.json'):
    if os.path.exists(_part):
        PAIR_CONTENT.update(json.load(open(_part)))
# Hindi twins of the same top-50 pages (Yogesh, 21 Dec 2026: content in the
# language the visitor selects — English, and Hindi when Hindi is chosen).
# Each pair with Hindi content also gets a /hi/<slug>/ page, mirroring the
# /hi/ exam and guide routes, with hreflang both ways.
PAIR_CONTENT_HI = {}
for _part in ('content/pair-content-hi-part1.json', 'content/pair-content-hi-part2.json',
              'content/pair-content-hi-part3.json', 'content/pair-content-hi-part4.json',
              'content/pair-content-hi-part5.json', 'content/pair-content-hi-part6.json',
              'content/pair-content-hi-part7.json', 'content/pair-content-hi-part8.json',
              'content/pair-content-hi-part9.json', 'content/pair-content-hi-part10.json',
              'content/pair-content-hi-part11.json', 'content/pair-content-hi-part12.json',
              'content/pair-content-hi-part13.json', 'content/pair-content-hi-part14.json',
              'content/pair-content-hi-part15.json', 'content/pair-content-hi-part16.json'):
    if os.path.exists(_part):
        PAIR_CONTENT_HI.update(json.load(open(_part)))

# shared by the tool pages, the guides and the hubs
TOOL_BY_SLUG = {t['slug']: t for t in TOOLPAGES.all_pages()}
LANDING_SLUGS = set('%s-to-%s' % p for p in SEO_PAIRS)


def tool_btn_label(slug):
    """Button label for a link to a tool: a fixed-size page (a child) is
    named from its title ('Compress PDF to 300 KB'), a plain tool by its
    name."""
    t = TOOL_BY_SLUG.get(slug)
    if not t:
        return slug
    if t.get('parent'):
        lab = t['title'].split(' — ')[0].split(' Online')[0]
        return re.sub(r'(\d)(KB|MB)\b', r'\1 \2', lab)
    return t['name']


def kit_tool_slug(tool, title, text):
    """Form Kit cards that name an exact size target link to that size's
    own page instead of the generic tool (1 Dec 2026 GSC fix: the size
    pages had almost no internal links — some 500 kit buttons pointed at
    the two generic tools). Conservative: remap only on a 'target N'
    phrase, a range that contains a size page, a single exact size, or an
    'under N' cap with a size page at or below it."""
    sizes = TOOLPAGES.KB_PAGES.get(tool)
    if not sizes:
        return tool
    blob = '%s %s' % (title, text)

    def num(m):
        return int(float(m.group(1)) * (1024 if m.group(2).upper() == 'MB' else 1))

    tm = re.search(r'(?:target|set to|preset)[^0-9]{0,24}?(\d+(?:\.\d+)?)\s*(KB|MB)', blob, re.I)
    if tm:
        n = num(tm)
        if n in sizes:
            return '%s-to-%s' % (tool, TOOLPAGES.kb_slug(n))
        if n <= 2048 and re.search(r'(under|below|within|up to|max|से कम)', blob, re.I):
            under = [s for s in sizes if s <= n]
            if under:
                return '%s-to-%s' % (tool, TOOLPAGES.kb_slug(under[-1]))
    vals = [num(m) for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(KB|MB)', blob, re.I)]
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(KB|MB)', blob, re.I):
        f = 1024 if m.group(3).upper() == 'MB' else 1
        vals += [int(float(m.group(1)) * f), int(float(m.group(2)) * f)]
    if len(vals) >= 2:
        inside = [s for s in sizes if min(vals) <= s <= max(vals)]
        if inside:
            return '%s-to-%s' % (tool, TOOLPAGES.kb_slug(inside[len(inside) // 2]))
    elif len(vals) == 1:
        n = vals[0]
        if n in sizes:
            return '%s-to-%s' % (tool, TOOLPAGES.kb_slug(n))
        if n <= 2048 and re.search(r'(under|below|within|up to|max|से कम)', blob, re.I):
            under = [s for s in sizes if s <= n]
            if under:
                return '%s-to-%s' % (tool, TOOLPAGES.kb_slug(under[-1]))
    return tool
HERO_P = '<p>Free, no sign-up &mdash; pick a file, choose what it should become, download the result. Everything runs inside your browser; nothing is uploaded.</p>'


def crumbs(items):
    """Visible breadcrumb trail plus its structured data."""
    trail = ' <span aria-hidden="true">&rsaquo;</span> '.join(
        ('<a href="%s">%s</a>' % (esc(u), esc(n))) if u else ('<span>%s</span>' % esc(n)) for n, u in items)
    ld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, **({'item': DOMAIN + u} if u else {})}
        for i, (n, u) in enumerate(items)]}
    return '<nav class="crumbs" aria-label="Breadcrumb">%s</nav>' % trail, ld


for f, t in SEO_PAIRS:
    F, T = f.upper(), t.upper()
    path = '%s-to-%s/' % (f, t)
    fname, tname = PAGES.name_of(f, EXT), PAGES.name_of(t, EXT)
    why = PAGES.reason(f, t, EXT)
    what = PAGES.expect(f, t, EXT)
    qa = PAGES.faqs(f, t, EXT)
    rich = PAIR_CONTENT.get('%s-to-%s' % (f, t))
    if rich:
        qa = qa + [tuple(x) for x in rich.get('faqs', [])]
    group_title, group_fam = PAGES.group_of(f)

    SF, ST = KW.search_name(f), KW.search_name(t)               # "Word", not "DOCX"
    title = '%s to %s Converter \u2014 Free Online, No Sign-up, Nothing Uploaded' % (SF, ST)
    # the H1 carries the exact extension too, so "Free PDF to Word (DOCX) converter"
    h1 = 'Free %s to %s converter' % (SF + (' (%s)' % F if SF != F else ''), ST + (' (%s)' % T if ST != T else ''))
    desc = meta_desc(F, T, why, what)
    # Per-pair title/desc overrides where the searched phrasing differs from
    # the template's (GSC queries, 14 Nov 2026). Only the two pairs below;
    # every other pair keeps the generated title and description.
    SEO_OVERRIDE = {
        ('webm', 'png'): ('WEBM to PNG Converter \u2014 Free Online, No Sign-up, Nothing Uploaded',
                          'WEBM to PNG free in your browser \u2014 pick a point in the clip and save that frame as a PNG image. No sign-up, nothing is uploaded.'),
        ('mov', 'jpg'): ('MOV to JPEG (JPG) Converter \u2014 Free Online, Nothing Uploaded',
                         'MOV to JPEG free in your browser \u2014 pick a point in an iPhone MOV clip and save the frame as a JPG image. No sign-up, nothing is uploaded.'),
    }
    if (f, t) in SEO_OVERRIDE:
        title, desc = SEO_OVERRIDE[(f, t)]
    crumb_html, crumb_ld = crumbs([('Home', '/'), (group_title, '/formats/'), ('%s to %s' % (F, T), None)])

    steps = [
        ('Choose your %s file' % F, 'Drop it on the box above, or tap to browse. You can pick several files at once.'),
        ('Confirm the target is .%s' % t, 'It is preselected when your browser can encode it; otherwise the closest available target is chosen. Adjust quality, size or the other options if you want to.'),
        ('Convert and download', 'Press Convert, then Download. Your file stays on your device the whole time.'),
    ]

    body = ['<section class="seo">', crumb_html,
            '<h2>Why convert %s to %s?</h2><p>%s</p>' % (F, T, esc(why))]
    if rich:
        for para in rich.get('intro', []):
            body.append('<p>%s</p>' % esc(para))
        if rich.get('uses'):
            body.append('<h2>When people convert %s to %s</h2><ul>' % (F, T)
                        + ''.join('<li>%s</li>' % esc(u) for u in rich['uses']) + '</ul>')
        if rich.get('watch'):
            body.append('<h2>Things to watch</h2><p>%s</p>' % esc(rich['watch']))
    body.append('<h2>How to convert %s to %s</h2><ol class="howto">' % (F, T))
    for st, sd in steps:
        body.append('<li><strong>%s.</strong> %s</li>' % (esc(st), esc(sd)))
    body.append('</ol>')
    for ext_ in (f, t):
        info = SEO.FORMATS.get(ext_)
        if info:
            body.append('<h2>What is a .%s file?</h2><p>%s</p>' % (ext_, esc(info['blurb'])))
    body.append('<h2>What to expect from this conversion</h2><p>%s</p>' % esc(what))
    body.append('<h2>Is it private?</h2><p>Yes, by design. Every conversion happens inside your own browser using your '
                'device\u2019s processor \u2014 there is no server that receives your %s file, so there is nothing for anyone '
                'to store, scan or leak. You can confirm it yourself: open your browser\u2019s developer tools, watch the '
                'Network tab while you convert, and you will see no upload.</p>' % F)
    body.append('<h2>Questions about %s to %s</h2><dl class="faq-list">' % (F, T))
    for q, a in qa:
        body.append('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)))
    body.append('</dl>')

    if rich and rich.get('tools'):
        body.append('<h2>Tools that go with this</h2><div class="rel">' + ''.join(
            '<a href="/%s/">%s</a>' % (slug, esc(label)) for slug, label in rich['tools']) + '</div>')

    rel = PAGES.related(f, t, SEO_PAIRS)
    if rel:
        body.append('<h2>Related conversions</h2><div class="rel">' + ''.join(
            '<a href="/%s-to-%s/">%s to %s</a>' % (a, b, a.upper(), b.upper()) for a, b in rel) + '</div>')
    # Hindi twin as a real <a> link (crawling audit 21 Dec 2026: all 100
    # /hi/<pair>/ pages had ZERO inbound <a> links — only the hreflang
    # <link> tag pointed at them, so they were unreachable by crawling
    # internal links from the homepage).
    _pair_slug = '%s-to-%s' % (f, t)
    _hi_link = (' &middot; <a href="/hi/%s/" hreflang="hi" lang="hi">हिंदी में देखें</a>'
                % _pair_slug) if _pair_slug in PAIR_CONTENT_HI else ''
    body.append('<p class="seo-more"><a href="/formats/">See all %s conversions</a> &middot; '
                '<a href="/blog/">Read the blog</a>%s</p>' % (len(SEO_PAIRS), _hi_link))
    body.append('</section>')

    howto_ld = {'@context': 'https://schema.org', '@type': 'HowTo',
                'name': 'How to convert %s to %s' % (F, T),
                'description': 'Convert a %s file to %s in a browser, without uploading it anywhere.' % (F, T),
                'totalTime': 'PT1M', 'supply': [{'@type': 'HowToSupply', 'name': 'A %s file' % F}],
                'tool': [{'@type': 'HowToTool', 'name': 'A web browser'}],
                'step': [{'@type': 'HowToStep', 'position': i + 1, 'name': st, 'text': sd,
                          'url': '%s/%s#step%d' % (DOMAIN, path, i + 1)} for i, (st, sd) in enumerate(steps)]}
    faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
              'mainEntity': [{'@type': 'Question', 'name': q,
                              'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa]}
    slug = '%s-to-%s' % (f, t)
    rich_hi = PAIR_CONTENT_HI.get(slug)
    pair_hreflang = ''
    if rich_hi:
        pair_hreflang = ('<link rel="alternate" hreflang="en" href="%s/%s/">'
                         '<link rel="alternate" hreflang="hi" href="%s/hi/%s/">'
                         '<link rel="alternate" hreflang="x-default" href="%s/%s/">'
                         % (DOMAIN, slug, DOMAIN, slug, DOMAIN, slug))
    meta = page_meta(title, desc, path,
                     extra_meta='<meta name="cf-preset" content="%s>%s">' % (f, t) + pair_hreflang,
                     jsonld=[crumb_ld, howto_ld, faq_ld])
    page = replace_block(BASE, 'page:meta', meta)
    page = replace_block(page, 'page:body', '\n'.join(body))
    page = page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>%s</h1>' % esc(h1))
    page = page.replace('<p>Free, no sign-up &mdash; pick a file, choose what it should become, download the result. Everything runs inside your browser; nothing is uploaded.</p>',
                        '<p>Convert %s to %s free, in your browser, in seconds &mdash; nothing uploaded anywhere.</p>' % (esc(fname), esc(tname)))
    write(path + 'index.html', lazy_content(strip_home(page)))

    # ---- Hindi twin (/hi/<slug>/): same converter, Hindi content.
    if rich_hi:
        qa_hi = [tuple(x) for x in rich_hi.get('faqs', [])]
        steps_hi = [
            ('अपनी %s file चुनें' % F, 'ऊपर वाले box पर file डालें, या tap करके चुनें। एक साथ कई files भी चुन सकते हैं।'),
            ('देख लें कि target .%s है' % t, 'यह पहले से चुना होता है जब आपका browser उसे बना सकता है; नहीं तो सबसे नज़दीकी उपलब्ध target चुन लिया जाता है। चाहें तो quality, size या बाकी options बदल लें।'),
            ('Convert करके download करें', 'Convert दबाएँ, फिर Download। आपकी file पूरे समय आपके device पर ही रहती है।'),
        ]
        crumb_hi, crumb_hi_ld = crumbs([('मुख्य पृष्ठ', '/'), ('सभी conversions', '/formats/'),
                                        ('%s से %s' % (F, T), None)])
        body_hi = ['<section class="seo">', crumb_hi,
                   '<h2>%s को %s में क्यों बदलें?</h2>' % (F, T)]
        for para in rich_hi.get('intro', []):
            body_hi.append('<p>%s</p>' % esc(para))
        if rich_hi.get('uses'):
            body_hi.append('<h2>लोग %s को %s में कब बदलते हैं</h2><ul>' % (F, T)
                           + ''.join('<li>%s</li>' % esc(u) for u in rich_hi['uses']) + '</ul>')
        if rich_hi.get('watch'):
            body_hi.append('<h2>ध्यान देने वाली बात</h2><p>%s</p>' % esc(rich_hi['watch']))
        body_hi.append('<h2>%s को %s में कैसे बदलें</h2><ol class="howto">' % (F, T))
        for st, sd in steps_hi:
            body_hi.append('<li><strong>%s।</strong> %s</li>' % (esc(st), esc(sd)))
        body_hi.append('</ol>')
        body_hi.append('<h2>क्या यह private है?</h2><p>हाँ, by design। हर conversion आपके अपने browser के अंदर, '
                       'आपके device के processor से होता है — कोई server आपकी %s file लेता ही नहीं, इसलिए '
                       'किसी के पास store, scan या leak करने को कुछ है ही नहीं। खुद देख सकते हैं: browser के '
                       'developer tools खोलकर convert करते समय Network tab देखें, कोई upload नहीं दिखेगा।</p>' % F)
        body_hi.append('<h2>%s से %s के बारे में सवाल</h2><dl class="faq-list">' % (F, T))
        for q, a in qa_hi:
            body_hi.append('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)))
        body_hi.append('</dl>')
        if rich_hi.get('tools'):
            body_hi.append('<h2>इसके साथ काम आने वाले tools</h2><div class="rel">' + ''.join(
                '<a href="/%s/">%s</a>' % (tslug, esc(label)) for tslug, label in rich_hi['tools']) + '</div>')
        if rel:
            # Related conversions stay in Hindi where a Hindi page exists,
            # so Hindi pages link to each other instead of every path
            # leading back to English (same audit as the twin link above).
            body_hi.append('<h2>जुड़े हुए conversions</h2><div class="rel">' + ''.join(
                '<a href="/%s%s-to-%s/">%s to %s</a>' % (
                    'hi/' if '%s-to-%s' % (a, b) in PAIR_CONTENT_HI else '',
                    a, b, a.upper(), b.upper()) for a, b in rel) + '</div>')
        body_hi.append('<p class="seo-more"><a href="/formats/">सभी %s conversions देखें</a> &middot; '
                       '<a href="/hi/blog/">हिन्दी में ब्लॉग पढ़ें</a> &middot; '
                       '<a href="/%s/" hreflang="en" lang="en">Read in English</a></p>'
                       % (len(SEO_PAIRS), slug))
        body_hi.append('</section>')
        howto_hi_ld = {'@context': 'https://schema.org', '@type': 'HowTo', 'inLanguage': 'hi',
                       'name': '%s को %s में कैसे बदलें' % (F, T),
                       'description': 'Browser में %s file को %s में बदलें, बिना कहीं upload किए।' % (F, T),
                       'totalTime': 'PT1M', 'supply': [{'@type': 'HowToSupply', 'name': 'एक %s file' % F}],
                       'tool': [{'@type': 'HowToTool', 'name': 'एक web browser'}],
                       'step': [{'@type': 'HowToStep', 'position': i + 1, 'name': st, 'text': sd,
                                 'url': '%s/hi/%s#step%d' % (DOMAIN, path, i + 1)}
                                for i, (st, sd) in enumerate(steps_hi)]}
        faq_hi_ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'inLanguage': 'hi',
                     'mainEntity': [{'@type': 'Question', 'name': q,
                                     'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa_hi]}
        title_hi = '%s से %s Converter — मुफ़्त Online, Sign-up नहीं, कुछ Upload नहीं होता' % (SF, ST)
        desc_hi = ('%s को %s में मुफ़्त बदलें, सीधे अपने browser में। कुछ भी upload नहीं होता — '
                   'file आपके device पर ही रहती है।' % (F, T))
        meta_hi = page_meta(title_hi, desc_hi, 'hi/' + path,
                            extra_meta='<meta name="cf-preset" content="%s>%s">' % (f, t) + pair_hreflang,
                            jsonld=[crumb_hi_ld, howto_hi_ld, faq_hi_ld])
        page_hi = replace_block(BASE, 'page:meta', meta_hi)
        page_hi = replace_block(page_hi, 'page:body', '\n'.join(body_hi))
        page_hi = page_hi.replace('<html lang="en">', '<html lang="hi">', 1)
        page_hi = page_hi.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>',
                                  '<h1>मुफ़्त %s से %s converter</h1>' % (esc(SF + (' (%s)' % F if SF != F else '')),
                                                                       esc(ST + (' (%s)' % T if ST != T else ''))))
        page_hi = page_hi.replace('<p>Free, no sign-up &mdash; pick a file, choose what it should become, download the result. Everything runs inside your browser; nothing is uploaded.</p>',
                                  '<p>%s को %s में मुफ़्त बदलें, अपने browser में, कुछ seconds में — कुछ भी कहीं upload नहीं होता।</p>' % (esc(fname), esc(tname)))
        write('hi/' + path + 'index.html', lazy_content(strip_home(page_hi)))


# ------------------------------------------------------------- hub page
hub = ['<section class="seo hub">']
hub_crumb, hub_crumb_ld = crumbs([('Home', '/'), ('All conversions', None)])
hub.append(hub_crumb)
hub.append('<p class="lead">Every conversion below has its own page with step-by-step instructions, an explanation of both '
           'formats and answers to the questions people ask. All of them run inside your browser \u2014 nothing is uploaded.</p>')
by_source = {}
for f, t in SEO_PAIRS:
    by_source.setdefault(f, []).append(t)
for group_title, fam, members in SEO.GROUPS:
    present = [m for m in members if m in by_source]
    if not present:
        continue
    hub.append('<h2 id="%s">%s</h2>' % (fam, group_title))
    for src in present:
        hub.append('<div class="hub-row"><b>From .%s</b><div class="rel">%s</div></div>' % (
            src, ''.join('<a href="/%s-to-%s/">%s to %s</a>' % (src, tt, src.upper(), tt.upper())
                         for tt in sorted(by_source[src]))))
# Hindi converter pages, linked from the hub as well as from their English
# twins and each other (crawling audit 21 Dec 2026: they had no inbound
# <a> links at all). Sorted by slug so the row is stable between builds.
if PAIR_CONTENT_HI:
    hub.append('<h2 id="hindi" lang="hi">हिंदी में conversions</h2>')
    _hi_intro = ('सारे %d conversions अब हिंदी में भी' if len(PAIR_CONTENT_HI) == len(SEO_PAIRS)
                 else 'सबसे ज़्यादा इस्तेमाल होने वाले %d conversions अब हिंदी में भी')
    hub.append(('<p lang="hi">' + _hi_intro + ' — '
                'पूरी जानकारी, सवाल-जवाब और वही मुफ़्त converter, कुछ upload नहीं होता।</p>')
               % len(PAIR_CONTENT_HI))
    hub.append('<div class="hub-row"><b lang="hi">हिंदी pages</b><div class="rel">%s</div></div>' % ''.join(
        '<a href="/hi/%s/" hreflang="hi" lang="hi">%s to %s हिंदी में</a>' % (
            s, s.split('-to-')[0].upper(), s.split('-to-')[1].upper())
        for s in sorted(PAIR_CONTENT_HI)))
# Upload-error fix pages (SEO blueprint Batch C, 6 Dec 2026): the two
# dedicated fix pages plus the exact-size pages people land on from the
# same errors, linked from the foot of the formats hub.
hub.append('<h2 id="fix">Fix a rejected upload</h2>')
hub.append('<div class="hub-row"><b>Form errors</b><div class="rel">'
           '<a href="/photo-3-5-x-4-5-cm/">Photo must be 3.5 cm \u00d7 4.5 cm</a>'
           '<a href="/encrypted-pdf-upload-error/">PDF is encrypted \u2014 upload error</a>'
           '<a href="/compress-image-to-20kb/">Compress image to 20 KB</a>'
           '<a href="/compress-image-to-50kb/">Compress image to 50 KB</a>'
           '<a href="/compress-image-to-100kb/">Compress image to 100 KB</a>'
           '<a href="/200-dpi-converter/">200 DPI converter</a>'
           '<a href="/300-dpi-converter/">300 DPI converter</a>'
           '<a href="/mask-aadhaar/">Mask Aadhaar number</a>'
           '</div></div>')
hub.append('</section>')
hub_page = replace_block(BASE, 'page:meta', page_meta(
    'Free File Converters \u2014 All %d Conversions, Nothing Uploaded' % len(SEO_PAIRS),
    'Every conversion Convert Files supports — PNG to JPG, PDF to Word, MOV to MP4 and 396 more, each with its own guide. Free, nothing uploaded.', 'formats/', jsonld=[hub_crumb_ld]))
hub_page = replace_block(hub_page, 'page:body', '\n'.join(hub))
hub_page = hub_page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>All free conversions — nothing uploaded</h1>')
hub_page = hub_page.replace('<p>Free, no sign-up &mdash; pick a file, choose what it should become, download the result. Everything runs inside your browser; nothing is uploaded.</p>',
                            '<p>%d conversions, each with its own page. Pick the one you need and convert it there.</p>' % len(SEO_PAIRS))
write('formats/index.html', lazy_content(hide_converter(strip_home(hub_page))))

# ------------------------------------------------------------- guide pages
def render_body(lines):
    out = []
    for line in lines:
        kind, text = line[:1], line[2:]
        if line.startswith('ul:'):
            out.append('<ul>' + ''.join('<li>%s</li>' % t for t in line[3:].split('|')) + '</ul>')
        elif kind == 't':
            # spec table: rows split by '||', cells by '|', first row is the header
            tbl = ['<table class="dates wide">']
            for ri, row in enumerate(text.split('||')):
                tag = 'th' if ri == 0 else 'td'
                tbl.append('<tr>' + ''.join('<%s>%s</%s>' % (tag, c, tag) for c in row.split('|')) + '</tr>')
            tbl.append('</table>')
            out.append('\n'.join(tbl))
        elif kind == 'h':
            out.append('<h2>%s</h2>' % text)
        else:
            out.append('<p>%s</p>' % text)
    return '\n'.join(out)


# ------------------------------------------------------------- blog pages
# Blog (23 Dec 2026, Yogesh approved the animated demo): the guides section
# is now the ConvertFiles Blog — /blog/ + /hi/blog/ indexes and
# /blog/<slug>/ articles, same editorial data (content/guides.json).
# Design is ours (Liquid Glass aurora, no gold): featured card, category
# chips, search, staggered card grid; articles get TOC, key takeaways,
# tool CTA, FAQ, share and related cards. Old /guides/ URLs redirect via
# REDIRECT_STUBS additions near the end of this file.
BLOG_CSS = """<style>
.blog-wrap{position:relative;max-width:1040px;margin:0 auto;padding:8px 4px 10px;overflow:visible}
.blog-aurora{position:absolute;inset:-40px -20px auto;height:420px;pointer-events:none;z-index:0;overflow:hidden;border-radius:32px}
.blog-aurora i{position:absolute;border-radius:50%;filter:blur(60px);opacity:.55;animation:blogDrift 14s ease-in-out infinite alternate}
.blog-aurora i:nth-child(1){width:340px;height:340px;left:-60px;top:-120px;background:#2dd4bf}
.blog-aurora i:nth-child(2){width:300px;height:300px;right:-40px;top:-100px;background:#8b5cf6;animation-delay:-5s}
.blog-aurora i:nth-child(3){width:240px;height:240px;left:42%;top:40px;background:#fb7185;opacity:.4;animation-delay:-9s}
@keyframes blogDrift{from{transform:translate(0,0) scale(1)}to{transform:translate(46px,30px) scale(1.14)}}
.blog-hero{position:relative;z-index:1;text-align:center;padding:34px 12px 8px}
.blog-hero h1{font-family:var(--display);font-size:clamp(34px,6vw,54px);letter-spacing:-.03em;margin:6px 0;background:linear-gradient(92deg,#0d9488,#7c3aed 55%,#e11d48);-webkit-background-clip:text;background-clip:text;color:transparent;background-size:200% 100%;animation:blogGrad 7s ease infinite}
@keyframes blogGrad{0%,100%{background-position:0 50%}50%{background-position:100% 50%}}
.blog-hero p{color:var(--ink-2);max-width:62ch;margin:0 auto;font-size:15.5px;line-height:1.65}
.blog-kicker{font-size:11.5px;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:var(--accent)}
.blog-tools{position:relative;z-index:1;display:flex;flex-direction:column;gap:14px;align-items:center;margin:22px 0 8px}
.blog-search{width:min(520px,100%);display:flex;align-items:center;gap:10px;background:color-mix(in srgb,var(--surface) 78%,transparent);backdrop-filter:blur(14px);border:1px solid var(--line);border-radius:999px;padding:11px 18px;box-shadow:var(--shadow);transition:width .35s cubic-bezier(.2,.8,.2,1),box-shadow .3s}
.blog-search:focus-within{width:min(640px,100%);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 30%,transparent),var(--shadow-lg)}
.blog-search input{flex:1;min-width:0;border:0;background:none;outline:none;font:inherit;color:var(--ink)}
.blog-chips{display:flex;flex-wrap:wrap;gap:8px;justify-content:center}
.blog-chip{border:1px solid var(--line);background:color-mix(in srgb,var(--surface) 80%,transparent);backdrop-filter:blur(10px);color:var(--ink-2);border-radius:999px;padding:7px 15px;font:inherit;font-size:13px;font-weight:700;cursor:pointer;transition:transform .2s,background .25s,color .25s}
.blog-chip:hover{transform:translateY(-2px)}
.blog-chip.on{background:linear-gradient(92deg,#0d9488,#7c3aed);color:#fff;border-color:transparent}
.blog-grid{position:relative;z-index:1;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr));gap:18px;margin-top:20px}
.blog-card{position:relative;display:flex;flex-direction:column;gap:9px;text-decoration:none;color:inherit;background:color-mix(in srgb,var(--surface) 86%,transparent);backdrop-filter:blur(16px);border:1px solid var(--line);border-radius:22px;padding:22px;box-shadow:var(--shadow);overflow:hidden;opacity:.28;transform:translateY(26px);transition:opacity .6s,transform .55s cubic-bezier(.2,.8,.2,1),box-shadow .35s}
.blog-card.in{opacity:1;transform:none}
.blog-card:hover{transform:translateY(-6px);box-shadow:0 22px 44px -18px color-mix(in srgb,var(--fam,var(--accent)) 65%,transparent)}
.blog-card::after{content:"";position:absolute;inset:0;background:linear-gradient(115deg,transparent 30%,rgba(255,255,255,.35) 48%,transparent 62%);transform:translateX(-120%);transition:transform .8s;pointer-events:none}
.blog-card:hover::after{transform:translateX(120%)}
.blog-card .cat{font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:color-mix(in srgb,var(--fam,var(--accent)) 75%,var(--ink))}
.blog-card h2,.blog-card h3{font-family:var(--display);font-size:18px;line-height:1.32;margin:0;letter-spacing:-.01em;color:var(--ink)}
.blog-card p{margin:0;color:var(--ink-2);font-size:14px;line-height:1.6;flex:1}
.blog-card .rt{font-size:12.5px;color:var(--muted);font-weight:600}
.blog-card .go{font-weight:800;font-size:13.5px;color:var(--accent)}
.blog-feat{grid-column:1/-1;padding:30px;background:linear-gradient(120deg,color-mix(in srgb,#2dd4bf 20%,var(--surface)),color-mix(in srgb,#8b5cf6 18%,var(--surface)) 60%,color-mix(in srgb,#fb7185 16%,var(--surface)))}
.blog-feat h2{font-size:clamp(22px,3.4vw,32px)}
.blog-feat p{font-size:15.5px;max-width:72ch}
.blog-badge{align-self:flex-start;background:linear-gradient(92deg,#0d9488,#7c3aed);color:#fff;font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;border-radius:999px;padding:5px 12px}
.blog-empty{display:none;text-align:center;color:var(--muted);padding:34px 10px;font-weight:600}
.blog-progress{position:fixed;top:0;left:0;height:4px;width:0;background:linear-gradient(92deg,#14b8a6,#8b5cf6,#f43f5e);z-index:80;transition:width .12s linear}
.blog-article{position:relative;z-index:1;animation:blogIn .55s cubic-bezier(.2,.8,.2,1)}
@keyframes blogIn{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:none}}
.blog-take{background:linear-gradient(120deg,color-mix(in srgb,#2dd4bf 16%,var(--surface)),color-mix(in srgb,#8b5cf6 14%,var(--surface)));border:1px solid var(--line);border-radius:18px;padding:18px 20px;margin:20px 0}
.blog-take b{display:block;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--accent);margin-bottom:6px}
.blog-take p{margin:0;color:var(--ink-2);line-height:1.65}
.blog-toc{background:color-mix(in srgb,var(--surface) 86%,transparent);backdrop-filter:blur(12px);border:1px solid var(--line);border-radius:18px;padding:16px 20px;margin:20px 0}
.blog-toc b{font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.blog-toc ol{margin:10px 0 0;padding-left:20px;display:grid;gap:6px}
.blog-toc a{color:var(--ink-2);text-decoration:none;font-weight:600;font-size:14.5px}
.blog-toc a:hover,.blog-toc a.on{color:var(--accent)}
.blog-share{display:flex;flex-wrap:wrap;gap:10px;margin:28px 0 6px}
.blog-share a{display:inline-flex;align-items:center;gap:8px;text-decoration:none;font-weight:800;font-size:13.5px;border-radius:999px;padding:10px 18px;color:#fff;transition:transform .2s}
.blog-share a:hover{transform:translateY(-2px) scale(1.03)}
.blog-share .wa{background:#128c4a}.blog-share .tg{background:#1d7fb8}
.blog-article .try{animation:blogPulse 3.2s ease-in-out infinite}
@keyframes blogPulse{0%,100%{box-shadow:0 0 0 0 color-mix(in srgb,var(--accent) 0%,transparent)}50%{box-shadow:0 0 0 7px color-mix(in srgb,var(--accent) 16%,transparent)}}
.blog-article .body table{display:block;overflow-x:auto;max-width:100%}
.blog-rel{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(260px,100%),1fr));gap:14px;margin-top:14px}
@media (prefers-reduced-motion:reduce){.blog-aurora i,.blog-hero h1,.blog-article,.blog-article .try{animation:none}.blog-card{opacity:1;transform:none;transition:none}.blog-card::after{display:none}.blog-search,.blog-chip,.blog-share a{transition:none}}
</style>"""
BLOG_JS = """<script>
(function(){
 var cards=[].slice.call(document.querySelectorAll('.blog-card'));
 if('IntersectionObserver' in window&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
  var io=new IntersectionObserver(function(es){es.forEach(function(e,i){if(e.isIntersecting){setTimeout(function(){e.target.classList.add('in')},(i%6)*70);io.unobserve(e.target)}})},{threshold:.08});
  cards.forEach(function(c){io.observe(c)});
 }else{cards.forEach(function(c){c.classList.add('in')})}
 var chips=[].slice.call(document.querySelectorAll('.blog-chip'));
 var search=document.getElementById('blog-search');
 var empty=document.getElementById('blog-empty');
 var cat='all';
 function apply(){
  var q=search?search.value.trim().toLowerCase():'';
  var shown=0;
  cards.forEach(function(c){
   var ok=(cat==='all'||c.getAttribute('data-cat')===cat)&&(!q||c.getAttribute('data-search').indexOf(q)>-1);
   c.style.display=ok?'':'none';if(ok){shown++;c.classList.add('in')}
  });
  if(empty)empty.style.display=shown?'none':'block';
 }
 chips.forEach(function(ch){ch.addEventListener('click',function(){
  chips.forEach(function(x){x.classList.remove('on')});ch.classList.add('on');
  cat=ch.getAttribute('data-cat');apply();
 })});
 if(search)search.addEventListener('input',apply);
 var bar=document.getElementById('blog-progress');
 if(bar){addEventListener('scroll',function(){
  var h=document.documentElement;var max=h.scrollHeight-h.clientHeight;
  bar.style.width=(max>0?(h.scrollTop/max)*100:0)+'%';
 },{passive:true})}
 var toc=[].slice.call(document.querySelectorAll('.blog-toc a'));
 if(toc.length&&'IntersectionObserver' in window){
  var map={};toc.forEach(function(a){map[a.getAttribute('href').slice(1)]=a});
  var io2=new IntersectionObserver(function(es){es.forEach(function(e){
   if(e.isIntersecting){toc.forEach(function(a){a.classList.remove('on')});
    var a=map[e.target.id];if(a)a.classList.add('on')}
  })},{rootMargin:'-20% 0px -70% 0px'});
  toc.forEach(function(a){var t=document.getElementById(a.getAttribute('href').slice(1));if(t)io2.observe(t)});
 }
})();
</script>"""


def blog_inject(page):
    """Blog-only CSS in <head>, blog JS before </body> (idempotent)."""
    if 'blog-aurora' not in page:
        page = page.replace('</head>', BLOG_CSS + '\n</head>', 1)
    if 'blog-progress' not in page.split('</body>')[0].split('blog-wrap')[-1]:
        page = page.replace('</body>', BLOG_JS + '\n</body>', 1)
    return page


GUIDE_BY_SLUG = {g['slug']: g for g in CONTENT['GUIDES']}

# Language pairs are two-way even when only one side records the "alt" slug:
# if guide A says alt=B, then B's pair is A as well (audit 16 Nov 2026: the
# EN heic-to-jpg guide had no alt recorded, so it shipped without hreflang
# while its Hindi twin pointed at it).
GUIDE_PAIR = {}
for _pg in CONTENT['GUIDES']:
    _po = GUIDE_BY_SLUG.get(_pg.get('alt') or '')
    if _po:
        GUIDE_PAIR[_pg['slug']] = _po
        GUIDE_PAIR[_po['slug']] = _pg


def guide_path(g):
    return ('hi/blog/%s/' if g.get('lang') == 'hi' else 'blog/%s/') % g['slug']


def hreflang_links(g):
    """<link rel=alternate> pairs when a guide exists in both languages."""
    other = GUIDE_PAIR.get(g['slug'])
    if not other:
        return ''
    en, hi = (other, g) if g.get('lang') == 'hi' else (g, other)
    return ('<link rel="alternate" hreflang="en" href="%s/%s">' % (DOMAIN, guide_path(en)) +
            '<link rel="alternate" hreflang="hi" href="%s/%s">' % (DOMAIN, guide_path(hi)) +
            '<link rel="alternate" hreflang="x-default" href="%s/%s">' % (DOMAIN, guide_path(en)))


def _blog_read_min(gd, hindi):
    words = len(re.sub(r'<[^>]+>', '', ' '.join(gd['body'])).split())
    return max(2, round(words / (180 if hindi else 200)))


for gd in CONTENT['GUIDES']:
    path = guide_path(gd)
    hindi = gd.get('lang') == 'hi'
    # TOC from the body's own h: headings; ids are stamped onto the
    # rendered <h2>s in the same order.
    _heads = [re.sub(r'<[^>]+>', '', ln[2:]).strip()
              for ln in gd['body'] if ln.startswith('h:')]
    _body_html = render_body(gd['body'])
    for _hi_i, _h in enumerate(_heads):
        _body_html = _body_html.replace(
            '<h2>%s</h2>' % _h, '<h2 id="sec-%d">%s</h2>' % (_hi_i + 1, _h), 1)
    article = ['<div class="blog-progress" id="blog-progress"></div>',
               '<div class="cat">%s</div>' % esc(gd['cat']), '<h1>%s</h1>' % esc(gd['title']),
               '<div class="meta">%s</div>' % (('%d मिनट में पढ़ें · ConvertFiles Blog · Updated Dec 2026' % _blog_read_min(gd, hindi)) if hindi else ('%d min read · ConvertFiles Blog · Updated Dec 2026' % _blog_read_min(gd, hindi))),
               '<div class="blog-take"><b>%s</b><p>%s</p></div>' % (
                   'मुख्य बातें' if hindi else 'Key takeaways', esc(gd['teaser']))]
    if _heads:
        article.append('<nav class="blog-toc"><b>%s</b><ol>%s</ol></nav>' % (
            'इस लेख में' if hindi else 'In this article',
            ''.join('<li><a href="#sec-%d">%s</a></li>' % (i + 1, esc(h))
                    for i, h in enumerate(_heads))))
    article.append('<div class="body">' + _body_html + '</div>')
    if gd.get('faq'):
        article.append('<h2>%s</h2><dl class="faq-list">%s</dl>' % (
            'आम सवाल' if hindi else 'Questions',
            ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)) for q, a in gd['faq'])))
    if gd.get('tryTool'):
        article.append('<div class="try"><span class="t">%s</span><a class="btn primary" href="/%s/">%s</a></div>'
                       % (esc(gd.get('tryLabel') or 'Try it — free, in your browser.'), gd['tryTool'], esc(tool_btn_label(gd['tryTool']))))
    elif gd.get('tryFrom'):
        article.append('<div class="try"><span class="t">%s</span><a class="btn primary" href="/%s-to-%s/">Convert .%s to .%s</a></div>'
                       % (esc(gd.get('tryLabel') or ('Try it: convert a .%s to .%s — free, in your browser.' % (gd['tryFrom'], gd['tryTo']))), gd['tryFrom'], gd['tryTo'], gd['tryFrom'], gd['tryTo']))
    for _xe in GUIDE_TO_EXAMS.get(gd['slug'], []):
        _xlang = 'hi' if hindi else 'en'
        _xname = _xe[_xlang]['name']
        if hindi:
            article.append('<div class="try"><span class="t">इसी परीक्षा की सभी तारीखें, शुल्क, form kit और आधिकारिक link — परीक्षा फॉर्म केंद्र में देखें: %s (%s)</span><a class="btn primary" href="/%s">Exam Form Centre</a></div>'
                           % (esc(_xname), esc(_xe['advt']), exam_path(_xe, 'hi')))
        else:
            article.append('<div class="try"><span class="t">Every date, the fees, the form kit and the official apply link for this exam — see the Exam Form Centre: %s (%s)</span><a class="btn primary" href="/%s">Exam Form Centre</a></div>'
                           % (esc(_xname), esc(_xe['advt']), exam_path(_xe, 'en')))
    _share_url = DOMAIN + '/' + path
    _share_txt = _urlquote(gd['title'] + ' — ' + _share_url)
    article.append('<div class="blog-share">'
                   '<a class="wa" target="_blank" rel="noopener" href="https://wa.me/?text=%s">%s</a>'
                   '<a class="tg" target="_blank" rel="noopener" href="https://t.me/share/url?url=%s&text=%s">%s</a></div>' % (
                       _share_txt, 'WhatsApp पर शेयर करें' if hindi else 'Share on WhatsApp',
                       _urlquote(_share_url), _urlquote(gd['title']),
                       'Telegram पर शेयर करें' if hindi else 'Share on Telegram'))
    # Related articles + language twin as real links (crawling audit
    # 21 Dec 2026: 12 guides were linked from their hub alone). Same
    # category first, then ring neighbours in the same-language list, so
    # every article is guaranteed peer inbound links as the list grows.
    _same_lang = [g for g in CONTENT['GUIDES']
                  if (g.get('lang') == 'hi') == hindi]
    _gi = next(i for i, g in enumerate(_same_lang) if g['slug'] == gd['slug'])
    _rel_guides, _seen_g = [], {gd['slug']}
    for _cand in ([g for g in _same_lang if g.get('cat') == gd.get('cat')]
                  + [_same_lang[(_gi + k) % len(_same_lang)] for k in (1, 2, 3)]):
        if _cand['slug'] not in _seen_g and len(_rel_guides) < 4:
            _seen_g.add(_cand['slug'])
            _rel_guides.append(_cand)
    if _rel_guides:
        article.append('<h2>%s</h2><div class="blog-rel">%s</div>' % (
            'और लेख पढ़ें' if hindi else 'More from the blog',
            ''.join('<a class="blog-card in" style="--fam:var(--f-%s)" href="/%s"><span class="cat">%s</span><h3>%s</h3><p>%s</p><span class="go">%s →</span></a>'
                    % (g['fam'], guide_path(g), esc(g['cat']), esc(g['title']),
                       esc(g['teaser']), 'पढ़ें' if hindi else 'Read more')
                    for g in _rel_guides)))
    _twin = GUIDE_PAIR.get(gd['slug'])
    if _twin:
        article.append('<p class="seo-more"><a href="/%s" hreflang="%s" lang="%s">%s</a></p>' % (
            guide_path(_twin), 'en' if hindi else 'hi',
            'en' if hindi else 'hi',
            'Read in English' if hindi else 'हिंदी में पढ़ें'))
    guides_crumb = ('ब्लॉग', '/hi/blog/') if hindi else ('Blog', '/blog/')
    _, gcrumb_ld = crumbs([('Home', '/'), guides_crumb, (gd['title'], None)])
    jsonld = [gcrumb_ld, {'@context': 'https://schema.org', '@type': 'Article', 'headline': gd['title'], 'description': gd['teaser'],
              'author': {'@type': 'Organization', 'name': 'Convert Files'}, 'publisher': {'@type': 'Organization', 'name': 'Convert Files'},
              'mainEntityOfPage': DOMAIN + '/' + path, 'image': DOMAIN + '/assets/og.png'}]
    if gd.get('faq'):
        jsonld.append({'@context': 'https://schema.org', '@type': 'FAQPage',
                       'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in gd['faq']]})
    for _extra_ld in gd.get('extra_jsonld', []):
        jsonld.append(_extra_ld)
    page = replace_block(BASE, 'page:meta', page_meta(_clip(gd.get('seo_title', gd['title']), 45) + ' · Convert Files', _clip(gd['teaser'], 155), path, kind='article',
                                                       extra_meta='<meta name="cf-guide" content="%s">' % gd['slug'] + hreflang_links(gd), jsonld=jsonld))
    if hindi:
        page = page.replace('<html lang="en">', '<html lang="hi">', 1)
    page = page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>',
                        '<p class="lede">Convert any file, right here.</p>')
    page = replace_block(page, 'page:body', '')
    # pre-render the article for crawlers; the app takes over on load
    page = page.replace('<section class="view" id="view-convert">', '<section class="view" id="view-convert" hidden>')
    page = page.replace('<section class="view" id="view-guides" hidden>', '<section class="view" id="view-guides">')
    page = page.replace('<div id="guides-list">', '<div id="guides-list" hidden>')
    page = page.replace('<article class="article" id="article" hidden></article>', '<article class="article blog-article" id="article">' + '\n'.join(article) + '</article>')
    page = page.replace('id="nav-convert" role="tab" aria-selected="true"', 'id="nav-convert" role="tab" aria-selected="false"')
    gc_html, gc_ld = crumbs([('Home', '/'), guides_crumb, (gd['title'], None)])
    page = page.replace('<article class="article blog-article" id="article">', '<article class="article blog-article" id="article">' + gc_html)
    write(path + 'index.html', blog_inject(strip_home(page)))


# ------------------------------------------------------------ blog indexes
EN_GUIDES = [g for g in CONTENT['GUIDES'] if g.get('lang') != 'hi']
HI_GUIDES = [g for g in CONTENT['GUIDES'] if g.get('lang') == 'hi']


def blog_index(hindi):
    items = HI_GUIDES if hindi else EN_GUIDES
    cats = []
    for g in items:
        if g['cat'] not in cats:
            cats.append(g['cat'])
    crumb, crumb_ld = crumbs([('Home', '/'), ('ब्लॉग' if hindi else 'Blog', None)])
    out = ['<div class="blog-wrap"><div class="blog-aurora"><i></i><i></i><i></i></div>',
           crumb,
           '<div class="blog-hero"><div class="blog-kicker">ConvertFiles Blog</div>'
           '<h1>%s</h1><p>%s</p></div>' % (
               'फ़ाइलों की हर उलझन, आसान भाषा में' if hindi else 'File problems, explained simply',
               'फोटो और PDF का साइज़, पासपोर्ट फोटो, iPhone की HEIC फोटो, प्राइवेसी — आसान हिन्दी में, बिना किसी ऐप के। सब कुछ आपके ब्राउज़र में होता है; कोई फाइल अपलोड नहीं होती।' if hindi else
               'Photo and PDF sizes, HEIC photos, privacy and the formats people wrestle with most — plain-language articles, each with the free tool that fixes it. Nothing is ever uploaded.'),
           '<div class="blog-tools"><label class="blog-search">🔍'
           '<input id="blog-search" type="search" placeholder="%s" aria-label="%s"></label>'
           '<div class="blog-chips"><button class="blog-chip on" data-cat="all">%s</button>%s</div></div>' % (
               'लेख खोजें…' if hindi else 'Search articles…',
               'लेख खोजें' if hindi else 'Search articles',
               'सभी' if hindi else 'All',
               ''.join('<button class="blog-chip" data-cat="%s">%s</button>' % (esc(c), esc(c)) for c in cats)),
           '<div class="blog-grid">']
    for i, gd in enumerate(items):
        feat = i == 0
        out.append(
            '<a class="blog-card%s" style="--fam:var(--f-%s)" data-cat="%s" data-search="%s" href="/%s">'
            '%s<span class="cat">%s</span><h2>%s</h2><p>%s</p>'
            '<span class="rt">%s · %d %s</span><span class="go">%s →</span></a>' % (
                ' blog-feat' if feat else '', gd['fam'], esc(gd['cat']),
                esc((gd['title'] + ' ' + gd['teaser'] + ' ' + gd['cat']).lower()),
                guide_path(gd),
                ('<span class="blog-badge">%s</span>' % ('सबसे नया' if hindi else 'Featured')) if feat else '',
                esc(gd['cat']), esc(gd['title']), esc(gd['teaser']),
                'Updated Dec 2026', _blog_read_min(gd, hindi),
                'मिनट में पढ़ें' if hindi else 'min read',
                'पढ़ें' if hindi else 'Read more'))
    out.append('</div><p class="blog-empty" id="blog-empty">%s</p>' % (
        'कोई लेख नहीं मिला — दूसरा शब्द आज़माएँ।' if hindi else
        'No article matches — try another word.'))
    out.append('<p class="seo-more">%s</p></div>' % (
        '<a href="/blog/">Blog in English</a> &middot; <a href="/tools/">सभी टूल</a>' if hindi else
        '<a href="/hi/blog/" lang="hi">हिन्दी में ब्लॉग पढ़ें</a>'))
    path = 'hi/blog/' if hindi else 'blog/'
    page = replace_block(BASE, 'page:meta', page_meta(
        'ConvertFiles ब्लॉग — फोटो, PDF और फाइल कन्वर्ट करने के आसान तरीके' if hindi else
        'ConvertFiles Blog — photo, PDF and file-format help without the jargon',
        'फोटो का साइज़ कम करना, PDF छोटी करना, पासपोर्ट साइज़ फोटो और HEIC को JPG में बदलना — हिन्दी में, फ्री, बिना अपलोड।' if hindi else
        'Practical articles on photo and signature sizes, compressing PDFs, HEIC photos, image formats and converting files privately — each with the free tool that does it.',
        path, jsonld=[crumb_ld],
        extra_meta='<link rel="alternate" hreflang="en" href="%s/blog/"><link rel="alternate" hreflang="hi" href="%s/hi/blog/"><link rel="alternate" hreflang="x-default" href="%s/blog/">' % (DOMAIN, DOMAIN, DOMAIN)))
    if hindi:
        page = page.replace('<html lang="en">', '<html lang="hi">', 1)
    page = replace_block(page, 'page:body', '\n'.join(out))
    page = page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>',
                        '<p class="lede">%s</p>' % ('ब्लॉग' if hindi else 'Blog'))
    page = page.replace(HERO_P, '<p>%s</p>' % (
        '%d लेख, आसान हिन्दी में।' % len(items) if hindi else
        '%d articles on the formats people ask about most.' % len(items)))
    write(path + 'index.html', blog_inject(lazy_content(hide_converter(strip_home(page)))))


blog_index(False)
blog_index(True)


# --------------------------------------------- Exam Form Centre: hubs + pages
def exam_hreflang(e):
    return ('<link rel="alternate" hreflang="en" href="%s/%s">' % (DOMAIN, exam_path(e, 'en')) +
            '<link rel="alternate" hreflang="hi" href="%s/%s">' % (DOMAIN, exam_path(e, 'hi')) +
            '<link rel="alternate" hreflang="x-default" href="%s/%s">' % (DOMAIN, exam_path(e, 'en')))


def exam_faqs(e, lang):
    c, d = e[lang], e['dates']
    hi = lang == 'hi'
    name = c['name']
    faqs = []
    _stage = exam_stage(e)
    if _stage == 'result-out':
        faqs.append(('क्या %s का result आ गया है?' % name,
                     'हाँ। Result %s को घोषित हुआ। इस पेज पर Check Result button दबाओ — वह आधिकारिक result %s पर खोलेगा।' % (dstr(d['result'], 'hi'), e['portal'])) if hi else
                    ('Has the %s result been declared?' % name,
                     'Yes. The result was declared on %s. Use the Check Result button on this page — it opens the official result on %s.' % (dstr(d['result']), e['portal'])))
    elif _stage == 'result-awaited':
        faqs.append(('%s का result कब आएगा?' % name,
                     'अभी घोषित नहीं हुआ है। Board result %s पर घोषित करेगा; आधिकारिक result link उसी दिन इस पेज पर लग जाएगा, और यह परीक्षा Exam Form Centre के Exam Results block में track हो रही है।' % e['portal']) if hi else
                    ('When will the %s result be declared?' % name,
                     'It has not been declared yet. The board will announce it on %s; the official result link is added to this page the same day, and this exam is tracked in the Exam Results block of the Exam Form Centre.' % e['portal']))
    elif hi:
        faqs.append(('%s के लिए आवेदन की आखिरी तारीख क्या है?' % name,
                     'Online फॉर्म %s को बंद होगा। शुल्क %s तक भरा जा सकता है।' % (dstr(d['apply_end'], 'hi'), dstr(d['fee_end'], 'hi'))))
    else:
        faqs.append(('What is the last date to apply for %s?' % name,
                     'The online form closes on %s. The fee can be paid till %s.' % (dstr(d['apply_end']), dstr(d['fee_end']))))
    # Posts + qualification and how-to-apply FAQs (Yogesh, 18 Dec 2026):
    # AI search sabse zyada yahi sawal uthata hai — jawab exams.json se hi.
    if e.get('posts'):
        faqs.append(('%s me kitni posts hain aur qualification kya hai?' % name,
                     'Kul %s posts hain. Qualification: %s.' % ('{:,}'.format(e['posts']), c['qual'])) if hi else
                    ('How many posts are there in %s and what is the qualification?' % name,
                     'There are %s posts in total. Qualification: %s.' % ('{:,}'.format(e['posts']), c['qual'])))
    if _stage == 'open':
        faqs.append(('%s ke liye apply kaise karein?' % name,
                     'Online apply sirf official portal %s par hota hai, last date %s hai. Is page par diye Apply Online button se seedha official form khulega — form yahan submit nahi hota.' % (e['portal'], dstr(d['apply_end'], 'hi'))) if hi else
                    ('How do I apply for %s?' % name,
                     'Apply online only on the official portal, %s, by the last date, %s. The Apply Online button on this page opens the official form directly — no form is submitted on this website.' % (e['portal'], dstr(d['apply_end']))))
    kind = e['photo_kind']
    if kind == 'live':
        faqs.append(('क्या मुझे फोटो upload करनी होगी?' if hi else 'Do I have to upload a photograph?',
                     'नहीं। इस फॉर्म में फोटो आवेदन के समय camera से live ली जाती है। Plain, हल्की background के सामने बैठो, रोशनी चेहरे पर रखो और पूरा चेहरा साफ दिखे — कोई फोटो फाइल तैयार नहीं करनी।' if hi else
                     'No. In this form the photo is captured live through the camera while you apply. Sit before a plain, light background, face the light and keep your full face clearly visible — there is no photo file to prepare.'))
    elif kind == 'upload':
        faqs.append(('फोटो और हस्ताक्षर का size क्या होना चाहिए?' if hi else 'What size should the photo and signature be?',
                     ' '.join(c['specs'][:2])))
    elif kind == 'autofetch':
        faqs.append(('क्या मुझे फोटो या हस्ताक्षर upload करने होंगे?' if hi else 'Do I have to upload a photo or signature?',
                     'नहीं। दोनों आपके PET-2025 record से auto-fetch हो जाते हैं — इस फॉर्म में कोई नया upload नहीं है।' if hi else
                     'No. Both are auto-fetched from your PET-2025 record when you apply — there is no fresh upload in this form.'))
    else:
        faqs.append(('इस फॉर्म के लिए फोटो और हस्ताक्षर के size क्या हैं?' if hi else 'What are the photo and signature sizes for this form?',
                     'विस्तृत अधिसूचना का अभी इंतज़ार है। Exact size, notice आते ही इस पेज पर update होंगे — upload से पहले size हमेशा आधिकारिक notice में ज़रूर जाँचो।' if hi else
                     'The detailed notification is still awaited. The exact sizes will be updated on this page as soon as it is published — always confirm them in the official notice before uploading.'))
    if d.get('correction_end'):
        if d.get('correction_start'):
            win = ('%s से %s तक' % (dstr(d['correction_start'], lang), dstr(d['correction_end'], lang))) if hi else \
                  ('from %s to %s' % (dstr(d['correction_start']), dstr(d['correction_end'])))
        else:
            win = ('%s तक' % dstr(d['correction_end'], 'hi')) if hi else ('till %s' % dstr(d['correction_end']))
        faqs.append(('क्या submit के बाद फॉर्म में सुधार हो सकता है?' if hi else 'Can I correct the form after submitting?',
                     ('हाँ। Correction window %s खुला रहेगा।' % win) if hi else ('Yes. The correction window runs %s.' % win)))
    for x in c.get('extra_faq', []):
        faqs.append((x['q'], x['a']))
    faqs.append(('फॉर्म आखिर में submit कहाँ होता है?' if hi else 'Where is the form finally submitted?',
                 ('सिर्फ आधिकारिक portal %s पर। Convert Files सिर्फ तैयारी में मदद करता है — तारीखें, size और फ्री टूल। इस website पर कोई फॉर्म submit नहीं होता, और Convert Files कोई सरकारी website नहीं है।' % e['portal']) if hi else
                 ('Only on the official portal, %s. Convert Files only helps you prepare — dates, sizes and free tools. No form is submitted on this website, and Convert Files is not a government website.' % e['portal'])))
    faqs.append(('क्या इस पेज की हर चीज़ फ्री है?' if hi else 'Is everything on this page free?',
                 'हाँ। Convert Files के सभी टूल और गाइड फ्री हैं, आपके browser में ही काम करते हैं और कुछ भी upload नहीं करते — आपकी फाइलें आपके device से बाहर नहीं जातीं।' if hi else
                 'Yes. Every tool and guide on Convert Files is free, works inside your browser and uploads nothing — your files never leave your device.'))
    return faqs


HUB_FAQS = {
    'en': [
        ('Where can I see all sarkari exam forms in one place?',
         'Right here. This page lists every big sarkari exam form that is open now — {count} exams at the moment — sorted by last date, with a live countdown to the next deadline at the top. The table below the cards shows every exam\u2019s last date, fee last date and correction window in one view.'),
        ('Which sarkari forms are closing this week?',
         'The cards are sorted by last date, so the forms closing soonest are always first, and the countdown at the top of this page shows the next deadline live. Each card also shows how many days are left, so you can see at a glance which forms close this week.'),
        ('Is Convert Files a government website?',
         'No. Convert Files is a free help platform. Every form is finally submitted only on the official government portal — we help you prepare: the right dates, the right file sizes, and free tools to make them.'),
        ('Will my form be submitted on this website?',
         'No — and no third-party website can submit it for you. You prepare everything here, then submit on the official portal through the apply link on each exam\u2019s page.'),
        ('Do I have to pay anything here?',
         'No. Every tool, guide and page on Convert Files is free. The application fee itself is charged by the government and is paid on the official portal.'),
        ('Are my files uploaded anywhere?',
         'No. Every tool runs inside your browser — your files never leave your device.'),
    ],
    'hi': [
        ('सभी सरकारी परीक्षा फॉर्म एक जगह कहाँ देख सकते हैं?',
         'यहीं, इसी पेज पर। यहाँ हर बड़ा सरकारी परीक्षा फॉर्म जो अभी खुला है — इस समय {count} परीक्षाएँ — अंतिम तिथि के क्रम में लगा है, और ऊपर live countdown अगले deadline तक का समय दिखाता है। Cards के नीचे वाली table में हर परीक्षा की अंतिम तिथि, शुल्क की अंतिम तिथि और correction window एक साथ दिखता है।'),
        ('इस हफ्ते कौन से सरकारी फॉर्म बंद हो रहे हैं?',
         'Cards अंतिम तिथि के क्रम में लगे हैं, इसलिए सबसे पहले बंद होने वाले फॉर्म हमेशा सबसे ऊपर रहते हैं — और पेज के ऊपर का live countdown अगला deadline दिखाता है। हर card पर यह भी दिखता है कि कितने दिन बचे हैं, तो एक नज़र में पता चल जाता है कि इस हफ्ते कौन से फॉर्म बंद हो रहे हैं।'),
        ('क्या Convert Files कोई सरकारी website है?',
         'नहीं। Convert Files एक फ्री मदद platform है। हर फॉर्म अंत में सिर्फ आधिकारिक सरकारी portal पर ही submit होता है — हम आपकी तैयारी में मदद करते हैं: सही तारीखें, सही file size, और उन्हें बनाने के फ्री टूल।'),
        ('क्या मेरा फॉर्म इसी website पर submit होगा?',
         'नहीं — और कोई भी तीसरी website आपके लिए submit नहीं कर सकती। आप सब कुछ यहाँ तैयार करो, फिर हर परीक्षा के पेज पर दिए official apply link से सरकारी portal पर submit करो।'),
        ('क्या यहाँ कुछ पैसे लगते हैं?',
         'नहीं। Convert Files के हर टूल, गाइड और पेज बिल्कुल फ्री हैं। आवेदन शुल्क सरकार लेती है और वह official portal पर ही भरा जाता है।'),
        ('क्या मेरी फाइलें कहीं upload होती हैं?',
         'नहीं। हर टूल आपके browser के अंदर ही चलता है — आपकी फाइलें आपके device से बाहर नहीं जातीं।'),
    ],
}


def _corr_value(e, lang):
    """Correction window as a short display string, or None when unannounced."""
    if e.get('no_correction'):
        return '\u0915\u094b\u0908 \u0928\u0939\u0940\u0902' if lang == 'hi' else 'None'
    d = e['dates']
    if not d.get('correction_end'):
        return None
    if d.get('correction_start'):
        return '%s \u2013 %s' % (dstr(d['correction_start'], lang), dstr(d['correction_end'], lang))
    return ('%s \u0924\u0915' % dstr(d['correction_end'], 'hi')) if lang == 'hi' else ('till %s' % dstr(d['correction_end']))


def _dedupe_words(text):
    """Drop repeated words, first occurrence wins. The hub filter checks
    each query word as a substring (js/app.js), so a word kept once matches
    exactly as before — but data-search was 31-38% of the exam/mock hub
    HTML (157 KB / 267 KB, speed audit 21 Dec 2026), much of it the same
    name/board words repeated across name + slug + tagline."""
    seen, out = set(), []
    for w in text.split():
        if w not in seen:
            seen.add(w)
            out.append(w)
    return ' '.join(out)


def _search_text(e):
    """Lowercase searchable text for the hub live filter (js/app.js reads it
    from each card's data-search): both names, advt, board, slug words, both
    taglines and the portal — so 'ntpc', 'police', 'bank', 'teacher', a board
    name or an advt number all find the right card."""
    parts = [e['en']['name'], e['hi']['name'], e['advt'], e['board_en'], e['board_hi'],
             e['slug'].replace('-', ' '), e['en']['tagline'], e['hi']['tagline'], e['portal']]
    return esc(_dedupe_words(' '.join(parts).lower()))


# Brand icons (Yogesh, 22 Dec 2026): share button par WhatsApp/Telegram
# ke asal icon + 'Share on WhatsApp' / 'Share on Telegram' text.
WA_SVG = ('<svg class="share-svg" viewBox="0 0 24 24" width="16" height="16" '
          'fill="#25D366" aria-hidden="true"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>')
TG_SVG = ('<svg class="share-svg" viewBox="0 0 24 24" width="16" height="16" '
          'fill="#229ED9" aria-hidden="true"><path d="M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z"/></svg>')


def share_btns(text, url, lang, small=False, kind='exam', slug=''):
    """WhatsApp + Telegram share buttons (Yogesh, 21 Dec 2026): user jis
    exam/mock test ko share kare, wahi page seedha khule — site ka naam
    alag se batane ki zaroorat na pade. text me URL mat jodo; WhatsApp
    text ke aakhir me url lagta hai, Telegram url alag parameter me.
    22 Dec 2026: dono par brand icon + 'Share on WhatsApp' /
    'Share on Telegram' text, card wale chhote button par bhi."""
    cls = 'btn sm' if small else 'btn'
    wa = 'https://wa.me/?text=' + _urlquote(text + '\n' + url)
    tg = ('https://t.me/share/url?url=' + _urlquote(url) +
          '&text=' + _urlquote(text))
    # data-share-* sirf GA4 share_click ginati ke liye hai (21 Dec 2026):
    # ginati SIRF owner ko GA4 me dikhegi, public page par count kabhi nahi.
    da = ' data-share-kind="%s" data-share-slug="%s"' % (esc(kind), esc(slug))
    return ('<a class="%s wa-share" href="%s" target="_blank" rel="noopener"%s '
            'data-share-channel="whatsapp">%s Share on WhatsApp</a> '
            '<a class="%s tg-share" href="%s" target="_blank" '
            'rel="noopener"%s data-share-channel="telegram">%s Share on Telegram</a>' % (
                cls, wa, da, WA_SVG, cls, tg, da, TG_SVG))

def exam_share_text(e, lang, bit):
    """Exam share text: naam + posts + last date/status + converter tool
    ki baat, taaki dost ko form ke saath photo/sign resizer bhi mile."""
    hi = lang == 'hi'
    c = e[lang]
    posts = '{:,}'.format(e['posts']) if e.get('posts') else ''
    tool = ('Photo/Signature exact KB me resize bhi yahi free hai.'
            if hi else
            'Photo/Signature resize to exact KB is free here too.')
    return '%s%s — %s\n%s' % (
        c['name'], (' (%s posts)' % posts) if posts else '', bit, tool)


WA_CHANNEL = 'https://whatsapp.com/channel/0029Vb9rTow9MF8uLafFiR0Q'
TG_CHANNEL = 'https://t.me/convertfilesin'


def channel_cta(lang, heading=True):
    """Telegram/WhatsApp channel CTA (23 Dec 2026 sangam): roz update
    wala audience hi asal kila hai — homepage aur exam page dono par
    saaf jagah, share buttons se alag (ye join hai, share nahi)."""
    hi = lang == 'hi'
    h = ('<h2>%s</h2>' % ('Roz ke exam update phone par pao' if hi else
                           'Get daily exam updates on your phone')) if heading else ''
    return ('<div class="chan-cta rv"><div>%s<p>%s</p></div>'
            '<div class="chan-btns">'
            '<a class="btn primary" href="%s" target="_blank" rel="noopener">%s %s</a>'
            '<a class="btn" href="%s" target="_blank" rel="noopener">%s %s</a>'
            '</div></div>' % (
                h,
                'Naya form, last date, admit card aur result — roz subah channel par. Free hai, spam nahi.' if hi else
                'New forms, last dates, admit cards and results — on the channel every day. Free, no spam.',
                WA_CHANNEL, WA_SVG, 'WhatsApp Channel Join Karo' if hi else 'Join WhatsApp Channel',
                TG_CHANNEL, TG_SVG, 'Telegram Channel Join Karo' if hi else 'Join Telegram Channel'))


# Hub filter facets (23 Dec 2026): qualification aur state exams.json ke
# asal text se nikale jate hain — koi naya data invent nahi hota. State
# sirf tab jab board/naam me rajya ka naam saaf dikhe; warna 'All India'.
_QUAL_RULES = [
    # 23 Dec reverify: 33/157 open exams filter me khaali the — qual text
    # ke asal shabdon (MBBS/MD, Graduation, BE/BTech bina dot, NTC, 4th
    # pass) se rules badhaye, taaki koi open exam filter me gayab na ho.
    ('10th', ('10th', 'matriculation', 'matriculate', 'secondary school',
              'class x', '4th pass', '4th standard', 'literate')),
    ('12th', ('12th', 'intermediate', 'higher secondary', '10+2', 'class xii')),
    ('diploma-iti', ('diploma', 'iti', 'polytechnic', 'ntc', 'cts',
                     'd.pharm', 'gnm', 'anm')),
    ('graduate', ('bachelor', 'graduate', 'graduation', 'b.tech', 'btech',
                  'b.e.', 'be/', 'b.sc', 'bsc', 'b.com', 'b.a.', 'degree',
                  'mbbs', 'bds', 'llb', 'advocate', 'ca (final)',
                  'chartered accountant')),
    ('pg', ('master', 'postgraduate', 'post-graduate', 'post-graduation',
            'm.tech', 'mtech', 'm.sc', 'msc', 'mba', 'pgdm', 'mca',
            'phd', 'ph.d', 'md/', 'md ', 'ms/', 'dnb', 'dm/', 'm.ch',
            ' pg ', ' pg/', 'pg (', '2-year pg')),
]
# Qual text "post-wise as per advertisement" ho to naam/tagline ke asal
# shabdon se sabse sahi bucket — guess nahi, post ka star padh kar.
_QUAL_FALLBACK = [
    ('pg', ('professor', 'faculty')),
    ('graduate', ('professional', 'manager', 'engineer', 'officer',
                  'registrar', 'librarian', 'nurse', 'midwifery',
                  'retired', 'executive', 'advisor')),
    ('12th', ('clerk',)),
    ('10th', ('mts', 'multi tasking', 'kotwal', 'revenue servant',
              'revenue sevak', 'peon', 'attendant')),
]
_STATE_NAMES = ['Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar',
                'Chhattisgarh', 'Delhi', 'Goa', 'Gujarat', 'Haryana',
                'Himachal Pradesh', 'Jammu', 'Jharkhand', 'Karnataka',
                'Kerala', 'Ladakh', 'Madhya Pradesh', 'Maharashtra',
                'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha',
                'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana',
                'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal']


def exam_facets(e):
    qual = (e['en'].get('qual') or '').lower()
    quals = [k for k, pats in _QUAL_RULES if any(x in qual for x in pats)]
    if not quals:
        hay2 = (e['en']['name'] + ' ' + (e['en'].get('tagline') or '')).lower()
        quals = [k for k, pats in _QUAL_FALLBACK
                 if any(x in hay2 for x in pats)]
    if not quals:
        quals = ['graduate']  # aakhri sahara: filter me gayab hone se behtar
    hay = (e['board_en'] + ' ' + e['en']['name']).lower()
    state = next((st for st in _STATE_NAMES if st.lower() in hay), 'All India')
    return ' '.join(quals), state



def exam_card(e, lang, mini=False):
    c = e[lang]
    hi = lang == 'hi'
    cls, st_en, st_hi = exam_status(e)
    status = st_hi if hi else st_en
    path = exam_path(e, lang)
    cells = []
    if e.get('posts'):
        cells.append(('\u0915\u0941\u0932 \u092a\u0926' if hi else 'Total posts', '{:,}'.format(e['posts'])))
    if c.get('qual'):
        cells.append(('\u092f\u094b\u0917\u094d\u092f\u0924\u093e' if hi else 'Qualification', esc(c['qual'])))
    _dl = (datetime.date.fromisoformat(e['dates']['apply_end']) - _ist_today()).days
    last = (dstr(e['dates']['apply_end'], lang) + ' \u00b7 <span class="dl%s">%s</span>'
            % (' hot' if 0 <= _dl <= 3 else '', days_left_text(e['dates']['apply_end'], lang)))
    cells.append(('\u0905\u0902\u0924\u093f\u092e \u0924\u093f\u0925\u093f' if hi else 'Last date', last))
    if c.get('fees_short'):
        cells.append(('\u0936\u0941\u0932\u094d\u0915' if hi else 'Fee', esc(c['fees_short'])))
    cv = _corr_value(e, lang)
    if cv:
        cells.append(('Correction', cv))
    grid = ''.join('<div class="ecell"><span>%s</span><b>%s</b></div>' % (k, v) for k, v in cells)
    gsl = e['guide'].get(lang)
    gbtn = ''
    if gsl and gsl in GUIDE_BY_SLUG:
        gbtn = '<a class="btn" href="/%s">%s</a>' % ((('hi/blog/%s/' if hi else 'blog/%s/') % gsl), '\u0917\u093e\u0907\u0921' if hi else 'Guide')
    tag = '' if mini else '<p>%s</p>' % esc(c['tagline'])
    # Card share icons (21 Dec 2026): bina page khole wahi exam share ho.
    # Result-out exam par share nahi (Yogesh: result par share nahi).
    sbtn = ''
    if not mini and exam_stage(e) != 'result-out':
        _bit = (('Last date: %s' % dstr(e['dates']['apply_end'], lang))
                if exam_stage(e) == 'open' else status)
        sbtn = share_btns(exam_share_text(e, lang, _bit),
                          '%s/%s' % (DOMAIN, path), lang, small=True,
                          kind='exam', slug=e['slug'])
    _fq, _fs = exam_facets(e)
    return ('<article class="ecard" data-search="%s" data-qual="%s" data-state="%s"><div class="ecard-head"><span class="advt-chip">%s</span>'
            '<span class="status-chip %s">%s</span>%s</div>'
            '<span class="cat">%s</span><h3><a href="/%s">%s</a></h3>%s'
            '<div class="ecard-grid">%s</div>'
            '<div class="ecard-foot"><a class="btn primary" href="/%s">%s</a>%s%s</div></article>'
            % (_search_text(e), esc(_fq), esc(_fs), esc(e['advt']), cls, esc(status), tags_html(e, lang), esc(e['board_hi' if hi else 'board_en']),
               path, esc(c['name']), tag, grid, path,
               '\u092a\u0942\u0930\u0940 \u091c\u093e\u0928\u0915\u093e\u0930\u0940 \u2192' if hi else 'Full details \u2192', gbtn, sbtn))


def result_card(e, lang):
    """Card for the hub's Exam Results block: a closed exam whose result is
    awaited or out. Same card family as exam_card, but the chip and cells
    speak result, not form."""
    c = e[lang]
    hi = lang == 'hi'
    out = exam_stage(e) == 'result-out'
    if out:
        cls, status = 'out', ('Result आ गया' if hi else 'Result out')
    else:
        cls, status = 'result', ('Result का इंतज़ार' if hi else 'Result awaited')
    path = exam_path(e, lang)
    cells = []
    if e.get('posts'):
        cells.append(('कुल पद' if hi else 'Total posts', '{:,}'.format(e['posts'])))
    cells.append(('फॉर्म बंद' if hi else 'Form closed', dstr(exam_closed_date(e), lang)))
    cells.append(('Result', (dstr(e['dates']['result'], lang) if e['dates'].get('result') else ('घोषित हो गया' if hi else 'Declared')) if out else ('इंतज़ार है' if hi else 'Awaited')))
    if c.get('qual'):
        cells.append(('योग्यता' if hi else 'Qualification', esc(c['qual'])))
    grid = ''.join('<div class="ecell"><span>%s</span><b>%s</b></div>' % (k, v) for k, v in cells)
    rbtn = ''
    if out and e['links'].get('result'):
        rbtn = '<a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a>' % (
            e['links']['result'], 'Result देखो ↗' if hi else 'Check Result ↗')
    return ('<article class="ecard rcard" data-search="%s"><div class="ecard-head"><span class="advt-chip">%s</span>'
            '<span class="status-chip %s">%s</span>%s</div>'
            '<span class="cat">%s</span><h3><a href="/%s">%s</a></h3>'
            '<div class="ecard-grid">%s</div>'
            '<div class="ecard-foot"><a class="btn" href="/%s">%s</a>%s</div></article>'
            % (_search_text(e), esc(e['advt']), cls, esc(status), tags_html(e, lang), esc(e['board_hi' if hi else 'board_en']),
               path, esc(c['name']), grid, path,
               'पूरी जानकारी →' if hi else 'Full details →', rbtn))


def exam_tabs(active, lang):
    """Full-width tab bar shared by the three Exam Centre pages (Variant B,
    approved by Yogesh 23 Dec 2026): Exam Forms | Results | Admit Card,
    three equal tabs spanning the whole container width (no empty space on
    the right), each with its live count badge. The active tab rides on a
    sliding gradient indicator (CSS --seg-i); the others link to their page."""
    hi = lang == 'hi'
    base = 'hi/' if hi else ''
    tabs = [('forms', '📝', 'परीक्षा फॉर्म' if hi else 'Exam Forms',
             base + 'exam-forms/', len(OPEN_EXAMS)),
            ('results', '🏆', 'Results', base + 'exam-results/', len(RESULT_ITEMS)),
            ('admit', '🎫', 'Admit Card', base + 'admit-cards/', len(ADMIT_ITEMS))]
    parts = []
    active_i = 0
    for i, (key, icon, label, path, count) in enumerate(tabs):
        inner = ('<span class="seg-ic" aria-hidden="true">%s</span>'
                 '<span class="seg-lb">%s</span>'
                 '<span class="seg-badge">%s</span>' % (icon, label, '{:,}'.format(count)))
        if key == active:
            active_i = i
            parts.append('<span class="cur" aria-current="page">%s</span>' % inner)
        else:
            parts.append('<a href="/%s">%s</a>' % (path, inner))
    return '<nav class="exam-seg" style="--seg-i:%d" aria-label="%s">%s</nav>' % (
        active_i, 'परीक्षा केंद्र के भाग' if hi else 'Exam Centre sections', ''.join(parts))


def _result_row(item, lang):
    """One compact sidebar row for a result item. Declared results link
    straight to the official result page (no intermediate page); awaited
    ones link to the exam's own page, where the link will appear."""
    hi = lang == 'hi'
    e = item.get('exam')
    if e is not None:
        name = esc(e[lang]['name'])
        if exam_stage(e) == 'result-out':
            sub = '%s · %s' % (esc(e['advt']), ('%s को घोषित' % dstr(e['dates']['result'], 'hi')) if hi and e['dates'].get('result')
                               else ('Declared on %s' % dstr(e['dates']['result'])) if e['dates'].get('result')
                               else ('घोषित हो गया' if hi else 'Declared'))
            return ('<a class="prow" href="%s" target="_blank" rel="noopener"><span class="prow-tx">'
                    '<span class="nm">%s</span><span class="sub">%s</span></span>'
                    '<span class="stag out">%s</span></a>'
                    % (e['links']['result'], name, sub, 'Result आ गया' if hi else 'Result out'))
        sub = '%s · %s %s' % (esc(e['advt']), 'फ़ॉर्म बंद' if hi else 'form closed', dstr(exam_closed_date(e), lang))
        return ('<a class="prow" href="/%s"><span class="prow-tx">'
                '<span class="nm">%s</span><span class="sub">%s</span></span>'
                '<span class="stag await">%s</span></a>'
                % (exam_path(e, lang), name, sub, 'Result का इंतज़ार' if hi else 'Result awaited'))
    n = item['notice']
    sub = esc(n.get('date') or '')
    return ('<a class="prow" href="%s" target="_blank" rel="noopener"><span class="prow-tx">'
            '<span class="nm">%s</span><span class="sub">%s</span></span>'
            '<span class="stag out">%s</span></a>'
            % (n['official_url'], esc(n['name']), sub, 'Result आ गया' if hi else 'Result out'))


def _admit_row(item, lang):
    """One compact sidebar row for an admit-card item. A card that is out
    links straight to the official download page; an expected one links to
    the exam's own page."""
    hi = lang == 'hi'
    e = item.get('exam')
    if e is not None:
        a = e.get('admit') or {}
        name = esc(e[lang]['name'])
        if a.get('status') == 'out':
            sub = '%s · %s' % (esc(e['advt']), ('%s से उपलब्ध' % dstr(a['date'], 'hi')) if hi and a.get('date')
                               else ('Available from %s' % dstr(a['date'])) if a.get('date')
                               else ('अब उपलब्ध है' if hi else 'Available now'))
            return ('<a class="prow" href="%s" target="_blank" rel="noopener"><span class="prow-tx">'
                    '<span class="nm">%s</span><span class="sub">%s</span></span>'
                    '<span class="stag out">%s</span></a>'
                    % (a['link'], name, sub, 'आ गया' if hi else 'Out now'))
        sub = esc(a.get('note_hi' if hi else 'note_en') or
                  (('अपेक्षित %s' % dstr(a['date'], 'hi')) if hi and a.get('date') else
                   ('Expected %s' % dstr(a['date'])) if a.get('date') else
                   ('जल्द अपेक्षित' if hi else 'Expected soon')))
        chip = esc(a.get('chip_hi' if hi else 'chip_en') or ('अपेक्षित' if hi else 'Expected'))
        return ('<a class="prow" href="/%s"><span class="prow-tx">'
                '<span class="nm">%s</span><span class="sub">%s</span></span>'
                '<span class="stag exp">%s</span></a>'
                % (exam_path(e, lang), name, sub, chip))
    n = item['notice']
    sub = esc(n.get('date') or '')
    return ('<a class="prow" href="%s" target="_blank" rel="noopener"><span class="prow-tx">'
            '<span class="nm">%s</span><span class="sub">%s</span></span>'
            '<span class="stag out">%s</span></a>'
            % (n['official_url'], esc(n['name']), sub, 'आ गया' if hi else 'Out now'))


def side_panel(kind, lang):
    """Hub sidebar panel (Sample 2): the 12 most relevant results or admit
    cards, with a View-all footer to the full page. The Results panel keeps
    id="exam-results" so detail-page links to /exam-forms/#exam-results
    land on it now that the old bottom block is gone."""
    hi = lang == 'hi'
    base = 'hi/' if hi else ''
    if kind == 'result':
        items, row = RESULT_ITEMS, _result_row
        title, icon, foot = ('Exam Results', '🏆', 'सभी results देखो →' if hi else 'View all results →')
        pid, foot_path = ' id="exam-results"', base + 'exam-results/'
        aria = 'Exam Results'
    else:
        items, row = ADMIT_ITEMS, _admit_row
        title, icon, foot = ('Admit Card', '🎫', 'सभी admit card देखो →' if hi else 'View all admit cards →')
        pid, foot_path = '', base + 'admit-cards/'
        aria = 'Admit Card'
    if not items:
        return ''
    return ('<div class="side-panel %s"%s role="region" aria-label="%s">'
            '<div class="panel-head"><span class="picon" aria-hidden="true">%s</span><h3>%s</h3>'
            '<span class="live">%s</span></div>%s'
            '<a class="pfoot" href="/%s">%s</a></div>'
            % ('res' if kind == 'result' else 'adm', pid, aria, icon,
               'परीक्षा परिणाम' if hi and kind == 'result' else title,
               'ताज़ा' if hi else 'Recent',
               ''.join(row(it, lang) for it in items[:12]), foot_path, foot))


def admit_card(e, lang):
    """Full-page card for /admit-cards/: our exam whose admit card is out or
    officially expected. Same card family as exam_card / result_card."""
    c = e[lang]
    hi = lang == 'hi'
    a = e.get('admit') or {}
    out = a.get('status') == 'out'
    if out:
        cls, status = 'out', ('Admit Card आ गया' if hi else 'Admit card out')
    else:
        cls = 'soon'
        status = a.get('chip_hi' if hi else 'chip_en') or ('अपेक्षित' if hi else 'Expected')
    path = exam_path(e, lang)
    cells = []
    if e.get('posts'):
        cells.append(('कुल पद' if hi else 'Total posts', '{:,}'.format(e['posts'])))
    exam_txt = e['dates'].get('exam_hi' if hi else 'exam')
    if exam_txt:
        cells.append(('परीक्षा' if hi else 'Exam', esc(exam_txt)))
    if out:
        aval = (dstr(a['date'], lang) if a.get('date') else ('अब उपलब्ध है' if hi else 'Available now'))
    else:
        aval = a.get('note_hi' if hi else 'note_en') or (dstr(a['date'], lang) if a.get('date') else ('जल्द अपेक्षित' if hi else 'Expected soon'))
    cells.append(('Admit Card', esc(aval)))
    if c.get('qual'):
        cells.append(('योग्यता' if hi else 'Qualification', esc(c['qual'])))
    grid = ''.join('<div class="ecell"><span>%s</span><b>%s</b></div>' % (k, v) for k, v in cells)
    dbtn = ''
    if out and a.get('link'):
        dbtn = '<a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a>' % (
            a['link'], 'Admit Card Download करो ↗' if hi else 'Download Admit Card ↗')
    _spot = SPOTLIGHT_ACTIVE and e['slug'] == SPOTLIGHT_SLUG
    return ('<article class="ecard acard%s" data-search="%s"><div class="ecard-head"><span class="advt-chip">%s</span>'
            '<span class="status-chip %s">%s</span>%s</div>%s'
            '<span class="cat">%s</span><h3><a href="/%s">%s</a></h3>'
            '<div class="ecard-grid">%s</div>'
            '<div class="ecard-foot"><a class="btn" href="/%s">%s</a>%s</div></article>'
            % (' spot' if _spot else '', _search_text(e), esc(e['advt']), cls, esc(status), tags_html(e, lang),
               '<p class="spot-tag">📌 Spotlight</p>' if _spot else '',
               esc(e['board_hi' if hi else 'board_en']),
               path, esc(c['name']), grid, path,
               'पूरी जानकारी →' if hi else 'Full details →', dbtn))


def notice_card(n, kind, lang):
    """Full-page card for an external scanned entry (an exam we do not
    carry). The whole card points at the official page — clicking must land
    on the result / admit-card page directly, with no stop in between."""
    hi = lang == 'hi'
    is_res = kind == 'result'
    chip = 'Result' if is_res else 'Admit Card'
    status = 'घोषित' if hi else 'Declared'
    cells = []
    if n.get('date'):
        cells.append(('तारीख़' if hi else 'Date', esc(n['date'])))
    cells.append((chip, 'आधिकारिक page पर उपलब्ध' if hi else 'Available on the official page'))
    grid = ''.join('<div class="ecell"><span>%s</span><b>%s</b></div>' % (k, v) for k, v in cells)
    btn = 'Result देखो ↗' if hi and is_res else 'Check Result ↗' if is_res else \
          'Admit Card Download करो ↗' if hi else 'Download Admit Card ↗'
    _ntag = ('Result आ गया' if hi else 'Result Out') if is_res else ('Admit Card आ गया' if hi else 'Admit Card Out')
    return ('<article class="ecard ncard" data-search="%s"><div class="ecard-head"><span class="advt-chip">%s</span>'
            '<span class="status-chip out">%s</span><span class="xtags"><span class="xtag %s">%s</span></span></div>'
            '<h3><a href="%s" target="_blank" rel="noopener">%s</a></h3>'
            '<div class="ecard-grid">%s</div>'
            '<div class="ecard-foot"><a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a></div></article>'
            % (esc(n['name'].lower()), chip, status, 'result' if is_res else 'admit', _ntag, n['official_url'], esc(n['name']),
               grid, n['official_url'], btn))


def result_pdf_search_html(e, lang):
    """Result-PDF search box (Yogesh, 4 Dec 2026): when a result is a PDF
    merit list, the candidate searches their own name / roll number /
    application number right on this page — pdf.js reads the PDF in the
    browser and reports the matching lines with page numbers. The box is
    driven by the exam's `result_pdf` field (an official PDF URL or a
    site-hosted copy under /assets/results/); with no PDF yet it renders
    a standby note, so the day the lifecycle run adds `result_pdf` the
    search switches on with no template change."""
    hi = lang == 'hi'
    pdf = e.get('result_pdf')
    head = 'Result PDF में अपना नाम / Roll Number खोजो' if hi else \
        'Search your name / roll number in the result PDF'
    if pdf:
        return ('<div class="rpdf" id="rpdf" data-pdf="%s" data-hi="%d">'
                '<h2>%s</h2>'
                '<p>%s</p>'
                '<div class="rpdf-row"><input id="rpdf-q" type="text" '
                'placeholder="%s" autocomplete="off">'
                '<button class="btn primary" id="rpdf-go" type="button">%s</button></div>'
                '<div class="rpdf-out" id="rpdf-out"></div>'
                '<p class="rpdf-note">%s <a href="%s" target="_blank" rel="noopener">%s</a></p></div>'
                % (esc(pdf), 1 if hi else 0, head,
                   'अपना नाम, roll number या application number लिखो — poori merit list PDF इसी page पर search hogi, matching lines page number ke saath dikhengi।' if hi else
                   'Type your name, roll number or application number — the full merit-list PDF is searched right on this page, and matching lines are shown with their page number.',
                   'Naam / Roll Number / Application Number' if hi else 'Name / Roll Number / Application Number',
                   'खोजो' if hi else 'Search',
                   'PDF सीधे खोलना है तो:' if hi else 'To open the PDF directly:',
                   esc(pdf), 'Result PDF (आधिकारिक)' if hi else 'Result PDF (official)'))
    return ('<div class="rpdf standby"><h2>%s</h2><p>%s</p></div>' % (
        head,
        'Result merit list PDF में आते ही तुम यहीं, इसी page पर अपना नाम / roll number search karke turant check kar sakoge — poori list download karke dhundne ki zaroorat nahi padegi।' if hi else
        'The day the result merit-list PDF is out, you will be able to search your name / roll number right here on this page and check instantly — no need to download and scan the whole list.'))


def _kb_ranges_in(text):
    """KB constraints named in a spec line, as (lo, hi) pairs in KB: a stated
    range stays a range; a lone size counts as a cap when the line words it
    as one (max / under / up to), otherwise as that exact size."""
    out = []
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(KB|MB)\s*to\s*(\d+(?:\.\d+)?)\s*(KB|MB)', text, re.I):
        f1 = 1024 if m.group(2).upper() == 'MB' else 1
        f2 = 1024 if m.group(4).upper() == 'MB' else 1
        out.append((int(float(m.group(1)) * f1), int(float(m.group(3)) * f2)))
        text = text[:m.start()] + ' ' + text[m.end():]
    ranged = list(re.finditer(r'(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(KB|MB)', text, re.I))
    for m in ranged:
        f = 1024 if m.group(3).upper() == 'MB' else 1
        out.append((int(float(m.group(1)) * f), int(float(m.group(2)) * f)))
    rest = text
    for m in reversed(ranged):
        rest = rest[:m.start()] + ' ' + rest[m.end():]
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(KB|MB)', rest, re.I):
        f = 1024 if m.group(2).upper() == 'MB' else 1
        n = int(float(m.group(1)) * f)
        before = rest[max(0, m.start() - 14):m.start()]
        out.append((0, n) if re.search(r'(max|under|up to|below|अधिकतम|से कम)\s*$', before, re.I) else (n, n))
    return out


def _spec_lines(e):
    """The exam's own photo and signature spec lines (EN text — the numbers
    are the same in every language). 'Photo and signature:' lines serve as
    both. Documents lines are the fallback when specs carry neither."""
    specs = e['en']['specs']
    photo = sign = None
    for s in specs:
        low = s.lower()
        if low.startswith('photo and signature'):
            photo = photo or s
            sign = sign or s
        elif low.startswith('photo'):
            photo = photo or s
        elif low.startswith('signature'):
            sign = sign or s
    if photo is None or sign is None:
        for s in e['en'].get('documents', []):
            low = s.lower()
            if photo is None and low.startswith('photo'):
                photo = s
            if sign is None and low.startswith('signature'):
                sign = s
    return photo, sign


def _kb_phrase(ranges):
    """A compact '20–50 KB' / 'under 1 MB' phrase for the first range."""
    if not ranges:
        return None
    lo, hi = ranges[0]

    def lab(n):
        return ('%d MB' % (n // 1024)) if n >= 1024 and n % 1024 == 0 else ('%d KB' % n)
    if lo and hi and lo != hi:
        return '%s \u2013 %s' % (lab(lo), lab(hi))
    if lo == 0 and hi:
        return 'under %s' % lab(hi)
    return lab(hi or lo)


_SPEC_INFO = {}


def exam_spec_info(e):
    """Parsed photo/signature/PDF constraints for one exam, cached — shared
    by the exam page's Quick Spec Table and the tool pages' exam blocks."""
    if e['slug'] in _SPEC_INFO:
        return _SPEC_INFO[e['slug']]
    photo, sign = _spec_lines(e)
    all_lines = e['en']['specs'] + e['en'].get('documents', [])
    info = {
        'photo_line': photo, 'sign_line': sign,
        'img_ranges': _kb_ranges_in(' '.join(x for x in (photo, sign) if x)),
        'pdf_ranges': _kb_ranges_in(' '.join(x for x in all_lines if 'pdf' in x.lower())),
        'dpi': {int(m.group(1)) for x in all_lines for m in re.finditer(r'(\d+)\s*DPI', x, re.I)},
        'dims': bool(re.search(r'\d+\s*[x×]\s*\d+\s*(px|pixels|mm)', ' '.join(x for x in (photo, sign) if x), re.I)),
    }
    _SPEC_INFO[e['slug']] = info
    return info


def quick_spec_rows(e, lang):
    """The 4-row Quick Spec Table for the top of an exam page, from the
    exam's own spec text. Rows with nothing behind them are omitted."""
    hi = lang == 'hi'
    info = exam_spec_info(e)
    rows = []
    kind = e.get('photo_kind')
    if kind == 'live':
        rows.append(('फोटो' if hi else 'Photo',
                     'Form पर live capture — कोई upload नहीं' if hi else 'Captured live on the form — no upload'))
    elif kind == 'autofetch':
        rows.append(('फोटो' if hi else 'Photo',
                     'पुराने record से auto-fetch — कोई upload नहीं' if hi else 'Auto-fetched from your earlier record — no upload'))
    else:
        p = _kb_phrase(_kb_ranges_in(info['photo_line'] or ''))
        if p:
            rows.append(('फोटो' if hi else 'Photo', p))
    s = _kb_phrase(_kb_ranges_in(info['sign_line'] or ''))
    if s:
        rows.append(('हस्ताक्षर' if hi else 'Signature', s))
    dims = []
    for line in (info['photo_line'], info['sign_line']):
        if not line:
            continue
        for m in re.finditer(r'(\d+)\s*[x×]\s*(\d+)\s*(px|pixels|mm)', line, re.I):
            d = '%s × %s %s' % (m.group(1), m.group(2), 'px' if m.group(3).lower().startswith('p') else 'mm')
            if d not in dims:
                dims.append(d)
        for m in re.finditer(r'(\d+)\s*DPI', line, re.I):
            d = '%s DPI' % m.group(1)
            if d not in dims:
                dims.append(d)
    if dims:
        rows.append(('Dimensions / DPI', ' · '.join(dims[:3])))
    fmts = []
    for line in (info['photo_line'], info['sign_line']):
        if not line:
            continue
        for f in ('JPG', 'JPEG', 'PNG'):
            if re.search(r'\b%s\b' % f, line, re.I) and f not in fmts:
                fmts.append(f)
    if fmts:
        rows.append(('Format', ' / '.join(fmts)))
    return rows


def preset_tool_btn(e, lang):
    """One direct pre-set tool button under the spec section: the exact-size
    compress-image page this exam's own photo (or signature) band maps to,
    via the same mapping the Form Kit uses."""
    hi = lang == 'hi'
    info = exam_spec_info(e)
    target = None
    if e.get('photo_kind') == 'upload' and _kb_ranges_in(info['photo_line'] or ''):
        target = ('Photo', info['photo_line'])
    elif _kb_ranges_in(info['sign_line'] or ''):
        target = ('Signature', info['sign_line'])
    if not target:
        return ''
    what, line = target
    slug = kit_tool_slug('compress-image', what, line)
    band = _kb_phrase(_kb_ranges_in(line))
    if not band:
        return ''
    if hi:
        lab = 'इस Exam के लिए %s %s में तैयार करो' % (what, band.replace('under ', ''))
        if band.startswith('under '):
            lab = 'इस Exam के लिए %s %s से कम में तैयार करो' % (what, band[6:])
    else:
        lab = 'Resize %s to %s for this Exam' % (what, band)
    return '<p class="mt-examlink"><a class="btn primary" href="/%s/">📐 %s</a></p>' % (slug, esc(lab))



def _kit_target(ranges):
    """ZIP target inside a KB band: the cap for 'under N', the middle of a
    band (20-50 -> 35) so the result cannot fall below the floor."""
    if not ranges:
        return None
    lo, hi = ranges[0]
    if not hi:
        return None
    return hi if not lo else max(lo, round((lo + hi) / 2))


def _kit_dims(line):
    """Exact pixels from a spec line: '413 x 531 px' as-is, '35 x 45 mm'
    converted at the DPI the line states (300 when it states none)."""
    if not line:
        return None
    m = re.search(r'(\d+(?:\.\d+)?)\s*[x\u00d7]\s*(\d+(?:\.\d+)?)\s*(px|pixels|mm|cm)', line, re.I)
    if not m:
        return None
    w, h, unit = float(m.group(1)), float(m.group(2)), m.group(3).lower()
    if unit.startswith('p'):
        return int(w), int(h)
    dpi_m = re.search(r'(\d+)\s*DPI', line, re.I)
    dpi = int(dpi_m.group(1)) if dpi_m else 300
    f = dpi / 25.4 * (10 if unit == 'cm' else 1)
    return round(w * f), round(h * f)


def form_kit_zip_url(e):
    """1-click Form Kit ZIP (24 Dec 2026 Build Next): the exam page sends
    its own photo/signature targets to /exam-form-kit/, so the ZIP is made
    at this exam's exact sizes. Defaults are the common 50/20 KB pair when
    the notice prints no numbers — the tool page says to check the notice."""
    info = exam_spec_info(e)
    pkb = _kit_target(_kb_ranges_in(info['photo_line'] or '')) or 50
    skb = _kit_target(_kb_ranges_in(info['sign_line'] or '')) or 20
    q = [('exam', e['en']['name'][:90]), ('pkb', pkb), ('skb', skb)]
    pd = _kit_dims(info['photo_line'])
    sd = _kit_dims(info['sign_line'])
    if pd:
        q += [('pw', pd[0]), ('ph', pd[1])]
    if sd:
        q += [('sw', sd[0]), ('sh', sd[1])]
    return '/exam-form-kit/?' + '&'.join('%s=%s' % (k, _urlquote(str(v))) for k, v in q)

_OPEN_BY_DEADLINE = None


def exams_for_tool(t):
    """Currently-open exams (nearest last date first) whose own spec text
    asks for what this tool page makes — for the 'Used in active exams'
    block. Empty when nothing can be derived honestly for the tool."""
    global _OPEN_BY_DEADLINE
    slug = t['slug']
    m = re.match(r'compress-image-to-(\d+)(kb|mb)$', slug)
    if m:
        kind, target = 'img', int(m.group(1)) * (1024 if m.group(2) == 'mb' else 1)
    elif slug == 'compress-image':
        kind, target = 'img', None
    elif re.match(r'compress-pdf-to-(\d+)(kb|mb)$', slug):
        mm = re.match(r'compress-pdf-to-(\d+)(kb|mb)$', slug)
        kind, target = 'pdf', int(mm.group(1)) * (1024 if mm.group(2) == 'mb' else 1)
    elif slug in ('compress-pdf', 'images-to-pdf'):
        kind, target = 'pdf', None
    elif slug == 'passport-photo':
        kind, target = 'photo', None
    elif slug == 'change-dpi':
        kind, target = 'dpi', None
    elif re.match(r'(\d+)-dpi-converter$', slug):
        kind, target = 'dpi', int(re.match(r'(\d+)-dpi-converter$', slug).group(1))
    elif slug in ('resize-image', 'crop-image'):
        kind, target = 'dims', None
    else:
        return []
    if _OPEN_BY_DEADLINE is None:
        _OPEN_BY_DEADLINE = sorted((e for e in EXAMS if exam_stage(e) == 'open'),
                                   key=lambda e: e['dates']['apply_end'])
    out = []
    for e in _OPEN_BY_DEADLINE:
        info = exam_spec_info(e)
        if kind == 'img':
            ok = any(lo <= target <= hi for lo, hi in info['img_ranges']) if target else bool(info['img_ranges'])
        elif kind == 'pdf':
            ok = any(lo <= target <= hi for lo, hi in info['pdf_ranges']) if target else bool(info['pdf_ranges'])
        elif kind == 'photo':
            ok = e.get('photo_kind') == 'upload' and bool(info['photo_line'])
        elif kind == 'dpi':
            ok = target in info['dpi'] if target else bool(info['dpi'])
        else:
            ok = info['dims']
        if ok:
            out.append(e)
        if len(out) >= 4:
            break
    return out


def _stamp_today():
    """'6 Dec 2026' — the build date, for 'Updated:' stamps."""
    t = _ist_today()
    return '%d %s %d' % (t.day, t.strftime('%b'), t.year)


def admit_hero(e, lang):
    """Top-of-page status badge + official download CTA for admit-card
    pages (SEO blueprint 7.1). Driven entirely by the exam's admit dict:
    while the status is 'expected', the entry's hero_en / hero_hi line
    shows (a computed line is the fallback); the day the lifecycle flips
    the status to 'out' and sets the direct link, the same block becomes
    'Admit Card OUT — Download Now' with the primary download button —
    no template change. The stamp is the build date, so every rebuild
    refreshes it."""
    a = e.get('admit') or {}
    hi = lang == 'hi'
    out = a.get('status') == 'out'
    link = a.get('link') or e['links'].get('site') or ''
    if out:
        cls = 'out'
        chip = 'Admit Card आ गया' if hi else 'Admit card out'
        line = 'Admit Card आ गया — अभी Download करो' if hi else 'Admit Card OUT — Download Now'
        btn = 'Admit Card Download करो ↗' if hi else 'Download Admit Card ↗'
    else:
        cls = 'soon'
        chip = a.get('chip_hi' if hi else 'chip_en') or ('Admit Card जल्द' if hi else 'Admit card soon')
        line = a.get('hero_hi' if hi else 'hero_en')
        if not line:
            line = (('Admit Card: Expected %s — Direct Link जल्द आ रहा है' % dstr(a['date'], 'hi')) if a.get('date') else
                    'Admit Card जल्द आ रहा है — Direct Link Coming') if hi else \
                   (('Admit Card: Expected %s — Direct Link Coming' % dstr(a['date'])) if a.get('date') else
                    'Admit Card: Expected Soon — Direct Link Coming')
        btn = 'आधिकारिक Admit Card Page →' if hi else 'Official Admit Card Page →'
    return ('<div class="admit-hero"><p class="admit-hero-line"><span class="status-chip %s">%s</span> '
            '<b>%s</b></p>'
            '<p><a class="btn primary lg" href="%s" target="_blank" rel="noopener">%s</a></p>'
            '<p class="admit-hero-meta">Updated: %s · %s: %s</p></div>'
            % (cls, esc(chip), esc(line), esc(link), btn, _stamp_today(),
               'आधिकारिक site' if hi else 'Official site', esc(e['portal'])))


def exam_hall_strip(lang):
    """Exam Hall Utility Strip (SEO blueprint 7.1): two high-contrast
    tool buttons under the download block of every admit-card page — the
    two things a candidate scrambles for the night before the exam.
    Reusable by design; not tied to any one exam."""
    hi = lang == 'hi'
    return ('<div class="hall-strip"><b>%s</b>'
            '<div class="hall-btns"><a class="btn primary" href="/passport-photo/">%s</a>'
            '<a class="btn primary" href="/mask-aadhaar/">%s</a></div>'
            '<p>%s</p></div>' % (
                'Exam Hall Utility — exam से पहले तैयार रखो' if hi else 'Exam Hall Utility — be ready before exam day',
                '📸 8-Photo A4 Print Sheet बनाओ' if hi else '📸 Make 8-Photo A4 Print Sheet',
                '🪪 Masked Aadhaar PDF बनाओ' if hi else '🪪 Create Masked Aadhaar PDF',
                '100% Browser-Based, Nothing Uploaded — file तुम्हारे device से बाहर नहीं जाती।' if hi else
                '100% Browser-Based, Nothing Uploaded — your files never leave your device.'))


def hall_docs_box(e, lang):
    """Exam-day documents checklist box. Data-driven: renders only where
    the exam entry carries an en/hi 'hall_docs' list, so any exam can
    opt in by adding the data."""
    docs = e[lang].get('hall_docs') or []
    if not docs:
        return ''
    hi = lang == 'hi'
    return ('<div class="hall-docs"><h2>%s</h2><ul>%s</ul></div>' % (
        'Exam Day Documents Checklist — ये साथ लेकर जाना है' if hi else
        'Exam-day documents checklist — carry these',
        ''.join('<li>%s</li>' % esc(x) for x in docs)))


# ------------------------------------------------------- Exam meta (short)
# Audit 22 Dec 2026, P1-3: exam titles had a 157-char median and every
# description was >170 chars, so SERPs truncated both. Titles now fit
# ~60 chars (exam name + posts, last date only when it fits) and
# descriptions ~155 chars (posts / last date / qualification). Only the
# <title> and meta description change — H1, the seedha-jawab block and
# page content are untouched. og:/twitter: reuse the same short pair
# via page_meta.
_META_DANGLING = {'&', 'and', 'or', '/', '(', '+', 'और', 'या', 'के', 'की',
                  'का', 'में', 'से', 'पर', 'with', 'for', 'of', 'the', 'a',
                  'an', 'in', 'on', 'to', 'senior', 'junior', 'deputy',
                  'physical', 'skilled', 'chief', 'general', 'special',
                  'technical', 'only', 'सीनियर', 'जूनियर', 'डिप्टी'}


def _meta_clip(text, budget):
    """Word-boundary clip (never mid-word) that also drops a dangling
    connector/adjective or an incomplete parenthetical left at the cut."""
    t = clip(text, budget)
    if not t:
        # One long slash-chained token (e.g. a qualification list):
        # cut at the last '/' inside the budget instead of giving up.
        cut = ' '.join(text.split())[:budget + 1]
        sp = cut.rfind('/')
        t = cut[:sp].rstrip(' ,;:-—') if sp > 0 else ''
    if t.count('(') > t.count(')'):
        t = t[:t.rfind('(')].rstrip(' ,;:-—&/')
    while t:
        last = t.split()[-1].strip(' ,;:-—')
        if last.lower() in _META_DANGLING:
            t = ' '.join(t.split()[:-1]).rstrip(' ,;:-—&/+')
        else:
            break
    return t.rstrip(' ,;:-—&/+')


def _short_date(iso, lang, year=True):
    """'2026-12-31' -> '31 Dec 2026' / '31 दिसंबर 2026' (meta-sized)."""
    y, m, dd = (int(x) for x in iso.split('-'))
    if lang == 'hi':
        return ('%d %s %d' % (dd, MONTHS_HI[m - 1], y)) if year else \
               ('%d %s' % (dd, MONTHS_HI[m - 1]))
    return ('%d %s %d' % (dd, MONTHS_EN[m - 1][:3], y)) if year else \
           ('%d %s' % (dd, MONTHS_EN[m - 1][:3]))


def _title_name(name, budget):
    """Exam name fitted to `budget`: a trailing '— N Posts' suffix and
    filler 'Recruitment/भर्ती' go only when the name does not fit as-is,
    then a word-boundary clip — a word is never cut in the middle."""
    n = ' '.join(name.split())
    if len(n) <= budget:
        return n
    n = re.sub(r'\s*[—–-]\s*[\d,]+\s*(?:Posts|पद)\b.*$', '', n)
    n = re.sub(r'\s+(?:Direct\s+)?(?:Recruitment|भर्ती)'
               r'(?=\s+(?:19|20)\d\d\b|\s*[—–-]|\s*$)', '', n)
    n = ' '.join(n.split())
    return n if len(n) <= budget else _meta_clip(n, budget)


def exam_meta(e, lang):
    """(title, description) for one exam page: title <=60 chars,
    description <=158 chars, EN and HI alike."""
    hi = lang == 'hi'
    c, d = e[lang], e['dates']
    stage = exam_stage(e)
    today = _ist_today().isoformat()
    # Admit-card precedence mirrors the old template (speed rule: the
    # admit label leads the title as soon as the card is out).
    label = None
    if (e.get('answer_key') or {}).get('status') == 'out' and stage != 'result-out':
        # Answer-key stage outranks the (already over) admit-card stage:
        # the live query is the key + objection deadline (UP TGT, 26 Dec).
        label = 'Answer Key'
    elif e.get('admit_page'):
        label = next((w for w in ('Admit Card', 'Hall Ticket', 'Call Letter')
                      if w in c['name']), 'Admit Card')
    elif (e.get('admit') or {}).get('status') == 'out' and stage != 'result-out':
        chip = ((e.get('admit') or {}).get('chip_en') or '').lower()
        label = ('Hall Ticket' if 'hall' in chip else
                 'City Slip' if 'city' in chip else 'Admit Card')
    posts_bit = None
    if e.get('posts'):
        posts_bit = ('{:,} पद'.format(e['posts'])) if hi else \
                    ('{:,} Posts'.format(e['posts']))
    name = ' '.join(c['name'].split())

    # ---- title: name + posts (+ last date only when it fits whole)
    if label:
        core = '' if label.lower() in name.lower() else ' ' + label
        suffix = (' — ' + posts_bit) if posts_bit else ''
        title = (name + core + suffix) if len(name + core + suffix) <= 60 \
            else _title_name(name, 60 - len(core)) + core
    elif stage == 'open':
        # The date worth showing: apply last date while applying runs,
        # the correction end once only correction is left, none after.
        if today <= d['apply_end']:
            last = (', अंतिम तिथि %s' % _short_date(d['apply_end'], lang, year=False)) if hi else \
                   (', Last Date %s' % _short_date(d['apply_end'], lang, year=False))
        elif d.get('correction_end') and today <= d['correction_end']:
            last = (', Correction %s तक' % _short_date(d['correction_end'], lang, year=False)) if hi else \
                   (', Correction Till %s' % _short_date(d['correction_end'], lang, year=False))
        else:
            last = ''
        if posts_bit:
            if last and len(name) + len(' — ' + posts_bit) + len(last) <= 60:
                title = name + ' — ' + posts_bit + last
            elif last and today <= d['apply_end']:
                # GSC Dec 2026: open pages ranking 1-2 got 0 clicks when
                # the title showed only name+posts (UKSSSC 23 imp/0 click,
                # BOB Hindi 15/0). The click reason is the deadline, so
                # when everything cannot fit, Apply Online + last date
                # outrank the posts count in the title.
                act = (' — ऑनलाइन आवेदन' if hi else ' — Apply Online') + last
                title = _title_name(name, 60 - len(act)) + act
            elif len(name) <= 60 and re.search(r'[—–-]\s*[\d,]+\s*(?:Posts|पद)\b', name):
                title = name  # posts already part of the name
            else:
                title = _title_name(name, 60 - len(' — ' + posts_bit)) + ' — ' + posts_bit
        elif last:
            suffix = ' —' + last[1:]
            title = _title_name(name, 60 - len(suffix)) + suffix
        else:
            title = _title_name(name, 60)
    else:
        # GSC Dec 2026: result-awaited pages ranking 1-2 with a bare
        # "Result" title got 0 clicks (BEL Ghaziabad 33 imp/0) — the
        # result is not out, so the title must answer the real query:
        # result kab aayega. Result-out keeps the plain label.
        if stage == 'result-out':
            core = ' Result Out'
        elif hi:
            core = ' Result कब आएगा'
        else:
            core = ' Result Kab Aayega'
        suffix = (' — ' + posts_bit) if posts_bit else ''
        if len(name + core + suffix) <= 60:
            title = name + core + suffix
        elif len(name + core) <= 60:
            title = name + core
        else:
            title = _title_name(name, 60 - len(core)) + core

    # ---- description: posts / last date / qualification
    if label:
        head = ('%s — %s आ गया है।' % (posts_bit, label)) if (posts_bit and hi) else \
               ('%s — %s is out.' % (posts_bit, label)) if posts_bit else \
               ('%s आ गया है।' % label) if hi else ('%s is out.' % label)
        tail = (' Official answer-key aur objection link — bilkul free।' if hi else
                ' Official answer-key and objection link — free.') if label == 'Answer Key' else \
               (' Official download link, exam date aur checklist — bilkul free।' if hi else
                ' Official download link, exam date and checklist — free.')
    elif stage == 'open' and today <= d['apply_end']:
        head = ('%s — ऑनलाइन फॉर्म की अंतिम तिथि %s।' % (posts_bit, _short_date(d['apply_end'], lang))) if (posts_bit and hi) else \
               ('%s — online form last date %s.' % (posts_bit, _short_date(d['apply_end'], lang))) if posts_bit else \
               ('ऑनलाइन फॉर्म की अंतिम तिथि %s।' % _short_date(d['apply_end'], lang)) if hi else \
               ('Online form last date %s.' % _short_date(d['apply_end'], lang))
        tail = (' आधिकारिक apply link और form kit — बिल्कुल फ्री।' if hi else
                ' Official apply link and form kit — free.')
    elif stage == 'open' and d.get('correction_end') and today <= d['correction_end']:
        # Apply band, correction window baki/chal raha hai — wahi date
        # aage rakho, purani last date par apply ka bulawa mat do.
        head = ('%s — आवेदन बंद, correction window %s तक।' % (posts_bit, _short_date(d['correction_end'], lang))) if (posts_bit and hi) else \
               ('%s — applications closed, correction window till %s.' % (posts_bit, _short_date(d['correction_end'], lang))) if posts_bit else \
               ('आवेदन बंद, correction window %s तक।' % _short_date(d['correction_end'], lang)) if hi else \
               ('Applications closed, correction window till %s.' % _short_date(d['correction_end'], lang))
        tail = (' आधिकारिक link और form kit — बिल्कुल फ्री।' if hi else
                ' Official link and form kit — free.')
    elif stage == 'result-out' and d.get('result'):
        head = ('%s — Result %s को घोषित।' % (posts_bit, _short_date(d['result'], lang))) if (posts_bit and hi) else \
               ('%s — result declared %s.' % (posts_bit, _short_date(d['result'], lang))) if posts_bit else \
               ('Result %s को घोषित।' % _short_date(d['result'], lang)) if hi else \
               ('Result declared %s.' % _short_date(d['result'], lang))
        tail = (' Merit list और आधिकारिक result link — बिल्कुल फ्री।' if hi else
                ' Merit list and official result link — free.')
    else:
        head = ('%s — आवेदन %s को बंद हुए, result का इंतज़ार।' % (posts_bit, _short_date(d['apply_end'], lang))) if (posts_bit and hi) else \
               ('%s — applications closed %s, result awaited.' % (posts_bit, _short_date(d['apply_end'], lang))) if posts_bit else \
               ('आवेदन %s को बंद हुए, result का इंतज़ार।' % _short_date(d['apply_end'], lang)) if hi else \
               ('Applications closed %s, result awaited.' % _short_date(d['apply_end'], lang))
        tail = (' Result update और आधिकारिक link — बिल्कुल फ्री।' if hi else
                ' Result updates and official link — free.')
    desc = head
    qual = ' '.join((c.get('qual') or '').split())
    if qual:
        qlabel = ' योग्यता: ' if hi else ' Qualification: '
        budget = 158 - len(head) - len(tail) - len(qlabel) - 1
        if budget >= 25:
            q = _meta_clip(qual, budget)
            if q and len(q) < len(qual) and ';' in q and \
                    len(q.rsplit(';', 1)[1].strip()) < 25:
                # A clipped-off '; final-year' stub reads as a fragment;
                # the complete first clause alone is cleaner.
                q = q.rsplit(';', 1)[0].rstrip(' ,;:-—')
            if q:
                desc = head + qlabel + q + ('।' if hi else '.')
    desc += tail
    return title, (_meta_clip(desc, 158) if len(desc) > 158 else desc)


def exam_detail(e, lang):
    c, d = e[lang], e['dates']
    hi = lang == 'hi'
    path = exam_path(e, lang)
    cls, st_en, st_hi = exam_status(e)
    status = st_hi if hi else st_en
    _stage = exam_stage(e)
    if _stage == 'result-awaited':
        cls, status = 'result', ('Result का इंतज़ार' if hi else 'Result awaited')
    elif _stage == 'result-out':
        cls, status = 'out', ('Result आ गया' if hi else 'Result out')
    _admit = e.get('admit') or {}
    _akey = e.get('answer_key') or {}
    if _akey.get('status') == 'out' and _stage != 'result-out':
        cls, status = 'out', ('Answer Key आ गई' if hi else 'Answer key out')
    elif _admit.get('status') == 'out':
        cls, status = 'out', ('Admit Card आ गया' if hi else 'Admit card out')
    elif _admit.get('status') == 'expected':
        cls = 'soon'
        status = _admit.get('chip_hi' if hi else 'chip_en') or ('Admit Card जल्द' if hi else 'Admit card soon')
    hub_name = 'परीक्षा फॉर्म केंद्र' if hi else 'Exam Form Centre'
    hub_path = 'hi/exam-forms/' if hi else 'exam-forms/'
    crumb_html, crumb_ld = crumbs([('Home', '/'), (hub_name, '/' + hub_path), (c['name'], None)])
    body = ['<section class="seo exam">', crumb_html]
    body.append('<p class="lead">%s</p>' % esc(c['tagline']))
    body.append('<p class="status-row"><span class="status-chip %s">%s</span>%s</p>' % (cls, esc(status), tags_html(e, lang)))
    # Quick-answer block (Yogesh, 18 Dec 2026): seedha jawab pehle — exam
    # naam, posts, last date/status, qualification aur official link 3-4
    # line me, taaki AI search (ChatGPT/Perplexity) aur jaldi me aaya
    # aspirant dono turant sahi jawab utha saken. Facts sirf exams.json se.
    _posts_txt = ('{:,}'.format(e['posts'])) if e.get('posts') else None
    if _akey.get('status') == 'out' and _akey.get('link') and _stage != 'result-out':
        _qa = ('<b>Seedha jawab:</b> %s ki provisional Answer Key aa gayi hai%s. Qualification: %s. '
               'Objection sirf official portal par: <a href="%s" target="_blank" rel="noopener">official answer-key / objection link</a>.' % (
                   esc(c['name']), (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), _akey['link'])) if hi else \
              ('<b>Quick answer:</b> The %s provisional Answer Key is out%s. Qualification: %s. '
               'Raise objections only on the official portal: <a href="%s" target="_blank" rel="noopener">official answer-key / objection link</a>.' % (
                   esc(c['name']), (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), _akey['link']))
    elif _admit.get('status') == 'out' and _admit.get('link'):
        _qa = ('<b>Seedha jawab:</b> %s ka Admit Card aa gaya hai%s. Qualification: %s. '
               'Admit card sirf official site se download karo: <a href="%s" target="_blank" rel="noopener">official download link</a>.' % (
                   esc(c['name']), (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), _admit['link'])) if hi else \
              ('<b>Quick answer:</b> The %s Admit Card is out%s. Qualification: %s. '
               'Download it only from the official site: <a href="%s" target="_blank" rel="noopener">official download link</a>.' % (
                   esc(c['name']), (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), _admit['link']))
    elif _stage == 'result-out':
        _qa = ('<b>Seedha jawab:</b> %s ka Result aa gaya hai%s%s. Qualification: %s. '
               'Result sirf official site par dekho: <a href="%s" target="_blank" rel="noopener">official result link</a>.' % (
                   esc(c['name']), (' (%s ko ghoshit)' % dstr(d['result'], 'hi')) if d.get('result') else '',
                   (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), e['links']['result'])) if hi else \
              ('<b>Quick answer:</b> The %s Result is out%s%s. Qualification: %s. '
               'Check it only on the official site: <a href="%s" target="_blank" rel="noopener">official result link</a>.' % (
                   esc(c['name']), (' (declared on %s)' % dstr(d['result'])) if d.get('result') else '',
                   (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), e['links']['result']))
    elif _stage == 'result-awaited':
        _qa = ('<b>Seedha jawab:</b> %s ke form band ho chuke hain (last date %s thi)%s. Qualification: %s. '
               'Result ka intezaar hai — aate hi official link isi page par lagega. Official site: <a href="%s" target="_blank" rel="noopener">%s</a>.' % (
                   esc(c['name']), dstr(d['apply_end'], 'hi'),
                   (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), e['links']['site'], esc(e['portal']))) if hi else \
              ('<b>Quick answer:</b> Applications for %s are closed (last date was %s)%s. Qualification: %s. '
               'The result is awaited — the official link will be added to this page the day it is declared. Official site: <a href="%s" target="_blank" rel="noopener">%s</a>.' % (
                   esc(c['name']), dstr(d['apply_end']),
                   (' — %s posts' % _posts_txt) if _posts_txt else '',
                   esc(c['qual']), e['links']['site'], esc(e['portal'])))
    else:
        _qa = ('<b>Seedha jawab:</b> %s me %s posts hain, apply karne ki last date %s hai. Qualification: %s. '
               'Form sirf official portal par bharo: <a href="%s" target="_blank" rel="noopener">Apply Online — %s</a>.' % (
                   esc(c['name']), _posts_txt or '—', dstr(d['apply_end'], 'hi'),
                   esc(c['qual']), e['links']['apply'], esc(e['portal']))) if hi else \
              ('<b>Quick answer:</b> %s has %s posts and the last date to apply is %s. Qualification: %s. '
               'Apply only on the official portal: <a href="%s" target="_blank" rel="noopener">Apply Online — %s</a>.' % (
                   esc(c['name']), _posts_txt or '—', dstr(d['apply_end']),
                   esc(c['qual']), e['links']['apply'], esc(e['portal'])))
    body.append('<div class="quick-answer">%s</div>' % _qa)
    # WhatsApp share (Yogesh, 18 Dec 2026): aspirant apne group me bhejta
    # hai — wahi sabse tez viral raasta hai. Text pehle se bhara: exam
    # naam + posts + last date/status + is page ka URL.
    if _akey.get('status') == 'out' and _stage != 'result-out':
        _share_bit = 'Answer Key aa gayi hai' if hi else 'Answer Key is out'
    elif _admit.get('status') == 'out':
        _share_bit = 'Admit Card aa gaya hai' if hi else 'Admit Card is out'
    elif _stage == 'result-out':
        _share_bit = 'Result aa gaya hai' if hi else 'Result is out'
    elif _stage == 'result-awaited':
        _share_bit = 'Result ka intezaar hai' if hi else 'Result awaited'
    else:
        _share_bit = ('Last date: %s' % dstr(d['apply_end'], 'hi')) if hi else ('Last date: %s' % dstr(d['apply_end']))
    _share_text = exam_share_text(e, lang, _share_bit)
    # Language twin as a real <a> link, not only the hreflang <link> tag
    # (crawling audit 21 Dec 2026: Hindi exam pages sat at crawl depth 4-5
    # because nothing linked to them except the Hindi hub, itself reached
    # only through the JS language picker).
    # WhatsApp + Telegram share (21 Dec 2026); result-out page par share
    # nahi (Yogesh: result par share button nahi chahiye).
    _share_btns = ('' if _stage == 'result-out' else
                   share_btns(_share_text, '%s/%s' % (DOMAIN, path), lang, kind='exam', slug=e['slug']) + ' ')
    body.append('<p class="share-row">%s'
                '<a class="btn" href="/%s" hreflang="%s" lang="%s">%s</a></p>' % (
                    _share_btns,
                    exam_path(e, 'en' if hi else 'hi'),
                    'en' if hi else 'hi', 'en' if hi else 'hi',
                    'Read in English' if hi else 'हिंदी में पढ़ो'))
    # Unified Form Kit box (Yogesh, 23 Dec 2026 sangam): photo/signature
    # size + exact-KB tool + mock test + official apply — ek hi jagah,
    # page ke upar, taaki aspirant ko poora kaam ek box me mile.
    if _stage == 'open':
        _kit_items = []
        _spec_txt = ' '.join(c.get('specs', [])[:2])
        _pb = preset_tool_btn(e, lang)
        _kit_items.append('<div class="form-kit-item"><b>%s</b><p>%s</p>%s</div>' % (
            '📐 Photo & Signature Size' if not hi else '📐 फोटो और हस्ताक्षर Size',
            esc(_spec_txt) if _spec_txt else ('Exact size official notice me dekho.' if hi else 'Check the exact size in the official notice.'),
            _pb or '<a class="btn" href="/compress-image/">%s</a>' % ('Photo exact KB me resize karo' if hi else 'Resize photo to exact KB')))
        _kit_items.append('<div class="form-kit-item"><b>%s</b><p>%s</p>'
                          '<a class="btn primary" href="%s">%s</a></div>' % (
                              '🧰 1-Click Form Kit ZIP',
                              'Photo + signature ek saath is exam ke exact size par, ek ZIP me checklist ke saath.' if hi else
                              'Photo + signature together at this exam\u2019s exact size, one ZIP with a checklist.',
                              esc(form_kit_zip_url(e)),
                              'Form Kit ZIP banao — free' if hi else 'Make my Form Kit ZIP — free'))
        _tf2 = 'mock' if (e.get('mock') and e['mock'] in MOCK_BY_SLUG) else \
            ('model' if (e.get('model') and e['model'] in MOCK_BY_SLUG) else None)
        if _tf2:
            _kit_items.append('<div class="form-kit-item"><b>🎯 Mock Test</b><p>%s</p>'
                              '<a class="btn" href="/mock-tests/%s/">%s</a></div>' % (
                                  'Isi exam ka free test — timer aur instant result ke saath.' if hi else
                                  'Free test of this exam — with timer and instant result.',
                                  e[_tf2], 'Test shuru karo' if hi else 'Start test'))
        _gsl = e['guide'].get(lang)
        if _gsl and _gsl in GUIDE_BY_SLUG:
            _kit_items.append('<div class="form-kit-item"><b>📚 %s</b><p>%s</p>'
                              '<a class="btn" href="/%s">%s</a></div>' % (
                                  'Blog Guide' if not hi else 'ब्लॉग Guide',
                                  esc(GUIDE_BY_SLUG[_gsl]['teaser']),
                                  ('hi/blog/%s/' if hi else 'blog/%s/') % _gsl,
                                  'Guide padho' if hi else 'Read the guide'))
        _kit_items.append('<div class="form-kit-item"><b>✅ %s</b><p>%s</p>'
                          '<a class="btn primary" href="%s" target="_blank" rel="noopener">%s — %s ↗</a></div>' % (
                              'Official Apply' if not hi else 'आधिकारिक Apply',
                              ('Last date %s. Form sirf official portal par submit hota hai.' % dstr(d['apply_end'], 'hi')) if hi else
                              ('Last date %s. The form is submitted only on the official portal.' % dstr(d['apply_end'])),
                              e['links']['apply'],
                              'Apply Online' if not hi else 'ऑनलाइन आवेदन करो', esc(e['portal'])))
        body.append('<div class="form-kit rv"><h2>%s</h2><p>%s</p>'
                    '<div class="form-kit-grid">%s</div>'
                    '<p class="mt-small">%s <a href="/%ssecurity.html">%s</a></p></div>' % (
                        'Form Kit — sab kuch ek jagah, free' if hi else 'Form Kit — everything in one place, free',
                        'Photo, signature, mock test aur official apply — is exam ka poora saathi, bina upload, bina sign-up.' if hi else
                        'Photo, signature, mock test and the official apply link — this exam\u2019s complete companion, no upload, no sign-up.',
                        ''.join(_kit_items),
                        'Tumhari file upload hi nahi hoti — sab browser me banta hai.' if hi else
                        'Your file is never uploaded — everything is made in your browser.',
                        'hi/' if hi else '',
                        'Security page dekho' if hi else 'See the security page'))
    if e.get('admit_page') and _admit:
        # Admit-card pages lead with the download block (blueprint 7.1):
        # status badge + official CTA, the exam-hall utility strip and,
        # where the data exists, the exam-day documents checklist.
        body.append(admit_hero(e, lang))
        body.append(exam_hall_strip(lang))
        _hd = hall_docs_box(e, lang)
        if _hd:
            body.append(_hd)
    facts = []
    if e.get('posts'):
        facts.append(('कुल पद' if hi else 'Posts', '{:,}'.format(e['posts'])))
    facts.append(('अंतिम तिथि' if hi else 'Last date', dstr(d['apply_end'], lang)))
    facts.append(('शुल्क की अंतिम तिथि' if hi else 'Fee last date', dstr(d['fee_end'], lang)))
    facts.append(('विज्ञापन' if hi else 'Advertisement', e['advt']))
    body.append('<div class="facts">' + ''.join('<div class="fact"><span>%s</span><b>%s</b></div>' % (esc(k), esc(v)) for k, v in facts) + '</div>')
    _qs = quick_spec_rows(e, lang)
    if _qs:
        body.append('<h2>%s</h2><table class="dates">%s</table>' % (
            'Quick Specs — फोटो और हस्ताक्षर' if hi else 'Quick specs — photo & signature',
            ''.join('<tr><th>%s</th><td>%s</td></tr>' % (esc(k), esc(v)) for k, v in _qs)))
    if e.get('note_hi' if hi else 'note_en'):
        body.append('<p class="exam-note"><b>%s</b> %s</p>' % ('ध्यान दो:' if hi else 'Check first:', esc(e['note_hi' if hi else 'note_en'])))
    if _admit:
        _a_out = _admit.get('status') == 'out'
        _ap = ['<b>%s</b>' % (('Admit Card आ गया' if hi else 'Admit card out') if _a_out else
                              ('Admit Card — ' + (_admit.get('chip_hi' if hi else 'chip_en') or 'जल्द आएगा')) if hi else
                              ('Admit card — ' + (_admit.get('chip_en') or 'expected soon')))]
        _a_note = _admit.get('note_hi' if hi else 'note_en')
        if _a_note:
            _ap.append('<p>%s</p>' % esc(_a_note))
        if _admit.get('date'):
            _ap.append('<p><b>%s:</b> %s</p>' % ('तारीख़' if hi else ('Released' if _a_out else 'Expected'),
                                                 dstr(_admit['date'], lang)))
        # Admit-card pages carry the CTA in the top download block
        # (admit_hero) — the panel below keeps the note, date and the
        # all-cards link, without repeating the same button.
        if _a_out and _admit.get('link'):
            if not e.get('admit_page'):
                _ap.append('<p><a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a></p>' % (
                    _admit['link'], 'Admit Card Download करो ↗' if hi else 'Download Admit Card ↗'))
        elif _admit.get('link'):
            if not e.get('admit_page'):
                _ap.append('<p><a class="btn" href="%s" target="_blank" rel="noopener">%s</a></p>' % (
                    _admit['link'], 'आधिकारिक Admit Card Page →' if hi else 'Official Admit Card Page →'))
        _ap.append('<p><a href="/%sadmit-cards/">%s</a></p>' % (
            'hi/' if hi else '', 'सभी Admit Cards देखो →' if hi else 'See all Admit Cards →'))
        body.append('<div class="result-panel admit">%s</div>' % ''.join(_ap))
        if _a_out:
            body.append('<p>🧾 <a href="/merge-pdf/">%s</a> — %s</p>' % (
                'Admit Card + ID Proof को एक PDF मे Merge करो' if hi else 'Merge Admit Card + ID Proof into 1 PDF',
                'कई centres दोनों साथ मांगते हैं — एक ही PDF तैयार रखो, free, browser मे ही बनता है।' if hi else
                'Many centres ask for both together — keep one ready PDF, free, made in your browser.'))
    if _akey.get('status') == 'out' and _stage != 'result-out':
        _kp = ['<b>%s</b>' % ('Provisional Answer Key आ गई' if hi else 'Provisional answer key out')]
        _k_note = _akey.get('note_hi' if hi else 'note_en')
        if _k_note:
            _kp.append('<p>%s</p>' % esc(_k_note))
        if _akey.get('date'):
            _kp.append('<p><b>%s:</b> %s</p>' % ('जारी' if hi else 'Released',
                                                 dstr(_akey['date'], lang)))
        if _akey.get('objection_end'):
            _kp.append('<p><b>%s:</b> %s</p>' % ('Objection की अंतिम तिथि' if hi else 'Objection last date',
                                                 esc(_akey['objection_end'])))
        if _akey.get('link'):
            _kp.append('<p><a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a></p>' % (
                _akey['link'], 'Answer Key देखो / Objection करो (आधिकारिक) ↗' if hi else
                'Check Answer Key / Raise Objection (official) ↗'))
        if _akey.get('notice'):
            _kp.append('<p><a href="%s" target="_blank" rel="noopener">%s</a></p>' % (
                _akey['notice'], 'आधिकारिक notice (PDF) →' if hi else 'Official notice (PDF) →'))
        body.append('<div class="result-panel out">%s</div>' % ''.join(_kp))
    if _stage == 'result-awaited':
        _rp = ['<b>%s</b>' % ('Result का इंतज़ार' if hi else 'Result awaited')]
        _rp.append('<p>%s</p>' % (
            'आवेदन बंद हो गए हैं — result की प्रतीक्षा है। Result यहाँ आधिकारिक website से link किया जाएगा।' if hi else
            'Applications closed — result awaited. The result will be linked here from the official website.'))
        _exp = e.get('result_expected') or {}
        if _exp.get('hi' if hi else 'en'):
            _rp.append('<p><b>%s:</b> %s</p>' % ('Expected' if not hi else 'Expected (अनुमान)',
                                                 esc(_exp['hi' if hi else 'en'])))
        if e['links'].get('result'):
            _rp.append('<p><a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a></p>' % (
                e['links']['result'],
                'Result यहीं आएगा — Official Result Page →' if hi else
                'The result will appear here — Official Result Page →'))
        _rp.append('<p><a href="/%s#exam-results">%s</a></p>' % (
            hub_path, 'सभी Exam Results देखो →' if hi else 'See all Exam Results →'))
        body.append('<div class="result-panel">%s</div>' % ''.join(_rp))
        body.append('<p>📄 <a href="/images-to-pdf/">%s</a> — %s</p>' % (
            'Scorecard का Screenshot PDF बनाओ' if hi else 'Convert Scorecard Screenshot to PDF',
            'Result आते ही scorecard का screenshot PDF बनाकर रख लो — free, browser मे ही।' if hi else
            'When the result lands, turn the scorecard screenshot into a PDF and keep it safe — free, in your browser.'))
        body.append(result_pdf_search_html(e, lang))
    elif _stage == 'result-out':
        # result_note_en/hi carries the shortlist counts, cut-offs and the
        # extra list PDFs (List-2/3/4) — it was stored but never rendered
        # (found 26 Dec 2026, SSC GD Lists I/III/IV invisible). Render it
        # with its plain-text URLs linkified.
        _rnote = e.get('result_note_hi' if hi else 'result_note_en') or ''
        _rnote_html = ('<p>%s</p>' % re.sub(
            r'https?://[^\s)]+',
            lambda m: '<a href="%s" target="_blank" rel="noopener">%s</a>' % (m.group(0), m.group(0)),
            esc(_rnote))) if _rnote else ''
        body.append('<div class="result-panel out"><b>%s</b><p>%s</p>%s<p><a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a></p></div>' % (
            'Result घोषित हो गया' if hi else 'Result declared',
            (('Result %s को घोषित हुआ।' % dstr(d['result'], 'hi')) if d.get('result') else 'Result घोषित हो गया है।') if hi else
            (('The result was declared on %s.' % dstr(d['result'])) if d.get('result') else 'The result has been declared.'),
            _rnote_html,
            e['links']['result'], 'Result देखो (आधिकारिक)' if hi else 'Check Result (official)'))
        body.append('<p>📄 <a href="/images-to-pdf/">%s</a> — %s</p>' % (
            'Scorecard का Screenshot PDF बनाओ' if hi else 'Convert Scorecard Screenshot to PDF',
            'Scorecard का screenshot PDF बनाकर रख लो — counselling और document verification मे काम आएगा, free।' if hi else
            'Turn the scorecard screenshot into a PDF and keep it safe — you will need it for counselling and document verification. Free.'))
        body.append(result_pdf_search_html(e, lang))
    rows = [('फॉर्म शुरू' if hi else 'Form opens', dstr(d['apply_start'], lang)),
            ('आवेदन की अंतिम तिथि' if hi else 'Last date to apply', dstr(d['apply_end'], lang)),
            ('शुल्क भुगतान की अंतिम तिथि' if hi else 'Last date for fee payment', dstr(d['fee_end'], lang))]
    if e.get('no_correction'):
        rows.append(('Correction window', 'कोई नहीं — final submission के बाद कोई बदलाव नहीं होगा' if hi else 'None — no changes are allowed after final submission'))
    elif d.get('correction_end'):
        if d.get('correction_start'):
            cv = '%s \u2013 %s' % (dstr(d['correction_start'], lang), dstr(d['correction_end'], lang))
        else:
            cv = ('%s तक' % dstr(d['correction_end'], 'hi')) if hi else ('till %s' % dstr(d['correction_end']))
        rows.append(('Correction window', cv))
    exam_txt = d.get('exam_hi' if hi else 'exam') or ('अभी घोषित नहीं — घोषित होते ही यहाँ update होगा' if hi else 'To be announced — updated here as soon as it is')
    rows.append(('परीक्षा तिथि' if hi else 'Exam date', exam_txt))
    if _stage == 'result-out':
        _result_txt = (('%s को घोषित — नीचे Check Result button से देखो' % dstr(d['result'], 'hi')) if d.get('result') else 'घोषित हो गया — नीचे Check Result button से देखो') if hi else \
                      (('Declared on %s — see the Check Result button below' % dstr(d['result'])) if d.get('result') else 'Declared — see the Check Result button below')
    elif _stage == 'result-awaited':
        _result_txt = 'अभी घोषित नहीं — आते ही आधिकारिक link यहाँ लगेगा' if hi else \
                      'Not declared yet — the official link will be added here the day it is'
        _exp2 = (e.get('result_expected') or {}).get('hi' if hi else 'en')
        if _exp2:
            _result_txt += ' · Expected: %s' % _exp2
    else:
        _result_txt = 'अभी घोषित नहीं — आते ही यहाँ update होगा' if hi else 'Not declared yet — updated here as soon as it is'
    rows.append(('परिणाम (Result)' if hi else 'Result', _result_txt))
    body.append('<h2>%s</h2><table class="dates">%s</table>' % ('महत्वपूर्ण तिथियाँ' if hi else 'Important dates',
                ''.join('<tr><th>%s</th><td>%s</td></tr>' % (esc(k), esc(v)) for k, v in rows)))
    body.append('<h2>%s</h2><ul>%s</ul>' % ('पात्रता और शुल्क' if hi else 'Eligibility & fees',
                ''.join('<li>%s</li>' % esc(x) for x in c['eligibility'] + c.get('fees', []))))
    body.append(age_calc_html(e, lang))
    body.append('<h2>%s</h2><ul>%s</ul>' % ('फोटो और हस्ताक्षर — क्या चाहिए' if hi else 'Photo & signature — what the form asks',
                ''.join('<li>%s</li>' % esc(x) for x in c['specs'])))
    if _stage == 'open':
        _pb = preset_tool_btn(e, lang)
        if _pb:
            body.append(_pb)
    if c.get('dos') or c.get('donts'):
        dd = []
        if c.get('dos'):
            dd.append('<div class="dd-col do"><h3>%s</h3><ul>%s</ul></div>' % (
                'यह करो' if hi else 'Do this', ''.join('<li>%s</li>' % esc(x) for x in c['dos'])))
        if c.get('donts'):
            dd.append('<div class="dd-col dont"><h3>%s</h3><ul>%s</ul></div>' % (
                'यह मत करो' if hi else 'Avoid this', ''.join('<li>%s</li>' % esc(x) for x in c['donts'])))
        body.append('<h2>%s</h2><div class="dd">%s</div>' % (
            'फोटो और हस्ताक्षर — क्या करें, क्या न करें' if hi else 'Photo & signature — do\u2019s and don\u2019ts', ''.join(dd)))
    if c.get('checklist'):
        body.append('<h2>%s</h2><ul class="check-list">%s</ul>' % (
            'तैयारी Checklist — ये सब तैयार रखो' if hi else 'Taiyaari checklist — keep these ready',
            ''.join('<li>%s</li>' % esc(x) for x in c['checklist'])))
    if c.get('documents'):
        body.append('<h2>%s</h2><ul>%s</ul>' % (
            'दस्तावेज़ जो लगेंगे' if hi else 'Documents you will need',
            ''.join('<li>%s</li>' % esc(x) for x in c['documents'])))
    # Exam pages carry NO paper downloads (Yogesh, 2 Dec 2026). The page gets
    # one slim button that opens that exam's own test page directly, ready to
    # start — the PYQ test when the exam has one, otherwise its Sample
    # (Model) test. Below it, the exam's full papers list (Yogesh, 3 Dec
    # 2026): every Sample Paper of this exam (target 5–10 per exam), each
    # running the same way — same pattern, timing and negative marking.
    _tf = 'mock' if (e.get('mock') and e['mock'] in MOCK_BY_SLUG) else \
        ('model' if (e.get('model') and e['model'] in MOCK_BY_SLUG) else None)
    if _tf:
        _mt = MOCK_BY_SLUG[e[_tf]]
        _lab = ('PYQ Mock Test' if _tf == 'mock' else 'Sample Mock Test')
        body.append('<p class="mt-examlink"><a class="btn primary" href="/mock-tests/%s/">🎯 %s — %s</a></p>' % (
            _mt['slug'], _lab,
            'शुरू करो · Free' if hi else 'Start · Free'))
    # Papers list (Yogesh, 3 Dec 2026): every test of THIS exam from
    # mocktests.json (grouped by exam_slug) — PYQ first, then its Sample
    # Papers in order, each a card with the exam's own timing/negative.
    _papers = [m for m in MOCKTESTS if m.get('exam_slug') == e['slug']]
    if _papers:
        _papers = sorted(_papers, key=lambda m: 0 if m.get('kind') != 'model' else 1)
        _pcards = []
        _pno = 0
        for _pm in _papers:
            _pnq = len(load_json(_pm['data'][:-5]))
            if _pm.get('kind') == 'model':
                _pno += 1
                _ptitle = ('Sample Paper %d' % _pno) if not hi else ('सैंपल Paper %d' % _pno)
                _pchip = 'MODEL · Sample Paper'
            else:
                _ptitle = 'Previous Year Paper (PYQ)' if not hi else 'पिछले साल का Paper (PYQ)'
                _pchip = 'PYQ · Previous Year Paper'
            _pcards.append('<div class="kitcard"><span class="cat">%s</span><h3>%s</h3>'
                           '<p>%d %s · %d min · Negative −%s · Free</p>'
                           '<a class="btn primary" href="/mock-tests/%s/">%s</a></div>' % (
                               _pchip, _ptitle, _pnq, 'सवाल' if hi else 'questions',
                               _pm['minutes'], _pm['neg'], _pm['slug'],
                               'Test शुरू करो' if hi else 'Start Test'))
        body.append('<h2>%s</h2><p>%s</p><div class="kit">%s</div>' % (
            ('Mock Tests — PYQ और Sample Papers' if any(m.get('kind') != 'model' for m in _papers)
             else 'Sample Papers — इसी exam के Model Tests') if hi else
            ('Mock Tests — PYQ & Sample Papers' if any(m.get('kind') != 'model' for m in _papers)
             else 'Sample Papers — model tests of this exam'),
            'सारे papers इसी exam के official pattern पर हैं — वही timing, वही negative marking, वही sections। एक-एक करके सारे दो, हर बार result में topic-wise feedback मिलेगा।' if hi else
            'Every paper follows this exam\u2019s official pattern — same timing, same negative marking, same sections. Take them one by one; every result gives topic-wise feedback.',
            ''.join(_pcards)))
    if e['slug'] in STORY_MAP:
        body.append('<p class="mt-examlink"><a class="btn" href="/stories/%s/">📖 %s</a></p>' % (
            e['slug'], 'Web Story — 5 slides me is exam ki poori jankari' if hi else
            'Web Story — this exam in 5 quick slides'))
    body.append(channel_cta(lang))
    if _stage == 'open':
        # The Form Kit, mistake list and apply steps only make sense while
        # the form can still be filled; a closed exam's page must not
        # invite applying.
        kit = []
        for k in c['kit']:
            btn = ''
            if k.get('tool'):
                _slug = kit_tool_slug(k['tool'], k['title'], k['text'])
                btn = '<a class="btn primary" href="/%s/">%s</a>' % (_slug, esc(tool_btn_label(_slug)))
            kit.append('<div class="kitcard"><h3>%s</h3><p>%s</p>%s</div>' % (esc(k['title']), esc(k['text']), btn))
        body.append('<h2>%s</h2><div class="kit">%s</div><p>%s</p>' % (
            'Form Kit — फाइलें यहीं तैयार करो (फ्री)' if hi else 'Form Kit — prepare every file here, free',
            ''.join(kit),
            'सभी टूल आपके browser में ही चलते हैं — कोई फाइल upload नहीं होती, कोई sign-up नहीं।' if hi else
            'Every tool runs inside your browser — nothing is uploaded and no sign-up is needed.'))
        if c.get('mistakes'):
            body.append('<h2>%s</h2><ul>%s</ul>' % (
                'फॉर्म भरते समय आम गलतियाँ' if hi else 'Common mistakes that get forms rejected',
                ''.join('<li>%s</li>' % esc(x) for x in c['mistakes'])))
        body.append('<h2>%s</h2><ol class="howto">%s</ol>' % ('फॉर्म कैसे भरें — step by step' if hi else 'How to apply — step by step',
                    ''.join('<li>%s</li>' % esc(s) for s in c['steps'])))
    links = []
    if _stage == 'open':
        links.append('<a class="btn primary" href="%s" target="_blank" rel="noopener">%s \u2014 %s</a>' % (e['links']['apply'], 'Apply Online' if not hi else 'ऑनलाइन आवेदन करो', esc(e['portal'])))
    elif _stage == 'result-out' and e['links'].get('result'):
        links.append('<a class="btn primary" href="%s" target="_blank" rel="noopener">%s</a>' % (e['links']['result'], 'Result देखो (आधिकारिक)' if hi else 'Check Result (official)'))
    if e['links'].get('notice'):
        links.append('<a class="btn" href="%s" target="_blank" rel="noopener">%s</a>' % (e['links']['notice'], 'Official notification (PDF)' if not hi else 'आधिकारिक अधिसूचना (PDF)'))
    links.append('<a class="btn" href="%s" target="_blank" rel="noopener">%s</a>' % (e['links']['site'], 'Official website' if not hi else 'आधिकारिक website'))
    body.append('<h2>%s</h2><div class="official-links">%s</div>' % ('आधिकारिक लिंक' if hi else 'Official links', ''.join(links)))
    if e.get('see_also'):
        _by_slug = {x['slug']: x for x in EXAMS}
        _sa = []
        for _s in e['see_also']:
            _t = _by_slug.get(_s)
            if _t:
                _sa.append('<a class="btn" href="/%s">%s</a>' % (exam_path(_t, lang), esc(_t[lang]['name'])))
        if _sa:
            body.append('<div class="official-links"><b>%s</b> %s</div>' % (
                'यह भी देखो:' if hi else 'Also see:', ''.join(_sa)))
    if e.get('no_correction'):
        _corr_txt = 'कोई नहीं — submission के बाद बदलाव नहीं' if hi else 'No correction window — nothing changes after final submission'
    else:
        _corr_txt = _corr_value(e, lang) or ('अभी घोषित नहीं' if hi else 'Not announced yet')
    tl = [('फॉर्म' if hi else 'Form', ('अंतिम तिथि ' if hi else 'Last date ') + dstr(d['apply_end'], lang)),
          ('Correction (सुधार)' if hi else 'Correction', _corr_txt),
          ('Admit Card (प्रवेश पत्र)' if hi else 'Admit card', 'अभी घोषित नहीं' if hi else 'To be announced'),
          ('परीक्षा' if hi else 'Exam', exam_txt),
          ('Result (परिणाम)' if hi else 'Result', _result_txt)]
    body.append('<h2>%s</h2><div class="timeline">%s</div>' % (
        'आगे क्या होगा' if hi else 'What happens next',
        ''.join('<div class="tl-step"><b>%s</b><span>%s</span></div>' % (esc(k), esc(v)) for k, v in tl)))
    gsl = e['guide'].get('hi' if hi else 'en')
    if gsl and gsl in GUIDE_BY_SLUG:
        gpath = ('hi/blog/%s/' if hi else 'blog/%s/') % gsl
        body.append('<div class="exam-note">%s <a href="/%s"><b>%s</b></a></div>' % (
            'फोटो और हस्ताक्षर के नियम पूरी detail में चाहिए? हमारी गाइड पढ़ो:' if hi else
            'Want the photo and signature rules in full detail? Read the guide:', gpath, esc(GUIDE_BY_SLUG[gsl]['title'])))
    _rel = NEAREST_OPEN[e['slug']]
    body.append('<h2>%s</h2><div class="exam-grid">%s</div>' % (
        'बाकी Exams भी देखो' if hi else 'More exams — also open now',
        ''.join(exam_card(x, lang, mini=True) for x in _rel)))
    # Compact related list (same board / qualification / deadline, ring-
    # guaranteed — see RELATED_EXAMS): the crawl path that keeps every
    # exam, however small, linked from several peer pages, not the hub
    # alone. Link text carries posts + last date so it reads as a real
    # recommendation, not a link farm.
    _related = RELATED_EXAMS.get(e['slug'], [])
    if _related:
        def _rel_label(x):
            bits = [re.sub(r'\s*[\u2014-]\s*[\d,]+ [Pp]osts$', '', x[lang]['name'])]
            if x.get('posts'):
                bits.append(('%s पद' if hi else '%s posts')
                            % '{:,}'.format(x['posts']))
            if exam_stage(x) == 'open':
                bits.append(('अंतिम तिथि %s' if hi else 'last date %s')
                            % dstr(x['dates']['apply_end'], lang))
            else:
                bits.append('Result')
            return ' · '.join(bits)
        body.append('<h2>%s</h2><div class="rel">%s</div>' % (
            'इसी board और मिलती-जुलती परीक्षाएँ' if hi
            else 'Same board & similar exams',
            ''.join('<a href="/%s">%s</a>' % (exam_path(x, lang),
                                              esc(_rel_label(x)))
                    for x in _related)))
    faqs = exam_faqs(e, lang)
    body.append('<h2>%s</h2><dl class="faq-list">%s</dl>' % ('आम सवाल' if hi else 'Questions',
                ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)) for q, a in faqs)))
    body.append('<p class="exam-disc">%s</p>' % (
        'अंतिम अपडेट: %s। सभी जानकारी आधिकारिक अधिसूचना से ली गई है।' % _stamp_today() + ' फॉर्म अंत में सिर्फ आधिकारिक portal (%s) पर ही submit होता है — Convert Files एक फ्री मदद platform है, कोई सरकारी website नहीं। यहाँ हर चीज़ फ्री है; कोई sign-up नहीं चाहिए।' % e['portal'] if hi else
        'Last updated: %s. All information here is taken from the official notification.' % _stamp_today() + ' The form is finally submitted only on the official portal (%s) — Convert Files is a free help platform, not a government website. Everything here is free; no sign-up is needed.' % e['portal']))
    body.append('<p class="seo-more"><a href="/%s">%s</a> \u00b7 <a href="/%s#exam-results">%s</a> \u00b7 <a href="/%s">%s</a> \u00b7 <a href="/%s">%s</a></p>' % (
        hub_path, 'सभी परीक्षाएँ' if hi else 'All exams', hub_path, 'Exam Results',
        'hi/admit-cards/' if hi else 'admit-cards/', 'Admit Card',
        'hi/blog/' if hi else 'blog/', 'ब्लॉग' if hi else 'Blog'))
    body.append('</section>')
    faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
              'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faqs]}
    # Short meta (audit P1-3): title <=60, description <=158 — see
    # exam_meta(). Per-exam CTR overrides in the data still win on open
    # pages, but they pass through the same length caps; an admit-card
    # page keeps its admit label over any override, as before.
    title, desc = exam_meta(e, lang)
    if _stage == 'open' and not e.get('admit_page') and _admit.get('status') != 'out':
        if c.get('seo_title'):
            title = _meta_clip(c['seo_title'], 60)
        if c.get('seo_desc'):
            desc = _meta_clip(c['seo_desc'], 158)
    _jsonld = [crumb_ld, faq_ld]
    if _stage == 'open':
        # JobPosting only while the form runs — never on closed pages,
        # and never with an expired validThrough (jobposting_ld returns
        # None once apply + correction are both over).
        _jp = jobposting_ld(e, lang)
        if _jp:
            _jsonld.append(_jp)
    page = replace_block(BASE, 'page:meta', page_meta(title, desc, path, extra_meta=exam_hreflang(e), jsonld=_jsonld))
    if hi:
        page = page.replace('<html lang="en">', '<html lang="hi">', 1)
    page = replace_block(page, 'page:body', '\n'.join(body))
    page = page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>%s</h1>' % esc(c['name']))
    page = page.replace(HERO_P, '<p>%s \u00b7 %s \u00b7 <b>%s</b> \u00b7 %s %s</p>' % (
        esc(e['board_hi' if hi else 'board_en']), esc(e['advt']), esc(status),
        'अंतिम तिथि' if hi else 'Last date', dstr(d['apply_end'], lang)) + cd_chip(e, lang))
    write(path + 'index.html', lazy_content(hide_converter(strip_home(page))))


for _e in EXAMS:
    exam_detail(_e, 'en')
    exam_detail(_e, 'hi')

for _lang in ('en', 'hi'):
    _hi = _lang == 'hi'
    _hub_path = 'hi/exam-forms/' if _hi else 'exam-forms/'
    _hub_name = 'परीक्षा फॉर्म केंद्र' if _hi else 'Exam Form Centre'
    _hc, _hc_ld = crumbs([('Home', '/'), (_hub_name, None)])
    _trust = ('<div class="trust-strip"><span>\u2713 %s</span><span>\u2713 %s</span><span>\u2713 %s</span></div>' % (
        'सब कुछ FREE है' if _hi else 'Everything here is FREE',
        'आपकी फाइल कहीं upload नहीं होती' if _hi else 'Your files are never uploaded',
        'फॉर्म सिर्फ official portal पर submit होता है' if _hi else 'Forms are submitted only on the official portal'))
    _steps3 = ['<div class="how-strip">']
    for _i, _t in enumerate([
            'अपनी परीक्षा चुनो' if _hi else 'Choose your exam',
            'Form Kit से फोटो और हस्ताक्षर तैयार करो' if _hi else 'Prepare your photo and signature with the free Form Kit',
            'Official portal पर जाकर submit करो' if _hi else 'Submit on the official portal']):
        _steps3.append('<div class="how-step"><b>%d</b><span>%s</span></div>' % (_i + 1, _t))
    _steps3.append('</div>')
    _trows = []
    for _e2 in EXAMS_SORTED:
        _trows.append('<tr><th><a href="/%s">%s</a> %s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            exam_path(_e2, _lang), esc(_e2[_lang]['name']), tags_html(_e2, _lang), dstr(_e2['dates']['apply_end'], _lang),
            dstr(_e2['dates']['fee_end'], _lang), _corr_value(_e2, _lang) or '\u2014'))
    _dates_tbl = ('<h2>%s</h2><table class="dates wide"><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr>%s</table>' % (
        'सभी परीक्षाओं की तारीखें — एक नज़र में' if _hi else 'All exam dates — at a glance',
        'परीक्षा' if _hi else 'Exam', 'अंतिम तिथि' if _hi else 'Last date',
        'शुल्क की अंतिम तिथि' if _hi else 'Fee last date', 'Correction', ''.join(_trows)))
    _hfaqs = [(q, a.replace('{count}', str(len(OPEN_EXAMS)))) for q, a in HUB_FAQS[_lang]]
    _hfaq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
                'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in _hfaqs]}
    _hfaq_html = ('<h2>%s</h2><dl class="faq-list">%s</dl>' % (
        'आम सवाल' if _hi else 'Questions',
        ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)) for q, a in _hfaqs)))
    _search = ('<div class="exam-search uni-wrap" data-uni-search data-lang="%s" data-index="%s">'
               '<div class="exam-search-pill"><span class="exam-search-ic" aria-hidden="true"><svg><use href="#i-search"/></svg></span>'
               '<input type="search" id="examSearch" autocomplete="off" role="combobox" '
               'aria-expanded="false" aria-controls="uniResultsHub" aria-autocomplete="list" '
               'placeholder="%s" aria-label="%s">'
               '<button type="button" class="exam-search-btn" id="examGo">%s</button></div>'
               '<div class="uni-results" id="uniResultsHub" role="listbox" hidden></div>'
               '<p class="exam-count" id="examCount" data-showing="%s">%s</p></div>'
               '<script src="/js/site-search.js?v=%s" defer></script>' % (
                   _lang, search_index_url(_lang),
                   esc('Exam, tool ya blog khojo — jaise NTPC, Police, photo resize…' if _hi else
                       'Search exams, tools, blog — try NTPC, Police, photo resize…'),
                   esc('Exam खोजें' if _hi else 'Search exams'),
                   'खोजें' if _hi else 'Search',
                   esc('{n} में से {x} exam दिख रहे हैं' if _hi else 'Showing {x} of {n} exams'),
                   ('%d में से %d exam दिख रहे हैं' % (len(OPEN_EXAMS), len(OPEN_EXAMS))) if _hi else
                   ('Showing %d of %d exams' % (len(OPEN_EXAMS), len(OPEN_EXAMS))), VER))
    _none = ('<div class="exam-none" id="examNone" hidden><p>%s</p>'
             '<button type="button" class="btn" id="examClear">%s</button></div>' % (
                 'आपकी search से कोई exam match नहीं हुआ। Board का नाम try करो — जैसे RRB, SSC, IBPS — या Police, Bank, Teacher जैसा शब्द।' if _hi else
                 'No exam matches your search. Try a board name like RRB, SSC, IBPS or a word like Police, Bank, Teacher.',
                 'Search साफ़ करो' if _hi else 'Clear search'))
    _panels = ''.join(x for x in (side_panel('result', _lang), side_panel('admit', _lang)) if x)
    _grid_html = '<div class="exam-grid">' + ''.join(exam_card(_e, _lang) for _e in EXAMS_SORTED) + '</div>'
    if _panels:
        _main_html = ('<div class="hub-cols"><aside class="hub-side">%s</aside>'
                      '<div class="hub-main">%s%s</div></div>' % (_panels, _grid_html, _none))
    else:
        _main_html = _grid_html + _none
    _states = sorted({exam_facets(_e)[1] for _e in EXAMS_SORTED})
    _qual_opts = [('all', 'Sab qualification' if _hi else 'All qualifications'),
                  ('10th', '10th pass'), ('12th', '12th pass'),
                  ('diploma-iti', 'Diploma / ITI'),
                  ('graduate', 'Graduate'), ('pg', 'PG / Master')]
    _filters = ('<div class="hub-filters">'
                '<label>%s<select id="qualFilter">%s</select></label>'
                '<label>%s<select id="stateFilter"><option value="all">%s</option>%s</select></label>'
                '</div>' % (
                    'योग्यता' if _hi else 'Qualification',
                    ''.join('<option value="%s">%s</option>' % (v, esc(t)) for v, t in _qual_opts),
                    'राज्य' if _hi else 'State',
                    'सभी राज्य / All India' if _hi else 'All states / All India',
                    ''.join('<option value="%s">%s</option>' % (esc(st), esc(st)) for st in _states)))
    _hb = ['<section class="seo hub exam-hub">', _hc,
           _search, _filters,
           exam_tabs('forms', _lang),
           '<div class="hub-intro"><p class="lead">%s</p>' % (
               'अभी खुले हुए सभी सरकारी परीक्षा फॉर्म एक ही जगह — हर सरकारी भर्ती के लिए online form की अंतिम तिथि, शुल्क, correction window, सही फोटो-हस्ताक्षर size और आधिकारिक apply link, साथ में apply करने से पहले फाइलें तैयार करने के फ्री टूल। बिना sign-up, बिल्कुल फ्री। किसी भी परीक्षा पर click करो — उसका पूरा पेज खुलेगा।' if _hi else
               'Every sarkari exam form open right now, in one place — the Indian Exam Form Kit: for each sarkari bharti, the online form\u2019s last date, fees, correction window, exact photo-signature size and the official apply link, plus free tools to prepare your files before you apply. No sign-up, nothing to pay. Click any exam for its full page.'),
           _trust + '</div>',
           '<p class="mt-note"><b>%s</b> %s <a href="/%smock-tests/">%s</a></p>' % (
               'Naya: ' if _hi else 'New: ',
               'Mock Tests — asal pichle saal ke papers aur official-pattern model papers ke online test, timer aur turant feedback ke saath.' if _hi else
               'Mock Tests — online tests from real previous-year papers and official-pattern model papers, with a timer and instant feedback.',
               ('hi/' if _hi else ''), 'Mock Tests dekho \u2192' if _hi else 'See Mock Tests \u2192'),
                      ''.join(_steps3),
           _main_html,
           _dates_tbl,
           _hfaq_html,
           '<p class="exam-disc">%s</p>' % (
               'सभी जानकारी आधिकारिक अधिसूचनाओं से ली गई है। फॉर्म अंत में सिर्फ आधिकारिक portal पर ही submit होते हैं — Convert Files एक फ्री मदद platform है, कोई सरकारी website नहीं।' if _hi else
               'All information is taken from the official notifications. Forms are finally submitted only on the official portals — Convert Files is a free help platform, not a government website.'),
           '<p class="seo-more"><a href="/%s">%s</a> \u00b7 <a href="/tools/">%s</a> \u00b7 '
           '<a href="/stories/">Web Stories</a> \u00b7 '
           '<a href="/%sexam-forms/" hreflang="%s" lang="%s">%s</a></p>' % (
               'hi/blog/' if _hi else 'blog/', 'फोटो-हस्ताक्षर ब्लॉग' if _hi else 'Photo & signature blog',
               'सभी टूल' if _hi else 'All tools',
               '' if _hi else 'hi/', 'en' if _hi else 'hi', 'en' if _hi else 'hi',
               'Exam forms in English' if _hi else 'हिंदी में परीक्षा फॉर्म'),
           '</section>']
    _hl = ('<link rel="alternate" hreflang="en" href="%s/exam-forms/">'
           '<link rel="alternate" hreflang="hi" href="%s/hi/exam-forms/">'
           '<link rel="alternate" hreflang="x-default" href="%s/exam-forms/">') % (DOMAIN, DOMAIN, DOMAIN)
    _hp = replace_block(BASE, 'page:meta', page_meta(
        'सरकारी परीक्षा फॉर्म 2026 — सभी सरकारी भर्तियों के ऑनलाइन फॉर्म, अंतिम तिथि व फोटो-हस्ताक्षर साइज़ | ConvertFiles' if _hi else
        'Sarkari Exam Forms 2026 — All Govt Exam Online Forms, Last Dates & Photo-Signature Size | ConvertFiles',
        ('%d खुले सरकारी परीक्षा फॉर्म एक जगह — हर सरकारी भर्ती की अंतिम तिथि, शुल्क, correction window और सही फोटो-हस्ताक्षर size, साथ में फाइलें तैयार करने के फ्री टूल। बिल्कुल फ्री, बिना sign-up।' % len(OPEN_EXAMS)) if _hi else
        ('All %d open sarkari exam forms in one place — last dates, fees, correction windows and exact photo-signature sizes, with free tools to prepare every file. Free, no sign-up.' % len(OPEN_EXAMS)),
        _hub_path, extra_meta=_hl, jsonld=[_hc_ld, _hfaq_ld]))
    if _hi:
        _hp = _hp.replace('<html lang="en">', '<html lang="hi">', 1)
    _hp = replace_block(_hp, 'page:body', '\n'.join(_hb))
    _hp = _hp.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>%s</h1>' % _hub_name)
    _hp = _hp.replace(HERO_P, ('<p>%s</p>' % (
        '%d परीक्षाएँ, अंतिम तिथि के क्रम में — फॉर्म, correction और result, सबके update यहीं।' % len(OPEN_EXAMS) if _hi else
        '%d exams, sorted by last date — forms, corrections and results, all tracked here.' % len(OPEN_EXAMS))) + cd_chip(None, _lang))
    write(_hub_path + 'index.html', lazy_content(hide_converter(strip_home(_hp))))

# ------------------------------------------- Exam Results + Admit Card pages
# The two full lists behind the hub sidebar's View-all links. Same hub
# family: segmented tabs (respective tab active), the same pill search
# filtering the cards (js/app.js, unchanged), truthful counts. Declared
# entries link straight to the official page; awaited/expected entries for
# our own exams link to the exam's page.
for _kind in ('result', 'admit'):
    _is_res = _kind == 'result'
    _items_all = RESULT_ITEMS if _is_res else ADMIT_ITEMS
    if not _is_res and SPOTLIGHT_ACTIVE:
        # Spotlight pin (blueprint 7.1): the pinned exam's card leads the
        # admit-cards hub while the pin is active; every other card keeps
        # its normal order, and the ItemList schema follows the same loop.
        _pin = [it for it in _items_all if (it.get('exam') or {}).get('slug') == SPOTLIGHT_SLUG]
        if _pin:
            _items_all = _pin + [it for it in _items_all if it is not _pin[0]]
    for _lang in ('en', 'hi'):
        _hi = _lang == 'hi'
        _base = 'hi/' if _hi else ''
        _path = _base + ('exam-results/' if _is_res else 'admit-cards/')
        _hub_name = 'परीक्षा फॉर्म केंद्र' if _hi else 'Exam Form Centre'
        _page_name = 'Exam Results' if _is_res else 'Admit Card'
        _cc, _cc_ld = crumbs([('Home', '/'), (_hub_name, '/' + _base + 'exam-forms/'), (_page_name, None)])
        _noun = ('results' if _is_res else 'admit cards')
        _search_l = ('<div class="exam-search uni-wrap" data-uni-search data-lang="%s" data-index="%s">'
                     '<div class="exam-search-pill"><span class="exam-search-ic" aria-hidden="true"><svg><use href="#i-search"/></svg></span>'
                     '<input type="search" id="examSearch" autocomplete="off" role="combobox" '
                     'aria-expanded="false" aria-controls="uniResultsHub" aria-autocomplete="list" '
                     'placeholder="%s" aria-label="%s">'
                     '<button type="button" class="exam-search-btn" id="examGo">%s</button></div>'
                     '<div class="uni-results" id="uniResultsHub" role="listbox" hidden></div>'
                     '<p class="exam-count" id="examCount" data-showing="%s">%s</p></div>'
                     '<script src="/js/site-search.js?v=%s" defer></script>' % (
                         _lang, search_index_url(_lang),
                         esc('Exam, tool ya blog khojo — jaise NTPC, Police, photo resize…' if _hi else 'Search exams, tools, blog — try NTPC, Police, photo resize…'),
                         esc('खोजें' if _hi else 'Search'),
                         'खोजें' if _hi else 'Search',
                         esc(('{n} में से {x} ' + _noun + ' दिख रहे हैं') if _hi else ('Showing {x} of {n} ' + _noun)),
                         (('%d में से %d ' % (len(_items_all), len(_items_all))) + _noun + ' दिख रहे हैं') if _hi else
                         ('Showing %d of %d %s' % (len(_items_all), len(_items_all), _noun)), VER))
        _none_l = ('<div class="exam-none" id="examNone" hidden><p>%s</p>'
                   '<button type="button" class="btn" id="examClear">%s</button></div>' % (
                       'आपकी search से कुछ match नहीं हुआ। Board का नाम try करो — जैसे RRB, SSC, IBPS।' if _hi else
                       'Nothing matches your search. Try a board name like RRB, SSC, IBPS.',
                       'Search साफ़ करो' if _hi else 'Clear search'))
        _cards = []
        _ld_items = []
        for _it in _items_all:
            _e = _it.get('exam')
            if _e is not None:
                _cards.append(result_card(_e, _lang) if _is_res else admit_card(_e, _lang))
                _ld_items.append({'@type': 'ListItem', 'position': len(_ld_items) + 1,
                                  'name': _e[_lang]['name'], 'url': DOMAIN + '/' + exam_path(_e, _lang)})
            else:
                _cards.append(notice_card(_it['notice'], _kind, _lang))
                _ld_items.append({'@type': 'ListItem', 'position': len(_ld_items) + 1,
                                  'name': _it['notice']['name'], 'url': _it['notice']['official_url']})
        _list_ld = {'@context': 'https://schema.org', '@type': 'ItemList',
                    'name': _page_name, 'itemListElement': _ld_items}
        _lead = ('जिन परीक्षाओं के फॉर्म बंद हो चुके हैं, उनके result यहीं मिलते हैं — घोषित result पर click करते ही आधिकारिक result page सीधे खुलता है, बीच में कोई और page नहीं। जिनका result अभी नहीं आया, वे प्रतीक्षा सूची में हैं और उनके अपने page पर link उसी दिन लगेगा।' if _hi else
                 'Results for every exam whose form has closed — click a declared result and the official result page opens directly, with no page in between. Results not yet declared are listed as awaited, and the official link lands on the exam\u2019s own page the day it is out.') if _is_res else \
                ('जिन परीक्षाओं के admit card आ गए हैं, उन पर click करते ही आधिकारिक download page सीधे खुलता है। जिनके card अभी आने हैं, उनके सामने आधिकारिक schedule के हिसाब से अपेक्षित तिथि दी है — card आते ही यहाँ direct link लग जाएगा।' if _hi else
                 'Where an admit card is out, clicking opens the official download page directly. Where it is still to come, the expected date from the official schedule is shown — the direct link appears here the day the card is released.')
        _lb = ['<section class="seo hub exam-hub notice-hub">', _cc,
               _search_l,
               exam_tabs('results' if _is_res else 'admit', _lang),
               '<p class="lead">%s</p>' % _lead,
               '<div class="exam-grid">' + ''.join(_cards) + '</div>',
               _none_l,
               '<p class="exam-disc">%s</p>' % (
                   'सभी link आधिकारिक board website के हैं। Convert Files एक फ्री मदद platform है, कोई सरकारी website नहीं — result और admit card हमेशा आधिकारिक page पर ही खुलते हैं।' if _hi else
                   'Every link points to the official board website. Convert Files is a free help platform, not a government website — results and admit cards always open on the official page itself.'),
               '<p class="seo-more"><a href="/%sexam-forms/">%s</a> \u00b7 <a href="/%s">%s</a> \u00b7 '
               '<a href="/%s%s" hreflang="%s" lang="%s">%s</a></p>' % (
                   _base, 'सभी परीक्षा फॉर्म' if _hi else 'All exam forms',
                   _base + ('admit-cards/' if _is_res else 'exam-results/'),
                   'Admit Card' if _is_res else 'Exam Results',
                   '' if _hi else 'hi/', 'exam-results/' if _is_res else 'admit-cards/',
                   'en' if _hi else 'hi', 'en' if _hi else 'hi',
                   'In English' if _hi else 'हिंदी में देखें'),
               '</section>']
        _ll = ('<link rel="alternate" hreflang="en" href="%s/%s">'
               '<link rel="alternate" hreflang="hi" href="%s/hi/%s">'
               '<link rel="alternate" hreflang="x-default" href="%s/%s">') % (
                   DOMAIN, 'exam-results/' if _is_res else 'admit-cards/',
                   DOMAIN, 'exam-results/' if _is_res else 'admit-cards/',
                   DOMAIN, 'exam-results/' if _is_res else 'admit-cards/')
        _title = ('सरकारी परीक्षा परिणाम 2026 — घोषित व प्रतीक्षित Results | ConvertFiles' if _hi else
                  'Sarkari Exam Results 2026 — Declared & Awaited Results | ConvertFiles') if _is_res else \
                 ('सरकारी परीक्षा Admit Card 2026 — Hall Ticket Download व अपेक्षित तिथियाँ | ConvertFiles' if _hi else
                  'Sarkari Exam Admit Cards 2026 — Hall Ticket Downloads & Expected Dates | ConvertFiles')
        _desc = ('%d परीक्षा परिणाम एक जगह — घोषित result के लिए सीधा आधिकारिक link, बाक़ी के लिए प्रतीक्षा स्थिति। बिल्कुल फ्री।' % len(_items_all) if _hi else
                 'All %d exam results in one place — a direct official link for every declared result, awaited status for the rest. Free.' % len(_items_all)) if _is_res else \
                ('%d परीक्षाओं के admit card एक जगह — आए हुए card के लिए सीधा आधिकारिक download link, बाक़ी के लिए आधिकारिक schedule से अपेक्षित तिथि। बिल्कुल फ्री।' % len(_items_all) if _hi else
                 'Admit cards for %d exams in one place — a direct official download link for every card that is out, the expected date from the official schedule for the rest. Free.' % len(_items_all))
        _lp = replace_block(BASE, 'page:meta', page_meta(_title, _desc, _path, extra_meta=_ll, jsonld=[_cc_ld, _list_ld]))
        if _hi:
            _lp = _lp.replace('<html lang="en">', '<html lang="hi">', 1)
        _lp = replace_block(_lp, 'page:body', '\n'.join(_lb))
        _lp = _lp.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>%s</h1>' % (
            'परीक्षा परिणाम' if _hi and _is_res else _page_name))
        _lp = _lp.replace(HERO_P, '<p>%s</p>' % (
            ('%d results — घोषित और प्रतीक्षित, सब एक जगह।' % len(_items_all)) if _hi and _is_res else
            ('%d results — declared and awaited, all in one place.' % len(_items_all)) if _is_res else
            ('%d परीक्षाओं के admit card — आए हुए और आने वाले, सब एक जगह।' % len(_items_all)) if _hi else
            ('Admit cards for %d exams — out now and expected, all in one place.' % len(_items_all))))
        write(_path + 'index.html', lazy_content(hide_converter(strip_home(_lp))))

# ------------------------------------------------------------- tool pages
# /compress-image/, /merge-pdf/ and friends: the converter's shell, the drop
# zone, and <meta name="cf-tool"> so tools.js knows which tool to run.
TOOL_CSS = '<style>' + open('css/tools.css').read().replace('</style>', '') + '</style>'
TOOL_JS = ('<script defer src="/js/imaging.js?v=%s"></script>\n'
           '<script defer src="/js/tools.js?v=%s"></script>') % (VER, VER)


# Spec-chart images for the top portal kits (24 Dec 2026): a build-time
# SVG chart of the portal's own sizes (the same numbers the page text
# states — toolpages.PORTAL_PAGES) with alt text and width/height, so the
# spec is scannable, shareable and layout-stable. No gold: slate surface,
# sky/purple accents, theme-independent (an image cannot follow themes).
SPEC_CHARTS = {
    'pan-card-photo-signature-size': (
        'PAN Card Photo & Signature Size Chart',
        [('Photo (UTIITSL)', '213 × 213 px · max 30 KB'),
         ('Signature (UTIITSL)', '400 × 200 px · max 60 KB'),
         ('Resolution', '300 DPI · JPG'),
         ('Protean DSC route', 'Photo max 20 KB · Signature max 10 KB')]),
    'epfo-passbook-pdf': (
        'EPFO Claim Document Size Chart',
        [('Passbook / cancelled cheque', 'PDF · max 500 KB'),
         ('Claim forms', 'Form 19 · 10C · 31'),
         ('Must stay readable', 'Name · Account number · IFSC')]),
    'driving-licence-photo-signature': (
        'Sarathi Driving Licence Photo & Signature Size Chart',
        [('Photo', '420 × 525 px (35 × 45 mm) · 10–20 KB'),
         ('Signature', '256 × 64 px · 10–20 KB'),
         ('Format', 'JPG · 300 DPI · light background')]),
    'passport-photo-india': (
        'Indian Passport Photo Size Chart',
        [('Photo size', '2 × 2 inch (51 × 51 mm)'),
         ('Digital file', '20–100 KB · 350×350 to 1000×1000 px'),
         ('Resolution', '200–300 DPI'),
         ('Background', 'Plain white / off-white')]),
    'scholarship-photo-documents': (
        'Scholarship Photo & Document Size Chart',
        [('UP Scholarship photo', 'JPG · max 20 KB'),
         ('NSP documents', 'PDF / JPEG · max 200 KB each'),
         ('Upload', 'UP portal: log out, log in again, then upload')]),
}


def spec_chart_html(t):
    chart = SPEC_CHARTS.get(t['slug'])
    if not chart:
        return ''
    title, rows = chart
    w, row_h, head_h = 800, 56, 84
    h = head_h + row_h * len(rows) + 28
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
             'viewBox="0 0 %d %d" role="img">' % (w, h, w, h),
             '<rect width="%d" height="%d" rx="24" fill="#17222F"/>' % (w, h),
             '<rect width="%d" height="6" fill="#38BDF8"/>' % w,
             '<text x="36" y="52" font-family="system-ui,sans-serif" '
             'font-size="27" font-weight="700" fill="#E9F0F7">%s</text>'
             % esc(title)]
    for i, (label, value) in enumerate(rows):
        y = head_h + i * row_h
        if i:
            parts.append('<line x1="36" x2="%d" y1="%d" y2="%d" '
                         'stroke="#26384C" stroke-width="1"/>' % (w - 36, y, y))
        parts.append('<text x="36" y="%d" font-family="system-ui,sans-serif" '
                     'font-size="20" font-weight="600" fill="#94A9BC">%s</text>'
                     % (y + 36, esc(label)))
        parts.append('<text x="%d" y="%d" text-anchor="end" '
                     'font-family="system-ui,sans-serif" font-size="21" '
                     'font-weight="700" fill="#7DD3FC">%s</text>'
                     % (w - 36, y + 36, esc(value)))
    parts.append('<text x="36" y="%d" font-family="system-ui,sans-serif" '
                 'font-size="16" fill="#94A9BC">convertfiles.in — free, '
                 'nothing uploaded</text>' % (h - 18))
    parts.append('</svg>')
    os.makedirs('assets/spec-charts', exist_ok=True)
    path = 'assets/spec-charts/%s.svg' % t['slug']
    open(path, 'w').write('\n'.join(parts) + '\n')
    alt = title + ': ' + '; '.join('%s — %s' % r for r in rows)
    return ('<figure class="spec-chart"><img src="/%s" width="%d" height="%d" '
            'alt="%s" loading="lazy"><figcaption>%s</figcaption></figure>'
            % (path, w, h, esc(alt), esc(title)))


def related_links(slugs):
    out = []
    for s in slugs:
        if s in TOOL_BY_SLUG:
            out.append('<a href="/%s/">%s</a>' % (s, esc(TOOL_BY_SLUG[s]['h1'] if TOOL_BY_SLUG[s].get('parent') else TOOL_BY_SLUG[s]['name'])))
        elif s in LANDING_SLUGS:
            f, t = s.split('-to-')
            out.append('<a href="/%s/">%s to %s</a>' % (s, f.upper(), t.upper()))
    return ''.join(out)


def tool_hero_answer(t):
    """Direct-answer lead shown directly under the tool page H1, before the
    tool UI: the tool's own description plus the first sentences of its
    intro, so the answer is extractable without scrolling past the tool.
    Facts come only from the tool's existing metadata."""
    txt = t['desc']
    for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9\u201c])', t['intro']):
        if len(txt) + len(s) + 1 > 340:
            break
        txt += ' ' + s
    return txt


for t in TOOLPAGES.all_pages():
    path = t['slug'] + '/'
    tool_id = t.get('parent') or t['slug']
    extra = '<meta name="cf-tool" content="%s">' % tool_id
    if t.get('preset'):
        extra += '<meta name="cf-tool-preset" content="%s">' % esc(json.dumps(t['preset']))
    extra += '\n' + TOOL_CSS
    crumb_html, crumb_ld = crumbs([('Home', '/'), ('Tools', '/tools/'), (t['h1'], None)])
    steps = [s for s in t['steps'] if s[0]]
    howto_ld = {'@context': 'https://schema.org', '@type': 'HowTo', 'name': t['h1'], 'description': t['desc'],
                'tool': {'@type': 'HowToTool', 'name': 'Convert Files (any modern browser)'},
                'step': [{'@type': 'HowToStep', 'position': i + 1, 'name': s[0], 'text': s[1] or s[0]} for i, s in enumerate(steps)]}
    faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
              'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in t['faq']]}
    app_ld = {'@context': 'https://schema.org', '@type': 'SoftwareApplication', 'name': t['h1'], 'applicationCategory': 'UtilitiesApplication',
              'operatingSystem': 'Any', 'browserRequirements': 'Requires a modern browser', 'url': DOMAIN + '/' + path,
              'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'INR'}, 'description': t['desc']}
    body = ['<section class="tool" id="tool" aria-label="%s"></section>' % esc(t['h1']),
            '<section class="seo">', crumb_html,
            '<p class="lead">%s</p>' % esc(t['intro']),
            '<p>🔒 <b>100% browser-based, nothing uploaded.</b> This tool runs entirely on your own device — '
            'your file is never sent, stored or seen by anyone, and there is no server copy to delete afterwards.</p>']
    _chart = spec_chart_html(t)
    if _chart:
        body.append(_chart)
    if t.get('uses'):
        body.append('<h2>%s</h2><dl class="faq-list">%s</dl>' % (
            esc(t.get('uses_h', 'Where you need it')),
            ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(u[0]), esc(u[1])) for u in t['uses'])))
    body += ['<h2>How to use it</h2><ol class="howto">' + ''.join('<li><b>%s</b>%s</li>' % (esc(s[0]), (' ' + esc(s[1])) if s[1] else '') for s in steps) + '</ol>']
    _ue = exams_for_tool(t)
    if _ue:
        body.append('<h2>Used in active exam forms</h2><p>These open forms ask for exactly what this tool makes — '
                    'prepare your file here first, then apply:</p><div class="rel">%s</div>' % ''.join(
                        '<a href="/%s">%s</a>' % (exam_path(e, 'en'), esc(e['en']['name'])) for e in _ue))
    body += ['<h2>Questions</h2><dl class="faq-list">' + ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)) for q, a in t['faq']) + '</dl>',
            '<h2>Related tools</h2><div class="rel">%s</div>' % related_links(t.get('related', [])),
            '<p class="seo-more"><a href="/tools/">All tools</a> &middot; <a href="/formats/">All %d conversions</a></p>' % len(SEO_PAIRS),
            '</section>']
    page = replace_block(BASE, 'page:meta', page_meta(t['title'], t['desc'], path, extra_meta=extra, jsonld=[crumb_ld, howto_ld, faq_ld, app_ld]))
    page = replace_block(page, 'page:body', '\n'.join(body))
    page = page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>%s</h1>' % esc(t['h1']))
    page = page.replace(HERO_P, '<p>%s</p>' % esc(tool_hero_answer(t)))
    page = page.replace('<div class="section">', '<div class="section" hidden>', 1)          # the format chooser is the converter's, not ours
    page = page.replace('</body>', TOOL_JS + '\n</body>')
    write(path + 'index.html', lazy_content(strip_home(page)))

# ---- /tools/ hub
th = ['<section class="seo hub tools-hub">']
th_crumb, th_crumb_ld = crumbs([('Home', '/'), ('Tools', None)])
th.append(th_crumb)
th.append('<p class="lead">All the file tools you need in one place. From compression to conversion, image editing to PDF '
          'management \u2014 everything runs in your browser, and nothing is uploaded.</p>')
_tags = {TOOLPAGES.RAIL_ORDER[0]: 'Most used', TOOLPAGES.RAIL_ORDER[1]: 'Most used', TOOLPAGES.RAIL_ORDER[2]: 'Popular'}
for gid, gname in TOOLPAGES.GROUPS:
    members = [x for x in TOOLPAGES.TOOLS if x['group'] == gid]
    th.append('<h2>%s</h2><div class="tgrid">' % gname)
    for x in members:
        _hint, _icon = TOOLPAGES.RAIL_META[x['slug']]
        th.append('<a class="tcard rv" href="/%s/"><span class="ic" style="--fam:var(--f-%s)"><svg><use href="#t-%s"/></svg></span>'
                  '<h3>%s</h3><p>%s</p>%s</a>'
                  % (x['slug'], TOOLPAGES.GROUP_FAM[gid], _icon, esc(x['name']), esc(_hint),
                     ('<span class="ttag">%s</span>' % _tags[x['slug']]) if x['slug'] in _tags else ''))
    th.append('</div>')
th.append('<div class="tools-foot"><p>%d tools available &bull; No signup required &bull; No file limits</p><a class="btn primary" href="/">Start converting <span>&rarr;</span></a></div>' % len(TOOLPAGES.TOOLS))
th.append('<h2>Fixed sizes</h2><div class="rel">%s</div>' % ''.join(
    '<a href="/%s/">%s</a>' % (p['slug'], esc(p['h1'])) for p in TOOLPAGES.all_pages() if p.get('parent')))
th.append('<h2>Exam form help</h2><div class="rel"><a href="/age-calculator-for-govt-exams/">Age &amp; Eligibility Calculator for Govt Exams</a></div>')
th.append('</section>')
th_page = replace_block(BASE, 'page:meta', page_meta(
    'Free Online Tools \u2014 Compress, PDF, OCR, QR, Nothing Uploaded',
    'Free browser tools: compress an image or PDF to a size, passport photo, merge and split PDF, OCR, trim video, cut MP3, QR codes, unzip. Nothing uploaded.',
    'tools/', jsonld=[th_crumb_ld]))
th_page = replace_block(th_page, 'page:body', '\n'.join(th))
th_page = th_page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>Free online tools</h1>')
th_page = th_page.replace(HERO_P, '<p>%d tools that work on your device. Pick one below.</p>' % len(TOOLPAGES.TOOLS))
write('tools/index.html', lazy_content(hide_converter(strip_home(th_page))))

# ---- /embed/: the converter alone, for other sites to put in an iframe
emb = BASE
emb = re.sub(r'(?s)<header class="nav">.*?</header>', '', emb, count=1)
emb = re.sub(r'(?s)<!-- masthead:band -->.*?<!-- /masthead:band -->\s*', '', emb, count=1)   # bare converter: no brand masthead in the iframe either
emb = re.sub(r'(?s)<footer class="footer">.*?</footer>', '', emb, count=1)
emb = emb.replace('<body>', '<body class="embed">', 1)
emb = replace_block(emb, 'page:meta', page_meta('Convert Files widget', 'Embedded file converter.', 'embed/',
                                              extra_meta='<meta name="robots" content="noindex,nofollow">'))
emb = replace_block(emb, 'page:body', '<p class="powered">Powered by <a href="%s/?ref=widget" target="_blank" rel="noopener">Convert Files</a> — free file converter, nothing uploaded</p>' % DOMAIN)
emb = emb.replace(HERO_P, '<p>Pick a file, choose what it should become, download the result. Nothing is uploaded.</p>')
emb = emb.replace(BELL_HTML, '')      # no bell inside other sites' iframes
os.makedirs('embed', exist_ok=True)
open('embed/index.html', 'w').write(strip_home(emb))      # noindex: kept out of the sitemap on purpose

# ---- /widget/: how to embed it
snippet = ('<iframe src="%s/embed/" title="Convert Files — free file converter" width="100%%" height="620" '
           'style="border:0;border-radius:12px" loading="lazy" allow="clipboard-write"></iframe>') % DOMAIN
wd = ['<section class="seo">']
wd_crumb, wd_crumb_ld = crumbs([('Home', '/'), ('Widget', None)])
wd.append(wd_crumb)
wd.append('<p class="lead">Put a working file converter on your own website with one line of HTML. It is free, carries no ads of ours, '
          'and your visitors’ files never leave their browser — they are not sent to you, and not to us.</p>')
wd.append('<h2>The code</h2><p>Paste this where you want the converter to appear:</p><pre class="snippet">%s</pre>' % esc(snippet))
wd.append('<h2>What it looks like</h2><div class="widget-demo">%s</div>' % snippet)
exam_snippet = snippet + '\n<p>Free Exam Photo &amp; Signature Resizer by <a href="https://convertfiles.in/">ConvertFiles.in</a></p>'
wd.append('<h2>For exam &amp; job blogs: the photo / signature resizer</h2>'
          '<p>Run a job-alert or cyber-café blog? Give your readers the exam photo and signature '
          'resizer they keep leaving your site to find — the same converter, with the exam presets (SSC, bank, railway, '
          'PAN, passport sizes) built in. Paste this where the resizer should appear; the “Powered by” line under it '
          'is part of the deal, please keep it as it is:</p>'
          '<pre class="snippet">%s</pre>' % esc(exam_snippet))
wd.append('<h2>Live preview of the resizer embed</h2><div class="widget-demo">%s'
          '<p>Free Exam Photo &amp; Signature Resizer by <a href="https://convertfiles.in/">ConvertFiles.in</a></p></div>' % snippet)
wd.append('<h2>Questions</h2><dl class="faq-list">'
          '<dt>Does it cost anything?</dt><dd>No. Use it on any site, commercial or not.</dd>'
          '<dt>Do my visitors’ files go through your server?</dt><dd>No. The widget is the same browser-side converter as the site: files are read, converted and downloaded on the visitor’s own device.</dd>'
          '<dt>Can I change the look?</dt><dd>The width and height are yours to set. The colours follow the visitor’s light or dark setting.</dd>'
          '<dt>What do you get out of it?</dt><dd>A small “Powered by Convert Files” line under the converter, linking here. Please keep it.</dd>'
          '</dl>')
wd.append('</section>')
wd_page = replace_block(BASE, 'page:meta', page_meta('Free File Converter Widget for Your Site — One Line of HTML',
                                                    'Embed a free, private file converter on your website with one iframe. Files never leave the visitor’s browser. No cost, no sign-up.',
                                                    'widget/', jsonld=[wd_crumb_ld]))
wd_page = replace_block(wd_page, 'page:body', '\n'.join(wd))
wd_page = wd_page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>Put a free file converter on your website</h1>')
wd_page = wd_page.replace(HERO_P, '<p>One line of HTML. Free. Your visitors’ files stay in their browser.</p>')
write('widget/index.html', lazy_content(hide_converter(strip_home(wd_page))))

# ---- /age-calculator-for-govt-exams/: standalone Age & Eligibility
# Calculator (Master Fix Plan 9.2 item 5). Per-exam age limits live only
# in free-text eligibility strings in exams.json (no structured
# age_min/age_max, and 24 exams carry several post-wise ranges), so an
# on-page verdict box would be guessing. Instead the student copies the
# min age, max age and "as on" date from the notification (every exam
# page here quotes them under Eligibility & fees) and gets an instant
# verdict with the standard central relaxation on the maximum age:
# OBC +3, SC/ST +5, PwBD +10. All client-side; nothing is sent anywhere.
AGECALC_CSS = ('<style>'
               '.agecalc{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-lg);padding:18px;box-shadow:var(--shadow);margin:14px 0}'
               '.agecalc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}'
               '.agecalc label{display:flex;flex-direction:column;gap:6px;font-weight:600;font-size:13.5px;color:var(--ink-2)}'
               '.agecalc input,.agecalc select{background:var(--surface-2);border:1px solid var(--line-2);border-radius:9px;padding:9px 10px;font-weight:600;color:var(--ink)}'
               '.agecalc input:focus,.agecalc select:focus{border-color:var(--accent);outline:none}'
               '.agecalc-out{margin-top:14px;border-radius:var(--r);padding:12px 14px;font-size:15px;line-height:1.55;display:none}'
               '.agecalc-out.ok{display:block;background:var(--ok-soft);border:1px solid var(--ok)}'
               '.agecalc-out.bad{display:block;background:var(--err-soft);border:1px solid var(--err)}'
               '.agecalc-note{font-size:13px;color:var(--muted);margin:10px 0 0}'
               '</style>')
AGECALC_FAQ = [
    ('Where do I find the minimum and maximum age?',
     'In the official notification\u2019s eligibility section \u2014 look for a line like \u201cAge limit: 18\u201327 years as on 1 January 2027\u201d. '
     'Every exam page in our Exam Form Centre quotes the same line under \u201cEligibility & fees\u201d, so you can copy the three numbers from there.'),
    ('What is the \u201cas on\u201d date?',
     'The date on which your age is counted, printed in the notification \u2014 often 1 January or 1 August of the exam year, sometimes the closing date of the form. '
     'If the notification gives one, enter it exactly; if it does not, leave the field as today.'),
    ('Does category relaxation change the minimum age?',
     'No. In the standard central-government pattern the relaxation (OBC +3 years, SC/ST +5 years, PwBD +10 years) applies only to the maximum age. '
     'A few state boards and specific posts count differently \u2014 the notification\u2019s own age rule is always final.'),
    ('Is my date of birth uploaded or stored?',
     'No. This calculator runs entirely in your browser \u2014 your date of birth never leaves your device and is not saved anywhere.'),
]
AGECALC_JS = """<script>
(function(){
  var $=function(id){return document.getElementById(id)};
  var asonEl=$('ac-ason');
  if(asonEl && !asonEl.value){ asonEl.value=new Date().toISOString().slice(0,10); }
  function parse(v){ var p=(v||'').split('-'); if(p.length!==3) return null;
    var d=new Date(+p[0],+p[1]-1,+p[2]); return isNaN(d.getTime())?null:d; }
  function ageOn(dob,on){ var y=on.getFullYear()-dob.getFullYear(), m=on.getMonth()-dob.getMonth(), d=on.getDate()-dob.getDate();
    if(d<0){ m--; d+=new Date(on.getFullYear(),on.getMonth(),0).getDate(); }
    if(m<0){ y--; m+=12; }
    return {y:y,m:m,d:d}; }
  function iso(d){ return d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2); }
  $('ac-go').addEventListener('click', function(){
    var out=$('ac-out'); out.className='agecalc-out';
    function fail(msg){ out.classList.add('bad'); out.textContent=msg; }
    var dob=parse($('ac-dob').value), on=parse($('ac-ason').value);
    var mn=parseInt($('ac-min').value,10), mx=parseInt($('ac-max').value,10);
    var relax=parseInt($('ac-cat').value,10)||0;
    if(!dob||!on||isNaN(mn)||isNaN(mx)){ fail('Please fill all the fields: date of birth, the \\u201cas on\\u201d date, minimum age and maximum age.'); return; }
    if(on<dob){ fail('The \\u201cas on\\u201d date is before the date of birth \\u2014 please check the dates.'); return; }
    var a=ageOn(dob,on), eff=mx+relax;
    var ageTxt=a.y+' years, '+a.m+' months, '+a.d+' days';
    var base='Your age on '+iso(on)+' is '+ageTxt+'. ';
    if(a.y<mn){
      var reach=new Date(dob.getFullYear()+mn, dob.getMonth(), dob.getDate());
      fail('\\u274c Not eligible yet. '+base+'This exam needs at least '+mn+' years on that date \\u2014 you complete '+mn+' years on '+iso(reach)+'.');
    } else if(a.y>eff){
      fail('\\u274c Over the age limit. '+base+'The maximum for your category is '+eff+' years'+(relax?' ('+mx+' + '+relax+' years relaxation)':'')+'.');
    } else {
      out.classList.add('ok');
      var msg='\\u2705 Eligible on age. '+base+'The limit for your category is '+mn+'\\u2013'+eff+' years'+(relax?' (maximum '+mx+' + '+relax+' years relaxation)':'')+'.';
      if(relax && a.y>mx){ msg+=' Without your category relaxation (limit '+mx+') you would have been over age.'; }
      msg+=' Age is only one condition \\u2014 also check the qualification and other rules in the notification.';
      out.textContent=msg;
    }
  });
})();
</script>"""
ac = ['<section class="seo">']
ac_crumb, ac_crumb_ld = crumbs([('Home', '/'), ('Tools', '/tools/'), ('Age Calculator for Govt Exams', None)])
ac.append(ac_crumb)
ac.append('<p class="lead">Every government exam notification prints an age limit \u2014 a minimum age, a maximum age, and the date your age is counted on. '
          'Type in your date of birth, copy those three numbers from the notification, pick your category, and see instantly whether you fit \u2014 '
          'with the standard relaxation on the maximum age counted for you.</p>')
ac.append('<p>🔒 <b>100% browser-based, nothing uploaded.</b> Your date of birth is never sent, stored or seen by anyone \u2014 the calculation happens on your own device.</p>')
ac.append('<div class="agecalc" id="agecalc"><div class="agecalc-grid">'
          '<label>Date of birth <input type="date" id="ac-dob"></label>'
          '<label>Age counted as on <input type="date" id="ac-ason"></label>'
          '<label>Minimum age (years) <input type="number" id="ac-min" min="0" max="60" inputmode="numeric" placeholder="e.g. 18"></label>'
          '<label>Maximum age (years) <input type="number" id="ac-max" min="0" max="80" inputmode="numeric" placeholder="e.g. 27"></label>'
          '<label>Category <select id="ac-cat">'
          '<option value="0">General / EWS \u2014 no relaxation</option>'
          '<option value="3">OBC \u2014 +3 years</option>'
          '<option value="5">SC \u2014 +5 years</option>'
          '<option value="5">ST \u2014 +5 years</option>'
          '<option value="10">PwBD \u2014 +10 years</option>'
          '</select></label></div>'
          '<p style="margin:14px 0 0"><button type="button" class="btn primary" id="ac-go">Check eligibility</button></p>'
          '<div class="agecalc-out" id="ac-out" aria-live="polite"></div>'
          '<p class="agecalc-note">Where to find the three numbers: the notification\u2019s eligibility section \u2014 a line like \u201cAge 18\u201327 years as on 1 January 2027\u201d. '
          'Every exam page in the <a href="/exam-forms/">Exam Form Centre</a> quotes that line under \u201cEligibility &amp; fees\u201d.</p></div>')
ac.append('<h2>How to use it</h2><ol class="howto">'
          '<li><b>Find the age limit</b> in the official notification (or on the exam\u2019s page here) \u2014 minimum age, maximum age and the \u201cas on\u201d date.</li>'
          '<li><b>Enter your date of birth</b> exactly as on your Class 10 certificate \u2014 that is the document the board checks it against.</li>'
          '<li><b>Copy the three numbers</b> \u2014 minimum age, maximum age, and the \u201cas on\u201d date (leave it as today only if the notification gives no date).</li>'
          '<li><b>Pick your category</b> \u2014 the relaxation on the maximum age is added automatically.</li>'
          '<li><b>Read the result</b> \u2014 your exact age on that date, and whether you are inside the limit.</li></ol>')
ac.append('<h2>Standard age relaxation (central pattern)</h2>'
          '<table class="dates">'
          '<tr><th>General / EWS</th><td>No relaxation</td></tr>'
          '<tr><th>OBC</th><td>+3 years on the maximum age</td></tr>'
          '<tr><th>SC / ST</th><td>+5 years on the maximum age</td></tr>'
          '<tr><th>PwBD</th><td>+10 years on the maximum age</td></tr></table>'
          '<p>This is the pattern most SSC, UPSC, railway, bank and PSU notifications follow. A few boards count age differently, and ex-servicemen get a separate rule. '
          'The official notification is always final \u2014 if its text and this calculator ever disagree, follow the notification.</p>')
ac.append('<h2>Questions</h2><dl class="faq-list">' + ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(q), esc(a)) for q, a in AGECALC_FAQ) + '</dl>')
ac.append('<h2>Related</h2><div class="rel"><a href="/exam-forms/">Exam Form Centre</a><a href="/mock-tests/">Free Mock Tests</a><a href="/tools/">All tools</a></div>')
ac.append('</section>')
ac_faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
             'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in AGECALC_FAQ]}
ac_page = replace_block(BASE, 'page:meta', page_meta('Age Calculator for Govt Exam Forms \u2014 Check Eligibility by DOB & Category',
                                                     'Enter your date of birth, the exam\u2019s minimum and maximum age and your category \u2014 instantly see your exact age on the notification\u2019s cutoff date and whether you are eligible, with OBC (+3), SC/ST (+5) and PwBD (+10) relaxation. Free, in your browser, nothing uploaded.',
                                                     'age-calculator-for-govt-exams/', extra_meta=AGECALC_CSS, jsonld=[ac_crumb_ld, ac_faq_ld]))
ac_page = replace_block(ac_page, 'page:body', '\n'.join(ac))
ac_page = ac_page.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>Age &amp; eligibility calculator for govt exams</h1>')
ac_page = ac_page.replace(HERO_P, '<p>Your date of birth, the exam\u2019s age limit, your category \u2014 one instant answer, with relaxation counted.</p>')
ac_page = ac_page.replace('</body>', AGECALC_JS + '\n</body>')
write('age-calculator-for-govt-exams/index.html', lazy_content(hide_converter(strip_home(ac_page))))

# ---- PWA: manifest and service worker (the shell is precached with this build's version)
manifest = {
    'name': 'Convert Files', 'short_name': 'Convert Files', 'id': '/', 'start_url': '/?source=pwa', 'scope': '/',
    'display': 'standalone', 'background_color': '#0F1620', 'theme_color': '#0F1620',
    'description': 'Free file converter that runs entirely on your device. Nothing is uploaded.',
    'icons': [{'src': '/assets/icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
              {'src': '/assets/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any maskable'}],
    'share_target': {'action': '/share/', 'method': 'POST', 'enctype': 'multipart/form-data',
                     'params': {'files': [{'name': 'files', 'accept': ['image/*', 'video/*', 'audio/*', 'application/pdf', 'application/zip',
                                                                       '.docx', '.xlsx', '.pptx', '.csv', '.txt', '.md', '.json', '.xml', '.epub', '.heic', '.stl', '.obj', '.glb']}]}},
    'shortcuts': [{'name': 'Compress image', 'url': '/compress-image/?source=pwa'}, {'name': 'Merge PDF', 'url': '/merge-pdf/?source=pwa'},
                  {'name': 'HEIC to JPG', 'url': '/heic-to-jpg/?source=pwa'}]
}
open('manifest.webmanifest', 'w').write(json.dumps(manifest, indent=1) + '\n')
sw = open('pages/sw.js').read()
shell = ['/', '/css/app.css?v=%s' % VER] + ['/js/%s?v=%s' % (f, VER) for f in sorted(os.listdir('js')) if f.endswith('.js')] + \
        ['/assets/fonts/manrope-latin.woff2', '/assets/fonts/sora-latin.woff2', '/assets/fonts/jetbrains-mono-latin.woff2', '/assets/favicon.svg', '/manifest.webmanifest']
open('sw.js', 'w').write(sw.replace('{{VER}}', VER).replace('{{SHELL}}', json.dumps(shell)))


# ------------------------------------------------------------- Mock Tests
# /mock-tests/ hub (EN + HI) and one page per test in MOCKTESTS. Hub design
# (Yogesh, 1 Dec 2026): card-wise index of EVERY exam — upcoming exams
# first (soonest last date first), then past exams — with the ready tests
# on top; clicking a ready card opens its test page (details + test),
# other cards open the exam's own page. The test itself is three screens
# (start / test / result) whose engine lives in js/app.js (guarded by
# #mt-data); questions ride along in a JSON script tag. Figure questions
# carry an `img` (a cleaned clip of the official print in assets/mock/,
# answer marks removed) instead of text.
def _mock_test_card(m, lang):
    hi = lang == 'hi'
    nq = len(load_json(m['data'][:-5]))
    _srch = esc(_dedupe_words((m['title_en'] + ' ' + m['title_hi'] + ' ' + m['crumb_en'] + ' ' +
                               m['slug'].replace('-', ' ')).lower()))
    return ('<article class="ecard mt-testcard" data-search="%s"><div class="ecard-head"><span class="advt-chip">%s</span>'
            '<span class="status-chip open">%s</span></div>'
            '<h3><a href="/mock-tests/%s/">%s</a></h3><p>%s</p>'
            '<div class="ecard-grid"><div class="ecell"><span>%s</span><b>%d</b></div>'
            '<div class="ecell"><span>%s</span><b>%d min</b></div>'
            '<div class="ecell"><span>Negative</span><b>−%s</b></div>'
            '<div class="ecell"><span>%s</span><b>%s</b></div></div>'
            '<p class="ecard-foot"><a class="btn primary" href="/mock-tests/%s/">%s</a>%s</p></article>' % (
        _srch,
        'MODEL · Sample Paper' if m.get('kind') == 'model' else 'PYQ · Previous Year Paper', 'TEST LIVE' if not hi else 'TEST LIVE',
        m['slug'], esc(m['title_' + lang]), esc(m['paper_' + lang]),
        'सवाल' if hi else 'Questions', nq,
        'समय' if hi else 'Time', m['minutes'], m['neg'],
        'फीस' if hi else 'Fee', 'Free',
        m['slug'], 'Mock Test शुरू करो' if hi else 'Start Mock Test',
        share_btns('Main ye free mock test de raha hoon — %s. Tum kitne score laoge? Challenge accept karo!' % m['title_' + lang],
                   '%s/mock-tests/%s/' % (DOMAIN, m['slug']), lang, small=True,
                   kind='mock', slug=m['slug'])))


def _mock_exam_card(e, lang):
    hi = lang == 'hi'
    c = e[lang]
    stage = exam_stage(e)
    _pyq_ready = e.get('mock') in MOCK_BY_SLUG
    _model_ready = e.get('model') in MOCK_BY_SLUG
    ready = _pyq_ready or _model_ready
    if stage == 'open':
        when = ('Last date: ' if not hi else 'अंतिम तिथि: ') + dstr(e['dates']['apply_end'], lang)
        chip = ('Form chal raha hai' if hi else 'Form open') if not ready else ('Mock Test LIVE' if not hi else 'Mock Test LIVE')
    else:
        when = 'Form band ho gaya' if hi else 'Form closed'
        chip = 'Exam ho gaya / result baaki' if hi else 'Exam over / result awaited'
    if ready:
        # Yogesh (2 Dec): an exam that has a PYQ gets TWO start buttons on its
        # hub card — one for the PYQ test, one for the Sample (Model) test.
        # An exam with only one test gets that one button.
        chip = ('PYQ + Sample LIVE' if (_pyq_ready and _model_ready) else
                ('Mock Test LIVE' if _pyq_ready else 'Model Test LIVE'))
        link = '/mock-tests/%s/' % (e['mock'] if _pyq_ready else e['model'])
        _btns = []
        if _pyq_ready:
            _btns.append('<a class="btn primary" href="/mock-tests/%s/">%s</a>' % (
                e['mock'], 'PYQ Test शुरू करो — Free' if hi else 'Start PYQ Test — Free'))
        if _model_ready:
            _btns.append('<a class="btn%s" href="/mock-tests/%s/">%s</a>' % (
                '' if _pyq_ready else ' primary', e['model'],
                'Sample Test शुरू करो — Free' if hi else 'Start Sample Test — Free'))
        btn = ' '.join(_btns)
    else:
        link = '/' + exam_path(e, lang)
        btn = '<a class="btn" href="%s">%s</a>' % (link, 'Exam ki jaankari' if hi else 'Exam details')
    cells = ''
    if e.get('posts'):
        cells += '<div class="ecell"><span>%s</span><b>%s</b></div>' % ('कुल पद' if hi else 'Total posts', '{:,}'.format(e['posts']))
    cells += '<div class="ecell"><span>%s</span><b>%s</b></div>' % ('स्थिति' if hi else 'Status', when)
    cells += '<div class="ecell"><span>Mock Test</span><b>%s</b></div>' % ((('PYQ + Sample ready' if _model_ready else 'Ready') if _pyq_ready else ('Model ready' if ready else 'Coming soon')),)
    return ('<article class="ecard" data-search="%s"><div class="ecard-head"><span class="advt-chip">%s</span>'
            '<span class="status-chip %s">%s</span></div>'
            '<span class="cat">%s</span><h3><a href="%s">%s</a></h3>'
            '<div class="ecard-grid">%s</div>'
            '<p class="ecard-foot">%s%s</p></article>' % (
        _search_text(e), esc(e['advt']), 'open' if ready else 'closed', chip,
        esc(e['board_' + lang]), link, esc(c['name']), cells, btn,
        # Card share (21 Dec 2026): ready test ho to wahi mock test share
        # ho (competition), warna exam page. Result-out par share nahi.
        '' if stage == 'result-out' else share_btns(
            ('Main ye free mock test de raha hoon — %s. Tum kitne score laoge? Challenge accept karo!' % c['name'])
            if ready else exam_share_text(e, lang, when),
            DOMAIN + link, lang, small=True,
            kind='mock' if ready else 'exam',
            slug=(e['mock'] if _pyq_ready else e['model']) if ready else e['slug'])))


_MOCK_FAQS = {
    'en': [
        ('Are these mock tests free?', 'Yes — every mock test here is completely free. No sign-up, no payment, nothing to install. The test runs in your browser.'),
        ('Are these real exam questions?', 'Most tests are built from the official previous-year paper of that exam, with the official answer key. Where a board never publishes its papers, the test is clearly marked as a Model Paper — original questions prepared by us on the official exam pattern, not the board\'s real questions. All tests are for practice only — we do not claim the same questions will come again.'),
        ('How does the timer work?', 'The countdown starts the moment you press Start, exactly like the real exam hall. When the time runs out, the test submits itself — and your result appears instantly.'),
        ('What feedback do I get after the test?', 'Your score with negative marking, accuracy, time per question, section-wise and topic-wise performance — and plain advice on which topics are weak and what to do next.'),
        ('Is there negative marking?', 'Yes, the same as the real paper. For RRB NTPC it is −1/3 mark per wrong answer, so guessing blindly costs you — the result shows exactly how many marks negative marking took away.'),
        ('Can I download the question paper?', 'The mock test is attempted online on this page only, so the practice stays honest. Where the board\u2019s official paper PDF is available, it is linked free on that exam\u2019s own page in the Exam Form Centre.'),
    ],
    'hi': [
        ('क्या ये mock test free हैं?', 'हाँ — यहाँ हर mock test बिल्कुल free है। कोई sign-up नहीं, कोई payment नहीं, कुछ install नहीं करना। Test आपके browser में ही चलता है।'),
        ('क्या ये असल exam के questions हैं?', 'ज़्यादातर test उस exam के official पिछले साल के paper से बने हैं, official answer key के साथ। जहाँ board अपने papers कभी public नहीं करता, वहाँ test पर साफ़ Model Paper लिखा होता है — वे official pattern पर हमारे बनाए हुए original questions हैं, board के असल questions नहीं। सारे test सिर्फ़ practice के लिए हैं — हम यह दावा नहीं करते कि यही questions फिर आएँगे।'),
        ('Timer कैसे चलता है?', 'Start दबाते ही countdown शुरू, बिल्कुल असल exam hall की तरह। समय ख़त्म होते ही test अपने आप submit हो जाता है — और result तुरंत दिखता है।'),
        ('Test के बाद feedback में क्या मिलेगा?', 'Negative marking के साथ score, accuracy, per-question time, section-wise और topic-wise performance — और साफ़ सलाह कि कौन से topics कमज़ोर हैं और आगे क्या करना है।'),
        ('क्या negative marking है?', 'हाँ, बिल्कुल असल paper जितनी। RRB NTPC में हर ग़लत जवाब पर −1/3 mark है, इसलिए अंधा guess महँगा पड़ता है — result में दिखेगा कि negative से कितने marks कटे।'),
        ('क्या question paper download हो सकता है?', 'Mock test सिर्फ़ इसी page पर online दिया जाता है, ताकि practice ईमानदार रहे। जहाँ board का official paper PDF उपलब्ध है, वह उस exam के अपने page पर free linked है।'),
    ],
}

for _lang in ('en', 'hi'):
    _hi = _lang == 'hi'
    _base = 'hi/' if _hi else ''
    # Yogesh (1 Dec): the hub keeps closed exams ONLY from boards whose exams
    # repeat in cycles (railway, SSC-type selection boards, PSCs, banks) —
    # their PYQs serve the next cycle. One-off past recruitments stay in the
    # Exam Form Centre, not here.
    _REPEAT_KEYS = ('railway recruitment', 'staff selection', 'subordinate service',
                    'public service commission', 'education service selection', 'bank',
                    'examinations authority', 'state selection board')
    _closed = sorted((e for e in EXAMS if exam_stage(e) != 'open'
                      and any(k in e['board_en'].lower() for k in _REPEAT_KEYS)),
                     key=lambda e: e['dates']['apply_end'], reverse=True)
    _all_exams = EXAMS_SORTED + _closed
    _hb = ['<section class="seo hub exam-hub">']
    _hc, _hc_ld = crumbs([('Home', '/'), ('Mock Tests', None)])
    _hb.append(_hc)
    _hb.append('<p class="lead">%s</p>' % (
        'पिछले सालों के असल exam papers, अब online test के रूप में — और जहाँ board paper public नहीं करता, वहाँ official pattern पर बने model papers (साफ़ MODEL लिखा हुआ) — timer, auto-submit और तुरंत result के साथ। नीचे card-wise exams हैं: जिनके form चल रहे हैं वे पहले (सबसे नज़दीक last date सबसे ऊपर), फिर बड़े repeat होने वाले exams (Railway, SSC, DSSSB, UPSC, bank, PSC) के पिछले cycle — जिनके papers से अगले cycle की तैयारी होती है। हर test के बाद topic-wise feedback मिलेगा कि तैयारी कहाँ कमज़ोर है। सब बिल्कुल free, कोई sign-up नहीं।' if _hi else
        'Real previous-year exam papers as online tests — and, where a board never publishes its papers, model papers built on the official pattern (clearly marked MODEL) — with a timer, auto-submit and an instant result. Below, the exams as cards: exams whose forms are still open come first (soonest last date on top), then the previous cycles of the big recurring exams (Railway, SSC, DSSSB, UPSC, banks, PSCs) whose papers the next cycle is prepared from. After every test you get topic-wise feedback on exactly where your preparation is weak. All free, no sign-up.'))
    _hb.append('<div class="exam-search"><div class="exam-search-pill"><span class="exam-search-ic" aria-hidden="true"><svg><use href="#i-search"/></svg></span>'
               '<input type="search" id="examSearch" autocomplete="off" placeholder="%s" aria-label="%s">'
               '<button type="button" class="exam-search-btn" id="examGo">%s</button></div>'
               '<p class="exam-count" id="examCount" data-showing="%s">%s</p></div>' % (
                   esc('अपना exam खोजें — जैसे NTPC, Police, Bank…' if _hi else 'Search your exam — try NTPC, Police, Bank…'),
                   esc('खोजें' if _hi else 'Search'),
                   'खोजें' if _hi else 'Search',
                   esc(('{n} में से {x} cards दिख रहे हैं') if _hi else 'Showing {x} of {n} cards'),
                   (('%d में से %d cards दिख रहे हैं' % (len(MOCKTESTS) + len(_all_exams), len(MOCKTESTS) + len(_all_exams)))) if _hi else
                   ('Showing %d of %d cards' % (len(MOCKTESTS) + len(_all_exams), len(MOCKTESTS) + len(_all_exams)))))
    _hb.append('<div class="exam-none" id="examNone" hidden><p>%s</p>'
               '<button type="button" class="btn" id="examClear">%s</button></div>' % (
                   'आपकी search से कुछ match नहीं हुआ। Board का नाम try करो — जैसे RRB, SSC, IBPS।' if _hi else
                   'Nothing matches your search. Try a board name like RRB, SSC, IBPS.',
                   'Search साफ़ करो' if _hi else 'Clear search'))
    _hb.append('<h2>%s</h2>' % ('Taiyaar Mock Tests — abhi do' if _hi else 'Ready Mock Tests — take one now'))
    _hb.append('<div class="exam-grid" id="mtTestGrid">' + ''.join(_mock_test_card(_m, _lang) for _m in MOCKTESTS) + '</div>')
    _hb.append('<h2>%s</h2>' % ('सारे Exams — Mock Test ki sthiti' if _hi else 'All Exams — Mock Test status'))
    _hb.append('<p>%s</p>' % (
        'जिन exams के official पिछले papers हमारे पास verified हैं, उनके test LIVE हैं, aur jin boards ke papers public nahi hote unke liye model papers bhi jud rahe hain। बाकी exams के test ek-ek karke ban rahe hain — pehle un exams ke jin ke form abhi chal rahe hain. Card par click karne se LIVE test wala page ya exam ki jaankari wala page khulega।' if _hi else
        'Tests are LIVE for the exams whose official previous-year papers we hold verified, and model papers are being added for exams whose boards publish no papers. Tests for the remaining exams are being built one by one — upcoming exams first. Past one-off recruitments are not listed here; they live in the Exam Form Centre. Click a card to open its live test, or the exam\u2019s detail page.'))
    _hb.append('<div class="exam-grid" id="mtExamGrid">' + ''.join(_mock_exam_card(_e, _lang) for _e in _all_exams) + '</div>')
    _hb.append('<h2>%s</h2><ul>%s</ul>' % (
        'कैसे चलता है' if _hi else 'How it works',
        ''.join('<li>%s</li>' % x for x in ([
            'Start दबाते ही timer शुरू — समय ख़त्म होते ही test अपने आप submit हो जाता है।',
            'Submit करते ही score, accuracy और per-question time के साथ पूरा result।',
            'Topic-wise feedback बताएगा कि किस topic में सुधार चाहिए और क्या करना है।',
            'Paper यहीं online देना है — download/print नहीं होता, और आपके जवाब कहीं save नहीं होते।'] if _hi else [
            'The timer starts the moment you press Start — when time runs out, the test submits itself.',
            'Instant result on submit: score, accuracy and per-question time.',
            'Topic-wise feedback tells you exactly which topics need work, and what to do next.',
            'The paper is attempted online here only — no download or print, and your answers are never saved anywhere.']))))
    _faq_items = _MOCK_FAQS[_lang]
    _hb.append('<h2>%s</h2>' % ('Aksar puche jaane wale sawal' if _hi else 'Frequently asked questions'))
    _hb.append(''.join('<details><summary>%s</summary><p>%s</p></details>' % (esc(q), esc(a)) for q, a in _faq_items))
    _hb.append('<p class="exam-disc">%s</p>' % (
        'Note: PYQ tests में पिछले exams के असल papers हैं; जिन tests पर Model Paper लिखा है, उनमें official pattern पर हमारे बनाए हुए original questions हैं। सब सिर्फ़ practice के लिए हैं। हम यह दावा नहीं करते कि यही questions आने वाले exam में आएँगे। पिछले papers पर हक़ exam board का है।' if _hi else
        'Note: PYQ tests use real previous-year exam papers; tests marked Model Paper carry original questions made by us on the official pattern. All are here for practice only. We do not claim the same questions will appear in any coming exam. The previous-year papers belong to their exam boards.'))
    _hb.append('<p class="seo-more"><a href="/%sexam-forms/">%s</a> \u00b7 '
               '<a href="/%smock-tests/" hreflang="%s" lang="%s">%s</a></p>' % (
        _base, 'Exam Form Centre — सारे खुले हुए फॉर्म' if _hi else 'Exam Form Centre — every open form',
        '' if _hi else 'hi/', 'en' if _hi else 'hi', 'en' if _hi else 'hi',
        'Mock Tests in English' if _hi else 'हिंदी में Mock Tests'))
    _hb.append('</section>')
    _faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
               'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in _faq_items]}
    _hpage = replace_block(BASE, 'page:meta', page_meta(
        'Mock Tests — Free Online PYQ और Model Papers' if _hi else
        'Free Mock Tests — PYQ & Model Papers | Convert Files',
        'पिछले सालों के असल papers और official pattern पर बने model papers के free mock test — timer, instant result, topic-wise feedback। कोई sign-up नहीं।' if _hi else
        'Free mock tests from real previous-year papers and official-pattern model papers — timer, auto-submit, instant result, topic-wise feedback. No sign-up.',
        _base + 'mock-tests/', jsonld=[_hc_ld, _faq_ld],
        extra_meta='<link rel="alternate" hreflang="en" href="%s/mock-tests/"><link rel="alternate" hreflang="hi" href="%s/hi/mock-tests/"><link rel="alternate" hreflang="x-default" href="%s/mock-tests/">' % (DOMAIN, DOMAIN, DOMAIN)))
    _hpage = replace_block(_hpage, 'page:body', '\n'.join(_hb))
    if _hi:
        _hpage = _hpage.replace('<html lang="en">', '<html lang="hi">', 1)
    _hpage = _hpage.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>Mock Tests</h1>')
    _hpage = _hpage.replace(HERO_P, '<p>%s</p>' % (
        'पिछले papers और official pattern पर बने model papers के free online test — timer, auto-submit और topic-wise feedback के साथ।' if _hi else
        'Free online tests from real previous-year papers and official-pattern model papers — timer, auto-submit and topic-wise feedback.'))
    write(_base + 'mock-tests/index.html', lazy_content(hide_converter(strip_home(_hpage))))

# Sibling-test map (Yogesh, 2 Dec): when an exam has BOTH a PYQ test and a
# Sample test, each test page links to the other, so a student who lands on
# one can reach the second test from there too.
_SIBLING = {}
for _e in EXAMS:
    if _e.get('mock') in MOCK_BY_SLUG and _e.get('model') in MOCK_BY_SLUG:
        _SIBLING[_e['mock']] = _e['model']
        _SIBLING[_e['model']] = _e['mock']
_NQ = {m['slug']: len(load_json(m['data'][:-5])) for m in MOCKTESTS}

for _m in MOCKTESTS:
    _qs = load_json(_m['data'][:-5])
    _nq = len(_qs)
    # Result-page "Aur tests do" + share/events data (Yogesh, 3 Dec): the
    # sibling test of the same exam first, then the open exams with the
    # nearest last dates (hub order), one test per exam, max 4 more.
    _more_slugs = []
    _seen_slugs = {_m['slug']}
    if _m['slug'] in _SIBLING:
        _more_slugs.append(_SIBLING[_m['slug']])
        _seen_slugs.add(_SIBLING[_m['slug']])
    for _e in EXAMS_SORTED:
        if len(_more_slugs) >= 5:
            break
        for _f in ('mock', 'model'):
            _s = _e.get(_f)
            if _s in MOCK_BY_SLUG and _s not in _seen_slugs:
                _more_slugs.append(_s)
                _seen_slugs.add(_s)
                break
    _more_meta = [{'slug': _s, 'title': MOCK_BY_SLUG[_s]['title_en'],
                   'kind': MOCK_BY_SLUG[_s].get('kind', 'pyq'),
                   'nq': _NQ[_s], 'minutes': MOCK_BY_SLUG[_s]['minutes']}
                  for _s in _more_slugs]
    # Never emit a null into the payload: 'exam'/'sibling' are URL material
    # for the result screen (app.js builds /exam-forms/<exam>/ from 'exam'),
    # so a missing value must omit the key, not ship JSON null — a consumer
    # that stringifies it produces /exam-forms/<slug>/null-style 404s.
    _payload_d = {'minutes': _m['minutes'], 'neg': _m['neg'], 'questions': _qs,
                  'slug': _m['slug'], 'title': _m['title_en'],
                  'kind': _m.get('kind', 'pyq'), 'more': _more_meta}
    if _m.get('exam_slug'):
        _payload_d['exam'] = _m['exam_slug']
    if _SIBLING.get(_m['slug']):
        _payload_d['sibling'] = _SIBLING[_m['slug']]
    _payload = json.dumps(_payload_d, ensure_ascii=False).replace('</', '<\\/')
    _secrows = ''.join('<tr><td><b>%s</b></td><td>%d</td></tr>' % (esc(s), n) for s, n in _m['sections'])
    _tc, _tc_ld = crumbs([('Home', '/'), ('Mock Tests', '/mock-tests/'), (_m['crumb_en'], None)])
    _tb = ['<div class="mt-wrap">', _tc]
    _tb.append(
        '<section id="mt-screen-start"><div class="mt-card">'
        '<h2 class="mt-h">%s</h2><p class="mt-small">%s</p>' % (esc(_m['title_en']), esc(_m['paper_en'])) +
        '<div class="mt-chips"><span class="mt-chip">%d Questions</span><span class="mt-chip">%d Minutes</span>'
        '<span class="mt-chip">Max Marks: %d</span><span class="mt-chip">Sahi jawab: +1</span>'
        '<span class="mt-chip neg">Galat jawab: −%s (negative)</span></div>' % (_nq, _m['minutes'], _nq, _m['neg']) +
        '<h3 class="mt-h3">Sections</h3><div class="mt-tablewrap"><table class="mt-table">'
        '<tr><th>Section</th><th>Questions</th></tr>' + _secrows + '</table></div>' +
        '<div class="mt-note">' + _m['note_en'] + '</div>' +
        '<h3 class="mt-h3">Instructions</h3><ul class="mt-inst">'
        '<li>Test shuru karte hi <b>%d minute ka timer</b> chalega. Samay khatm hote hi test <b>apne aap submit</b> ho jayega.</li>' % _m['minutes'] +
        '<li>Har question ke 4 options hain — ek sahi hai. <b>Clear</b> se jawab hat jayega, <b>Mark for Review</b> se sawal baad ke liye chinhit hoga.</li>'
        '<li>Right side ki palette se kisi bhi sawal par seedha ja sakte ho.</li>'
        '<li>Submit karte hi turant result — score, accuracy, speed aur <b>topic-wise feedback</b> ke saath.</li>'
        '<li>Ye test sirf isi page par chalega — paper download ya print nahi hoga, aur aapke jawab kahin save nahi hote.</li></ul>'
        '<div class="mt-btnrow"><button class="btn primary" id="mt-start" style="font-size:16px">Start Test →</button></div>' +
        (('<p class="mt-small" style="text-align:center;margin-top:10px">Isi exam ka dusra test bhi do: '
          '<a href="/mock-tests/%s/"><b>%s</b></a></p>' % (
              _SIBLING[_m['slug']],
              'Sample Mock Test (Model Paper) →' if MOCK_BY_SLUG[_SIBLING[_m['slug']]].get('kind') == 'model'
              else 'PYQ Test (asal Previous-Year Paper) →')) if _m['slug'] in _SIBLING else '') +
        (('<div class="mt-share"><span class="mt-small"><b>Ye test doston ke saath share karo:</b></span>'
         '<button class="btn sm" id="mt-share-web" hidden>Share karo</button>'
         '<a class="btn sm wa-share" target="_blank" rel="noopener" data-share-kind="mock" data-share-slug="%s" data-share-channel="whatsapp" href="https://wa.me/?text=%s">' + WA_SVG + ' Share on WhatsApp</a>'
         '<a class="btn sm tg-share" target="_blank" rel="noopener" data-share-kind="mock" data-share-slug="%s" data-share-channel="telegram" href="https://t.me/share/url?url=%s&text=%s">' + TG_SVG + ' Share on Telegram</a></div>'
         ) % (_m['slug'], _urlquote('Main ye free mock test de raha hoon — %s. Timer, instant result aur topic-wise feedback ke saath. Tum kitne score laoge? Challenge accept karo: %s/mock-tests/%s/' % (_m['title_en'], DOMAIN, _m['slug'])),
            _m['slug'], _urlquote('%s/mock-tests/%s/' % (DOMAIN, _m['slug'])),
            _urlquote('Main ye free mock test de raha hoon — %s. Tum kitne score laoge? Challenge accept karo!' % _m['title_en']))) +
        '</div></section>')
    _tb.append(
        '<section id="mt-screen-test" hidden><div class="mt-topbar"><div class="mt-topbar-in">'
        '<b>' + esc(_m['crumb_en']) + (' · Model Test' if _m.get('kind') == 'model' else ' · PYQ Test') + '</b><span class="mt-small" id="mt-att"></span>'
        '<div class="mt-timer" id="mt-timer">%d:00</div>' % _m['minutes'] +
        '<button class="btn primary" id="mt-submit-top">Submit Test</button></div>'
        '<div class="mt-progress"><i id="mt-prog"></i></div></div>'
        '<div class="mt-layout"><div class="mt-card" id="mt-qcard"></div>'
        '<div class="mt-card"><b>Question Palette</b><div class="mt-grid" id="mt-palette"></div>'
        '<div class="mt-legend"><span><i style="background:var(--ok)"></i>Answered</span>'
        '<span><i style="background:var(--err-soft);border:1px solid var(--err)"></i>Not answered</span>'
        '<span><i style="background:var(--pop)"></i>Marked</span>'
        '<span><i style="background:var(--surface);border:1px solid var(--line)"></i>Not visited</span></div>'
        '<div class="mt-btnrow"><button class="btn primary" id="mt-submit2" style="width:100%">Submit Test</button></div>'
        '</div></div></section>')
    _tb.append('<section id="mt-result" hidden></section>')
    # Static content block (audit 22 Dec 2026, P1-6 / Top-5 Fix 4): the mock
    # detail page was thin static HTML (~769 words, FAQ 0) — pattern spec,
    # topics and the exam/Form Kit links lived only in JS (start chips +
    # result screen), invisible to crawlers and to anyone who does not
    # finish the test. This block sits BELOW the test UI (start flow
    # untouched, result-screen tool strip in app.js unchanged) and states
    # only what mocktests.json / the question file / exams.json already
    # hold: counts, minutes, negative marking, section split, the topics
    # actually asked (counted from the questions, never an invented
    # syllabus), the question language (detected from the questions), the
    # linked exam page and that exam's own Form Kit tools. Hindi mock
    # DETAIL pages do not exist (only the /hi/mock-tests/ hub), so this
    # lands on the EN detail pages; the copy keeps the page's Hinglish
    # voice.
    _is_model_pre = _m.get('kind') == 'model'
    _exam = _EXAM_BY_SLUG.get(_m.get('exam_slug') or '')
    _neg_s = str(_m['neg'])
    _neg_zero = _neg_s in ('0', '0.0')
    _neg_txt = 'koi negative marking nahi' if _neg_zero else 'har galat jawab par −%s mark' % _neg_s
    _topic_counts = {}
    for _q in _qs:
        if _q.get('topic'):
            _topic_counts[_q['topic']] = _topic_counts.get(_q['topic'], 0) + 1
    _top_topics = sorted(_topic_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    _dev_q = sum(1 for _q in _qs if re.search(r'[\u0900-\u097F]', _q.get('q') or ''))
    if _dev_q == _nq:
        _lang_txt = 'Is test ke saare sawal Hindi me hain.'
    elif _dev_q:
        _lang_txt = 'Is test me kuch sawal Hindi me aur kuch English me hain (%d sawal Hindi me).' % _dev_q
    else:
        _lang_txt = 'Is test ke saare sawal English me hain.'
    _kind_txt = ('Ye ek model (sample) paper hai — official exam pattern par humare banaye hue original questions, board ke asal questions nahi.'
                 if _is_model_pre else
                 'Ye asal previous-year paper hai (%s), online test ke roop me.' % _m['paper_en'])
    _sec_spec = ''.join('<tr><td><b>%s</b></td><td>%d</td><td>%d</td></tr>' % (esc(s), n, n)
                        for s, n in _m['sections'])
    _topic_rows = ''.join('<tr><td>%s</td><td>%d</td></tr>' % (esc(t), n) for t, n in _top_topics)
    _sb = ['<section class="mt-card mt-static" aria-label="Test ki jaankari">']
    _sb.append('<h2 class="mt-h">%s — Exam Pattern aur Test ki Jaankari</h2>' % esc(_m['crumb_en']))
    _sb.append('<p>%s Is free online mock test me <b>%d questions</b> hain, <b>%d minute</b> ka timer hai aur '
               'kul <b>%d marks</b> hain — har sahi jawab par +1 mark, %s, aur khali chhoda sawal 0. '
               'Submit karte hi score, accuracy aur topic-wise feedback turant milta hai. Koi sign-up ya login nahi chahiye.</p>'
               % (esc(_kind_txt), _nq, _m['minutes'], _nq, _neg_txt))
    _sb.append('<h3 class="mt-h3">Pattern — section-wise questions aur marks</h3>'
               '<div class="mt-tablewrap"><table class="mt-table">'
               '<tr><th>Section</th><th>Questions</th><th>Marks</th></tr>' + _sec_spec +
               '<tr><td><b>Kul (Total)</b></td><td><b>%d</b></td><td><b>%d</b></td></tr></table></div>'
               '<p class="mt-small">Samay: %d minute · Sahi jawab: +1 · Galat jawab: %s · Khali chhoda: 0</p>'
               % (_nq, _nq, _m['minutes'], '0 (koi katauti nahi)' if _neg_zero else '−' + _neg_s))
    if _topic_rows:
        _sb.append('<h3 class="mt-h3">Is test ke mukhya topics</h3>'
                   '<p>Neeche wahi topics hain jo is test ke sawalon me asal me aaye hain, sawalon ki ginti ke saath — '
                   'taiyaari me inhi par sabse zyada dhyaan do. Result ke baad topic-wise feedback batayega ki kaun sa topic kamzor hai.</p>'
                   '<div class="mt-tablewrap"><table class="mt-table">'
                   '<tr><th>Topic</th><th>Questions</th></tr>' + _topic_rows + '</table></div>')
    _sb.append('<h3 class="mt-h3">Test kaise dein — step by step</h3><ol class="mt-inst">'
               '<li>Upar <b>Start Test</b> dabao — %d minute ka timer turant shuru ho jayega, bilkul asal exam hall ki tarah.</li>' % _m['minutes'] +
               '<li>Har sawal ke 4 options me se ek chuno. <b>Clear</b> se jawab hatege, <b>Mark for Review</b> se sawal baad ke liye chinhit hoga, aur question palette se kisi bhi sawal par seedha ja sakte ho.</li>'
               '<li>%s — isliye jin sawalon me bilkul andaza nahi, unhe khali chhodna samajhdari hai.</li>' % (
                   'Is test me negative marking nahi hai' if _neg_zero else
                   'Har galat jawab par −%s mark katega' % _neg_s) +
               '<li><b>Submit Test</b> dabate hi (ya samay khatm hote hi apne aap) result turant dikhega — score, accuracy, section-wise aur topic-wise feedback ke saath.</li>'
               '<li>Result ke baad kamzor topics theek karke yehi test kuch din baad dobara do aur score compare karo. Jawab kahin save nahi hote, isliye test kitni bhi baar de sakte ho.</li></ol>')
    if _exam:
        _stage = exam_stage(_exam)
        if _stage == 'open' and _exam['dates']['apply_end'] >= _ist_today().isoformat():
            _exam_line = ('Form abhi khula hai — last date <b>%s</b>. Eligibility, fees, photo-signature size aur official apply link exam ke apne page par hai.'
                          % dstr(_exam['dates']['apply_end']))
        elif _stage == 'open':
            _exam_line = ('Form ki last date <b>%s</b> thi — taaza sthiti (correction window, admit card, exam date) exam ke apne page par check karo.'
                          % dstr(_exam['dates']['apply_end']))
        elif _stage == 'result-out':
            _exam_line = 'Is exam ka result aa chuka hai — result aur official links exam ke apne page par hain. Ye test agle cycle ki taiyaari ke liye hai.'
        else:
            _exam_line = 'Form band ho chuka hai — admit card, exam aur result updates exam ke apne page par milenge. Ye test taiyaari ke liye hai.'
        _sb.append('<h3 class="mt-h3">%s — exam ki poori jaankari</h3><p>%s</p>'
                   '<div class="mt-btnrow"><a class="btn primary" href="/exam-forms/%s/">%s — Exam Page Dekho</a>'
                   '<a class="btn" href="/exam-forms/">Saare Khule Forms</a>'
                   '<a class="btn" href="/mock-tests/">Saare Mock Tests</a></div>'
                   % (esc(_m['crumb_en']), _exam_line, _exam['slug'], esc(_exam['en']['name'])))
        _kit_cards = []
        for _k in _exam['en'].get('kit') or []:
            if isinstance(_k, dict) and _k.get('tool'):
                _kslug = kit_tool_slug(_k['tool'], _k.get('title') or '', _k.get('text') or '')
                _kit_cards.append('<div class="kitcard"><h3>%s</h3><p>%s</p>'
                                  '<a class="btn primary" href="/%s/">%s</a></div>'
                                  % (esc(_k.get('title') or ''), esc(_k.get('text') or ''),
                                     _kslug, esc(tool_btn_label(_kslug))))
        if not _kit_cards:
            _kit_cards = ['<div class="kitcard"><h3>Photo resize karo</h3><p>Form ke liye photo ko sahi size aur KB me karo — browser me hi, kuch upload nahi hota.</p><a class="btn primary" href="/resize-image/">Resize Image</a></div>',
                          '<div class="kitcard"><h3>Photo/signature compress karo</h3><p>Photo ya signature ki file ko form ki KB limit ke andar lao.</p><a class="btn primary" href="/compress-image/">Compress Image</a></div>',
                          '<div class="kitcard"><h3>Document PDF chhota karo</h3><p>Certificate ya document PDF badi hai to use form ki limit ke andar compress karo.</p><a class="btn primary" href="/compress-pdf/">Compress PDF</a></div>']
        _gsl = (_exam.get('guide') or {}).get('en')
        _guide_line = ''
        if _gsl and _gsl in GUIDE_BY_SLUG:
            _guide_line = ('<p>Photo aur signature ke niyam poori detail me chahiye? <a href="/blog/%s/"><b>%s</b></a></p>'
                           % (_gsl, esc(GUIDE_BY_SLUG[_gsl]['title'])))
        _sb.append('<h3 class="mt-h3">Form Kit — photo, signature aur document yahin taiyaar karo (free)</h3>'
                   '<div class="kit">%s</div>%s'
                   '<p class="mt-small">Saare tools tumhare browser me hi chalte hain — koi file upload nahi hoti, koi sign-up nahi.</p>'
                   % (''.join(_kit_cards), _guide_line))
    _mt_faqs = [
        ('Kya ye %s mock test free hai? Login ya sign-up chahiye?' % _m['crumb_en'],
         'Haan, bilkul free hai. Koi login, sign-up, payment ya app install nahi chahiye — test seedha tumhare browser me chalta hai aur tumhare jawab kahin save nahi hote.'),
        ('Kya ye board ka asal paper hai?' if _is_model_pre else 'Kya ye asal previous-year paper hai?',
         ('Nahi — ye ek model (sample) paper hai: official exam pattern (%d questions, %d minute, %s) par humare banaye hue original questions. Board ke asal questions nahi hain, aur hum ye dawa nahi karte ki yehi sawal asal exam me aayenge.'
          % (_nq, _m['minutes'], _neg_txt)) if _is_model_pre else
         ('Haan — %s. Wahi paper yahan online test ke roop me diya gaya hai, timer aur negative marking ke saath. Ye sirf practice ke liye hai; hum ye dawa nahi karte ki yehi sawal aane wale exam me aayenge.'
          % _m['paper_en'])),
        ('Result kab milega? Kya turant score dikhega?',
         'Haan, submit karte hi turant. Score (%d marks me se, negative marking ke baad), accuracy, section-wise aur topic-wise feedback — sab usi samay dikhta hai. Agar %d minute ka samay khatm ho jaye to test apne aap submit ho jata hai.'
         % (_nq, _m['minutes'])),
        ('Negative marking kitni hai?',
         ('Is test me koi negative marking nahi hai — galat jawab par 0, sahi par +1. Isliye har sawal attempt karna faydemand hai.'
          if _neg_zero else
          'Har sahi jawab par +1 mark, har galat jawab par −%s mark, aur khali chhode sawal par 0. Jin sawalon me bilkul andaza nahi hai, unhe khali chhodna is paper me faydemand hai.' % _neg_s)),
        ('Sawal Hindi me hain ya English me?', _lang_txt),
    ]
    _sb.append('<h3 class="mt-h3">Aksar puche jaane wale sawal (FAQ)</h3><div class="faq">'
               + ''.join('<details><summary>%s</summary><p>%s</p></details>' % (esc(q), esc(a)) for q, a in _mt_faqs)
               + '</div></section>')
    _tb.append(''.join(_sb))
    _tb.append(
        '<div class="mt-card"><h3 class="mt-h3" style="margin-top:0">Roz ke exam updates — channel join karo</h3>'
        '<div class="chan-join">'
        '<a class="btn primary" href="https://t.me/convertfilesin" target="_blank" rel="noopener">' + TG_SVG + ' Telegram Channel Join Karo</a>'
        '<a class="btn" href="https://whatsapp.com/channel/0029Vb9rTow9MF8uLafFiR0Q" target="_blank" rel="noopener">' + WA_SVG + ' WhatsApp Channel Join Karo</a></div>'
        '<p class="mt-small" style="margin-top:8px">Naye forms, last dates, admit cards aur results — roz seedha tumhare phone par, bilkul free.</p></div>')
    _tb.append(
        '<div class="mt-modal" id="mt-modal"><div class="mt-box">'
        '<h3 class="mt-h3" style="margin-top:0">Submit karein?</h3><p id="mt-modal-text"></p>'
        '<div class="mt-btnrow"><button class="btn" id="mt-modal-no">Wapas jao</button>'
        '<button class="btn primary" id="mt-modal-yes">Haan, Submit karo</button></div></div></div>')
    _tb.append('<script type="application/json" id="mt-data">' + _payload + '</script>')
    _tb.append('</div>')
    _is_model = _m.get('kind') == 'model'
    # SEO (1 Dec 2026): kind-aware title/description carrying the question
    # count and the search phrases candidates actually type ('Previous Year
    # Paper' / 'Sample Practice Paper', 'Free Online Mock Test'), built only
    # from fields already in mocktests.json. Plus a Quiz schema block that
    # states only what the page verifiably is — free, timed, about this exam.
    _mt_title = ('%s — Sample Practice Paper (Model Test), %d Questions, Free Online' % (_m['crumb_en'], _nq)) if _is_model else \
        ('%s Previous Year Paper — %d Questions, Free Online Mock Test' % (_m['crumb_en'], _nq))
    _mt_desc = ('Free online model test — %s sample practice paper (official pattern): %d questions, %d min timer, auto-submit, instant result & feedback. No sign-up.' % (_m['crumb_en'], _nq, _m['minutes'])) if _is_model else \
        ('Free online mock test — %s ka asal previous-year paper: %d questions, %d min timer, auto-submit, instant result & topic-wise feedback. No sign-up.' % (_m['crumb_en'], _nq, _m['minutes']))
    _quiz_ld = {'@context': 'https://schema.org', '@type': 'Quiz', 'name': _m['title_en'],
                'url': DOMAIN + '/mock-tests/' + _m['slug'] + '/', 'description': _mt_desc,
                'inLanguage': 'en-IN', 'isAccessibleForFree': True,
                'timeRequired': 'PT%dM' % _m['minutes'],
                'about': {'@type': 'Thing', 'name': _m['crumb_en']},
                'publisher': {'@type': 'Organization', 'name': 'Convert Files', 'url': DOMAIN + '/'}}
    _mt_faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage',
                  'mainEntity': [{'@type': 'Question', 'name': q,
                                  'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in _mt_faqs]}
    _tpage = replace_block(BASE, 'page:meta', page_meta(
        _mt_title, _mt_desc,
        'mock-tests/' + _m['slug'] + '/', jsonld=[_tc_ld, _quiz_ld, _mt_faq_ld]))
    _tpage = replace_block(_tpage, 'page:body', '\n'.join(_tb))
    _tpage = _tpage.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>%s — Mock Test</h1>' % esc(_m['crumb_en']))
    _tpage = _tpage.replace(HERO_P, ('<p>Official pattern par bana model (sample) paper, online test ke roop me — %d minute timer, instant result aur topic-wise feedback. Free, no sign-up.</p>' % _m['minutes']) if _is_model else
        ('<p>Asal previous-year paper, online test ke roop me — %d minute timer, instant result aur topic-wise feedback. Free, no sign-up.</p>' % _m['minutes']))
    write('mock-tests/' + _m['slug'] + '/index.html', lazy_content(hide_converter(strip_home(_tpage))))


# ------------------------------------------------------------- Web Stories
# AMP story pages (standalone documents, not the BASE template) + the
# /stories/ hub. Facts come from exams.json via STORY_MAP; the last page
# carries the amp-story-page-outlink to the exam's own page.
_AMP_BOILER = ('<style amp-boilerplate>body{-webkit-animation:-amp-start 8s steps(1,end) 0s 1 normal both;'
               '-moz-animation:-amp-start 8s steps(1,end) 0s 1 normal both;-ms-animation:-amp-start 8s steps(1,end) 0s 1 normal both;'
               'animation:-amp-start 8s steps(1,end) 0s 1 normal both}'
               '@-webkit-keyframes -amp-start{from{visibility:hidden}to{visibility:visible}}'
               '@-moz-keyframes -amp-start{from{visibility:hidden}to{visibility:visible}}'
               '@-ms-keyframes -amp-start{from{visibility:hidden}to{visibility:visible}}'
               '@-o-keyframes -amp-start{from{visibility:hidden}to{visibility:visible}}'
               '@keyframes -amp-start{from{visibility:hidden}to{visibility:visible}}</style>'
               '<noscript><style amp-boilerplate>body{-webkit-animation:none;-moz-animation:none;'
               '-ms-animation:none;animation:none}</style></noscript>')
# A story lives only while its exam is open: drop built story folders whose
# exam has closed (or left stories.json), so a stale story never stays live.
import glob as _glob_st
import shutil as _shutil_st
for _d in _glob_st.glob('stories/*/'):
    _slug = _d.rstrip('/').split('/')[-1]
    if _slug not in STORY_MAP:
        _shutil_st.rmtree(_d, ignore_errors=True)
for _d in _glob_st.glob('assets/stories/*/'):
    _slug = _d.rstrip('/').split('/')[-1]
    if _slug not in STORY_MAP:
        _shutil_st.rmtree(_d, ignore_errors=True)
for _slug, (_e, _s) in STORY_MAP.items():
    _pages = []
    # Panel-recruitment exams (posts None) carry no vacancy count.
    _posts_txt = '{:,} posts'.format(_e['posts']) if _e.get('posts') else 'panel recruitment'
    _alts = ['%s — %s, last date aur poori jankari' % (_s['kicker'], _posts_txt),
             '%s — last date' % _s['kicker'], '%s — eligibility aur fee' % _s['kicker'],
             '%s — photo aur signature size' % _s['kicker'], '%s — poori jankari aur apply link' % _s['kicker']]
    for _i in range(1, 6):
        _outlink = ''
        if _i == 5:
            _outlink = ('<amp-story-page-outlink layout="nodisplay">'
                        '<a href="%s/exam-forms/%s/">Poori Jankari + Apply Link</a>'
                        '</amp-story-page-outlink>' % (DOMAIN, _slug))
        _pages.append('<amp-story-page id="page%d"><amp-story-grid-layer template="fill">'
                      '<amp-img src="%s/assets/stories/%s/p%d.jpg" width="1080" height="1920" '
                      'layout="responsive" alt="%s"></amp-img></amp-story-grid-layer>%s</amp-story-page>'
                      % (_i, DOMAIN, _slug, _i, esc(_alts[_i - 1]), _outlink))
    _story_html = (
        '<!doctype html><html amp lang="en"><head><meta charset="utf-8">'
        '<title>%s — Web Story | ConvertFiles</title>'
        '<link rel="canonical" href="%s/stories/%s/">'
        '<meta name="viewport" content="width=device-width,minimum-scale=1,initial-scale=1">'
        '<meta name="description" content="%s">'
        '<script async src="https://cdn.ampproject.org/v0.js"></script>'
        '<script async custom-element="amp-story" src="https://cdn.ampproject.org/v0/amp-story-1.0.js"></script>'
        '%s</head><body>'
        '<amp-story standalone title="%s" publisher="ConvertFiles" '
        'publisher-logo-src="%s/assets/logo.png" poster-portrait-src="%s/assets/stories/%s/p1.jpg">'
        '%s</amp-story></body></html>'
        % (esc(_e['en']['name']), DOMAIN, _slug,
           esc('%s: %s, last date %s — eligibility, fee, photo-signature size aur apply link, 5 slides me.' % (
               _e['en']['name'], _posts_txt, dstr(_e['dates']['apply_end'], 'en'))),
           _AMP_BOILER, esc(_e['en']['name']), DOMAIN, DOMAIN, _slug, ''.join(_pages)))
    write('stories/' + _slug + '/index.html', _story_html)

if STORY_MAP:
    _shb = ['<section class="seo hub exam-hub">']
    _sc, _sc_ld = crumbs([('Home', '/'), ('Web Stories', None)])
    _shb.append(_sc)
    _shb.append('<p class="lead">Har bade exam ki kahani, 5 slides me — posts, last date, eligibility, fee aur photo-signature size. Slide par tap karo, poori story dekho, aur aakhir me seedha exam ke page par jao.</p>')
    _scards = []
    for _e in EXAMS_SORTED:
        if _e['slug'] not in STORY_MAP:
            continue
        _card_posts = '{:,}'.format(_e['posts']) if _e.get('posts') else 'Panel'
        _scards.append('<article class="ecard"><div class="ecard-head"><span class="advt-chip">%s</span>'
                       '<span class="status-chip open">WEB STORY</span></div>'
                       '<a href="/stories/%s/"><img src="/assets/stories/%s/p1.jpg" alt="%s" '
                       'width="1080" height="1920" decoding="async" '
                       'style="width:100%%;height:auto;border-radius:12px" loading="lazy"></a>'
                       '<h3><a href="/stories/%s/">%s</a></h3>'
                       '<div class="ecard-grid"><div class="ecell"><span>Total posts</span><b>%s</b></div>'
                       '<div class="ecell"><span>Last date</span><b>%s</b></div></div>'
                       '<p><a class="btn primary" href="/stories/%s/">Story Dekho</a> '
                       '<a class="btn" href="/exam-forms/%s/">Exam Page</a></p></article>'
                       % (esc(_e['advt']), _e['slug'], _e['slug'], esc(_e['en']['name']),
                          _e['slug'], esc(_e['en']['name']), _card_posts,
                          dstr(_e['dates']['apply_end'], 'en'), _e['slug'], _e['slug']))
    _shb.append('<div class="exam-grid">' + ''.join(_scards) + '</div>')
    _shb.append('</section>')
    _spage = replace_block(BASE, 'page:meta', page_meta(
        'Web Stories — Sarkari Exam ki Jankari 5 Slides Me | ConvertFiles',
        'Bade sarkari exams ki web stories: posts, last date, eligibility, fee aur photo-signature size — 5 slides me, seedha apply link ke saath.',
        'stories/', jsonld=[_sc_ld]))
    _spage = replace_block(_spage, 'page:body', '\n'.join(_shb))
    _spage = _spage.replace('<h1>Free Online File Converter<br><span class="h1-accent">Nothing Uploaded. Ever.</span></h1>', '<h1>Web Stories</h1>')
    _spage = _spage.replace(HERO_P, '<p>Har exam, 5 slides me — tap karke dekho, aakhir me poori jankari aur apply link.</p>')
    write('stories/index.html', lazy_content(hide_converter(strip_home(_spage))))


# ------------------------------------------------------------- IndexNow key
# Bing, Yandex, DuckDuckGo and Yahoo accept URL submissions signed by a key the
# site hosts at /<key>.txt. seo/indexnow.py does the submitting.
_ink = SITE.get('indexnow_key', '').strip()
if _ink:
    open(_ink + '.txt', 'w').write(_ink)   # not write(): it is not a page for the sitemap

# -------------------------------------------------------------- legal pages
shell = open('pages/_shell.html').read()
for name in ['about', 'privacy', 'terms', 'contact', 'support']:
    raw = open('pages/%s.html' % name).read()
    title = re.search(r'<!-- title: (.*?) -->', raw).group(1)
    desc = re.search(r'<!-- description: (.*?) -->', raw).group(1)
    content = re.sub(r'<!-- (title|description): .*? -->\n', '', raw)
    ga = SITE.get('ga4_measurement_id', '').strip()
    content = re.sub(r'\{\{#ga\}\}(.*?)\{\{/ga\}\}', (r'\1' if ga else ''), content, flags=re.S)
    page = shell
    for k, v in {'title': title, 'description': desc, 'path': name + '.html', 'domain': DOMAIN, 'v': VER, 'robots': '',
                 'head': site_head(), 'content': content}.items():
        page = page.replace('{{%s}}' % k, v)
    for k, v in {'email': SITE.get('contact_email', ''), 'date': TODAY, 'host': HOST,
                 'exams': '{:,}'.format(len(EXAMS)), 'tests': '{:,}'.format(len(MOCKTESTS)),
                 'pairs': '{:,}'.format(STATS_PAIRS),
                 'articles': '{:,}'.format(len(CONTENT['GUIDES']))}.items():
        page = page.replace('{{%s}}' % k, v)
    write(name + '.html', page)


# Security / trust pages (Yogesh, 23 Dec 2026 sangam): "file upload hi
# nahi hoti" zor se, EN + HI, asli numbers ke saath. Koi jhootha badge
# nahi — jo sach hai wahi, aur khud check karne ka tareeka bhi.
for _slang in ('en', 'hi'):
    _shi = _slang == 'hi'
    _spath = 'hi/security.html' if _shi else 'security.html'
    if _shi:
        _stitle = 'सुरक्षा — आपकी फाइल upload ही नहीं होती'
        _sdesc = 'ConvertFiles पर कोई फाइल upload नहीं होती। हर conversion आपके browser में होता है — Aadhaar, certificate और photo आपके device से बाहर नहीं जाते। खुद check करने का तरीका भी दिया है।'
        _sbody = """<h1>सुरक्षा — आपकी फाइल upload ही नहीं होती</h1>
<p class="upd">आखिरी update {{date}} &middot; {{host}}</p>
<div class="card"><p><strong>Seedhi baat:</strong> dusri websites aapki file apne server par le jaati hain, wahan convert karti hain aur kuch samay copy rakhti hain. ConvertFiles par file jaati hi nahi — conversion aapke browser ke andar, aapke phone/computer par hota hai. Jo cheez gayi hi nahi, use delete karne ka sawal hi nahi uthta.</p></div>
<div class="trust-grid">
<div class="trust-card"><b>0</b><span>files uploaded — kabhi nahi</span></div>
<div class="trust-card"><b>{{exams}}</b><span>sarkari exams Exam Form Centre me</span></div>
<div class="trust-card"><b>{{tests}}</b><span>free mock tests</span></div>
<div class="trust-card"><b>{{pairs}}</b><span>converter pages, har ek ki apni guide</span></div>
</div>
<h2>Khud check karo — 1 minute me</h2>
<ol><li>Browser me developer tools kholo (F12), Network tab par jao.</li>
<li>Yahan koi file convert karo.</li>
<li>Dekho: converter ki library pehli baar aayegi, lekin aapki file kahin jaati hui nahi dikhegi — koi request use bahar nahi le jaati.</li></ol>
<h2>Exam form ke documents ke liye kyun surakshit hai</h2>
<p>Aadhaar, certificate, photo, signature — ye sabse nazuk documents hain. Yahan ye aapke device se bahar nahi jaate, isliye kisi server par inki copy banti hi nahi. Form hamesha sirf official sarkari portal par submit hota hai; ConvertFiles koi sarkari website nahi hai aur yahan koi form submit nahi hota.</p>
<h2>Kya collect hota hai</h2>
<p>Naam, email, account — kuch nahi manga jata. Convert ki hui file ki copy sirf aapke browser me rehti hai (My files tab), "Clear all" se hat jati hai. Poori detail <a href="/privacy.html">Privacy Policy</a> me hai.</p>
<p><a class="btn primary" href="/exam-forms/">Exam forms dekho</a> <a class="btn" href="/tools/">Saare tools</a> <a class="btn" href="/security.html" hreflang="en" lang="en">Read in English</a></p>"""
    else:
        _stitle = 'Security — Your File Is Never Uploaded'
        _sdesc = 'No file is ever uploaded on ConvertFiles. Every conversion runs inside your browser — your Aadhaar, certificates and photos never leave your device. Includes how to check it yourself.'
        _sbody = """<h1>Security — your file is never uploaded</h1>
<p class="upd">Last updated {{date}} &middot; {{host}}</p>
<div class="card"><p><strong>The short version:</strong> other websites take your file to their server, convert it there and keep a copy for a while. On ConvertFiles the file never goes anywhere — conversion happens inside your browser, on your own phone or computer. What was never sent never needs deleting.</p></div>
<div class="trust-grid">
<div class="trust-card"><b>0</b><span>files uploaded — ever</span></div>
<div class="trust-card"><b>{{exams}}</b><span>sarkari exams in the Exam Form Centre</span></div>
<div class="trust-card"><b>{{tests}}</b><span>free mock tests</span></div>
<div class="trust-card"><b>{{pairs}}</b><span>converter pages, each with its own guide</span></div>
</div>
<h2>Check it yourself — in one minute</h2>
<ol><li>Open your browser developer tools (F12) and go to the Network tab.</li>
<li>Convert any file here.</li>
<li>Watch: the converter library is fetched the first time, but no request carries your file out.</li></ol>
<h2>Why this matters for exam documents</h2>
<p>Aadhaar, certificates, photos and signatures are your most sensitive documents. Here they never leave your device, so no copy of them exists on any server. Forms are always submitted only on the official government portal; ConvertFiles is not a government website and no form is submitted here.</p>
<h2>What is collected</h2>
<p>No name, email or account is ever asked for. A copy of each converted file stays only in your browser (the My files tab) and "Clear all" removes it. Full detail is in the <a href="/privacy.html">Privacy Policy</a>.</p>
<p><a class="btn primary" href="/exam-forms/">See exam forms</a> <a class="btn" href="/tools/">All tools</a> <a class="btn" href="/hi/security.html" hreflang="hi" lang="hi">हिंदी में पढ़ो</a></p>"""
    _spage = shell
    _shl = ('<link rel="alternate" hreflang="en" href="%s/security.html">'
            '<link rel="alternate" hreflang="hi" href="%s/hi/security.html">'
            '<link rel="alternate" hreflang="x-default" href="%s/security.html">') % (DOMAIN, DOMAIN, DOMAIN)
    for k, v in {'title': _stitle, 'description': _sdesc, 'path': _spath,
                 'domain': DOMAIN, 'v': VER, 'robots': '', 'head': site_head() + _shl,
                 'content': _sbody}.items():
        _spage = _spage.replace('{{%s}}' % k, v)
    for k, v in {'email': SITE.get('contact_email', ''), 'date': TODAY, 'host': HOST,
                 'exams': '{:,}'.format(len(EXAMS)), 'tests': '{:,}'.format(len(MOCKTESTS)),
                 'pairs': '{:,}'.format(STATS_PAIRS)}.items():
        _spage = _spage.replace('{{%s}}' % k, v)
    if _shi:
        _spage = _spage.replace('<html lang="en">', '<html lang="hi">', 1)
    write(_spath, _spage)

nf = shell
for k, v in {'title': 'Page not found', 'description': 'That link does not go anywhere. Head back to Convert Files to convert images, PDF, Word, Excel, audio, video and 3D models for free.', 'path': '404.html', 'domain': DOMAIN, 'v': VER, 'head': site_head(),
             'robots': '\n<meta name="robots" content="noindex,follow">',
             'content': '<h1>Page not found</h1><p class="upd">That link does not go anywhere.</p><p><a class="btn primary" href="/">Back to the converter</a></p>'}.items():
    nf = nf.replace('{{%s}}' % k, v)
write('404.html', nf)


# --------------------------------------------------------------- admin
adm = open('admin/index.html').read()
adm = re.sub(r'\?v=[0-9a-f]+', '?v=' + VER, adm)
adm = replace_block(adm, 'site:head', site_head())
open('admin/index.html', 'w').write(adm)

# --------------------------------------------------- redirect stubs (404 fix)
# Guessed/AI-invented URLs that real visitors (mostly AI assistants citing
# plausible-looking slugs) land on: GA4 showed ~71 views on the 404 page in
# Dec 2026, almost all /exam-forms/<guessed-slug>/ for exams we do not carry
# under that name. Each stub is a noindex meta-refresh page (same pattern as
# the retired guide stubs), written directly instead of via write() so it
# stays OUT of GENERATED and therefore out of the sitemap; the stale-file
# guard below allowlists noindex files. Target is the nearest real page for
# the same exam where one exists, else the hub — never a different exam
# dressed up as the one asked for. Add new guessed slugs here as they show
# up in GA4's 404 traffic.
_HUB = '/exam-forms/'
REDIRECT_STUBS = {
    # guessed exam slugs with a nearest real page
    'exam-forms/ap-police-constable-2026': '/exam-forms/ap-police-slprb-recruitment-2026/',
    'exam-forms/odisha-police-constable-2026': '/exam-forms/odisha-police-constable/',
    'exam-forms/rpsc-ras-2026': '/exam-forms/rpsc-ras-prelims-2026/',
    'exam-forms/ibps-po-2026': '/exam-forms/ibps-po-interview-2026/',
    'exam-forms/ssc-cgl-2026': '/exam-forms/ssc-cgl-2026-tier1-result/',
    'exam-forms/india-post-gds-2026': '/exam-forms/india-post-gds-schedule-2-result/',
    # guessed exam slugs we do not carry -> hub (all live exams listed there)
    'exam-forms/jkssb-junior-assistant-2026': _HUB,
    'exam-forms/mp-police-constable-2026': _HUB,
    'exam-forms/assam-police-constable-2026': _HUB,
    'exam-forms/jharkhand-police-constable-2026': _HUB,
    'exam-forms/karnataka-police-constable-2026': _HUB,
    'exam-forms/punjab-police-constable-2026': _HUB,
    'exam-forms/rajasthan-police-constable-2026': _HUB,
    'exam-forms/maharashtra-police-bharti-2026': _HUB,
    'exam-forms/army-agniveer-2026': _HUB,
    'exam-forms/ssc-gd-constable-2026': _HUB,
    'exam-forms/tnpsc-group-4-2026': _HUB,
    'exam-forms/upsssc-pet-2026': _HUB,
    'exam-forms/jsshs-junior-resident-2026': _HUB,
    'exam-forms/nhm-assam-staff-nurse-2026': _HUB,
    'exam-forms/npsc-nagaland-cee-2026': _HUB,
    'exam-forms/nabard-grade-a-2026': _HUB,
    'exam-forms/hpsc-hcs-2026': _HUB,
    'exam-forms/cgpsc-state-service-2026': _HUB,
    'exam-forms/dsssb-tgt-2026': _HUB,
    'exam-forms/bsf-constable-tradesman-2026': _HUB,
    # other guessed paths
    'convert/txt-to-html': '/txt-to-html/',
    'pptx-to-pdf': '/',
    'rrb-technician-result': '/exam-forms/rrb-technician-result/',
    'exam-results/ssc-cgl-result-2026': '/exam-forms/ssc-cgl-2026-tier1-result/',
    'exam-results/up-police-result-2026': '/exam-results/',
}
# Blog move (23 Dec 2026): every old /guides/ URL redirects to its blog
# twin so indexed/shared links keep working; stubs stay out of sitemap.
# Duplicate UP TGT entry removed 24 Dec 2026 (same Advt 07/2026, 17,735
# posts as up-tgt) — its URLs redirect to the kept page, no 404.
REDIRECT_STUBS['exam-forms/upessc-tgt-2026'] = '/exam-forms/up-tgt/'
REDIRECT_STUBS['hi/exam-forms/upessc-tgt-2026'] = '/hi/exam-forms/up-tgt/'
REDIRECT_STUBS['guides'] = '/blog/'
REDIRECT_STUBS['hi/guides'] = '/hi/blog/'
# Retired exam-specific guides (not in guides.json) pointed at the old
# general guide URL — send them straight to the blog twin, no double hop.
for _retired in ('rrb-ntpc-photo-signature-size', 'rrb-station-master-photo-signature-size',
                 'up-tgt-photo-signature-size', 'up-principal-photo-signature-size',
                 'up-headmaster-photo-signature-size'):
    REDIRECT_STUBS['guides/' + _retired] = '/blog/exam-form-photo-signature-size/'
    REDIRECT_STUBS['hi/guides/' + _retired.replace('-size', '-hindi')] = \
        '/hi/blog/exam-form-photo-signature-hindi/'
for _g in CONTENT['GUIDES']:
    _old = ('hi/guides/%s' if _g.get('lang') == 'hi' else 'guides/%s') % _g['slug']
    REDIRECT_STUBS[_old] = '/' + guide_path(_g)
for _src, _dst in sorted(REDIRECT_STUBS.items()):
    _path = _src + '/index.html'
    if _path in GENERATED:
        print('WARNING: redirect stub %s shadows a generated page, skipped' % _path)
        continue
    _target_file = 'index.html' if _dst == '/' else _dst.strip('/') + '/index.html'
    if not os.path.exists(_target_file):
        print('WARNING: redirect stub %s -> %s but target file missing' % (_path, _dst))
    os.makedirs(os.path.dirname(_path), exist_ok=True)
    open(_path, 'w').write(
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<title>Page moved — Convert Files</title>\n'
        '<meta name="robots" content="noindex">\n'
        '<link rel="canonical" href="%s%s">\n'
        '<meta http-equiv="refresh" content="0; url=%s">\n'
        '<script>location.replace("%s");</script>\n</head>\n<body>\n'
        '<p>This page has moved. <a href="%s">Continue to ConvertFiles</a>.</p>\n'
        '</body>\n</html>\n' % (DOMAIN, _dst, _dst, _dst, _dst))

# --------------------------------------------------- sitemap, robots, ads, CNAME
today = _ist_today().isoformat()

# lastmod is per page and content-based (seo/lastmod.py): a page keeps its
# old date until its meaningful content actually changes, so the daily
# exams.json edit no longer claims ~880 URLs changed today and a genuinely
# new/changed page stands out for recrawl. The manifest is committed with
# the build. Hindi/English twins also get xhtml:link hreflang alternates
# in the sitemap itself (mirrored /hi/ paths), a second discovery path
# for the Hindi pages besides the in-page hreflang tags.
_pages = []
for _p in GENERATED:
    if _p.endswith('.html') and _p != '404.html' and _p not in _pages:
        _pages.append(_p)
_dupes = [p for p in set(GENERATED) if GENERATED.count(p) > 1]
if _dupes:
    print('WARNING: pages generated more than once (sitemap deduped): %s'
          % ', '.join(sorted(_dupes)))
_page_set = set(_pages)
_manifest = LASTMOD.load_manifest()
_new_manifest = {}


def _url_of(p):
    return DOMAIN + '/' if p == 'index.html' else DOMAIN + '/' + p.replace('index.html', '')


sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">']
for p in _pages:
    _h = LASTMOD.page_hash(open(p).read())
    _old = _manifest.get(p)
    _date = _old[1] if _old and _old[0] == _h else today
    _new_manifest[p] = [_h, _date]
    _alts = ''
    _en = p[3:] if p.startswith('hi/') else p
    if _en != 'index.html' and _en in _page_set and ('hi/' + _en) in _page_set:
        _alts = ''.join(
            '<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (hl, esc(_url_of(q)))
            for hl, q in (('en', _en), ('hi', 'hi/' + _en), ('x-default', _en)))
    sitemap.append('  <url><loc>%s</loc><lastmod>%s</lastmod>%s</url>'
                   % (esc(_url_of(p)), _date, _alts))
sitemap.append('</urlset>')
# Segmented sitemaps (23 Dec 2026 audit): sitemap.xml becomes an index so
# GSC can report indexing per content type. Segments reuse the exact same
# <url> lines (same lastmod/hreflang) — no URL added or dropped.
_seg_lines = {}
_open_slugs = {e['slug'] for e in EXAMS if exam_stage(e) == 'open'}
for _line, _p in zip(sitemap[2:-1], _pages):
    _q = _p[3:] if _p.startswith('hi/') else _p
    if _q.startswith('mock-tests/'):
        _seg = 'sitemap-mocktests.xml'
    elif _q.startswith('blog/'):
        _seg = 'sitemap-blog.xml'
    elif _q.startswith('exam-forms/') and _q.count('/') >= 2:
        _seg = ('sitemap-exams-open.xml' if _q.split('/')[1] in _open_slugs
                else 'sitemap-exams-archive.xml')
    elif '-to-' in _q.split('/')[0]:
        _seg = 'sitemap-conversions.xml'
    elif '/' in _q and _q.split('/')[0] in {t['slug'] for t in TOOLPAGES.TOOLS}:
        _seg = 'sitemap-tools.xml'
    else:
        _seg = 'sitemap-pages.xml'
    _seg_lines.setdefault(_seg, []).append(_line)
for _seg in sorted(_seg_lines):
    write(_seg, '\n'.join(sitemap[:2] + _seg_lines[_seg] + ['</urlset>']) + '\n')
_index = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for _seg in sorted(_seg_lines):
    _index.append('  <sitemap><loc>%s/%s</loc><lastmod>%s</lastmod></sitemap>'
                  % (DOMAIN, _seg, today))
_index.append('</sitemapindex>')
write('sitemap.xml', '\n'.join(_index) + '\n')
LASTMOD.save_manifest(_new_manifest)

# Stale-file guard: build.py writes in place and never deletes, so a page
# removed from the data would keep being deployed (out of the sitemap but
# still crawlable). Warn loudly instead of silently shipping it; deleting
# is a human decision. Known non-generated pages are allowlisted: admin,
# embed, the pages/ sources, and noindex redirect stubs.
_stale = []
for _dp, _dn, _fn in os.walk('.'):
    _dn[:] = [d for d in _dn if d not in ('.git', 'node_modules', '__pycache__')]
    for _f in _fn:
        if not _f.endswith('.html'):
            continue
        _rel = os.path.join(_dp, _f)[2:]
        if (_rel in _page_set or _rel == '404.html'
                or _rel.startswith(('admin/', 'embed/', 'pages/'))):
            continue
        with open(_rel, errors='ignore') as _fh:
            if 'noindex' in _fh.read(4096):
                continue
        _stale.append(_rel)
if _stale:
    print('WARNING: %d html files on disk are not generated by this build '
          '(stale pages still deployed?): %s'
          % (len(_stale), ', '.join(sorted(_stale)[:10])))
# Everything is open, and the assistants are named explicitly rather than left
# to the wildcard: being quotable in an AI answer is how a tool site gets found
# now, and a crawler that cannot read the page cannot cite it. /admin/ and
# /embed/ stay out of search through their own noindex tags, which hold even
# when a URL is linked from somewhere else — a Disallow here would not.
ROBOTS = """User-agent: *
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: Googlebot
Allow: /
Disallow: /cgi-bin/

User-agent: GPTBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: Perplexity-User
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: Claude-User
Allow: /

User-agent: Claude-SearchBot
Allow: /

User-agent: OAI-SearchBot
Allow: /

User-agent: ChatGPT-User
Allow: /

User-agent: anthropic-ai
Allow: /

User-agent: Meta-ExternalAgent
Allow: /

User-agent: CCBot
Allow: /

User-agent: DeepSeekBot
Allow: /

User-agent: Amazonbot
Allow: /

User-agent: Applebot-Extended
Allow: /

Sitemap: %s/sitemap.xml
"""
write('robots.txt', ROBOTS % DOMAIN)
LLMS = """# ConvertFiles.in

> ConvertFiles.in is a free Indian website for government exam aspirants and everyday file tasks. It has three main sections: (1) free online Mock Tests with previous-year papers (PYQ) and original model/sample papers for SSC, IBPS, RRB, UPSC, state PSC and other Indian government exams; (2) an Exam Form Centre with verified government job and exam notifications, application-form help, admit-card download links and exam results - the actual form is always submitted on the official government portal, never on this site; (3) free online file tools (PDF and image converters, compressors and photo/signature resizers) that run in the browser with no sign-up. Content is in English and Hindi.

## Mock Tests
- Mock Tests hub (English): https://convertfiles.in/mock-tests/
- Mock Tests hub (Hindi): https://convertfiles.in/hi/mock-tests/

## Exam Form Centre
- Exam forms hub: https://convertfiles.in/exam-forms/
- Admit cards: https://convertfiles.in/admit-cards/
- Exam results: https://convertfiles.in/exam-results/
- Web stories: https://convertfiles.in/stories/

## Blog
- Blog (English): https://convertfiles.in/blog/
- Blog (Hindi): https://convertfiles.in/hi/blog/

## File Tools
- All tools (home): https://convertfiles.in/
- Compress PDF: https://convertfiles.in/compress-pdf/
- Compress PDF to 100 KB: https://convertfiles.in/compress-pdf-to-100kb/
- Compress image to 40 KB: https://convertfiles.in/compress-image-to-40kb/
- Resize image: https://convertfiles.in/resize-image/
- Remove EXIF data: https://convertfiles.in/remove-exif/
- Exam Form Kit ZIP (photo + signature at exact size, one ZIP): https://convertfiles.in/exam-form-kit/
- Watermark PDF: https://convertfiles.in/watermark-pdf/
- Add page numbers to PDF: https://convertfiles.in/add-page-numbers/

## Trust
- Security (English): https://convertfiles.in/security.html
- Security (Hindi): https://convertfiles.in/hi/security.html
- About: https://convertfiles.in/about.html

## Notes
- Everything on ConvertFiles.in is free; no account or sign-up is needed.
- Exam information is verified from official notifications. Application forms are submitted only on official government websites.
"""
write('llms.txt', LLMS)
client = SITE.get('adsense_client', '').strip()
write('ads.txt', ('google.com, %s, DIRECT, f08c47fec0942fa0\n' % client.replace('ca-', '')) if client else '# Add your AdSense line here after approval, e.g.\n# google.com, pub-0000000000000000, DIRECT, f08c47fec0942fa0\n')
write('CNAME', HOST + '\n')
write('.nojekyll', '')

print('built %d files for %s (assets v=%s, adsense %s, analytics %s)' % (
    len(GENERATED), DOMAIN, VER, 'on' if client else 'off — set adsense_client in site.json', 'on' if SITE.get('ga4_measurement_id') else 'off'))
