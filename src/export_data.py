"""Read-only public projection. No personal tables or raw model evidence are exposed."""

import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

WIB = timezone(timedelta(hours=7))
SOURCE = "biro-jodoh-kkn-ugm"
CHANNEL = "https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D"
KINDS = {
    "recruitment": "Rekrutmen",
    "extension": "Perpanjangan",
    "closing": "Penutupan",
    "cancellation": "Dibatalkan",
    "initiator": "Pengusung",
    "seeking_team": "Mencari tim",
    "correction": "Koreksi",
    "unknown": "Pengumuman",
}
# Scopes filter candidates, never an assertion of eligibility.
PROGRAMS = """Elektronika dan Instrumentasi|ELINS|Elektronika & Instrumentasi
Teknologi Rekayasa Perangkat Lunak|TRPL
Teknologi Rekayasa Instrumentasi|TRI
Teknologi Informasi
Teknik Industri
Teknik Elektro
Teknik Sipil
Teknik Geologi
Teknik Geodesi
Teknik Mesin
Teknik Kimia
Teknik Fisika
Teknik Nuklir
Teknik Biomedis
Teknik Infrastruktur Lingkungan
Teknik Pengelolaan dan Pemeliharaan Infrastruktur Sipil
Teknik Pengelolaan dan Perawatan Alat Berat
Teknologi Rekayasa Internet
Teknologi Rekayasa Elektro
Ilmu Komputer|Ilkom|Ilkomp
Kartografi dan Penginderaan Jauh|KPJ
Pembangunan Wilayah
Geografi Lingkungan
Geografi
Geofisika
Matematika
Fisika
Kimia
Statistika
Ilmu Aktuaria|Aktuaria
Biologi
Arsitektur
Perencanaan Wilayah dan Kota|PWK
Kedokteran Hewan
Kedokteran Gigi
Kedokteran|Pendidikan Dokter
Higiene Gigi
Keperawatan|Ilmu Keperawatan
Kebidanan
Farmasi
Gizi|Gizi Kesehatan
Manajemen Informasi Kesehatan|MIK
Psikologi
Akuntansi
Manajemen|Manajemen Bisnis
Ilmu Ekonomi
Ekonomi
Hukum
Ilmu Komunikasi
Ilmu Hubungan Internasional|Hubungan Internasional
Politik dan Pemerintahan
Pembangunan Sosial dan Kesejahteraan
Sosiologi
Manajemen dan Kebijakan Publik
Pariwisata
Bisnis Perjalanan Wisata
Sastra Inggris
Sastra Indonesia
Sastra Jawa
Bahasa Inggris
Antropologi Budaya
Arkeologi
Sejarah
Perikanan
Akuakultur
Ilmu dan Industri Peternakan|Peternakan
Kehutanan
Teknologi Pangan|Teknologi Pangan dan Hasil Pertanian|TPHP
Teknologi Industri Pertanian
Teknik Pertanian
Teknologi Pertanian
Pertanian
Agronomi
Agribisnis
Ilmu Tanah
Proteksi Tanaman
Penyuluhan dan Komunikasi Pertanian"""
ROLES = {
    "Sekretaris": r"sekretaris|kesekretariatan|sekben",
    "Bendahara": r"bendahara|sekben|keuangan",
    "Humas & publikasi": r"humas|humpub|hubungan masyarakat|public relations?|humaspro",
    "Media & desain": r"ddd|dde|pdd|ddv|ddp|dcm|mpd|ddm|desain|dokumentasi|media kreatif|publikasi desain",
    "Logistik & transportasi": r"perlogtrans|perlog|perlengkapan|logistik|transportasi|lokotrans|akotrans|perloko|lokotransportasi",
    "Konsumsi": r"konsumsi|lokotrans|perloko",
    "Sponsorship": r"sponsorship|sponsor|kemitraan|fundraising|sponsoran|dana usaha|danus",
    "SDM": r"psdm|msdm|hrd|sumber daya manusia",
    "Koordinator": r"kormasit|kormater|kormanit|koordinator",
    "Teknologi informasi": r"it|informasi dan teknologi",
}
REGIONS = {
    "Sumatra": "Aceh|Sumatera Utara|Sumatera Barat|Riau|Kepulauan Riau|Kepulauan Bangka Belitung|Jambi|Sumatera Selatan|Bengkulu|Lampung",
    "Jawa": "Banten|DKI Jakarta|Jawa Barat|Jawa Tengah|DI Yogyakarta|Jawa Timur",
    "Bali & Nusa Tenggara": "Bali|Nusa Tenggara Barat|Nusa Tenggara Timur",
    "Kalimantan": "Kalimantan Barat|Kalimantan Tengah|Kalimantan Selatan|Kalimantan Timur|Kalimantan Utara",
    "Sulawesi": "Sulawesi Utara|Sulawesi Tengah|Sulawesi Selatan|Sulawesi Tenggara|Sulawesi Barat|Gorontalo",
    "Maluku": "Maluku|Maluku Utara",
    "Papua": "Papua|Papua Barat|Papua Barat Daya|Papua Tengah|Papua Pegunungan|Papua Selatan",
}
REGION = {p: r for r, ps in REGIONS.items() for p in ps.split("|")}
ALIASES = {
    "DIY": "DI Yogyakarta",
    "Yogyakarta": "DI Yogyakarta",
    "NTB": "Nusa Tenggara Barat",
    "NTT": "Nusa Tenggara Timur",
    "Kaltim": "Kalimantan Timur",
    "Kalbar": "Kalimantan Barat",
    "Kalsel": "Kalimantan Selatan",
    "Kaltara": "Kalimantan Utara",
    "Kalteng": "Kalimantan Tengah",
    "Sulut": "Sulawesi Utara",
    "Sulbar": "Sulawesi Barat",
    "Sulsel": "Sulawesi Selatan",
    "Sulteng": "Sulawesi Tengah",
    "Sultra": "Sulawesi Tenggara",
    "Kepri": "Kepulauan Riau",
    "Jabar": "Jawa Barat",
    "Jatim": "Jawa Timur",
    "Jateng": "Jawa Tengah",
    "Sumbar": "Sumatera Barat",
    "Sumut": "Sumatera Utara",
    "Sumsel": "Sumatera Selatan",
    "Bangka Belitung": "Kepulauan Bangka Belitung",
}
DISTRICTS = {
    "Jepara": "Jawa Tengah",
    "Banjarnegara": "Jawa Tengah",
    "Kebumen": "Jawa Tengah",
    "Wonosobo": "Jawa Tengah",
    "Pangandaran": "Jawa Barat",
    "Banyuwangi": "Jawa Timur",
    "Pacitan": "Jawa Timur",
    "Magetan": "Jawa Timur",
    "Bondowoso": "Jawa Timur",
    "Lombok": "Nusa Tenggara Barat",
    "Alor": "Nusa Tenggara Timur",
    "Belitung Timur": "Kepulauan Bangka Belitung",
    "Bulukumba": "Sulawesi Selatan",
    "Bantaeng": "Sulawesi Selatan",
    "Minahasa Utara": "Sulawesi Utara",
    "Samosir": "Sumatera Utara",
    "Tabanan": "Bali",
    "Sambas": "Kalimantan Barat",
    "Mentawai": "Sumatera Barat",
}
PROVINCES = {**{p: p for p in REGION}, **ALIASES}
PROGS = {
    alias.casefold(): entry.split("|")[0]
    for entry in PROGRAMS.splitlines()
    for alias in entry.split("|")
}


def keywords(names):
    return re.compile(
        r"\b(?:"
        + "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
        + r")\b",
        re.I,
    )


PROGRAM_RE = keywords(PROGS)
PROV_RE = keywords(PROVINCES)
DIST_RE = keywords(DISTRICTS)
URL = re.compile(
    r'(?<![@\w./-])(?:https?://|(?:bit\.ly|s\.id|forms\.gle|docs\.google\.com|drive\.google\.com|ugm\.id|tinyurl\.com|linktr\.ee|wa\.me)/)[^\s<>"\]\[()]+',
    re.I,
)
CONTACT = re.compile(
    r"(?<!\d)(?:\+?62[\s.()–—/_-]*|0[\s.()–—/_-]*)?8(?:[\s.()–—/_-]*\d){8,13}(?!\d)|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?:https?://)?(?:api\.whatsapp\.com/send|wa\.me|t\.me)/?\S*|(?<![\w.])@[\w.]{2,}",
    re.I,
)
GUIDE = re.compile(r"guide\s*book|booklet|panduan|pedoman|buku\s*saku|guideline", re.I)
FORM = re.compile(
    r"pendaftaran|daftar|registrasi|form(?:ulir)?\b|register|registration|apply|join|oprec|recruitment|rekrutmen",
    re.I,
)
DATE = re.compile(
    r"\b(\d{1,2})\s+(jan|feb|mar|apr|mei|jun|jul|agu|sep|okt|nov|des)[a-z]*\s+(20\d\d)\b",
    re.I,
)
SCHEDULE = re.compile(
    r"pendaftaran|registrasi|registration|deadline|pengumpulan berkas|open recruitment|open submission|extend(?:ed)?\s*[:!]|perpanjangan",
    re.I,
)
TIME = re.compile(r"\b([0-2]?\d)[:.]([0-5]\d)\s*(WIB|WITA|WIT)\b", re.I)
REJECT_DATE = re.compile(
    r"wawancara|interview|pengumuman|pembekalan|penerjunan|hasil seleksi|pelaksanaan|administrasi",
    re.I,
)


def norm(s):
    return re.sub(
        "[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]",
        "",
        unicodedata.normalize("NFKC", s or ""),
    )


def scrub(s):
    return CONTACT.sub("[kontak disamarkan]", norm(s))


def literal(s):
    return re.sub(
        r"\s+",
        " ",
        re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F*_~]+", " ", scrub(s)),
    ).strip(" !|[]•.:,-–—")


def safe_url(u):
    u = norm(u).strip().rstrip(".,:;!*_~")
    if not u.lower().startswith(("https://", "http://")):
        u = "https://" + u
    try:
        p = urlsplit(u)
        host = p.hostname or ""
        if (
            p.scheme != "https"
            or p.port
            or "@" in p.netloc
            or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
        ):
            return None
        if host.endswith((".internal", ".local", ".localhost", ".test", ".invalid")):
            return None
        if (
            len(u) > 420
            or re.search(r'[\s\\\x00-\x1f<>"\']', u)
            or CONTACT.search(unquote(u))
        ):
            return None
        if re.search(
            r"(?:[?&#](?:token|auth|password|key|email|phone|access_token|entry\.\d+)=)",
            u,
            re.I,
        ):
            return None
        return u
    except ValueError:
        return None


def links_of(body):
    guide = apply = None
    links = []
    previous = ""
    for line in body.splitlines():
        for m in URL.finditer(line):
            url = safe_url(m[0])
            if not url or url in links:
                continue
            links.append(url)
            label = literal(line[: m.start()])[-55:] or previous
            if GUIDE.search(url) or (
                GUIDE.search(label)
                and not re.search("pendaftaran|registration", label, re.I)
            ):
                guide = guide or url
            elif (
                FORM.search(label)
                or FORM.search(url)
                or re.search(r"^https://(forms\.gle/|docs\.google\.com/forms/)", url)
            ):
                apply = apply or url
        if line.strip():
            previous = "" if URL.search(line) else literal(line)[-55:]
    return guide, apply, links[:12]


def date_time(raw):
    try:
        d = datetime.fromisoformat(str(raw))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(WIB)
    except ValueError:
        return None


def schedule(text, now, pub, kind):
    found = set()
    extended = set()
    hours = set()
    lines = [
        re.sub(r"~[^~\n]{1,60}~", "", part).replace("*", "").replace("_", "").strip()
        for part in text.splitlines()
        if part.strip()
    ]
    for idx, line in enumerate(lines):
        if REJECT_DATE.search(line):
            continue
        label = SCHEDULE.search(line)
        if not label and DATE.search(line) and len(line) < 50:
            # For a date on its own line either the next label or a preceding
            # header may own it. A bare previous label belongs to the date above.
            after = lines[idx + 1] if idx + 1 < len(lines) else ""
            before = lines[idx - 1] if idx else ""
            label = (
                SCHEDULE.search(after)
                and len(after) < 46
                and not DATE.search(after)
                and not REJECT_DATE.search(after)
            )
            if not after or not re.search(
                "seleksi|wawancara|interview|pengumuman|hasil", after, re.I
            ):
                label = label or (
                    SCHEDULE.search(before)
                    and len(before) < 46
                    and not DATE.search(before)
                    and not REJECT_DATE.search(before)
                )
        if label:
            for m in DATE.finditer(line):
                try:
                    d = date(
                        int(m[3]),
                        "jan feb mar apr mei jun jul agu sep okt nov des".split().index(
                            m[2].lower()
                        )
                        + 1,
                        int(m[1]),
                    )
                except ValueError:
                    continue
                dest = (
                    extended
                    if re.search(
                        r"\b(?:extended|diperpanjang|perpanjangan)\b", line, re.I
                    )
                    and not re.search(
                        r"(tidak|tanpa|no)\s+(ada\s+)?(?:extend|perpanjangan)",
                        line,
                        re.I,
                    )
                    else found
                )
                dest.add(d)
        if label or re.search(r"ditutup|tutup|berakhir", line, re.I):
            for h in TIME.finditer(line):
                if int(h[1]) < 24:
                    hours.add((int(h[1]), int(h[2]), h[3].upper()))
    choices = extended or found
    dl = next(iter(choices)) if len(choices) == 1 else None
    if kind in ("cancellation", "closing"):
        return "closed", dl, None
    if not dl:
        return ("verify" if choices else "unknown"), None, None
    if pub and (dl - pub.date()).days > 60:
        return "verify", None, None
    at = None
    if len(hours) == 1:
        hh, mm, zone = hours.pop()
        at = datetime(
            dl.year,
            dl.month,
            dl.day,
            hh,
            mm,
            tzinfo=timezone(timedelta(hours={"WIB": 7, "WITA": 8, "WIT": 9}[zone])),
        ).astimezone(WIB)
        dl = at.date()
    if dl < now.date() or (at and now >= at):
        return "closed", dl, at
    return (
        ("open" if kind in ("recruitment", "extension", "initiator") else "verify"),
        dl,
        at,
    )


def classify(text, kind):
    intro = literal(text[:280]).lower()
    if kind in ("cancellation", "sales"):
        return kind
    if re.search(r"\b(?:tim pengusung|open pengusung)\b", intro):
        return "initiator"
    if re.search("(?:pendaftaran|oprec) (?:telah|sudah|resmi) ditutup", intro):
        return "closing"
    if kind in ("cancellation", "seeking_team", "sales"):
        return kind
    de = re.sub(
        r"(?:no|tanpa|tidak|tak) (?:ada )?(?:extend(?:ed)?|perpanjangan)",
        "",
        text.lower(),
    )
    if re.search(r"\b(?:extend(?:ed)?|diperpanjang|perpanjangan)\b", de):
        return "extension"
    if re.search(
        "open recruitment|open recruit|oprec|rekrutmen|pendaftaran|open opportunity|registration",
        de,
    ):
        return "recruitment"
    return kind if kind in KINDS else "unknown"


def academic(text):
    academic = re.split(
        r"\b(?:narahubung|contact person|cp\s*:|hubungi kami)", text, flags=re.I
    )[0]
    clusters = ["Saintek", "Soshum", "Medika", "Agro"]
    accepted = set()
    excluded = set()
    cats = set()
    for line in academic.splitlines():
        if re.search(
            "terpenuhi|telah lengkap|terdiri dari|komposisi|sudah lengkap|terisi|4 klaster lengkap",
            line,
            re.I,
        ):
            continue
        if re.search(
            r"(?:semua|seluruh|all)\s+(?:k[lu][ua]ster|klaster|clusters?)", line, re.I
        ):
            cats.update(clusters)
        for c in clusters:
            if re.search(r"\b" + c + r"\b", line, re.I):
                cats.add(c)
        for match in PROGRAM_RE.finditer(line):
            value = PROGS[match[0].casefold()]
            if value == "Manajemen" and re.search(
                "sumber daya|waktu|divisi", line, re.I
            ):
                continue
            if match[0].casefold() == "tri" and match[0] != "TRI":
                continue
            if re.search(
                r"kecuali|tidak menerima|bukan untuk|selain|tidak terbuka",
                line[: match.start()],
                re.I,
            ):
                excluded.add(value)
            elif re.search(
                r"program kerja|program unggulan|bidang keahlian|lokasi|destinasi|pariwisata prioritas|berbasis|potensi|tema|strategis|pariwisata super|wisata alam|ekonomi kreatif|pemberdayaan|kesempatan belajar",
                line,
                re.I,
            ):
                continue
            elif len(line) < 125 or re.search(
                "prodi|jurusan|diutamakan|membutuhkan|dibutuhkan|program studi|mahasiswa",
                line,
                re.I,
            ):
                accepted.add(value)
    all_programs = bool(
        re.search(
            r"\b(?:(?:segala|semua|seluruh|semua mahasiswa dari)\s+(?:prodi|jurusan|program studi)|all majors)\b",
            academic,
            re.I,
        )
    )
    if re.search(
        r"\b(?:tidak|belum|bukan)\s+(?:(?:terbuka|menerima)\s+)?(?:untuk\s+)?(?:semua|seluruh)\s+(?:prodi|jurusan|program studi)",
        academic,
        re.I,
    ):
        all_programs = False
    return sorted(accepted - excluded), sorted(excluded), sorted(cats), all_programs


def geo(s):
    for pattern, names in [(PROV_RE, PROVINCES), (DIST_RE, DISTRICTS)]:
        for m in pattern.finditer(s):
            if m[0].lower() == "riau" and s[m.end() : m.end() + 10].lower().startswith(
                " islands"
            ):
                continue
            if m[0].lower() == "barat":
                continue
            if re.search(
                "luar |selain |dari luar ", s[max(0, m.start() - 10) : m.start()], re.I
            ):
                continue
            return names[m[0].title() if m[0].title() in names else m[0].upper()]
    return None


def heading(text, team, loc):
    # Prefer the team in a short heading; avoid inferring it from a URL or contact.
    lines = [literal(part) for part in text[:460].splitlines() if literal(part)]
    for t in [team or ""] + lines[:4]:
        s = re.sub(
            r"\b(?:extended|extend|oprec|open recruitment|rekrutmen terbuka|anggota tim|tim kkn[- ]?ppm|kkn[- ]?ppm|ugm|(?:tim )?kkn|tim|periode\s*(?:[iv]+|\d)|tahun|20\d\d|last call|last day|hari terakhir|info extended|is calling|dibuka|open opportunity|close recruitment|open submission|pengusung|h-\d+)\b",
            " ",
            literal(t),
            flags=re.I,
        )
        s = literal(s)
        if (
            3 <= len(s) <= 50
            and re.fullmatch(r"[A-Z0-9 '–\-&#]+", s.upper())
            and not re.search(
                r"\b(?:halo|assalam|hey|hai|terbuka|kriteria|penutupan|oprec|dicari|pendaftaran|waktu|tim|open|untuk|sobat|kami|semua|bersama|divisi|dpl|sampurasun|kabar|bagaimana|hallo|anggota|kkn|selamat|rekrutmen|timeline|assalamualaikum|terakhir|kesempatan|info|menunggu|baca|pendaftar)\b",
                s,
                re.I,
            )
        ):
            return s.title() if s.isupper() else s
    if loc:
        return "KKN · " + loc[:72]
    return lines[0][:85] if lines else "Pengumuman KKN"


def useful_fact(topic, s):
    """Older OCR records may contain topic words in unrelated job descriptions."""
    rules = {
        "Prodi": r"\b(prodi|program studi|jurusan|elins|elektronika|saintek|medika|soshum|fmipa)\b|\bagro\s*:",
        "Divisi": r"\b(humas|perlengkapan|perkap|sekben|transportasi|logistik|dokumentasi|sponsorship|publikasi|kormanit|sekretaris|bendahara|humpub|lokotrans|ddd\w?|dde|konsumsi)\b",
        "Biaya": r"\brp\.?\s*\d|biaya (transportasi|hidup)|dana pribadi|besaran iuran",
        "Syarat": r"bersedia|mahasiswa aktif|menguasai|wajib|diutamakan|berkomitmen|memiliki kemampuan",
        "Jadwal": r"\d",
    }
    if topic not in rules or not re.search(rules[topic], s, re.I):
        return False
    if topic == "Divisi" and re.search(
        r"berkoordinasi|bersama divisi|divisi lain", s, re.I
    ):
        return False
    if topic == "Prodi" and re.search(
        r"komposisi|kolaborasi|terdiri dari|lintas|terdapat empat", s, re.I
    ):
        return False
    return not re.search(
        r"\b(dan|yang|untuk|serta|dalam|seperti|akan|pada|berupa|dengan|terkait|selama periode)$",
        s,
        re.I,
    )


def project(row, cache, now):
    an = json.loads(row["result"] or "{}")
    text = scrub(row["body"])
    kind = classify(text, an.get("kind", "unknown"))
    # Do not publish blank posters, channel chatter, unrelated paid offers or goods.
    if (
        not text.strip()
        or kind == "sales"
        or re.search(
            r"\b(?:open po|order sekarang|study break|channel internship|lagi ada rencana pkl|tembiluk|pecel lele|promo|diskon|dijual|self.reward|ready jumat|apparel creative studio|full time barista|everyone deserves to be an entrepreneur|whatsapp kayaknya lagi error|athmin akan off|unpopular opinion|i have no idea why students|form jadwal keberangkatan|pengambilan atribut kkn|mekanisme usulan tema|input data usulan calon tema)\b",
            text[:240],
            re.I,
        )
    ):
        return
    uid = hashlib.sha256(row["external_id"].encode()).hexdigest()[:10]
    pub = date_time(row["published_at"])
    guide, apply, links = links_of(text)
    evidence = cache.get(uid, {})
    if (
        evidence.get("url")
        and safe_url(evidence["url"]) in links
        and (guide is None or safe_url(evidence["url"]) == guide)
    ):
        guide = safe_url(evidence["url"])
        if apply == guide:
            apply = None
    else:
        evidence = {}
    facts = []
    for fact in evidence.get("evidence", []):
        s = literal(fact.get("text", ""))
        if (
            (evidence.get("hermes") or useful_fact(fact.get("topic"), s))
            and type(fact.get("page")) is int
            and len(s) > 3
            and not re.search(
                r"kontak disamarkan|https?://|wa.me|@|\d{8}|narahubung|contact person",
                s,
                re.I,
            )
        ):
            facts.append(dict(page=fact["page"], topic=fact["topic"], text=s[:230]))
    facts = facts[:8]
    period, year = an.get("period"), an.get("year")
    p = re.search(
        r"\b(?:periode|period|P)\s*(IV|III|II|I|[1-4])\b(?:\s*[-/:]?\s*(?:tahun\s*)?(20\d\d))?",
        text,
        re.I,
    )
    if p:
        period = {"I": 1, "II": 2, "III": 3, "IV": 4}.get(
            p[1].upper(), int(p[1]) if p[1].isdigit() else None
        )
        if p[2]:
            year = int(p[2])
    if not year:
        y = re.search(r"\b20\d{2}\b", text[:130])
        if y and not DATE.search(text[:130]):
            year = int(y[0])
    status, dl, at = schedule(text, now, pub, kind)
    loc = literal(an.get("location")) or None
    province = geo((loc or "") + "\n" + text[:1250])
    if not loc:
        district = DIST_RE.search(text[:1250])
        if district and geo(district[0]) == province:
            loc = district[0].title()
    loc = loc or province
    title = heading(text, an.get("team"), loc)
    role_text = (
        "\n".join(an.get("roles") or [])
        + "\n"
        + "\n".join(
            part
            for part in text.splitlines()
            if len(part.strip()) < 90
            and not re.search(
                r"pengalaman|relasi|memiliki|didampingi|kemampuan|bisa|dapat|kontak disamarkan|gear|fotografi|sinyal|akses jalan|sertifikasi|keuntungan|potensi|perusahaan",
                part,
                re.I,
            )
        )
    )
    roles = [
        k for k, v in ROLES.items() if re.search(r"\b(?:" + v + r")\b", role_text, re.I)
    ]
    programs, exclusions, clusters, broad = academic(text)
    theme = literal(an.get("theme")) or None
    source = row["source_url"]
    if not source or not re.fullmatch(re.escape(CHANNEL) + r"(?:/\d+)?", source):
        source = CHANNEL
    search = " ".join(
        [
            title,
            loc or "",
            province or "",
            *roles,
            theme or "",
            *programs,
            *clusters,
            *(f["text"] for f in facts),
            text,
        ]
    )
    return dict(
        id=uid,
        title=title,
        team=literal(an.get("team")) or None,
        location=loc,
        roles=roles,
        theme=theme,
        period=period,
        year=year,
        kind=kind,
        kindLabel=KINDS[kind],
        deadline=dl.isoformat() if dl else None,
        deadlineRaw=None,
        deadlineAt=at.isoformat() if at else None,
        status=status,
        daysLeft=(dl - now.date()).days if dl else None,
        publishedAt=pub.isoformat() if pub else None,
        body=text,
        links=links,
        sourceUrl=source,
        province=province,
        region=REGION.get(province),
        hasLink=bool(apply),
        applyUrl=apply,
        guideUrl=guide,
        programs=programs,
        excludedPrograms=exclusions,
        clusters=clusters,
        allPrograms=broad,
        guideFacts=facts,
        guideMethod=evidence.get("method"),
        guidePages=evidence.get("pages"),
        guideAnalyzed=bool(facts),
        hermes=bool(facts and evidence.get("hermes")),
        topics=sorted({f["topic"] for f in facts}),
        search=" ".join(search.casefold().split()),
    )


def enrich_guides(guides, root):
    # Join through the currently resolved PDF, not a mutable short URL alone.
    try:
        results = json.loads((root / "hermes/results.json").read_text())
        ledger = json.loads((root / "sources.json").read_text())
    except (OSError, ValueError):
        return
    for guide in guides.values():
        record = ledger.get(guide.get("url"), {})
        name = record.get("file")
        if not name or not re.fullmatch(r"[0-9a-f]{64}\.pdf", name):
            continue
        result = results.get(name, {})
        if result.get("model") not in {"gpt-6.2-sol","deepseek-flash-1214"} or not result.get("facts"):
            continue
        valid = [
            x
            for x in result["facts"]
            if x.get("topic")
            in {"Prodi", "Divisi", "Berkas", "Jadwal", "Syarat", "Biaya"}
            and type(x.get("page")) is int
            and 0 < x["page"] <= guide.get("pages", 0)
            and 12 <= len(x.get("text", "")) <= 230
        ]
        if valid:
            guide.update(hermes=True, evidence=valid, method=result["method"])


def poster_quotes(root, items, rows):
    """Join only the current public revision, never export the transcription."""
    ledger = root / "posters.json"
    evidence = root / "evidence.json"
    originals = {
        hashlib.sha256(r["external_id"].encode()).hexdigest()[:10]: r["body"]
        for r in rows
    }
    refs = json.loads(ledger.read_text()) if ledger.exists() else {}
    facts = json.loads(evidence.read_text()) if evidence.exists() else {}
    for i in items:
        i["posterFacts"] = []
        ref = refs.get(i["id"], {})
        if ref.get("body") != hashlib.sha256(originals[i["id"]].encode()).hexdigest():
            continue
        result = facts.get(ref.get("meta", {}).get("sha256"), {})
        if result.get("model") not in {"gpt-6.2-sol","deepseek-flash-1214"}:
            continue
        for x in result.get("facts", [])[:6]:
            s = literal(x.get("text", ""))
            if x.get("topic") not in {
                "Prodi",
                "Divisi",
                "Berkas",
                "Jadwal",
                "Syarat",
                "Biaya",
            }:
                continue
            if not 12 <= len(s) <= 230 or re.search(
                r"kontak disamarkan|https?://|wa.me|@|\d{7}|narahubung|contact person",
                s,
                re.I,
            ):
                continue
            i["posterFacts"].append({"topic": x["topic"], "text": s})
            i["search"] += " " + s.casefold()


def export(db_path):
    db = Path(db_path).resolve()
    con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """
          SELECT p.external_id,r.body,r.published_at,r.source_url,a.result FROM posts p
          JOIN revisions r ON r.source_key=p.source_key AND r.external_id=p.external_id AND r.revision_hash=p.current_hash
          JOIN analysis_queue q ON q.source_key=p.source_key AND q.external_id=p.external_id AND q.revision_hash=p.current_hash
          JOIN analyses a ON a.queue_id=q.id
          WHERE p.source_key=? AND COALESCE(r.withdrawn,0)=0 ORDER BY r.published_at DESC,p.external_id DESC
        """,
            (SOURCE,),
        ).fetchall()
        src = con.execute(
            "SELECT last_success FROM sources WHERE source_key=?", (SOURCE,)
        ).fetchone()
    finally:
        con.close()
    cache = db.parent / "guidebooks/index.json"
    guides = json.loads(cache.read_text()) if cache.is_file() else {}
    enrich_guides(guides, cache.parent)
    now = datetime.now(WIB)
    items = [i for row in rows if (i := project(row, guides, now))]
    if not items or len(items) != len({i["id"] for i in items}):
        raise ValueError("No public posts or conflicting IDs")
    poster_quotes(db.parent / "vision", items, rows)
    groups = defaultdict(list)
    identity = defaultdict(set)
    for i in items:
        if i["applyUrl"]:
            identity[i["title"], i["province"], i["period"], i["year"]].add(
                i["applyUrl"]
            )
    for i in items:
        key = i["applyUrl"] or i["guideUrl"]
        # Linkless reposts can only join a uniquely identified dated campaign.
        candidates = identity[i["title"], i["province"], i["period"], i["year"]]
        if (
            not key
            and len(candidates) == 1
            and i["province"]
            and i["year"]
            and i["period"]
            and not i["title"].startswith("KKN ·")
        ):
            key = next(iter(candidates))
        if not key:
            key = (
                hashlib.sha256(i["body"].encode()).hexdigest() if i["body"] else i["id"]
            )
        groups[key, i["period"], i["year"]].append(i)
    for group in groups.values():
        for i in group:
            i["latestId"] = group[0]["id"]
            i["repeatCount"] = len(group)
    items.sort(
        key=lambda i: (
            {"open": 0, "unknown": 1, "verify": 2, "closed": 3}[i["status"]],
            i["deadline"] or "9999",
        )
    )
    last = date_time(src[0]) if src else None
    return dict(
        generatedAt=now.isoformat(),
        sourceUpdatedAt=last.isoformat() if last else None,
        total=len(items),
        items=items,
    )
