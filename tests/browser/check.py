"""Validate generated release without following remote links or altering the release."""

import sys, json, pathlib, collections, re
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
from html import unescape
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from profile_copy import division_label, program_label, copy_key


class Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.errors = []
        self.c = collections.Counter()
        self.links = set()
        self.ids = []
        self.in_a = False
        self.badcta = False

    def handle_starttag(self, tag, attrs):
        self.c[tag] += 1
        d = dict(attrs)
        if d.get("id"):
            self.ids.append(d["id"])
        if any(k.startswith("on") or k == "style" for k in d):
            self.errors.append("csp-inline")
        if (
            tag == "script"
            and not d.get("src")
            and d.get("type") not in ("application/json", "application/ld+json")
        ):
            self.errors.append("inline-script")
        if tag == "img" and "alt" not in d:
            self.errors.append("no-alt")
        if tag == "a":
            self.in_a = True
            self.a = d.get("href", "").lower()
        for k in ("href", "src"):
            v = d.get(k)
            if not v or v.startswith("#"):
                continue
            try:
                parts = urlsplit(v)
            except ValueError:
                self.errors.append("invalid-url")
                continue
            if parts.scheme not in ("https", "http", "mailto", "data", ""):
                self.errors.append("scheme")
            if not parts.scheme and parts.path:
                self.links.add(unquote(parts.path))
            elif (
                tag in ("script", "img", "link")
                and d.get("rel") != "canonical"
                and parts.scheme != "data"
            ):
                self.errors.append("external-asset")

    def handle_data(self, t):
        if (
            self.in_a
            and ("pendaftaran" in t.lower() or "daftar ke tim" in t.lower())
            and "guidebook" in self.a
        ):
            self.badcta = True

    def handle_endtag(self, t):
        if t == "a":
            self.in_a = False


p = pathlib.Path(sys.argv[1]).resolve()
allpages = list(p.rglob("*.html"))
errors = collections.defaultdict(list)
links = set()
for page in allpages:
    s = Scan()
    html = page.read_text()
    s.feed(html)
    if any("*" in text for text in re.findall(r'<div class="original">([^<]*)</div>',html)):
        s.errors.append("whatsapp-markup")
    if 'class="rank"' in html or "Ringkasan otomatis, bukan situs resmi UGM." in html:
        s.errors.append("obsolete-copy")
    # Check typed profile sections only, never rewrite source quotations.
    division_section = re.search(r'<section id="divisi">(.+?)</section>', html, re.S)
    if division_section:
        names = [unescape(n) for n in re.findall(r'<(?:details class="division"><summary|div class="division division-name")>([^<]+)', division_section[1])]
        if any(division_label(n) != n for n in names) or len(set(map(copy_key, names))) != len(names):
            s.errors.append("division-copy")
    program_section = re.search(r'<section id="program">(.+?)</section>', html, re.S)
    if program_section:
        names = [unescape(n) for n in re.findall(r'<li><p>([^<]+)</p></li>', program_section[1])]
        if any(program_label(n) != n for n in names) or len(set(map(copy_key, names))) != len(names):
            s.errors.append("program-copy")
    s.close()
    if len(s.ids) != len(set(s.ids)):
        s.errors.append("duplicate-id")
    if s.c["h1"] != 1 or s.c["title"] != 1:
        s.errors.append("headings")
    if s.badcta:
        s.errors.append("guidebook-cta")
    for link in s.links:
        dst = p / link[1:] if link.startswith("/") else page.parent / link
        if dst not in links:
            links.add(dst)
            if not ((dst / "index.html").is_file() if dst.is_dir() else dst.is_file()):
                s.errors.append("local-link")
    for e in set(s.errors):
        errors[e].append(str(page.relative_to(p)))
print(
    json.dumps(
        {
            "release": str(p),
            "pages": len(allpages),
            "linked": len(links),
            "errors": {k: [len(v), v[:2]] for k, v in errors.items()},
        },
        indent=2,
    )
)
sys.exit(bool(errors or not allpages))
