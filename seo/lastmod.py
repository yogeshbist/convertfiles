"""Sitemap <lastmod> that tells the truth (crawling fix, 21 Dec 2026).

Before this, lastmod came from the mtime of the shared source file behind
a page (content/exams.json for every exam page, content/pairs.json for
every converter page...). exams.json is edited daily, so ~880 URLs claimed
"changed today" every single day and search engines learn to ignore the
signal entirely — new/changed pages then get no recrawl priority.

Now lastmod is per page and content-based: build.py hashes each generated
page's meaningful content and compares it with seo/lastmod-manifest.json
(committed). Unchanged page -> its old date is kept, however often the
site rebuilds. Changed or new page -> the build date. The manifest is
rewritten by the build and committed with it, so the dates survive CI
checkouts (where every file mtime is the checkout time anyway).

The hash ignores things that are not a significant content change:
  - shared chrome (<header>, <footer>, the push bell) — a footer link
    added sitewide must not claim 1,700 pages changed;
  - asset version stamps (?v=<hash>) and non-JSON-LD <script> tags
    (defer/lazy-loading tweaks are not content);
  - volatile build-date text: "N days left" chips, the countdown chip's
    static fallback + its data-deadlines blob, "Updated: <today>" stamps
    and the legal pages' "Last updated <today>" line. Without this every
    exam page would "change" daily as the countdown ticks.
Status words that flip on a real event (Form open -> Form closed,
Result awaited -> Result out) are NOT stripped: that is a real change
and should earn a fresh lastmod.
"""
import hashlib
import json
import os
import re

MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'lastmod-manifest.json')

_MONTHS = ('January|February|March|April|May|June|July|August|September|'
           'October|November|December')
_STRIP = [
    (re.compile(r'\?v=[0-9a-f]+'), '?v='),
    (re.compile(r'(?s)<header\b.*?</header>'), ''),
    (re.compile(r'(?s)<footer\b.*?</footer>'), ''),
    (re.compile(r'(?s)<div class="cf-bell-wrap".*?</script>'), ''),
    (re.compile(r'(?s)<script(?![^>]*application/ld\+json)[^>]*>.*?</script>'), ''),
    (re.compile(r'<span class="dl[^"]*">[^<]*</span>'), '<span class="dl"></span>'),
    (re.compile(r'<span class="cd-time">[^<]*</span>'), '<span class="cd-time"></span>'),
    (re.compile(r" data-deadlines='[^']*'"), ''),
    (re.compile(r'Updated: \d{1,2} [A-Z][a-z]{2} \d{4}'), 'Updated:'),
    (re.compile(r'(?i)(last updated|updated on|effective)([^<]{0,20}?)\d{1,2} (?:'
                + _MONTHS + r') \d{4}'), r'\1\2'),
]


def page_hash(html_text):
    """Hash of a page's meaningful content (see module docstring)."""
    s = html_text
    for rx, rep in _STRIP:
        s = rx.sub(rep, s)
    return hashlib.sha1(s.encode('utf-8')).hexdigest()[:12]


def load_manifest():
    if os.path.exists(MANIFEST):
        with open(MANIFEST) as f:
            return json.load(f)
    return {}


def save_manifest(manifest):
    """Write only when something actually changed, so a no-op rebuild
    leaves the working tree clean (build idempotence). One page per line
    keeps git diffs to the pages whose date really moved."""
    lines = ['{']
    items = sorted(manifest.items())
    for i, (path, (h, date)) in enumerate(items):
        lines.append(' %s: [%s, %s]%s' % (
            json.dumps(path), json.dumps(h), json.dumps(date),
            ',' if i < len(items) - 1 else ''))
    lines.append('}')
    text = '\n'.join(lines) + '\n'
    if os.path.exists(MANIFEST) and open(MANIFEST).read() == text:
        return False
    with open(MANIFEST, 'w') as f:
        f.write(text)
    return True
