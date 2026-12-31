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
from recruitment import mode as recruitment_mode, confirmed_completion, last_day, private_keys
from contacts import extract_contacts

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
# Single catalogue source: assets/catalog.json. Derived text keeps the old
# PROGRAMS/PROGS names available for callers while avoiding a second list.
CATALOG_PATH = Path(__file__).resolve().parents[1] / "assets/catalog.json"
CATALOG = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
PROGRAMS = "\n".join(
    "|".join([entry["name"], *entry.get("aliases", [])]) for entry in CATALOG
)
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
    "Teknologi informasi": r"(?-i:\bIT\b)(?=[ \t]*(?:[,/&)]|\n|$))|\binformasi dan teknologi\b",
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
    "Kep. Riau": "Kepulauan Riau",
    "Kep Riau": "Kepulauan Riau",
    "Jabar": "Jawa Barat",
    "Jatim": "Jawa Timur",
    "Jateng": "Jawa Tengah",
    "Sumbar": "Sumatera Barat",
    "Sumut": "Sumatera Utara",
    "Sumsel": "Sumatera Selatan",
    "Bangka Belitung": "Kepulauan Bangka Belitung",
    "Kep. Bangka Belitung": "Kepulauan Bangka Belitung",
    "Kep Bangka Belitung": "Kepulauan Bangka Belitung",
}
DISTRICTS = {
    "Batam": "Kepulauan Riau",
    "Natuna": "Kepulauan Riau",
    "Bintan": "Kepulauan Riau",
    "Kepulauan Anambas": "Kepulauan Riau",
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
        re.sub(r"[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F*_~]+", " ", scrub(s)),
    ).strip(" !|[]•.:,-–—")


def _fact_body(topic, text):
    s = literal(text)
    if topic in NEW_FACT_TOPICS:
        s = FACT_LABEL.sub("", s, count=1).strip()
    return s


def _meaningful_fact(topic, text):
    s = literal(text)
    if topic not in NEW_FACT_TOPICS:
        return len(s) > 3
    body = _fact_body(topic, s)
    if len(body) < 3 or not re.search(r"[A-Za-z0-9]", body):
        return False
    return not GENERIC_FACT.fullmatch(body.strip(" .!?;:-–—"))


def _meaningful_value(value):
    s = literal(value)
    if len(s) < 3 or not re.search(r"[A-Za-z0-9]", s):
        return None
    if GENERIC_FACT.fullmatch(s.strip(" .!?;:-–—")):
        return None
    return s


def _evidence_fields(facts):
    profile, plans, themes = [], [], []
    seen = {"Profil": set(), "Program kerja": set(), "Tema": set()}
    for fact in facts or []:
        if not isinstance(fact, dict):
            continue
        topic, text = fact.get("topic"), fact.get("text")
        if topic not in seen or not isinstance(text, str):
            continue
        if not _meaningful_fact(topic, text):
            continue
        body = _fact_body(topic, text)
        key = body.casefold()
        if key in seen[topic]:
            continue
        seen[topic].add(key)
        if topic == "Profil":
            profile.append(body)
        elif topic == "Program kerja":
            plans.append(body)
        else:
            themes.append(body)
    return (" ".join(profile) or None, plans, themes[0] if themes else None)


def _apply_evidence_fields(item):
    combined = list(item.get("guideFacts") or []) + list(item.get("posterFacts") or [])
    profile, plans, theme = _evidence_fields(combined)
    item["profileSummary"] = profile
    item["programPlans"] = plans
    item["theme"] = _meaningful_value(item.get("theme")) or theme
    role_quotes = [f.get("text","") for f in combined if isinstance(f,dict) and f.get("topic")=="Divisi"]
    if role_quotes:
        item["roles"] = sorted(set(item.get("roles") or []) | {k for k,pat in ROLES.items() if re.search(r"\b(?:"+pat+r")\b","\n".join(role_quotes),re.I)})
    loc_quotes = [f.get("text","") for f in combined if isinstance(f,dict) and f.get("topic")=="Lokasi"
        and re.match(r"^\s*(?:lokasi(?: penempatan| kkn| kegiatan)?\s*[:–—-]|provinsi\s+)",f.get("text",""),re.I)]
    provinces = {geo(m[0]) for q in loc_quotes for m in PROV_RE.finditer(q)} - {None}
    if not item.get("province") and len(provinces)==1:
        province=next(iter(provinces));item["province"]=province;item["region"]=REGION.get(province)
        if not item.get("location"):item["location"]=province
    item["topics"] = sorted(set(item.get("topics") or []) | {f["topic"] for f in combined if isinstance(f,dict) and f.get("topic") in FACT_TOPICS})
    extra = [profile or "", item["theme"] or "", *plans]
    if extra:
        item["search"] = " ".join(
            ((item.get("search") or "") + " " + " ".join(extra).casefold()).split()
        )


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


MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "mei": 5,
    "jun": 6,
    "jul": 7,
    "agu": 8,
    "agt": 8,
    "sep": 9,
    "okt": 10,
    "nov": 11,
    "des": 12,
}
ZONES = {"WIB": 7, "WITA": 8, "WIT": 9}
MONTH_PAT = r"(jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des)[a-z]*"
TIME_PAT = r"(?:[,\s]*(?:pukul|jam)?\s*[0-2]?\d[.:][0-5]\d\s*(?:WIB|WITA|WIT))?"
RANGE_SEP = r"(?:[-–—]|s\.?d\.?|s\s*/\s*d|sampai|hingga|to)"
RANGE_SAME = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s*{RANGE_SEP}\s*(?<!\d)(\d{{1,2}})\s+{MONTH_PAT}\s+(20\d\d)",
    re.I,
)
RANGE_CROSS = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s+{MONTH_PAT}(?:\s+(20\d\d))?{TIME_PAT}\s*{RANGE_SEP}\s*"
    rf"(?<!\d)(\d{{1,2}})\s+{MONTH_PAT}(?:\s+(20\d\d))?{TIME_PAT}",
    re.I,
)
SINGLE_DATE = re.compile(rf"(?<!\d)(\d{{1,2}})\s+{MONTH_PAT}\s+(20\d\d)", re.I)
NUMERIC_DATE = re.compile(r"(?<![\d/.-])(?:(20\d{2})-(\d{1,2})-(\d{1,2})|(\d{1,2})([/.-])(\d{1,2})\5(20\d{2}))(?![\d/.-])")
WEB_LINK = re.compile(
    r"(?:https?://[^\s<>\[\]\"']+|(?<![\w/])(?:bit\.ly|s\.id|forms\.gle|tinyurl\.com|linktr\.ee)/[^\s<>\[\]\"')]+)",
    re.I,
)
MONTH_YEAR_WEB = re.compile(rf"\b{MONTH_PAT}\s+(20\d\d)\b", re.I)
ACADEMIC_YEAR = re.compile(r"\b20\d{2}\s*/\s*20\d{2}\b")
YEAR_TOKEN_WEB = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
PERIOD_WEB_WORD = re.compile(
    r"\b(?:periode|period)\s*[-–—/:]?\s*(IV|III|II|I|[1-4])\b(?:\s*[-–—/:]?\s*(?:tahun\s*)?(20\d\d))?",
    re.I,
)
PERIOD_WEB_SHORT = re.compile(
    r"\bP\s*[-–—/:]?\s*(IV|III|II|I|[1-4])\b(?:\s*[-–—/:]?\s*(?:tahun\s*)?(20\d\d))?",
    re.I,
)
TIME_RE = re.compile(r"\b([0-2]?\d)[.:]([0-5]\d)\s*(WIB|WITA|WIT)\b", re.I)
EVENT_KINDS = {
    "registration_open",
    "registration_close",
    "screening",
    "interview",
    "results",
    "briefing",
    "deployment",
}
SOURCE_PRIORITY = {"announcement": 0, "guide": 1, "poster": 2}
FACT_TOPICS = {
    "Prodi",
    "Divisi",
    "Berkas",
    "Jadwal",
    "Syarat",
    "Biaya",
    "Profil",
    "Tema",
    "Program kerja",
    "Lokasi",
}
NEW_FACT_TOPICS = {"Profil", "Tema", "Program kerja", "Lokasi"}
FACT_LABEL = re.compile(
    r"^\s*(?:profil(?:\s+tim)?|tema(?:\s+(?:besar|kegiatan|program|kkn))?|"
    r"program\s+kerja|proker|lokasi(?:\s+kegiatan)?)"
    r"(?:\s*[:：\-–—]\s*|\s+)",
    re.I,
)
GENERIC_FACT = re.compile(
    r"^(?:profil(?:\s+tim)?|tema(?:\s+(?:besar|kegiatan|program|kkn))?|"
    r"program\s+kerja|proker|lokasi(?:\s+kegiatan)?|"
    r"belum\s+(?:disebutkan?|ada|diketahui)|tidak\s+diketahui|"
    r"n/?a|unknown|kkn(?:-ppm)?(?:\s+ugm)?|kegiatan\s+kkn)$",
    re.I,
)


def _month_number(token):
    return MONTHS.get(token[:3].lower())


def _safe_date(year, month, day):
    try:
        return date(int(year), int(month), int(day))
    except (TypeError, ValueError):
        return None


def _time_value(day, match):
    if not match or not day:
        return None, None
    hh, mm, zone = int(match[1]), int(match[2]), match[3].upper()
    if hh > 23 or mm > 59 or zone not in ZONES:
        return None, None
    local = datetime(
        day.year,
        day.month,
        day.day,
        hh,
        mm,
        tzinfo=timezone(timedelta(hours=ZONES[zone])),
    )
    return local.astimezone(WIB), zone


def _date_exprs(line):
    """Return date/range expressions with their own time, never borrowing hours."""
    found = []
    taken = []
    for m in RANGE_SAME.finditer(line):
        month = _month_number(m[3])
        start = _safe_date(m[4], month, m[1])
        end = _safe_date(m[4], month, m[2])
        if not start or not end or end < start:
            continue
        times = list(TIME_RE.finditer(line, m.start(), m.end()))
        if not times:
            tm = TIME_RE.search(line[m.end() : m.end() + 45])
            if tm:
                times = [tm]
        start_at, start_tz = (None, None)
        end_at, end_tz = (None, None)
        if len(times) >= 2:
            start_at, start_tz = _time_value(start, times[0])
            end_at, end_tz = _time_value(end, times[-1])
        elif len(times) == 1:
            end_at, end_tz = _time_value(end, times[0])
        found.append(
            dict(
                start=start,
                end=end,
                start_at=start_at,
                start_tz=start_tz,
                end_at=end_at,
                end_tz=end_tz,
                span=m.span(),
            )
        )
        taken.append(m.span())
    for m in RANGE_CROSS.finditer(line):
        if any(m.start() < te and ts < m.end() for ts, te in taken):
            continue
        m1, m2 = _month_number(m[2]), _month_number(m[5])
        y1 = int(m[3]) if m[3] else None
        y2 = int(m[6]) if m[6] else None
        if y1 is None and y2 is None:
            continue
        if y1 is None:
            y1 = y2 - (1 if m1 > m2 else 0)
        if y2 is None:
            y2 = y1 + (1 if m2 < m1 else 0)
        start = _safe_date(y1, m1, m[1])
        end = _safe_date(y2, m2, m[4])
        if not start or not end or end < start:
            continue
        times = list(TIME_RE.finditer(line, m.start(), m.end()))
        if not times:
            tm = TIME_RE.search(line[m.end() : m.end() + 45])
            if tm:
                times = [tm]
        start_at, start_tz = (None, None)
        end_at, end_tz = (None, None)
        if len(times) >= 2:
            start_at, start_tz = _time_value(start, times[0])
            end_at, end_tz = _time_value(end, times[-1])
        elif len(times) == 1:
            end_at, end_tz = _time_value(end, times[0])
        found.append(
            dict(
                start=start,
                end=end,
                start_at=start_at,
                start_tz=start_tz,
                end_at=end_at,
                end_tz=end_tz,
                span=m.span(),
            )
        )
        taken.append(m.span())
    for m in SINGLE_DATE.finditer(line):
        if any(m.start() < te and ts < m.end() for ts, te in taken):
            continue
        month = _month_number(m[2])
        day = _safe_date(m[3], month, m[1])
        if not day:
            continue
        tail = line[m.end() : m.end() + 45]
        tm = TIME_RE.search(tail)
        at, tz = _time_value(day, tm)
        found.append(
            dict(
                start=day,
                end=None,
                start_at=at,
                start_tz=tz,
                end_at=None,
                end_tz=None,
                span=m.span(),
            )
        )
        taken.append(m.span())
    for m in NUMERIC_DATE.finditer(line):
        if any(m.start() < te and ts < m.end() for ts, te in taken):
            continue
        day = _safe_date(m[1], m[2], m[3]) if m[1] else _safe_date(m[7], m[6], m[4])
        if day:
            at, tz = _time_value(day, TIME_RE.search(line[m.end():m.end()+45]))
            found.append(dict(start=day,end=None,start_at=at,start_tz=tz,end_at=None,end_tz=None,span=m.span()))
    found.sort(key=lambda item: item["span"][0])
    return found


def _line_kind(line):
    de = re.sub(
        r"(?:no|tanpa|tidak|tak)\s+(?:ada\s+)?(?:extend(?:ed)?|diperpanjang|perpanjangan)",
        " ",
        line,
        flags=re.I,
    )
    if re.search(r"\b(?:extended|extend|diperpanjang|perpanjangan)\b", de, re.I):
        return "registration_close", True
    if re.search(r"(?i)\bdl\s*[:：]", line):
        return "registration_close", False
    if re.search(r"\b(?:pendaftaran|registrasi|registration)\s*(?:dan|&|/)\s*(?:seleksi|screening|pengumpulan)\b", line, re.I):
        return "registration_close", False
    if re.search(r"\b(?:wawancara|interview)\b", line, re.I):
        return "interview", False
    if re.search(
        r"\b(?:pengumuman\s+hasil|hasil\s+seleksi|pengumuman\s+seleksi|"
        r"pengumuman\s+kelulusan|hasil\s+(?:akhir|final)|final\s+announcement|announcement\b|pengumuman|lolos\s+(?:berkas|final|seleksi))\b",
        line,
        re.I,
    ):
        return "results", False
    if re.search(r"\b(?:pembekalan|briefing|first\s+gathering|gathering\s+pertama)\b", line, re.I):
        return "briefing", False
    if re.search(r"\b(?:penerjunan|deployment|pemberangkatan|pelaksanaan)\b", line, re.I):
        return "deployment", False
    if re.search(
        r"\b(?:seleksi\s+berkas|screening|review\s+berkas|pemeriksaan\s+(?:kelengkapan|berkas|dokumen)|seleksi\s+administrasi|"
        r"seleksi\s+tahap|seleksi\s+awal|seleksi)\b",
        line,
        re.I,
    ):
        return "screening", False
    if re.search(
        r"\b(?:pendaftaran|registrasi|registration|deadline|pengumpulan\s+berkas|"
        r"open\s+recruitment|rekrutmen\s+terbuka|open\s+submission|penutupan\s+pendaftaran|"
        r"batas\s+(?:akhir\s+)?(?:pendaftaran|pengisian|waktu)|ditutup|tutup|oprec)\b",
        line,
        re.I,
    ):
        if re.search(
            r"\b(?:pendaftaran\s+dibuka|dibuka\s+(?:mulai\s+)?|"
            r"pembukaan\s+pendaftaran|mulai\s+pendaftaran)\b",
            line,
            re.I,
        ) and not re.search(r"\b(?:ditutup|tutup|deadline|batas)\b", line, re.I):
            return "registration_open", False
        return "registration_close", False
    return None, False


_BARE_HEADING = re.compile(
    r"\b(?:panduan|guidebook|informasi|info|link|tautan|formulir|form|contact|"
    r"narahubung|cp|sosial|media|instagram|tiktok|email|persyaratan|kriteria|"
    r"divisi|prodi|klaster|benefit|keunggulan|lebih\s+lanjut)\b",
    re.I,
)
_DATE_PREFIX_WORDS = {
    "hari", "tanggal", "tgl", "ini", "besok", "lusa", "senin", "selasa",
    "rabu", "kamis", "jumat", "sabtu", "minggu", "ahad", "paling", "lambat",
    "sampai", "hingga", "sebelum", "batas", "deadline", "terakhir", "pukul",
    "jam", "wib", "wita", "wit", "mulai", "dari", "pada", "tahun", "bulan",
    "s", "d", "to", "and",
}


def _bare_label(line):
    s = re.sub(r"[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]+", " ", line)
    s = re.sub(r"\s+", " ", s.strip(" \t-–—•·*_>└┌│|:：")).strip()
    if not s or len(s) > 60 or _date_exprs(s) or re.search(r"[.!?]", s):
        return False
    if _BARE_HEADING.search(s):
        return False
    return bool(_line_kind(s)[0])


def _date_prefix_allowed(line, exprs):
    if not exprs:
        return False
    prefix = line[: exprs[0]["span"][0]]
    prefix = re.sub(r"[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]+", " ", prefix)
    prefix = re.sub(r"[^A-Za-z\s]", " ", prefix.replace("'", "").replace("’", ""))
    words = [w.casefold() for w in prefix.split()]
    return all(w in _DATE_PREFIX_WORDS for w in words)


def _deadline_lead(line):
    if _line_kind(line)[0] not in ("registration_close", "registration_open"):
        return False
    if re.search(
        r"\b(?:sampai|hingga|sebelum|paling\s+lambat|batas(?:\s+akhir)?|deadline|"
        r"diperpanjang(?:\s+hingga|\s+sampai)?|extended(?:\s+until)?)\s*[:：]?\s*$",
        line,
        re.I,
    ):
        return True
    return bool(
        re.search(
            r"\b(?:akan\s+dilaksanakan|dilaksanakan\s+pada|diselenggarakan(?:\s+pada)?|"
            r"menyelenggarakan|pelaksanaan)\b",
            line,
            re.I,
        )
    )


def _web_period_value(token):
    return {"I": 1, "II": 2, "III": 3, "IV": 4}.get(
        token.upper(), int(token) if token.isdigit() else None
    )


def _web_year_candidates(text):
    spans = (
        [m.span() for m in DATE.finditer(text)]
        + [m.span() for m in MONTH_YEAR_WEB.finditer(text)]
        + [m.span() for m in ACADEMIC_YEAR.finditer(text)]
    )
    out = []
    for m in YEAR_TOKEN_WEB.finditer(text):
        y = int(m[1])
        if not 2025 <= y <= 2030:
            continue
        if any(a <= m.start() < b for a, b in spans):
            continue
        out.append((y, m.start()))
    return out


def _web_url_years(text):
    urls = list(dict.fromkeys(m[0].rstrip(".,;:)") for m in WEB_LINK.finditer(text)))
    out = []
    for u in urls:
        if ACADEMIC_YEAR.search(u) or re.search(r"20\d{2}\s*[-/]\s*20\d{2}", u):
            continue
        ys = {int(x[1]) for x in YEAR_TOKEN_WEB.finditer(u) if 2025 <= int(x[1]) <= 2030}
        if len(ys) == 1:
            out.append((next(iter(ys)), u, text.find(u)))
    return out


def _web_year_scores(text, facts=None, kind=None):
    scores = {}
    active = kind in ("recruitment", "extension", "closing", "correction", "cancellation", "initiator")
    blocked = kind in ("sales", "seeking_team", "general")

    def add(y, w, ev, pos=10**9):
        if not 2025 <= y <= 2030:
            return
        row = scores.setdefault(y, [0, None, pos])
        row[0] += w
        if row[1] is None or pos < row[2]:
            row[1] = ev
            row[2] = pos

    if blocked:
        return scores
    for pat in (PERIOD_WEB_WORD, PERIOD_WEB_SHORT):
        for m in pat.finditer(text):
            if m[2]:
                add(int(m[2]), 6, m[0], m.start())
    url_spans = [m.span() for m in WEB_LINK.finditer(text)]
    for y, pos in _web_year_candidates(text):
        line_start = text.rfind("\n", 0, pos) + 1
        sentence_start = max([line_start] + [text.rfind(ch, 0, pos) + 1 for ch in ".!?"])
        prefix = text[max(sentence_start, pos - 120) : pos]
        in_url = any(a <= pos < b for a, b in url_spans)
        if re.search(r"KKN", prefix, re.I):
            add(y, 3, text[max(sentence_start, pos - 60) : min(len(text), pos + 12)].strip(), pos)
        elif active and not in_url and pos < 400:
            add(y, 1, text[max(0, pos - 40) : min(len(text), pos + 12)].strip(), pos)
    if active:
        for y, u, pos in _web_url_years(text):
            add(y, 2, u, pos)
    return scores


def _web_cycle_year(pub, period, kind, text):
    if not pub or kind not in ("recruitment", "extension", "initiator"):
        return None
    day = pub.date() if isinstance(pub, datetime) else pub
    if re.search(
        r"\b(?:reseller|open po|peluang usaha|berjualan|produk kuliner|donasi buku|"
        r"pengumpulan buku|heregistrasi|mendaftar ulang|ukt|semester genap|"
        r"pelatihan pengelolaan|konfirmasi kehadiran|penundaan pembayaran|"
        r"keringanan pembayaran)\b",
        text,
        re.I,
    ):
        return None
    if not (
        re.search(r"\bKKN\b|KKN[- ]?PPM|#KKN", text, re.I)
        or re.search(
            r"\b(?:DPL|dosen\s+pembimbing\s+lapangan|klaster|program\s+studi|prodi|"
            r"saintek|soshum|medika|agro|pengabdian\s+masyarakat)\b",
            text,
            re.I,
        )
    ):
        return None
    head = text[:600]
    if not re.search(
        r"\b(?:open\s+recruit(?:ment)?|oprec|rekrutmen(?:\s+terbuka)?|open\s+call|"
        r"penjaringan|open\s+opportunity|close\s+recruitment|last\s+call|last\s+day|"
        r"membuka\s+kesempatan|membuka\s+pendaftaran|pendaftaran\s+anggota|"
        r"mencari\s+anggota|golek\s+konco)\b",
        head,
        re.I,
    ):
        return None
    links = bool(WEB_LINK.search(text))
    date_like = bool(DATE.search(text) or re.search(rf"\b\d{{1,2}}\s+(?:{MONTH_PAT})\b", text, re.I))
    team_like = bool(
        re.search(
            r"(?:KKN(?:[- ]?PPM)?(?:\s+UGM)?|TIM\s+KKN)\s+(?:Periode\s+[IVX0-9]+\s+)?"
            r"(?:[-–—:]\s*)?(?:20\d{2}\s+)?[A-Z][A-Za-z'’.-]+(?:\s+[A-Z][A-Za-z'’.-]+){0,4}",
            text,
        )
    )
    if not (links or date_like or team_like):
        return None
    if period == 4:
        return day.year
    return day.year + 1 if day.month >= 11 else day.year


def _infer_period_year(text, facts, pub, kind):
    scores = _web_year_scores(text, facts, kind)
    year, source = None, None
    if scores:
        best = max(scores.items(), key=lambda kv: (kv[1][0], -kv[1][2]))
        year, source = best[0], "explicit"
    matches = []
    for pat in (PERIOD_WEB_WORD, PERIOD_WEB_SHORT):
        matches.extend(pat.finditer(text))
    period = None
    if matches:
        pick = next(
            (m for m in matches if m[2] and year is not None and int(m[2]) == year),
            None,
        ) or matches[0]
        period = _web_period_value(pick[1])
    if year is None:
        cycle = _web_cycle_year(pub, period, kind, text)
        if cycle is not None:
            year, source = cycle, "cycle"
    return period, year, source


def _event_dict(kind, day, end_day, at, tz, source, revised):
    if at and end_day is None:
        day = at.date()
    return dict(
        kind=kind,
        date=day.isoformat(),
        endDate=end_day.isoformat() if end_day else None,
        at=at.isoformat() if at else None,
        timezone=tz,
        precision="minute" if at else "date",
        source=source,
        revised=bool(revised),
    )


def _expr_events(kind, revised, expr, source):
    start, end = expr["start"], expr["end"]
    start_at, start_tz = expr["start_at"], expr["start_tz"]
    end_at, end_tz = expr["end_at"], expr["end_tz"]
    if kind == "registration_close" and end:
        if revised:
            return [
                _event_dict(
                    "registration_open",
                    start_at.date() if start_at else start,
                    end_at.date() if end_at else end,
                    start_at,
                    start_tz,
                    source,
                    False,
                ),
                _event_dict(
                    "registration_close",
                    end,
                    None,
                    end_at,
                    end_tz,
                    source,
                    True,
                ),
            ]
        return [
            _event_dict(
                "registration_open",
                start_at.date() if start_at else start,
                end_at.date() if end_at else end,
                start_at,
                start_tz,
                source,
                False,
            ),
            _event_dict(
                "registration_close",
                end,
                None,
                end_at,
                end_tz,
                source,
                False,
            ),
        ]
    if kind == "registration_open" and end:
        return _expr_events("registration_close", revised, expr, source)
    if end:
        at = end_at or start_at
        tz = end_tz if end_at else start_tz
        return [
            _event_dict(
                kind,
                start_at.date() if start_at else start,
                end_at.date() if end_at else end,
                at,
                tz,
                source,
                revised,
            )
        ]
    return [
        _event_dict(
            kind,
            start,
            None,
            start_at,
            start_tz,
            source,
            revised,
        )
    ]


# OCR and AI sometimes flatten a whole timeline into one line. Split only
# when each explicit label has its own following date; never apply the first
# detected event kind to all dates in the line.
_INLINE_SCHEDULE_LABEL = re.compile(
    r"\b(?:pengumuman(?:\s+(?:lolos|hasil|seleksi|kelulusan))?(?:\s+(?:berkas|final|seleksi))?|"
    r"lolos\s+(?:berkas|final|seleksi)|wawancara|interview|"
    r"seleksi\s+(?:berkas|administrasi)|pendaftaran|registrasi|registration|rekrutmen\s+terbuka|open\s+recruitment|"
    r"pembekalan|briefing|penerjunan|pemberangkatan)\b", re.I
)

def _split_schedule_line(line):
    labels=list(_INLINE_SCHEDULE_LABEL.finditer(line))
    if len(labels)<2 or len(_date_exprs(line))<2:
        return [line]
    # Ignore nested/redundant label matches without their own date. Keep
    # pieces if they cover every date and at least two distinct kinds.
    parts=[]
    for i,label in enumerate(labels):
        part=line[label.start():labels[i+1].start() if i+1<len(labels) else len(line)].strip()
        if _date_exprs(part):
            parts.append(part)
    if len(parts)>=2 and len({_line_kind(p)[0] for p in parts})>=2 and sum(len(_date_exprs(p)) for p in parts)==len(_date_exprs(line)):
        return parts
    return [line]

def _parse_source_events(text, source):
    if not isinstance(text, str):
        return []
    lines = []
    for raw in text.splitlines():
        cleaned = (
            re.sub(r"~[^~\n]{1,60}~", "", raw)
            .replace("*", "")
            .replace("_", "")
            .strip()
        )
        for part in cleaned.split(";"):
            part = part.strip()
            if part:
                lines.extend(_split_schedule_line(part))
    events = []
    explicit_revision = any(_line_kind(line)[1] and _date_exprs(line) for line in lines)
    pending_kind, pending_revised = None, False
    for idx, line in enumerate(lines):
        kind, revised = _line_kind(line)
        exprs = _date_exprs(line)
        if not exprs:
            if kind:
                if revised:
                    pending_kind, pending_revised = kind, True
                elif not pending_revised:
                    pending_kind, pending_revised = kind, revised
            continue
        if kind is None:
            if not _date_prefix_allowed(line, exprs):
                continue
            nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
            if nxt and not _date_exprs(nxt) and _bare_label(nxt):
                kind, revised = _line_kind(nxt)
            if kind is None:
                prev = lines[idx - 1] if idx else ""
                if prev and not _date_exprs(prev) and (_bare_label(prev) or _deadline_lead(prev)):
                    kind, revised = _line_kind(prev)
            if kind is None and pending_kind:
                kind, revised = pending_kind, pending_revised
        if kind is None:
            continue
        if pending_kind == kind and pending_revised and not explicit_revision:
            revised = True
        if kind == "registration_close":
            pending_kind, pending_revised = None, False
        elif not pending_revised:
            pending_kind, pending_revised = None, False
        ext = (
            re.search(r"\b(?:extended|extend|diperpanjang|perpanjangan)\b", line, re.I)
            if revised
            else None
        )
        for expr in exprs:
            expr_revised = revised
            if ext and len(exprs) > 1:
                expr_revised = expr["span"][0] >= ext.start()
            events.extend(_expr_events(kind, expr_revised, expr, source))
    return events


def _dedup_events(events):
    best = {}
    for ev in events:
        key = (
            ev["kind"],
            ev["date"],
            ev["endDate"],
            ev["at"],
            ev["timezone"],
            ev["precision"],
            ev["revised"],
        )
        old = best.get(key)
        if old is None or SOURCE_PRIORITY.get(ev["source"], 9) < SOURCE_PRIORITY.get(
            old["source"], 9
        ):
            best[key] = ev
    return sorted(
        best.values(),
        key=lambda e: (
            e["date"],
            e["endDate"] or "",
            e["kind"],
            e["at"] or "",
            e["source"],
        ),
    )


def _anchor_announcement(text, pub, kind):
    if not pub or kind not in ("recruitment","extension","initiator"):return text
    day=pub.date()
    out=[]
    for line in text.splitlines():
        line = re.sub(r"~[^~\n]{1,60}~", "", line).replace("*", "").replace("_", "")
        label,_=_line_kind(line)
        if label in ("registration_open","registration_close"):
            # Relative day only when used as the actual registration date.
            relative=re.search(r"(?i)\b(?:hari ini|besok)\b",line)
            if relative and not _date_exprs(line) and re.search(r"(?i)\b(?:hingga|sampai|ditutup|tutup|terakhir|deadline|batas|berakhir|diperpanjang|extended)\b",line):
                target=day+timedelta(days=int(relative[0].lower()=="besok"))
                line=line[:relative.start()]+target.isoformat()+line[relative.end():]
        if label:
            pattern=re.compile(rf"(?<!\d)(\d{{1,2}})\s+{MONTH_PAT}(?![a-z])(?!(?:\s+20\d{{2}}))",re.I)
            def year(m):
                month=_month_number(m[2]);candidates=[_safe_date(y,month,m[1]) for y in (day.year-1,day.year,day.year+1)]
                candidates=[d for d in candidates if d and -45<=(d-day).days<=60]
                return m[0]+" "+str(candidates[0].year) if len(candidates)==1 else m[0]
            if not _date_exprs(line):line=pattern.sub(year,line)
        out.append(line)
    return "\n".join(out)


def parse_schedule(text, now, pub, kind, facts=None):
    announcement = text
    raw = _parse_source_events(_anchor_announcement(announcement, pub, kind), "announcement")
    if pub and kind in ("recruitment","initiator") and last_day(announcement) and not any(e["kind"]=="registration_close" for e in raw):
        raw.append(_event_dict("registration_close",pub.date(),None,None,None,"announcement",False))
    for fact in facts or []:
        if not isinstance(fact, dict) or fact.get("topic") not in (None, "Jadwal"):
            continue
        text = fact.get("text")
        if not isinstance(text, str):
            continue
        source = fact.get("source") or "guide"
        if source not in SOURCE_PRIORITY:
            source = "guide"
        parts = re.split(r"\s*\|\s*", text)
        if len(parts) >= 4:
            # Label/date cells in reading order. Require exact pairs; reject ambiguous tables.
            if len(parts)%2==0 and all(_line_kind(parts[i])[0] and not _date_exprs(parts[i]) and _date_exprs(parts[i+1]) for i in range(0,len(parts),2)):
                for i in range(0,len(parts),2):
                    raw.extend(_parse_source_events(parts[i]+" "+parts[i+1],source))
                continue
            if len([p for p in parts if _line_kind(p)[0]])>1 and len(_date_exprs(text))>1:
                continue
        raw.extend(_parse_source_events(text, source))
    closes = [e for e in raw if e["kind"] == "registration_close"]
    opens = [e for e in raw if e["kind"] == "registration_open"]
    def plausible(e):
        return not pub or -45 <= (date.fromisoformat(e["date"]) - pub.date()).days <= 60
    # Clear out-of-window years can be a source typo; never auto-correct.
    # A valid explicitly revised date can supersede an outlier; otherwise keep
    # uncertainty and only infer closure from an elapsed downstream stage.
    valid_closes = [e for e in closes if plausible(e)]
    invalid_revised = any(e["revised"] and not plausible(e) for e in closes)
    valid_revised = [e for e in valid_closes if e["revised"] and e["source"]=="announcement"]
    candidates = valid_closes if valid_revised or not invalid_revised else closes
    announcement_closes = [e for e in candidates if e["source"] == "announcement"]
    revised_announcement = [e for e in announcement_closes if e["revised"]]
    announcement_conflict = False
    extended = []
    if kind in ("extension", "recruitment", "initiator") and revised_announcement:
        revised_dates = {e["date"] for e in revised_announcement}
        latest = max(revised_dates)
        if len(revised_dates) == 1 and not any(
            e["date"] > latest for e in announcement_closes if not e["revised"]
        ):
            extended = revised_announcement
        else:
            extended = revised_announcement
            announcement_conflict = True
    if extended:
        effective = extended
    elif announcement_closes and not any(e["revised"] for e in announcement_closes):
        direct_dates = {e["date"] for e in announcement_closes}
        effective = [e for e in candidates if not e["revised"] and e["date"] in direct_dates]
    else:
        effective = [e for e in candidates if not e["revised"]]
    # Merge same-date closes from multiple sources; a verified time may fill a
    # date-only announcement, but conflicting times remain a conflict.
    by_date = {}
    for ev in effective:
        by_date.setdefault(ev["date"], []).append(ev)
    merged_closes = []
    conflict = announcement_conflict
    for day, group in sorted(by_date.items()):
        timed = [e for e in group if e["at"]]
        if timed:
            times = {e["at"] for e in timed}
            if len(times) > 1:
                conflict = True
            chosen = sorted(
                timed,
                key=lambda e: SOURCE_PRIORITY.get(e["source"], 9),
            )[0]
        else:
            chosen = sorted(
                group,
                key=lambda e: SOURCE_PRIORITY.get(e["source"], 9),
            )[0]
        merged_closes.append(chosen)
    if len(merged_closes) > 1:
        conflict = True
    dl = None
    at = None
    if len(merged_closes) == 1 and not conflict:
        chosen = merged_closes[0]
        dl = date.fromisoformat(chosen["date"])
        if chosen["at"]:
            at = datetime.fromisoformat(chosen["at"])
    def elapsed(e):
        if not plausible(e):return False
        if e.get("at"):
            return datetime.fromisoformat(e["at"]) <= now
        return date.fromisoformat(e.get("endDate") or e["date"]) < now.date()
    # Uncertain *exact* deadline need not imply uncertain *status*: if every
    # credible candidate elapsed, or an explicit later selection phase already
    # happened, registration is finished. Do not fabricate its exact deadline.
    all_elapsed = bool(valid_closes) and all(elapsed(e) for e in valid_closes)
    downstream = [e for e in raw if e["kind"] in ("interview","results")
                  and plausible(e) and (not pub or date.fromisoformat(e["date"]) >= pub.date())]
    stage_elapsed = (any(e["kind"]=="interview" and elapsed(e) for e in downstream)
                     or len({e["date"] for e in downstream if e["kind"]=="results" and elapsed(e)})>=2)
    post_registration_closed = (kind in ("recruitment","extension","initiator")
                                and stage_elapsed and all(elapsed(e) for e in valid_closes)
                                and not any(plausible(e) and not elapsed(e) for e in opens))
    # An explicit same-day last call plus a same-day announced selection
    # resolves status (not the contradictory exact deadline) if a revised
    # date repeats the publication day/month with the following year.
    year_conflict_closed=False
    if pub and now.date()>pub.date() and invalid_revised and re.search(r"(?i)\b(?:last call|hari terakhir|last day)\b",announcement):
        year_conflict_closed=any(e["revised"] and date.fromisoformat(e["date"])==_safe_date(pub.year+1,pub.month,pub.day) for e in closes) and any(e["kind"]=="results" and e["date"]==pub.date().isoformat() for e in raw) and all(elapsed(e) for e in valid_closes)
    campaign=recruitment_mode(announcement,bool(links_of(announcement)[1]),kind)
    if kind in ("cancellation", "closing") or confirmed_completion(announcement):
        status = "closed"
        at = None
    elif year_conflict_closed:
        status, dl, at = "closed", None, None
    elif conflict:
        status = "closed" if (all_elapsed and not invalid_revised) or post_registration_closed else "verify"
        dl = None
        at = None
    elif not dl:
        status = "closed" if post_registration_closed else {"upcoming":"future", "info":"info", "direct":"contact"}.get(campaign,"unknown")
    elif pub and (dl - pub.date()).days > 60:
        status = "closed" if post_registration_closed else "verify"
        dl = None
        at = None
    elif dl < now.date() or (at and now >= at):
        status = "closed"
    else:
        status = "open" if kind in ("recruitment", "extension", "initiator") or (kind in ("unknown","correction") and announcement_closes) else "verify"
    starts = None
    open_events = [e for e in opens if plausible(e)]
    if extended:
        open_events = [e for e in open_events if not e["revised"]]
    open_dates = sorted({e["date"] for e in open_events})
    if open_dates and not conflict and dl and (len(open_dates) == 1 or extended):
        candidate = date.fromisoformat(open_dates[0])
        if candidate <= dl:
            starts = candidate
    # Build final event list: effective registration events plus other events.
    final = []
    if extended:
        final.extend(e for e in raw if e["kind"] == "registration_close" and plausible(e))
        final.extend(
            dict(e, endDate=dl.isoformat()) if dl else e
            for e in open_events
            if e["kind"] == "registration_open"
        )
    elif conflict:
        final.extend(e for e in merged_closes if plausible(e))
        final.extend(open_events)
    else:
        final.extend(e for e in merged_closes if plausible(e))
        final.extend(open_events)
    final.extend(
        e
        for e in raw
        if e["kind"] not in ("registration_open", "registration_close")
    )
    events = _dedup_events(final)
    return dict(status=status, deadline=dl, deadlineAt=at, starts=starts, events=events, recruitmentMode=campaign, scheduleNote="Tahun pada pengumuman perpanjangan bertentangan dengan jadwal seleksi. Pendaftaran telah berakhir; tenggat tepat belum terkonfirmasi." if year_conflict_closed else None)


def schedule(text, now, pub, kind):
    result = parse_schedule(text, now, pub, kind)
    return result["status"], result["deadline"], result["deadlineAt"]


def _schedule_facts(item):
    facts = []
    for fact in list(item.get("guideFacts") or []) + list(item.get("timelineFacts") or []):
        if isinstance(fact, dict):
            facts.append(dict(fact, source="guide"))
    for fact in item.get("posterFacts") or []:
        if isinstance(fact, dict):
            facts.append(dict(fact, source="poster"))
    return facts


def _apply_schedule(item, now):
    result = parse_schedule(
        item.get("body") or "",
        now,
        date_time(item.get("publishedAt")),
        item.get("kind") or "unknown",
        facts=_schedule_facts(item),
    )
    dl, at = result["deadline"], result["deadlineAt"]
    item.update(
        status=result["status"],
        deadline=dl.isoformat() if dl else None,
        deadlineAt=at.isoformat() if at else None,
        daysLeft=(dl - now.date()).days if dl else None,
        starts=result["starts"].isoformat() if result["starts"] else None,
        events=result["events"],
        recruitmentMode=result["recruitmentMode"],
        scheduleNote=result["scheduleNote"],
    )


def classify(text, kind):
    intro = literal(text[:280]).lower()
    if kind in ("cancellation", "sales"):
        return kind
    if re.search(r"\b(?:tim (?:inti )?pengusung|open pengusung|tim bidding)\b", intro):
        return "initiator"
    if re.search("(?:pendaftaran|oprec) (?:telah|sudah|resmi) ditutup", intro):
        return "closing"
    if kind in ("cancellation", "seeking_team", "sales"):
        return kind
    de = re.sub(
        r"(?:no|tanpa|tidak|tak) (?:ada )?(?:extend(?:ed)?|diperpanjang|perpanjangan)",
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
    from eligibility import exclusion_supported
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
                if exclusion_supported(line, "program", value, CATALOG):
                    excluded.add(value)
                # An unsupported negative mention is not an acceptance either.
                continue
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
            if m[0].lower() == "riau" and re.match(r"\s+silip\b",s[m.end():],re.I):
                continue
            if m[0].lower() == "barat":
                continue
            if re.search(
                "luar |selain |dari luar ", s[max(0, m.start() - 10) : m.start()], re.I
            ):
                continue
            return next((value for key,value in names.items() if key.casefold()==m[0].casefold()),None)
    return None


GENERIC_WORDS = {
    "progress",
    "last",
    "day",
    "call",
    "coming",
    "soon",
    "bidding",
    "bid",
    "open",
    "recruitment",
    "recruit",
    "oprec",
    "rekrutmen",
    "terbuka",
    "pendaftaran",
    "registration",
    "info",
    "terbaru",
    "update",
    "updated",
    "extended",
    "extend",
    "perpanjangan",
    "deadline",
    "tenggat",
    "closing",
    "penutupan",
    "hari",
    "terakhir",
    "segera",
    "new",
    "announcement",
    "pengumuman",
    "halo",
    "hallo",
    "hai",
    "hey",
    "assalamualaikum",
    "assalamu",
    "alaikum",
    "sampurasun",
    "kabar",
    "kesempatan",
    "chance",
    "don",
    "t",
    "miss",
    "jangan",
    "lewatkan",
    "we",
    "are",
    "hiring",
    "re",
    "dibuka",
    "opportunity",
    "submission",
    "close",
    "calling",
    "is",
    "tim",
    "kkn",
    "ppm",
    "ugm",
    "pengusung",
    "mencari",
    "seeking",
    "team",
    "penawaran",
    "lelang",
    "p1",
    "p2",
    "p3",
    "p4",
    "periode",
    "period",
    "putaran",
    "batch",
    "gelombang",
    "tahun",
    "anggota",
    "divisi",
    "untuk",
    "sobat",
    "kami",
    "semua",
    "bersama",
    "dpl",
    "bagaimana",
    "selamat",
    "timeline",
    "menunggu",
    "baca",
    "pendaftar",
    "kriteria",
    "dicari",
    "waktu",
    "link",
    "tautan",
    "akan",
    "ditutup",
    "tutup",
    "malam",
    "pukul",
    "wib",
    "wita",
    "wit",
    "jam",
    "menit",
    "of",
    "for",
    "days",
    "resmi",
    "penerus",
    "penjaringan",
    "awal",
    "ini",
}
GENERIC_TITLE_RE = re.compile(
    r"^(?:progress|last\s+day|last\s+call|coming\s+soon|coming|soon|bidding|bid|"
    r"open|open\s+recruitment|open\s+recruit|oprec|recruitment|rekrutmen|"
    r"rekrutmen\s+terbuka|pendaftaran|registration|info|info\s+terbaru|update|"
    r"updated|extended|extend|perpanjangan|deadline|tenggat|closing|penutupan|"
    r"penutupan\s+pendaftaran|hari\s+terakhir|segera|new|terbaru|announcement|"
    r"pengumuman|pengumuman\s+terbaru|halo|hallo|hai|hey|assalamualaikum|"
    r"assalamu'?alaikum|sampurasun|kabar|kesempatan|kesempatan\s+terakhir|"
    r"last\s+chance|don'?t\s+miss|jangan\s+lewatkan|we\s+are\s+hiring|"
    r"we'?re\s+hiring|dibuka|open\s+opportunity|open\s+submission|"
    r"close\s+recruitment|info\s+extended|is\s+calling|tim|kkn|kkn\s+ppm|"
    r"kkn-ppm|ugm|tim\s+kkn|tim\s+kkn\s+ppm|tim\s+kkn-ppm|tim\s+kkn\s+ugm|"
    r"kkn\s+ugm|kkn\s+ppm\s+ugm|pengusung|open\s+pengusung|tim\s+pengusung|"
    r"mencari\s+tim|seeking\s+team|penawaran|lelang)$",
    re.I,
)


def _words(s):
    return re.sub(r"[^a-z0-9]+", " ", literal(s).casefold()).strip()


def is_generic_title(title):
    t = _words(title)
    if not t:
        return True
    if GENERIC_TITLE_RE.fullmatch(t):
        return True
    tokens = t.split()
    meaningful = [x for x in tokens if x not in GENERIC_WORDS and not x.isdigit()]
    return not meaningful


CONTACT_HEADING = re.compile(
    r"\b(?:narahubung|contact(?:\s+person)?|cp|hubungi(?:\s+kami)?|"
    r"kontak(?:\s+person)?|whatsapp|telepon|telp|phone|email|instagram)\b",
    re.I,
)


def is_known_name(title):
    from semantic import BAD
    if title and BAD.search(title):
        return False
    if not title or title.startswith("KKN · ") or title == "Pengumuman KKN":
        return False
    if CONTACT_HEADING.search(literal(title)):
        return False
    return not is_generic_title(title)


def corroborated(value, text):
    v = re.sub(r"[^a-z0-9]+", "", literal(value).casefold())
    return bool(v) and v in re.sub(r"[^a-z0-9]+", "", literal(text).casefold())


def clean_name(value):
    raw = literal(value)
    if re.search(
        r"\b(?:akan|ditutup|tutup|malam|pukul|wib|wita|wit|jam|menit|link|tautan|"
        r"for\s+\d+\s+days?|hari\s+ini)\b",
        raw,
        re.I,
    ):
        return None
    s = re.sub(
        r"\b(?:extended|extend|oprec|open\s+recruit\w*|recruitmen\w*|rekrutmen terbuka|"
        r"penerus|resmi|diperpanjang|open\s+call|penjaringan|anggota\s+awal|"
        r"golek\s+konco|masih(?:\s+dibuka|\s+buka)?|membuka|buka|kesempatan|"
        r"untukmu|hadir|mengajak|for\s+\d+\s+days?|"
        r"anggota tim|tim kkn[- ]?ppm|kkn[- ]?ppm|ppm|ugm|(?:tim )?kkn|tim|"
        r"periode\s*(?:[iv]+|\d)|tahun|20\d\d|last call|last day|hari terakhir|"
        r"info extended|is calling|dibuka|open opportunity|close recruitment|"
        r"open submission|pengusung|h-\d+|progress|coming soon|coming|soon|"
        r"bidding|bid|segera|update|info|pengumuman|pendaftaran|recruitment|"
        r"rekrutmen|registration|(?:\d+\s*)?(?:hours?|hrs?|minutes?|mins?|days?)\s+left|"
        r"of)\b",
        " ",
        raw,
        flags=re.I,
    )
    s = literal(s)
    from semantic import BAD
    if BAD.search(s):
        return None
    if (
        3 <= len(s) <= 50
        and not is_generic_title(s)
        and not DATE.search(s)
        and not re.search(
            r"\b\d{1,2}\s*(?:[-–—]|s\.?d\.?|sampai|hingga)?\s*"
            r"(?:\d{1,2}\s+)?(?:jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des)[a-z]*\b",
            s,
            re.I,
        )
        and not URL.search(s)
        and not CONTACT.search(s)
        and not CONTACT_HEADING.search(s)
        and not re.search(r"[.!?]\s*$", s)
        and not re.match(r"^\d+[.)]\s", s)
        and len(s.split()) <= 8
        and not re.search(
            r"\b(?:halo|assalam|hey|hai|terbuka|kriteria|penutupan|oprec|dicari|"
            r"pendaftaran|waktu|tim|open|untuk|sobat|kami|semua|bersama|divisi|"
            r"dpl|sampurasun|kabar|bagaimana|hallo|anggota|kkn|selamat|rekrutmen|"
            r"timeline|assalamualaikum|terakhir|kesempatan|info|menunggu|baca|"
            r"pendaftar|progress|coming|soon|bidding|berkoordinasi|koordinasi|"
            r"pemda|sudah|link|tautan|akan|ditutup|tutup|malam|pukul|wib|wita|"
            r"wit|jam|menit|for|days?|of|ini|mahasiswa|mahasiswi|laki-laki|"
            r"perempuan|rumpun|kualifikasi|syarat|berkas|dokumen|jurusan|prodi|"
            r"klaster|program\s+studi|benefit|keunggulan|kontak)\b",
            s,
            re.I,
        )
    ):
        return s.title() if s.isupper() else s
    return None


KKN_TEAM_RE = re.compile(
    r"(?:^|[\s*\[\(])(?i:(?:TIM[ \t]+)?KKN(?:[- ]?PPM)?(?:[- ]?UGM)?)[?!.,:;\s]+"
    r"(?i:(?:Periode[ \t]+(?:IV|III|II|I|[1-4])[ \t]*)?)(?i:(?:Tahun\s+)?)"
    r"(?:[-–—:]\s*)?(?:20\d{2}\s+)?"
    r"((?:[A-Z][A-Za-z'’\-]*[ \t]+){0,5}[A-Z][A-Za-z'’\-]*)"
)
TEAM_YEAR_RE = re.compile(
    r"(?:^|[\n–—:—-])[ \t]*((?:[A-Z][A-Za-z'’\-]*[ \t]+){1,5}[A-Z][A-Za-z'’\-]*)[ \t]+20\d{2}\b"
)


def _explicit_team_candidates(text):
    raw = norm(text)
    out = []
    for m in KKN_TEAM_RE.finditer(raw):
        cand = m[1].strip()
        if cand and not re.match(
            r"(?i)^(?:PERIODE|PERIOD|TIM|KKN|PPM|UGM|I|II|III|IV|\d+)$", cand
        ):
            out.append(cand)
    for m in TEAM_YEAR_RE.finditer(raw):
        cand = m[1].strip()
        if cand and not re.search(r"(?i)\b(?:KKN|PPM|UGM|TIM|PERIODE|PERIOD)\b", cand):
            out.append(cand)
    return out


def heading(text, team, loc):
    # Prefer a corroborated team in a short heading; never infer from URL/contact.
    lines = [literal(part) for part in text[:600].splitlines() if literal(part)]
    candidates = []
    if team and corroborated(team, text):
        candidates.append(team)
    candidates.extend(_explicit_team_candidates(text[:1200]))
    candidates.extend(lines[:6])
    location_names = {
        name.casefold() for name in (*PROVINCES, *DISTRICTS)
    }
    explicit_loc = None
    for line in lines[:6]:
        if re.search(r"\b(?:kecamatan|kabupaten|kota)\b", line, re.I) and (
            "," in line
            or len(re.findall(r"\b(?:kecamatan|kabupaten|kota)\b", line, re.I)) >= 2
        ):
            if len(line) > 90 or re.search(r"[.!?]\s*$", line):
                m = re.search(
                    r"\b(?:Kecamatan|Kabupaten|Kota)\b[^.!?\n]{0,80}", line, re.I
                )
                if m:
                    explicit_loc = explicit_loc or m[0].strip(" ,")
            else:
                explicit_loc = explicit_loc or line
    for candidate in candidates:
        if explicit_loc and candidate == explicit_loc:
            continue
        s = clean_name(candidate)
        if (
            s
            and not is_generic_title(s)
            and s.casefold() not in location_names
            and not (
                "," in s
                and all(
                    part.strip().casefold() in location_names
                    for part in s.split(",")
                )
            )
        ):
            return s
    province_names = {name.casefold() for name in PROVINCES}
    loc_is_specific = bool(loc) and loc.casefold() not in province_names
    fallback = loc if loc_is_specific else (explicit_loc or loc)
    if fallback:
        return "KKN · " + fallback[:72]
    return "Pengumuman KKN"


def useful_fact(topic, s):
    """Older OCR records may contain topic words in unrelated job descriptions."""
    rules = {
        "Prodi": r"\b(prodi|program studi|jurusan|elins|elektronika|saintek|medika|soshum|fmipa)\b|\bagro\s*:",
        "Divisi": r"\b(humas|perlengkapan|perkap|sekben|transportasi|logistik|dokumentasi|sponsorship|publikasi|kormanit|sekretaris|bendahara|humpub|lokotrans|ddd\w?|dde|konsumsi)\b",
        "Biaya": r"\brp\.?\s*\d|biaya (transportasi|hidup)|dana pribadi|besaran iuran",
        "Syarat": r"bersedia|mahasiswa aktif|menguasai|wajib|diutamakan|berkomitmen|memiliki kemampuan",
        "Jadwal": r"\d",
        "Profil": r"\b(?:profil(?:\s+tim)?|tentang\s+tim|deskripsi\s+tim|gambaran\s+umum)\b",
        "Tema": r"\b(?:tema(?:\s+(?:besar|kegiatan|program|kkn))?)\b",
        "Program kerja": r"\b(?:program\s+kerja|program\s+unggulan|rencana\s+program|program\s+kegiatan|proker)\b",
        "Lokasi": r"\b(?:lokasi|destinasi|kecamatan|kabupaten|kota|provinsi)\b",
    }
    if topic not in rules or not re.search(rules[topic], s, re.I):
        if not (topic == "Lokasi" and geo(s)):
            return False
    if topic in NEW_FACT_TOPICS and not _meaningful_fact(topic, s):
        return False
    if re.search(
        r"kontak disamarkan|https?://|wa\.me|@|\d{8}|narahubung|contact person",
        s,
        re.I,
    ):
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
    seen_facts = set()
    raw_evidence = evidence.get("evidence", [])
    if not isinstance(raw_evidence, list):
        raw_evidence = []
    for fact in raw_evidence:
        if not isinstance(fact, dict):
            continue
        topic = fact.get("topic")
        s = literal(fact.get("text", ""))
        if (
            topic in FACT_TOPICS
            and (evidence.get("hermes") or useful_fact(topic, s))
            and type(fact.get("page")) is int
            and len(s) > 3
            and _meaningful_fact(topic, s)
            and not re.search(
                r"kontak disamarkan|https?://|wa.me|@|\d{8}|narahubung|contact person",
                s,
                re.I,
            )
        ):
            key = (topic, s)
            if key in seen_facts:
                continue
            seen_facts.add(key)
            facts.append(dict(page=fact["page"], topic=topic, text=s))
    period = an.get("period") if type(an.get("period")) is int and 1 <= an.get("period") <= 4 else None
    year = an.get("year") if type(an.get("year")) is int and 2025 <= an.get("year") <= 2030 else None
    det_period, det_year, det_source = _infer_period_year(
        text, [f["text"] for f in facts], pub, kind
    )
    if det_period is not None:
        period = det_period
    if det_year is not None and (det_source == "explicit" or year is None):
        year = det_year
    result = parse_schedule(
        text, now, pub, kind, facts=[dict(f, source="guide") for f in facts]
    )
    status, dl, at = result["status"], result["deadline"], result["deadlineAt"]
    raw_loc = literal(an.get("location")) or None
    loc = None
    if raw_loc and not is_generic_title(raw_loc):
        stripped = re.sub(
            r"^(?:kabupaten|kota|kecamatan|desa)\s+", "", raw_loc, flags=re.I
        )
        if corroborated(raw_loc, text) or corroborated(stripped, text):
            loc = raw_loc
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
    profile_summary, program_plans, theme_evidence = _evidence_fields(facts)
    theme = _meaningful_value(an.get("theme")) or theme_evidence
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
            profile_summary or "",
            *program_plans,
            *programs,
            *clusters,
            *(f["text"] for f in facts),
        ]
    )
    social, contact_keys = private_keys(row["body"])
    return dict(
        _social=social, _contacts=contact_keys,
        contacts=extract_contacts(row["body"]) if year == 2027 else [],
        recruitmentMode=result["recruitmentMode"], scheduleNote=result["scheduleNote"],
        id=uid,
        title=title,
        team=literal(an.get("team")) or None,
        location=loc,
        roles=roles,
        theme=theme,
        profileSummary=profile_summary,
        programPlans=program_plans,
        period=period,
        year=year,
        kind=kind,
        kindLabel=KINDS[kind],
        deadline=dl.isoformat() if dl else None,
        deadlineRaw=None,
        deadlineAt=at.isoformat() if at else None,
        starts=result["starts"].isoformat() if result["starts"] else None,
        events=result["events"],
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


def _ledger_files(record):
    if not isinstance(record, dict):
        return []
    files = []
    if isinstance(record.get("file"), str):
        files.append(record["file"])
    variants = record.get("variants")
    if isinstance(variants, list):
        for variant in variants:
            if isinstance(variant, str):
                files.append(variant)
            elif isinstance(variant, dict):
                for key in ("file", "name", "path"):
                    if isinstance(variant.get(key), str):
                        files.append(variant[key])
                        break
    elif isinstance(variants, dict):
        for variant in variants.values():
            if isinstance(variant, str):
                files.append(variant)
            elif isinstance(variant, dict):
                for key in ("file", "name", "path"):
                    if isinstance(variant.get(key), str):
                        files.append(variant[key])
                        break
    return list(dict.fromkeys(files))


def _bound_facts(result):
    """Local evidence is usable independently of the AI backlog; require matching coverage."""
    ai = result.get("facts") if result.get("model") in {"gpt-6.2-sol", "deepseek-flash-1214"} else []
    local = result.get("local_coverage") or {}
    coverage = result.get("coverage") or {}
    verified = (isinstance(local, dict) and isinstance(coverage, dict) and
                local.get("schema") == 1 and local.get("status") == "complete" and
                isinstance(local.get("source_hash"), str) and len(local["source_hash"]) == 64 and
                local.get("source_hash") == coverage.get("source_hash") and
                local.get("pages_total") == coverage.get("pages_total") and
                local.get("pages_checked") == coverage.get("pages_readable"))
    extra = result.get("local_facts") if verified else []
    return (ai if isinstance(ai, list) else []) + (extra if isinstance(extra, list) else [])


def enrich_guides(guides, root):
    # A multi-file guide link can contain different revisions. Use only shared facts until resolved.
    try:
        results = json.loads((root / "hermes/results.json").read_text())
        ledger = json.loads((root / "sources.json").read_text())
    except (OSError, ValueError):
        return
    if not isinstance(results, dict) or not isinstance(ledger, dict):
        return
    for guide in guides.values():
        if not isinstance(guide, dict):
            continue
        record = ledger.get(guide.get("url"), {})
        pages = guide.get("pages")
        if type(pages) is not int:
            pages = 0
        valid = []
        variants = []
        methods = []
        names = [name for name in _ledger_files(record) if re.fullmatch(r"[0-9a-f]{64}\.pdf", name)]
        for name in names:
            if not isinstance(name, str) or not re.fullmatch(
                r"[0-9a-f]{64}\.pdf", name
            ):
                continue
            result = results.get(name)
            if not isinstance(result, dict):
                continue
            raw_facts = _bound_facts(result)
            variant_valid = []
            seen = set()
            for x in raw_facts:
                if not isinstance(x, dict):
                    continue
                topic, page, text = x.get("topic"), x.get("page"), x.get("text")
                if topic not in FACT_TOPICS:
                    continue
                if type(page) is not int or not (0 < page <= pages):
                    continue
                if not isinstance(text, str) or len(text) < 12:
                    continue
                if CONTACT.search(text) or URL.search(text) or re.search(
                    r"kontak disamarkan|https?://|wa\.me|@|\d{8}|narahubung|contact person",
                    text,
                    re.I,
                ):
                    continue
                s = literal(text)
                if len(s) < 12 or not _meaningful_fact(topic, s):
                    continue
                key = (topic, s)
                if key in seen:
                    continue
                seen.add(key)
                variant_valid.append(dict(page=page, topic=topic, text=s))
            if variant_valid:
                variants.append(variant_valid)
                if result.get("method"):
                    methods.append(result["method"])
        if len(names) == 1 and variants:
            valid = variants[0]
        elif len(names) > 1:
            guide.pop("evidence", None)
            guide.pop("hermes", None)
            if len(variants) == len(names):
                common = set.intersection(*[{(f["topic"], f["text"]) for f in v} for v in variants])
                valid = [f for f in variants[0] if (f["topic"], f["text"]) in common]
        if valid:
            guide.update(
                hermes=True,
                evidence=valid,
                method=methods[0] if methods else None,
            )


def poster_quotes(root, items, rows, now=None):
    """Join only the current public revision, never export the transcription."""
    now = now or datetime.now(WIB)
    ledger = root / "posters.json"
    evidence = root / "evidence.json"
    originals = {
        hashlib.sha256((r["external_id"] or "").encode()).hexdigest()[:10]: (
            r["body"] or ""
        )
        for r in rows
    }
    try:
        refs = json.loads(ledger.read_text()) if ledger.exists() else {}
        facts = json.loads(evidence.read_text()) if evidence.exists() else {}
    except (OSError, ValueError):
        refs, facts = {}, {}
    if not isinstance(refs, dict):
        refs = {}
    if not isinstance(facts, dict):
        facts = {}
    for i in items:
        i["posterFacts"] = []
        original = originals.get(i.get("id"))
        if original is None:
            continue
        ref = refs.get(i["id"], {})
        if not isinstance(ref, dict):
            continue
        if ref.get("body") != hashlib.sha256(original.encode()).hexdigest():
            continue
        meta = ref.get("meta")
        digest = meta.get("sha256") if isinstance(meta, dict) else None
        # The immutable source binding is independent of extracted snippets.
        if isinstance(meta, dict) and meta.get("status") == "local_verified" and isinstance(digest,str) and re.fullmatch(r"[0-9a-f]{64}",digest):
            i["_posterDigest"] = digest
        result = facts.get(digest, {})
        if not isinstance(result, dict):
            continue
        raw_facts = _bound_facts(result)
        seen = set()
        for x in raw_facts:
            if not isinstance(x, dict):
                continue
            topic = x.get("topic")
            raw_text = x.get("text", "")
            if topic not in FACT_TOPICS or not isinstance(raw_text, str):
                continue
            s = literal(raw_text)
            if len(s) < 12 or not _meaningful_fact(topic, s):
                continue
            if CONTACT.search(raw_text) or URL.search(raw_text) or re.search(
                r"kontak disamarkan|https?://|wa\.me|@|\d{7}|narahubung|contact person",
                s,
                re.I,
            ):
                continue
            key = (topic, s)
            if key in seen:
                continue
            seen.add(key)
            i["posterFacts"].append({"topic": topic, "text": s})
            i["search"] = " ".join(
                ((i.get("search") or "") + " " + s.casefold()).split()
            )
        if "body" in i:
            _apply_schedule(i, now)
    for i in items:
        _apply_evidence_fields(i)


def reviewed_poster_facts(root, items, rows, now):
    """Only source-bound, manually verified schedule quotations from supplied posters."""
    ledger = root / "reviewed" / "schedule.json"
    try:
        records=json.loads(ledger.read_text())
    except (OSError,ValueError):
        return
    if not isinstance(records,dict):return
    originals={hashlib.sha256(r["external_id"].encode()).hexdigest()[:10]:r["body"] or "" for r in rows}
    checked={}
    for item in items:
        rec=records.get(item["id"])
        if not isinstance(rec,dict) or rec.get("body")!=hashlib.sha256(originals.get(item["id"],"").encode()).hexdigest():continue
        if not rec.get("link") or rec["link"] not in item.get("links",[]):continue
        filename=rec.get("file","")
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.(?:webp|png|jpg|jpeg)",filename):continue
        file=root/"reviewed"/filename
        if filename not in checked:
            try:checked[filename]=hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() and not file.is_symlink() and file.stat().st_size<=20*1024**2 else None
            except OSError:checked[filename]=None
        if not checked[filename] or checked[filename]!=rec.get("sha256"):continue
        facts=rec.get("schedule")
        if not isinstance(facts,list):continue
        for text in facts[:12]:
            if isinstance(text,str) and len(text)<240 and not CONTACT.search(text) and not URL.search(text) and _parse_source_events(text,"poster"):
                fact={"topic":"Jadwal","text":literal(text)}
                if fact not in item["posterFacts"]:item["posterFacts"].append(fact)
        _apply_schedule(item,now)

def archive_schedule_facts(root, items, now):
    """Recover omitted timeline facts from a uniquely bound vision archive.
    Conflicting dates or document revisions remain for review, not publication.
    """
    archive = root / "vision" / "archive.sqlite"
    ledger = root / "guidebooks" / "sources.json"
    try:
        records = json.loads(ledger.read_text())
        con = sqlite3.connect(archive.as_uri() + "?mode=ro", uri=True, timeout=5)
    except (OSError, ValueError, sqlite3.Error):
        return
    if not isinstance(records, dict):
        con.close()
        return
    timeline = re.compile(r"\b(?:lini\s*masa|timeline|jadwal\s+(?:rekrutmen|pendaftaran|seleksi)|rangkaian\s+seleksi)\b", re.I)
    cache = {}
    try:
        for item in items:
            if item.get("status") not in {"open", "future", "unknown", "closed"}:
                continue
            if item.get("status") == "closed" and not item.get("deadline"):
                continue
            files = _ledger_files(records.get(item.get("guideUrl")))
            if len(files) != 1 or not re.fullmatch(r"[0-9a-f]{64}\.pdf", files[0]):
                continue
            digest = files[0][:-4]
            if digest not in cache:
                facts = []
                for page, md in con.execute("SELECT n,md FROM pages WHERE digest=? ORDER BY n", (digest,)):
                    if not timeline.search(md):
                        continue
                    for raw in md.splitlines():
                        line = literal(raw)
                        if not line or len(line)>240 or CONTACT.search(line) or URL.search(line):
                            continue
                        if _parse_source_events(line, "guide"):
                            facts.append({"page":page, "topic":"Jadwal", "text":line})
                cache[digest] = facts
            facts = cache[digest]
            if not facts:
                continue
            guide_only = dict(item, body="", posterFacts=[], guideFacts=[], timelineFacts=facts)
            _apply_schedule(guide_only, now)
            candidate = guide_only.get("deadline")
            if not candidate or (item.get("deadline") and candidate != item["deadline"]):
                continue
            # Keep the deterministic schedule layer separate from descriptive
            # LLM evidence, so adding a date does not invalidate full profiles.
            trial = dict(item, timelineFacts=facts)
            _apply_schedule(trial, now)
            if trial.get("deadline") != candidate:
                continue
            if item.get("deadlineAt") and trial.get("deadlineAt") != item["deadlineAt"]:
                continue
            item.update(trial)
            item["guideAnalyzed"] = True
    except sqlite3.Error:
        return
    finally:
        con.close()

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
    poster_quotes(db.parent / "vision", items, rows, now)
    reviewed_poster_facts(db.parent / "vision", items, rows, now)
    archive_schedule_facts(db.parent, items, now)

    def _title_key(title):
        return re.sub(r"[^a-z0-9]+", " ", literal(title).casefold()).strip()

    by_apply, by_guide, by_title = defaultdict(set), defaultdict(set), defaultdict(list)
    for i in items:
        if not i.get("year"):
            continue
        if i.get("applyUrl"):
            by_apply[i["applyUrl"]].add((i["year"], i.get("period")))
        if i.get("guideUrl"):
            by_guide[i["guideUrl"]].add((i["year"], i.get("period")))
        if is_known_name(i.get("title", "")):
            by_title[_title_key(i["title"])].append(
                (i["year"], i.get("period"), i.get("province"))
            )
    for i in items:
        if i.get("year") and i.get("period") is not None and i.get("province"):
            continue
        for index, url in ((by_apply, i.get("applyUrl")), (by_guide, i.get("guideUrl"))):
            if not url:
                continue
            tuples = {t for t in index.get(url, set()) if t[0]}
            years = {t[0] for t in tuples}
            if not i.get("year") and len(years) == 1:
                i["year"] = next(iter(years))
            if i.get("period") is None and i.get("year"):
                periods = {
                    t[1] for t in tuples if t[0] == i["year"] and t[1] is not None
                }
                if len(periods) == 1:
                    i["period"] = next(iter(periods))
        if is_known_name(i.get("title", "")):
            tuples = by_title.get(_title_key(i["title"]), [])

            def common(values):
                counts = defaultdict(int)
                for value in values:
                    counts[value] += 1
                if not counts:
                    return None
                top = max(counts.values())
                winners = [v for v, n in counts.items() if n == top]
                return winners[0] if len(winners) == 1 else None

            if not i.get("year"):
                year_pick = common(t[0] for t in tuples)
                if year_pick is not None:
                    i["year"] = year_pick
            if i.get("period") is None and i.get("year"):
                period_pick = common(
                    t[1] for t in tuples if t[0] == i["year"] and t[1] is not None
                )
                if period_pick is not None:
                    i["period"] = period_pick
            if not i.get("province") and i.get("year"):
                province_pick = common(
                    t[2] for t in tuples if t[0] == i["year"] and t[2]
                )
                if province_pick is not None:
                    i["province"] = province_pick
                    i["region"] = REGION.get(i["province"])

    def identity(i):
        return (
            i["title"] if is_known_name(i["title"]) else None,
            i["province"],
            i["period"],
            i["year"],
        )

    apply_key = {}
    for i in items:
        if i.get("applyUrl"):
            apply_key[i["id"]] = (
                "apply",
                i["applyUrl"],
                i["period"],
                i["year"],
            )
    identity_applies = defaultdict(set)
    for i in items:
        key = apply_key.get(i["id"])
        if key and key[0] == "apply":
            identity_applies[identity(i)].add(key)
    guide_identities = defaultdict(set)
    for i in items:
        if i.get("guideUrl"):
            guide_identities[i["guideUrl"]].add(identity(i))
    generic_guides = {
        url for url, identities in guide_identities.items() if len(identities) > 1
    }
    groups = defaultdict(list)
    for i in items:
        key = apply_key.get(i["id"])
        if not key:
            ident = identity(i)
            known_title, province, period, year = ident
            candidates = identity_applies.get(ident, set())
            if (
                len(candidates) == 1
                and known_title
                and province
                and period
                and year
                and is_known_name(i["title"])
            ):
                key = next(iter(candidates))
            elif (
                i.get("guideUrl")
                and i["guideUrl"] not in generic_guides
                and known_title
                and province
                and period
                and year
            ):
                key = ("guide", i["guideUrl"], known_title, province, period, year)
            else:
                key = (
                    "body",
                    hashlib.sha256(i["body"].encode()).hexdigest()
                    if i["body"]
                    else i["id"],
                    period,
                    year,
                )
        groups[key].append(i)
    for group in groups.values():
        group.sort(key=lambda x: x.get("publishedAt") or "", reverse=True)
        latest = group[0]
        if len(group)>1 and latest.get("kind") not in ("cancellation","closing"):
            # A repost with the same form/identity may omit stable information.
            # No old deadline or eligibility rules are copied automatically.
            for field in ("theme","profileSummary"):
                prior={x[field] for x in group if isinstance(x.get(field),str) and x[field]}
                if not latest.get(field) and len(prior)==1:latest[field]=next(iter(prior))
            all_guides={x["guideUrl"] for x in group if x.get("guideUrl")}
            if not latest.get("guideUrl") and len(all_guides)==1:
                prior=next((x for x in group if x.get("guideUrl") and x.get("guideFacts")),None)
                if prior:
                    latest["guideUrl"]=prior["guideUrl"]
                    latest["guidePages"]=prior.get("guidePages")
                    latest["guideMethod"]=prior.get("guideMethod")
                    # Link recovered, but keep round-specific eligibility/date evidence out.
                    stable={"Profil","Tema","Lokasi","Program kerja"}
                    latest["guideFacts"]=[f for f in prior["guideFacts"] if f.get("topic") in stable]
                    latest["guideAnalyzed"]=bool(latest["guideFacts"])
                    _apply_evidence_fields(latest)
        # A repost without a date must not erase a current registration schedule.
        # Use the most recent explicit announcement for this exact group. A later
        # cancellation/closure always wins. Never use an interview date as a close.
        if len(group) > 1 and latest.get("kind") in ("recruitment", "extension", "initiator"):
            latest_direct = [e for e in latest.get("events", []) if e["kind"] == "registration_close" and e["source"] == "announcement"]
            if not latest_direct and latest.get("kind") != "extension" and latest.get("status") not in ("closed","future","contact"):
                prior = next((x for x in group[1:] if x.get("kind") in ("closing","cancellation") or any(e["kind"] == "registration_close" and e["source"] == "announcement" for e in x.get("events",[]))),None)
                if prior and prior.get("deadline") and prior.get("kind") not in ("closing","cancellation") and prior.get("status") != "verify":
                    for k in ("deadline","deadlineAt","starts","daysLeft","status"):
                        latest[k] = prior[k]
                    latest["events"] = _dedup_events([e for e in prior.get("events",[]) if e["kind"].startswith("registration_")] + [e for e in latest.get("events",[]) if not e["kind"].startswith("registration_")])
        canonical_title = next(
            (x["title"] for x in group if is_known_name(x["title"])), latest["title"]
        )
        location_item = next((x for x in group if x.get("location")), None)
        if (
            not any(is_known_name(x["title"]) for x in group)
            and location_item
        ):
            canonical_title = next(
                (
                    x["title"]
                    for x in group
                    if x["title"].startswith("KKN · ")
                ),
                "KKN · " + location_item["location"][:72],
            )
        for i in group:
            i["latestId"] = latest["id"]
            i["repeatCount"] = len(group)
            if canonical_title and i["title"] != canonical_title:
                i["title"] = canonical_title
                i["search"] = " ".join(
                    ((i.get("search") or "") + " " + canonical_title.casefold()).split()
                )
            if location_item:
                loc = location_item["location"]
                prov = location_item.get("province")
                if i.get("location") != loc:
                    i["location"] = loc
                    i["search"] = " ".join(
                        ((i.get("search") or "") + " " + loc.casefold()).split()
                    )
                if prov and i.get("province") != prov:
                    i["province"] = prov
                    i["region"] = REGION.get(prov)
                    i["search"] = " ".join(
                        ((i.get("search") or "") + " " + prov.casefold()).split()
                    )
    items.sort(
        key=lambda i: (
            {"open": 0, "contact": 1, "future": 2, "info": 3, "unknown": 4, "verify": 5, "closed": 6}[i["status"]],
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
