"""Scoped eligibility classification from explicit text evidence. Pure stdlib.

The legacy program arrays are kept for the existing browser/profile contract.
The authoritative representation is ``eligibilityRules`` with explicit scope,
target, rule, safe evidence and optional priority order.  Nothing is inferred
from a faculty or cluster into a program requirement.
"""

import json
import re
import unicodedata
from pathlib import Path

SCOPES = ("program", "faculty", "cluster", "division", "round", "cohort")
RULES = ("required", "preferred", "excluded", "mentioned", "all", "unspecified", "unknown")
CLUSTERS = ("Saintek", "Soshum", "Medika", "Agro")

NEG = re.compile(
    r"\b(?:kecuali|selain|bukan\s+(?:untuk|bagi)|dilarang|exclude[ds]?|not\s+eligible|"
    r"tidak\s+(?:menerima|terbuka|diperuntukkan|boleh|eligible|termasuk|diterima|"
    r"diperbolehkan|diutamakan|bisa|dapat)|belum\s+(?:menerima|terbuka))\b",
    re.I,
)
NEG_AFTER = re.compile(
    r"\b(?:dikecualikan|ditolak|tidak\s+(?:termasuk|diterima|diperbolehkan|diutamakan|"
    r"diperuntukkan|boleh|bisa|dapat)|bukan\s+(?:untuk|bagi))\b",
    re.I,
)
NOT_REQUIRED = re.compile(r"\b(?:tidak|bukan)\s+(?:wajib|harus|diwajibkan)\b", re.I)
PREF = re.compile(
    r"\b(?:diutamakan|diprioritaskan|prioritas|preferred|lebih\s+diutamakan|"
    r"mendapat\s+prioritas|prioritas\s+utama)\b",
    re.I,
)
REQ = re.compile(
    r"\b(?:wajib|harus|hanya|khusus|dibatasi|terbatas|terbuka\s+(?:untuk|bagi)|menerima|"
    r"membutuhkan|dibutuhkan|dicari|diterima|syarat|kriteria|mahasiswa|eligible|required|"
    r"boleh\s+(?:daftar|mendaftar))\b|"
    r"\b(?:prodi|program\s+studi|jurusan)\s*:",
    re.I,
)
ALL = re.compile(
    r"\b(?:semua|seluruh|segala|all)\s+(?:prodi|jurusan|program\s+studi|mahasiswa|majors?)\b",
    re.I,
)
ALL_NEG = re.compile(
    r"\b(?:tidak|belum|bukan|tanpa)\s+(?:(?:terbuka|menerima|diperuntukkan|ditujukan)\s+)?"
    r"(?:(?:untuk|bagi)\s+)?(?:semua|seluruh|segala|all)\b",
    re.I,
)
CLUSTER_ALL = re.compile(
    r"\b(?:semua|seluruh|segala|all)\s+(?:klaster|cluster|klaster\s+kkn)\b", re.I
)
OPEN_OTHERS = re.compile(
    r"\b(?:prodi|program\s+studi|jurusan)\s+lain(?:nya)?\b[^.\n]{0,80}"
    r"\b(?:boleh|bisa|dapat|diterima|diperbolehkan|terbuka|mendaftar|daftar|welcome|"
    r"dipersilakan|dibuka)\b|"
    r"\b(?:terbuka|menerima|diperuntukkan)\s+(?:untuk|bagi)\s+"
    r"(?:prodi|program\s+studi|jurusan)\s+lain(?:nya)?\b",
    re.I,
)
OPEN_OTHER_CLUSTERS = re.compile(
    r"\b(?:klaster|cluster)\s+lain(?:nya)?\b[^.\n]{0,60}"
    r"\b(?:terbuka|boleh|diterima|diperbolehkan|open|dibuka|semua)\b|"
    r"\b(?:terbuka|menerima)\s+(?:untuk|bagi)\s+(?:klaster|cluster)\s+lain(?:nya)?\b",
    re.I,
)
UNKNOWN = re.compile(
    r"\b(?:prodi|program\s+studi|jurusan)\b[^.\n]{0,45}"
    r"\b(?:belum\s+(?:ditentukan|jelas|diketahui|dipastikan|ada)|"
    r"tidak\s+(?:diketahui|ditentukan|jelas)|menyusul|tba|to\s+be\s+announced)\b|"
    r"\b(?:belum\s+(?:ditentukan|jelas|diketahui)|tidak\s+diketahui)\b[^.\n]{0,35}"
    r"\b(?:prodi|program\s+studi|jurusan)\b",
    re.I,
)
UNSPECIFIED = re.compile(
    r"\b(?:prodi|program\s+studi|jurusan)\b[^.\n]{0,45}"
    r"\b(?:belum\s+disebut(?:kan)?|tidak\s+disebutkan|belum\s+ada\s+(?:info|keterangan|syarat)|"
    r"belum\s+dicantumkan)\b",
    re.I,
)
COMPOSITION = re.compile(
    r"\b(?:komposisi|terdiri\s+dari|beranggotakan|sudah\s+lengkap|telah\s+lengkap|"
    r"terpenuhi|terisi)\b|\b(?:4|empat)\s+klaster\b",
    re.I,
)
FALSE = re.compile(
    r"\b(?:program\s+kerja|program\s+unggulan|bidang\s+keahlian|lokasi|destinasi|"
    r"tema|potensi|wisata|pemberdayaan|kesempatan\s+belajar|kegiatan|desa)\b",
    re.I,
)
PROGRAM_SCOPE = re.compile(r"\b(?:prodi|program\s+studi|jurusan)\b", re.I)
MANAJEMEN_FALSE = re.compile(
    r"^\s+(?:waktu|sumber\s+daya|divisi|proyek|risiko|kegiatan|acara|"
    r"organisasi|data|keuangan)\b",
    re.I,
)
ELIG_CONTEXT = re.compile(
    r"\b(?:prodi|program\s+studi|jurusan|mahasiswa|klaster|cluster|fakultas|sekolah|"
    r"divisi|wajib|harus|hanya|khusus|diutamakan|diprioritaskan|prioritas|preferred|"
    r"terbuka|menerima|diterima|dibutuhkan|dicari|kriteria|syarat|dibatasi|terbatas|"
    r"dikecualikan|kecuali|selain|bukan|tidak|belum|semua|seluruh|segala|boleh|daftar|"
    r"eligible|required|excluded|all)\b",
    re.I,
)
CONTACT = re.compile(
    r"(?<!\d)(?:\+?62[\s.()–—/_-]*|0[\s.()–—/_-]*)?8(?:[\s.()–—/_-]*\d){8,13}(?!\d)|"
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|"
    r"(?:https?://)?(?:api\.whatsapp\.com/send|wa\.me|t\.me)/?\S*|"
    r"(?<![\w.])@[\w.]{2,}",
    re.I,
)
URL = re.compile(r"https?://[^\s<>\"')\]]+", re.I)

# Small, unambiguous supplements to the verified catalogue.  Ambiguous
# abbreviations (TI, IT, etc.) remain deliberately absent.
SUPPLEMENTAL_PROGRAM_ALIASES = {"fkg": "Kedokteran Gigi"}
FACULTY_ALIASES = {
    "kedokteran": "Kedokteran, Kesehatan Masyarakat, dan Keperawatan",
    "ekonomi": "Ekonomika dan Bisnis",
    "ekonomi dan bisnis": "Ekonomika dan Bisnis",
    "mipa": "Matematika dan Ilmu Pengetahuan Alam",
    "fmipa": "Matematika dan Ilmu Pengetahuan Alam",
    "feb": "Ekonomika dan Bisnis",
    "fisip": "Ilmu Sosial dan Ilmu Politik",
    "fib": "Ilmu Budaya",
}
DIVISIONS = {
    "Sekretaris": r"sekretaris|kesekretariatan|sekben",
    "Bendahara": r"bendahara|keuangan",
    "Humas & publikasi": r"humas|humpub|hubungan masyarakat|public relations?|humaspro",
    "Media & desain": r"ddd|dde|pdd|ddv|ddp|dcm|mpd|ddm|desain|dokumentasi|media kreatif|publikasi desain",
    "Logistik & transportasi": r"perlogtrans|perlog|perlengkapan|logistik|transportasi|lokotrans|akotrans|perloko|lokotransportasi",
    "Konsumsi": r"konsumsi",
    "Sponsorship": r"sponsorship|sponsor|kemitraan|fundraising|sponsoran|dana usaha|danus",
    "SDM": r"psdm|msdm|hrd|sumber daya manusia",
    "Koordinator": r"kormasit|kormater|kormanit|koordinator",
    "Teknologi informasi": r"informasi dan teknologi",
}
DIVISION_RE = {
    name: re.compile(r"\b(?:" + pattern + r")\b", re.I)
    for name, pattern in DIVISIONS.items()
}


def _norm(text):
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]", "", text)


def _scrub(text):
    text = CONTACT.sub("[kontak disamarkan]", _norm(text))
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _scrub_quote(text, limit=240):
    text = _scrub(text)
    text = URL.sub("[tautan]", text)
    text = re.sub(r"\s+", " ", text).strip(" !|[]•.:,-–—")
    return text[:limit]


def _strip_urls(text):
    return URL.sub(" ", _norm(text))


def _load_default_catalog():
    path = Path(__file__).resolve().parents[1] / "assets/catalog.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _index(catalog):
    names, aliases, faculties = [], {}, set()
    for entry in catalog or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        if name not in names:
            names.append(name)
        faculty = str(entry.get("faculty") or "").strip()
        if faculty:
            faculties.add(faculty)
        for alias in [name] + list(entry.get("aliases") or []):
            alias = str(alias).strip()
            key = alias.casefold()
            if not alias or len(key) < 3 or key in {"ti", "it"}:
                continue
            aliases.setdefault(key, set()).add(name)
    for key, target in SUPPLEMENTAL_PROGRAM_ALIASES.items():
        if target in names and key not in aliases:
            aliases[key] = {target}
    pairs = [
        (key, next(iter(targets)))
        for key, targets in aliases.items()
        if len(targets) == 1
    ]
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    faculty_pairs = []
    for faculty in faculties:
        faculty_pairs.append((faculty, faculty))
    for alias, target in FACULTY_ALIASES.items():
        if target in faculties:
            faculty_pairs.append((alias, target))
    faculty_pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    return names, pairs, sorted(faculties), faculty_pairs


def _find_named(text, pairs, *, require_prefix=False, case_sensitive_tri=False):
    found, taken = [], []
    folded = text.casefold()
    for key, name in pairs:
        if key not in folded:
            continue
        if require_prefix:
            pattern = r"\b(?:Fakultas|Sekolah)\s+" + re.escape(key) + r"(?![A-Za-z0-9])"
        else:
            pattern = r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![A-Za-z0-9])"
        for match in re.finditer(pattern, text, re.I):
            start, end = match.span()
            if require_prefix:
                # Keep only the faculty name span, not the prefix.
                prefix = match.group(0)
                name_start = start + len(prefix) - len(match.group(0).split(" ", 1)[1])
                start = name_start
            if any(start < te and ts < end for ts, te in taken):
                continue
            if case_sensitive_tri and key == "tri" and match.group(0) != "TRI":
                continue
            if name == "Manajemen" and MANAJEMEN_FALSE.match(text[end:]):
                continue
            if FALSE.search(text[:start]) and not PROGRAM_SCOPE.search(text[:start]):
                continue
            taken.append((start, end))
            found.append((start, end, name))
    found.sort()
    return found


def _faculty_matches(text, faculty_pairs):
    found, taken = [], []
    # Full names and aliases require an explicit Fakultas/Sekolah prefix.
    for key, name in faculty_pairs:
        if key.casefold() not in text.casefold():
            continue
        if key in {"fmipa", "feb", "fisip", "fib"}:
            pattern = r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![A-Za-z0-9])"
        else:
            pattern = r"\b(?:Fakultas|Sekolah)\s+" + re.escape(key) + r"(?![A-Za-z0-9])"
        for match in re.finditer(pattern, text, re.I):
            start, end = match.span()
            if key not in {"fmipa", "feb", "fisip", "fib"}:
                # Trim the Fakultas/Sekolah prefix from the target span.
                prefix_len = len(match.group(0)) - len(key)
                start += prefix_len
            if any(start < te and ts < end for ts, te in taken):
                continue
            taken.append((start, end))
            found.append((start, end, name))
    found.sort()
    return found


def _cluster_matches(text):
    found, taken = [], []
    for cluster in CLUSTERS:
        for match in re.finditer(r"(?<![A-Za-z0-9])" + cluster + r"(?![A-Za-z0-9])", text, re.I):
            start, end = match.span()
            if any(start < te and ts < end for ts, te in taken):
                continue
            taken.append((start, end))
            found.append((start, end, cluster))
    found.sort()
    return found


def _division_matches(text):
    found, taken = [], []
    for name, pattern in DIVISION_RE.items():
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(start < te and ts < end for ts, te in taken):
                continue
            taken.append((start, end))
            found.append((start, end, name))
    found.sort()
    return found


# An exclusion is a high-impact claim: require directional admission evidence,
# not merely a negative word somewhere in a paragraph or a matching catalogue name.
EXCLUSION_BEFORE = re.compile(
    r"\b(?:kecuali|selain|bukan\s+(?:untuk|bagi)|dilarang|exclude[ds]?|not\s+eligible|"
    r"(?:tidak|belum)\s+(?:menerima|terbuka|diperuntukkan|boleh|eligible|diterima|diperbolehkan|bisa|dapat))\b", re.I)
EXCLUSION_AFTER = re.compile(
    r"\b(?:dikecualikan|ditolak|tidak\s+(?:diterima|diperbolehkan|diperuntukkan|boleh|bisa|dapat|eligible)|"
    r"bukan\s+(?:untuk|bagi))\b", re.I)
ADMISSION_CONTEXT = re.compile(
    r"\b(?:dicari|dibutuhkan|membutuhkan|menerima|terbuka|rekrutmen|recruitment|oprec|"
    r"(?:semua|seluruh)\s+(?:prodi|program\s+studi|jurusan|kl[au]ster)|(?:prodi|jurusan|kl[au]ster)\s+(?:apapun|apa\s+pun)|"
    r"untuk\s+(?:kl[au]ster|prodi|jurusan)\s+lain(?:nya)?)\b", re.I)
ADDITIVE = re.compile(r"\b(?:selain\s+itu|juga|tetap|dipersilahkan|dipersilakan)\b", re.I)
SCOPE_WORDS = re.compile(
    r"\b(?:mahasiswa|calon|pendaftar|dari|untuk|bagi|prodi|program\s+studi|jurusan|"
    r"kl[au]ster|cluster|fakultas|sekolah|divisi|dan|atau|serta)\b", re.I)


def exclusion_supported(quote, scope, target, catalog=None, *, idx=None, topic=None):
    """A target must belong to the exclusion phrase, not the following list.

    'Selain' can introduce extra information or a contrast; it is only an
    exclusion with an actual recruitment context. A bare course name or a
    description of the region is not grounds to disqualify a student.
    """
    if not isinstance(target, str) or not target or scope not in ("program", "faculty", "cluster", "division"):
        return False
    quote = _norm(quote)
    quote = re.sub(r"[*_~`]+", "", quote)
    if idx is None:
        idx = _index(catalog if catalog is not None else _load_default_catalog())
    _, pairs, _, faculty_pairs = idx
    if scope == "program":
        spans = _find_named(quote, pairs, case_sensitive_tri=True)
    elif scope == "faculty":
        spans = _faculty_matches(quote, faculty_pairs)
    elif scope == "cluster":
        spans = _cluster_matches(quote)
    else:
        spans = _division_matches(quote)
    # Descriptive document snippets cannot become restrictions through a
    # bare conjunction. Require an explicit academic/admission context.
    if topic and topic.casefold() in {"profil", "lokasi", "tema", "program kerja", "berkas", "biaya"} and not (
        PROGRAM_SCOPE.search(quote) or ADMISSION_CONTEXT.search(quote)
    ):
        return False

    def list_gap(start, end):
        gap = quote[start:end]
        if re.search(r"[.!?;]", gap):
            return False
        preceding = [(a,b) for a,b,_ in spans if start <= a and b <= end]
        # A parenthesized list after a named excluded target introduces a
        # different scope, e.g. 'selain Medika (Agro, Soshum, Saintek)'.
        if preceding and any(c in gap for c in "()[]"):
            return False
        for a,b in reversed(preceding):
            gap = gap[:a-start] + " " * (b-a) + gap[b-start:]
        gap = SCOPE_WORDS.sub(" ", gap)
        return not re.search(r"\w", gap)

    for start,end,name in spans:
        if name.casefold() != target.casefold():
            continue
        for marker in EXCLUSION_BEFORE.finditer(quote, 0, start):
            if not list_gap(marker.end(), start):
                continue
            if marker.group().casefold() == "kecuali" and quote[:marker.start()].strip(" :(-") and not (
                ADMISSION_CONTEXT.search(quote[:marker.start()]) or PROGRAM_SCOPE.search(quote[:marker.start()])
            ):
                continue
            if marker.group().casefold() == "selain":
                if not ADMISSION_CONTEXT.search(quote[:marker.start()]):
                    continue
                if ADDITIVE.search(quote[end:]):
                    continue
            # 'Tidak menerima X di divisi Y' is not a team-wide exclusion.
            if scope != "division" and re.search(r"(?i)\b(?:untuk|di|pada)\s+divisi\b",quote[end:]):
                continue
            return True
        for marker in EXCLUSION_AFTER.finditer(quote, end):
            if list_gap(end,marker.start()):
                if scope != "division" and re.search(r"(?i)\b(?:untuk|di|pada)\s+divisi\b",quote[marker.end():]):
                    continue
                return True
    return False


def _mask(text, spans):
    chars = list(text)
    for start, end in spans:
        for i in range(max(0, start), min(len(chars), end)):
            chars[i] = " "
    return "".join(chars)


def _protected_spans(line, pairs, faculty_pairs):
    spans = []
    for key, _ in pairs:
        for match in re.finditer(
            r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![A-Za-z0-9])", line, re.I
        ):
            spans.append(match.span())
    for key, _ in faculty_pairs:
        for match in re.finditer(
            r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![A-Za-z0-9])", line, re.I
        ):
            spans.append(match.span())
    return spans


def _split_clauses(line, protected_spans):
    chars = list(line)
    for start, end in protected_spans:
        for i in range(max(0, start), min(len(chars), end)):
            if chars[i] == ",":
                chars[i] = "\u0001"
    protected = "".join(chars)
    protected = re.sub(r"\s+(?:tetapi|namun|melainkan|sedangkan)\s+", "; ", protected, flags=re.I)
    # First split on sentence/semicolon boundaries.
    rough = []
    for part in re.split(r"(?<=[.!?;])(?<!\d\.)\s+|;\s*", protected):
        if not part.strip():
            continue
        # Split commas only where the next segment changes the rule/context.
        # This keeps "Mahasiswa TI, Ilmu Komputer, ..." as one list clause.
        segments = re.split(r",\s*", part)
        merged = []
        for segment in segments:
            segment = segment.strip()
            if not segment:
                continue
            if merged and (
                not _rule_changing(segment) or not _rule_changing(merged[-1])
            ):
                merged[-1] = merged[-1] + ", " + segment
            else:
                merged.append(segment)
        rough.extend(merged)
    return [part.replace("\u0001", ",").strip() for part in rough if part.strip()]


def _rule_changing(text):
    return bool(
        NEG.search(text)
        or NEG_AFTER.search(text)
        or PREF.search(text)
        or REQ.search(text)
        or ALL.search(text)
        or ALL_NEG.search(text)
        or CLUSTER_ALL.search(text)
        or OPEN_OTHERS.search(text)
        or OPEN_OTHER_CLUSTERS.search(text)
        or UNKNOWN.search(text)
        or UNSPECIFIED.search(text)
        or COMPOSITION.search(text)
    )


def _heading_info(line, pairs, faculty_pairs):
    """Return heading metadata when a line is a colon heading."""
    stripped = line.strip()
    if ":" not in stripped:
        return None
    head, rest = stripped.split(":", 1)
    head = head.strip()
    if not head or len(head) > 80:
        return None
    if re.search(r"[.!?;]\s", head):
        return None
    if OPEN_OTHERS.search(stripped):
        return None
    if COMPOSITION.search(head) and not OPEN_OTHERS.search(head):
        return None
    low = head.casefold()
    scope = None
    targets = []
    if re.search(r"\b(?:prodi|program\s+studi|jurusan|kriteria\s+prodi|syarat\s+prodi)\b", low):
        scope = "program"
    elif re.search(r"\b(?:fakultas|sekolah)\b", low):
        scope = "faculty"
        targets = [name for _, _, name in _faculty_matches(head, faculty_pairs)]
    elif re.search(r"\b(?:klaster|cluster)\b", low) or _cluster_matches(head):
        scope = "cluster"
        targets = [name for _, _, name in _cluster_matches(head)]
    elif re.search(r"\bdivisi\b", low):
        scope = "division"
        targets = [name for _, _, name in _division_matches(head)]
    elif re.search(r"\b(?:putaran|round)\b", low):
        scope = "round"
    elif re.search(r"\b(?:angkatan|cohort)\b", low):
        scope = "cohort"
    if not scope:
        return None
    if scope == "program":
        # A heading like "Prodi: Teknik Elektro" has the target after ':'.
        targets = []
    explicit_rule = _rule_from_text(head)
    rule = explicit_rule
    if rule is None:
        if scope == "program" and re.match(
            r"^(?:kriteria|syarat|daftar)?\s*(?:prodi|program\s+studi|jurusan)\b",
            low,
        ):
            rule = "required"
        else:
            rule = "mentioned"
    return {
        "scope": scope,
        "targets": targets,
        "rule": rule,
        "explicit_rule": explicit_rule is not None,
        "quote": _scrub_quote(head),
        "rest": rest.strip(),
    }


def _standalone_heading_info(line, faculty_pairs):
    """Recognise label-only headings such as ``PRIORITAS KLASTER``."""
    stripped = line.strip()
    if ":" in stripped or len(stripped) > 80:
        return None
    if re.search(r"[.!?;]\s", stripped) or stripped.endswith((".", "!", "?")):
        return None
    if not PREF.search(stripped):
        return None
    low = stripped.casefold()
    scope = None
    targets = []
    if re.search(r"\b(?:klaster|cluster)\b", low):
        scope = "cluster"
        targets = [name for _, _, name in _cluster_matches(stripped)]
    elif re.search(r"\b(?:prodi|program\s+studi|jurusan)\b", low):
        scope = "program"
    elif re.search(r"\b(?:fakultas|sekolah)\b", low):
        scope = "faculty"
        targets = [name for _, _, name in _faculty_matches(stripped, faculty_pairs)]
    elif re.search(r"\bdivisi\b", low):
        scope = "division"
        targets = [name for _, _, name in _division_matches(stripped)]
    if not scope:
        return None
    return {
        "scope": scope,
        "targets": targets,
        "rule": "preferred",
        "explicit_rule": True,
        "quote": _scrub_quote(stripped),
        "rest": "",
    }


def _rule_from_text(text):
    if NEG.search(text) or NEG_AFTER.search(text):
        return "excluded"
    if PREF.search(text):
        return "preferred"
    if ALL_NEG.search(text):
        return "unknown"
    if UNKNOWN.search(text):
        return "unknown"
    if UNSPECIFIED.search(text):
        return "unspecified"
    if ALL.search(text) or CLUSTER_ALL.search(text):
        return "all"
    if REQ.search(text):
        return "required"
    return None


def _evidence(quote, topic, source, page):
    return {
        "quote": _scrub_quote(quote),
        "topic": topic if isinstance(topic, str) and topic else None,
        "source": source if source in {"announcement", "guide", "poster"} else "announcement",
        "page": page if type(page) is int else None,
    }


def _topic_for(scope):
    return {
        "program": "Prodi",
        "faculty": "Fakultas",
        "cluster": "Klaster",
        "division": "Divisi",
        "round": "Putaran",
        "cohort": "Angkatan",
    }.get(scope)


def _parse_source(text, source, topic, page, idx, state):
    _, pairs, _, faculty_pairs = idx
    text = _strip_urls(_scrub(text))
    heading = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"[*_~`]+", "", line).strip()
        line = re.sub(r"^(?:[-•·–—]+|\d+[.)]|[a-zA-Z][.)])\s+", "", line).strip()
        if not line:
            continue
        # Open-others and composition phrases reset any previous heading.
        if OPEN_OTHERS.search(line) or (
            COMPOSITION.search(line) and not OPEN_OTHERS.search(line)
        ):
            heading = None
        if UNKNOWN.search(line):
            _add_rule(
                state,
                "program",
                None,
                "unknown",
                _evidence(line, topic or "Prodi", source, page),
            )
            continue
        if UNSPECIFIED.search(line):
            _add_rule(
                state,
                "program",
                None,
                "unspecified",
                _evidence(line, topic or "Prodi", source, page),
            )
            continue
        # "Divisi DDE, Sponsorship" is a list context, not a requirement.
        if re.match(r"^divisi\b", line, re.I) and ":" not in line:
            head_rule = _rule_from_text(line) or "mentioned"
            heading = {
                "scope": "division",
                "targets": [],
                "rule": head_rule,
                "quote": _scrub_quote(line),
                "rest": re.sub(r"^divisi\b", "", line, flags=re.I).strip(),
            }
            line = heading["rest"]
            if not line:
                continue
        else:
            info = _heading_info(line, pairs, faculty_pairs) or _standalone_heading_info(
                line, faculty_pairs
            )
            if info:
                # A colon-introduced list can itself state eligibility, e.g.
                # "Terbuka untuk seluruh prodi, diutamakan dari:".
                if (
                    not info["rest"]
                    and _rule_changing(info["quote"])
                    and (
                        ALL.search(info["quote"])
                        or REQ.search(info["quote"])
                        or NEG.search(info["quote"])
                    )
                ):
                    _parse_clause(info["quote"], None, source, topic, page, idx, state)
                # Plain label headings under an explicit priority/requirement
                # intro inherit that rule (e.g. "Medika: ..." under
                # "diutamakan dari:").
                if (
                    heading
                    and not info["explicit_rule"]
                    and heading.get("explicit_rule")
                    and heading.get("rule") in ("preferred", "required", "excluded")
                ):
                    info = dict(info)
                    info["rule"] = heading["rule"]
                    info["explicit_rule"] = True
                heading = {
                    "scope": info["scope"],
                    "targets": info["targets"],
                    "rule": info["rule"],
                    "explicit_rule": info["explicit_rule"],
                    "quote": info["quote"],
                    "rest": info["rest"],
                }
                if not info["rest"]:
                    # A heading with no inline content still records explicit
                    # faculty/cluster targets as context.
                    for target in info["targets"]:
                        rule = info["rule"]
                        if info["scope"] == "faculty" and rule == "required":
                            rule = "mentioned"
                        _add_rule(
                            state,
                            info["scope"],
                            target,
                            rule,
                            _evidence(
                                info["quote"],
                                topic or _topic_for(info["scope"]),
                                source,
                                page,
                            ),
                        )
                    continue
                line = info["rest"]
            elif ":" in line:
                head = line.split(":", 1)[0].strip()
                if head and len(head) <= 80 and not _rule_changing(head):
                    heading = None
        protected = _protected_spans(line, pairs, faculty_pairs)
        for clause in _split_clauses(line, protected):
            _parse_clause(clause, heading, source, topic, page, idx, state)


def _parse_clause(clause, heading, source, topic, page, idx, state):
    _, pairs, _, faculty_pairs = idx
    if COMPOSITION.search(clause) and not OPEN_OTHERS.search(clause):
        return
    if OPEN_OTHERS.search(clause):
        state["all_programs"] = True
        _add_rule(
            state,
            "program",
            None,
            "all",
            _evidence(_with_heading(clause, heading), topic or "Prodi", source, page),
        )
        return
    if UNKNOWN.search(clause):
        _add_rule(
            state,
            "program",
            None,
            "unknown",
            _evidence(_with_heading(clause, heading), topic or "Prodi", source, page),
        )
        return
    if UNSPECIFIED.search(clause):
        _add_rule(
            state,
            "program",
            None,
            "unspecified",
            _evidence(_with_heading(clause, heading), topic or "Prodi", source, page),
        )
        return
    if OPEN_OTHER_CLUSTERS.search(clause):
        mentioned = set(state["mentioned_clusters"])
        mentioned.update(name for _, _, name in _cluster_matches(clause))
        others = [c for c in CLUSTERS if c not in mentioned]
        quote = _with_heading(clause, heading)
        if others:
            for cluster in others:
                _add_rule(
                    state,
                    "cluster",
                    cluster,
                    "all",
                    _evidence(quote, topic or "Klaster", source, page),
                )
        else:
            _add_rule(
                state,
                "cluster",
                None,
                "all",
                _evidence(quote, topic or "Klaster", source, page),
            )
        return

    faculty = _faculty_matches(clause, faculty_pairs)
    masked = _mask(clause, [(s, e) for s, e, _ in faculty])
    programs = _find_named(masked, pairs, case_sensitive_tri=True)
    clusters = _cluster_matches(clause)
    divisions = _division_matches(clause) if (
        re.search(r"\bdivisi\b", clause, re.I)
        or (heading and heading.get("scope") == "division")
    ) else []
    # Only treat cluster mentions as eligibility evidence when there is an
    # eligibility context; this avoids "Desa Wisata Agro" false positives.
    if clusters and not ELIG_CONTEXT.search(clause) and not heading:
        clusters = []
    heading_faculty = []
    heading_clusters = []
    heading_divisions = []
    if heading:
        if heading.get("scope") == "faculty":
            present = {name for _, _, name in faculty}
            heading_faculty = [t for t in heading.get("targets") or [] if t not in present]
        elif heading.get("scope") == "cluster":
            present = {name for _, _, name in clusters}
            heading_clusters = [t for t in heading.get("targets") or [] if t not in present]
        elif heading.get("scope") == "division":
            present = {name for _, _, name in divisions}
            heading_divisions = [t for t in heading.get("targets") or [] if t not in present]
    quote = _with_heading(clause, heading)
    all_neg = bool(ALL_NEG.search(clause))
    all_pos = bool(ALL.search(clause))
    cluster_all = bool(CLUSTER_ALL.search(clause))
    if not (
        faculty
        or programs
        or clusters
        or divisions
        or heading_faculty
        or heading_clusters
        or heading_divisions
        or all_pos
        or all_neg
        or cluster_all
    ):
        return
    pref = bool(PREF.search(clause))
    req = bool(REQ.search(clause))
    negs = list(NEG.finditer(clause))
    global_neg_after = _global_neg_after(clause)
    exception = re.search(r"\bkecuali\b", clause, re.I)
    not_required = NOT_REQUIRED.search(clause)

    # "Soshum — semua prodi" under a cluster heading is scoped to that
    # cluster, not a global all-programs statement.
    scoped_cluster_all = bool(
        all_pos
        and not all_neg
        and clusters
        and not programs
        and heading
        and heading.get("scope") == "cluster"
    )

    # Program-level all / negative-all.
    if all_pos and not all_neg and not scoped_cluster_all:
        state["all_programs"] = True
        _add_rule(
            state,
            "program",
            None,
            "all",
            _evidence(quote, topic or "Prodi", source, page),
        )
    elif all_neg and not (exception and programs):
        _add_rule(
            state,
            "program",
            None,
            "unknown",
            _evidence(quote, topic or "Prodi", source, page),
        )

    # Cluster-level all ("Agro: semua prodi", "Semua klaster").
    if cluster_all:
        state["mentioned_clusters"].update(CLUSTERS)
        _add_rule(
            state,
            "cluster",
            None,
            "all",
            _evidence(quote, topic or "Klaster", source, page),
        )
    elif all_pos and not all_neg and clusters and not programs:
        for _, _, cluster in clusters:
            state["mentioned_clusters"].add(cluster)
            rule = "all"
            if scoped_cluster_all and heading.get("rule") in (
                "preferred",
                "required",
                "excluded",
            ):
                rule = heading["rule"]
            _add_rule(
                state,
                "cluster",
                cluster,
                rule,
                _evidence(quote, topic or "Klaster", source, page),
            )

    # Faculty rules.
    for start, end, name in faculty:
        rule = _target_rule(
            clause, start, end, heading, pref, req, negs, global_neg_after,
            all_neg, all_pos, exception, not_required, default="mentioned",
        )
        if rule:
            _add_rule(
                state,
                "faculty",
                name,
                rule,
                _evidence(quote, topic or "Fakultas", source, page),
            )

    # Program rules.
    program_rules = []
    for start, end, name in programs:
        rule = _target_rule(
            clause, start, end, heading, pref, req, negs, global_neg_after,
            all_neg, all_pos, exception, not_required, default="mentioned",
        )
        if not rule:
            continue
        program_rules.append((name, rule))
        _add_rule(
            state,
            "program",
            name,
            rule,
            _evidence(quote, topic or "Prodi", source, page),
        )

    # Targets named only in the heading keep their heading scope.
    for name in heading_faculty:
        rule = heading.get("rule") if heading.get("explicit_rule") else "mentioned"
        if rule not in RULES:
            rule = "mentioned"
        _add_rule(
            state,
            "faculty",
            name,
            rule,
            _evidence(quote, topic or "Fakultas", source, page),
        )
    for name in heading_clusters:
        state["mentioned_clusters"].add(name)
        if all_pos and not all_neg:
            rule = "all"
        elif all_neg:
            rule = "unknown"
        elif pref and programs:
            rule = "mentioned"
        elif req or (programs and heading.get("rule") == "required"):
            rule = "required"
        elif heading.get("explicit_rule"):
            rule = heading.get("rule")
        else:
            rule = "mentioned"
        if rule not in RULES:
            rule = "mentioned"
        _add_rule(
            state,
            "cluster",
            name,
            rule,
            _evidence(quote, topic or "Klaster", source, page),
        )
    for name in heading_divisions:
        rule = heading.get("rule") if heading.get("explicit_rule") else "mentioned"
        if rule not in RULES:
            rule = "mentioned"
        _add_rule(
            state,
            "division",
            name,
            rule,
            _evidence(quote, topic or "Divisi", source, page),
        )

    # Cluster rules.  A cluster heading with an explicit program list is a
    # scoped context; only explicit cluster-level wording becomes all/required.
    for start, end, name in clusters:
        state["mentioned_clusters"].add(name)
        if all_pos and not all_neg and not programs:
            continue  # already emitted as cluster all above
        if cluster_all:
            continue
        rule = _cluster_rule(
            clause, start, end, heading, pref, req, negs, global_neg_after,
            all_neg, all_pos, exception, not_required, program_rules,
        )
        if rule:
            _add_rule(
                state,
                "cluster",
                name,
                rule,
                _evidence(quote, topic or "Klaster", source, page),
            )

    # Division rules.
    for start, end, name in divisions:
        rule = _target_rule(
            clause, start, end, heading, pref, req, negs, global_neg_after,
            all_neg, all_pos, exception, not_required, default="mentioned",
        )
        if rule:
            _add_rule(
                state,
                "division",
                name,
                rule,
                _evidence(quote, topic or "Divisi", source, page),
            )

    # Round / cohort scopes when explicitly named with eligibility wording.
    if heading and heading.get("scope") in ("round", "cohort"):
        _emit_round_cohort(clause, heading, source, topic, page, state)
    else:
        _emit_round_cohort(clause, None, source, topic, page, state)


def _with_heading(clause, heading):
    if heading and heading.get("quote"):
        return heading["quote"] + ": " + clause
    return clause


def _global_neg_after(clause):
    match = NEG_AFTER.search(clause)
    if not match:
        return False
    before = clause[: match.start()]
    if PREF.search(before):
        return False
    # "tidak diterima" itself contains "diterima"; ignore that match.
    cleaned = NEG_AFTER.sub(" ", before)
    if REQ.search(cleaned):
        return False
    return True


def _target_rule(
    clause, start, end, heading, pref, req, negs, global_neg_after,
    all_neg, all_pos, exception, not_required, default="mentioned",
):
    before = clause[:start]
    after = clause[end:]
    neg_before = any(n.end() <= start for n in negs)
    if re.search(r"\b(?:bukan|tidak)\s+hanya\b", before, re.I):
        neg_before = False
    if all_neg and exception and exception.start() < start:
        return "required"
    if all_pos and exception and exception.start() < start:
        return "excluded"
    if neg_before or global_neg_after:
        return "excluded"
    if not_required and not_required.start() < start:
        return "mentioned"
    if pref:
        return "preferred"
    if req:
        return "required"
    if heading and heading.get("rule"):
        rule = heading["rule"]
        if rule in RULES:
            return rule
    return default


def _cluster_rule(
    clause, start, end, heading, pref, req, negs, global_neg_after,
    all_neg, all_pos, exception, not_required, program_rules,
):
    before = clause[:start]
    neg_before = any(n.end() <= start for n in negs)
    if re.search(r"\b(?:bukan|tidak)\s+hanya\b", before, re.I):
        neg_before = False
    if all_neg and exception and exception.start() < start:
        return "required"
    if all_pos and exception and exception.start() < start:
        return "excluded"
    if neg_before or global_neg_after:
        return "excluded"
    if not_required and not_required.start() < start:
        return "mentioned"
    if all_pos and not all_neg:
        return "all"
    if pref:
        return "preferred" if not program_rules else "mentioned"
    if req:
        if program_rules:
            # Explicit program list under a cluster heading: keep the cluster
            # scope visible without turning every program in the cluster into
            # a requirement.
            if any(rule == "required" for _, rule in program_rules):
                return "required"
            return "mentioned"
        return "required"
    if heading and heading.get("scope") == "cluster":
        if heading.get("rule") == "preferred":
            return "preferred"
        if program_rules:
            if any(rule == "required" for _, rule in program_rules):
                return "required"
            return "mentioned"
        return heading.get("rule") if heading.get("rule") in RULES else "mentioned"
    return "mentioned"


def _emit_round_cohort(clause, heading, source, topic, page, state):
    scope = heading.get("scope") if heading else None
    if scope not in ("round", "cohort"):
        if re.search(r"\b(?:putaran|round)\b", clause, re.I) and ELIG_CONTEXT.search(clause):
            scope = "round"
        elif re.search(r"\b(?:angkatan|cohort)\b", clause, re.I) and ELIG_CONTEXT.search(clause):
            scope = "cohort"
        else:
            return
    search_text = _with_heading(clause, heading)
    if scope == "round":
        match = re.search(r"\b(?:putaran|round)\s*([0-9]+|[ivx]+)\b", search_text, re.I)
        if not match:
            return
        raw = match.group(1)
        target = "Putaran " + (str(int(raw)) if raw.isdigit() else raw.upper())
    else:
        match = re.search(r"\b(?:angkatan|cohort)\s*(20\d\d)\b", search_text, re.I)
        if not match:
            return
        target = match.group(1)
    rule = _rule_from_text(clause) or (heading.get("rule") if heading else None) or "mentioned"
    if rule not in RULES:
        rule = "mentioned"
    _add_rule(
        state,
        scope,
        target,
        rule,
        _evidence(_with_heading(clause, heading), topic or _topic_for(scope), source, page),
    )


def _add_rule(state, scope, target, rule, evidence, order=None):
    if scope not in SCOPES or rule not in RULES:
        return
    if rule == "excluded" and scope in ("program", "faculty", "cluster", "division"):
        if not exclusion_supported(evidence.get("quote", ""), scope, target, idx=state.get("idx"), topic=evidence.get("topic")):
            return
    if scope == "program" and target:
        state["mentioned_programs"].add(target)
    if scope == "cluster" and target:
        state["mentioned_clusters"].add(target)
    # List order alone is not evidence of preference rank.
    order = None
    key = (scope, target, rule, order)
    if key in state["seen"]:
        return
    state["seen"].add(key)
    state["rules"].append(
        {
            "scope": scope,
            "target": target,
            "rule": rule,
            "evidence": evidence,
            "order": order,
        }
    )


def _finalize_rules(rules, mentioned_programs, mentioned_clusters):
    # Stronger rules supersede weaker ones for the same scoped target.
    by_target = {}
    for rule in rules:
        if rule["target"] is None:
            continue
        by_target.setdefault((rule["scope"], rule["target"]), set()).add(rule["rule"])
    cleaned = []
    for rule in rules:
        target = rule["target"]
        if target is not None:
            present = by_target.get((rule["scope"], target), set())
            if rule["rule"] == "mentioned" and present & {"required", "preferred", "excluded"}:
                continue
            if rule["rule"] == "required" and "preferred" in present:
                continue
            if rule["rule"] in {"required", "preferred", "mentioned"} and "excluded" in present:
                continue
        cleaned.append(rule)
    # If no program-scope rule exists, record the honest "unspecified" status.
    if not any(rule["scope"] == "program" for rule in cleaned):
        evidence = (
            cleaned[0]["evidence"]
            if cleaned
            else _evidence("", "Prodi", "announcement", None)
        )
        cleaned.append(
            {
                "scope": "program",
                "target": None,
                "rule": "unspecified",
                "evidence": dict(evidence),
                "order": None,
            }
        )
    return cleaned


def enrich(item, catalog=None):
    """Return scoped eligibility rules plus legacy canonical program arrays."""
    if catalog is None:
        catalog = _load_default_catalog()
    idx = _index(catalog)
    state = {
        "idx": idx,
        "rules": [],
        "seen": set(),
        "mentioned_programs": set(),
        "mentioned_clusters": set(),
        "all_programs": False,
    }

    sources = []
    if isinstance(item, str):
        sources.append((item, "announcement", None, None))
    elif isinstance(item, dict):
        body = item.get("body") or item.get("text") or item.get("title") or ""
        if body:
            sources.append((body, "announcement", None, None))
        for fact in item.get("guideFacts") or []:
            if isinstance(fact, dict) and (fact.get("text") or fact.get("quote")):
                sources.append(
                    (
                        fact.get("text") or fact.get("quote"),
                        "guide",
                        fact.get("topic"),
                        fact.get("page") if type(fact.get("page")) is int else None,
                    )
                )
        for fact in item.get("posterFacts") or []:
            if isinstance(fact, dict) and (fact.get("text") or fact.get("quote")):
                sources.append(
                    (
                        fact.get("text") or fact.get("quote"),
                        "poster",
                        fact.get("topic"),
                        None,
                    )
                )
    for text, source, topic, page in sources:
        _parse_source(text, source, topic, page, idx, state)

    rules = _finalize_rules(
        state["rules"], state["mentioned_programs"], state["mentioned_clusters"]
    )
    all_programs = bool(
        state["all_programs"]
        or any(
            r["scope"] == "program" and r["target"] is None and r["rule"] == "all"
            for r in rules
        )
    )
    if all_programs:
        # "Prodi lain boleh daftar" / open-all means a named program is not the
        # sole requirement; keep the mention without claiming exclusivity.
        for rule in rules:
            if rule["scope"] == "program" and rule["rule"] == "required":
                rule["rule"] = "mentioned"
    required = {
        r["target"]
        for r in rules
        if r["scope"] == "program" and r["rule"] == "required" and r["target"]
    }
    preferred = {
        r["target"]
        for r in rules
        if r["scope"] == "program" and r["rule"] == "preferred" and r["target"]
    }
    excluded = {
        r["target"]
        for r in rules
        if r["scope"] == "program" and r["rule"] == "excluded" and r["target"]
    }
    mentioned = {
        r["target"]
        for r in rules
        if r["scope"] == "program" and r["target"]
    }
    mentioned |= state["mentioned_programs"]
    required -= excluded | preferred
    preferred -= excluded
    return {
        "requiredPrograms": sorted(required),
        "preferredPrograms": sorted(preferred),
        "excludedPrograms": sorted(excluded),
        "mentionedPrograms": sorted(mentioned),
        "allPrograms": all_programs,
        "eligibilityRules": rules,
        "mentionedClusters": sorted(state["mentioned_clusters"]),
    }
