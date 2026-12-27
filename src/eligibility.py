"""Scoped eligibility classification from explicit text evidence. Pure stdlib."""

import re
import unicodedata

NEG = re.compile(
    r"\b(?:kecuali|selain|bukan\s+untuk|dilarang|exclude[ds]?|not\s+eligible|"
    r"tidak\s+(?:menerima|terbuka|diperuntukkan|boleh|eligible|termasuk|diterima|"
    r"diperbolehkan|diutamakan)|belum\s+(?:menerima|terbuka))\b",
    re.I,
)
NEG_AFTER = re.compile(
    r"\b(?:dikecualikan|tidak\s+(?:termasuk|diterima|diperbolehkan|diutamakan|"
    r"diperuntukkan)|bukan\s+untuk)\b",
    re.I,
)
PREF = re.compile(
    r"\b(?:diutamakan|diprioritaskan|prioritas|preferred|lebih\s+diutamakan|"
    r"mendapat\s+prioritas)\b",
    re.I,
)
REQ = re.compile(
    r"\b(?:wajib|harus|hanya|khusus|terbuka\s+(?:untuk|bagi)|menerima|"
    r"membutuhkan|dibutuhkan|diterima|syarat|kriteria|mahasiswa|eligible|required)\b|"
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
FALSE = re.compile(
    r"\b(?:program\s+kerja|program\s+unggulan|bidang\s+keahlian|lokasi|destinasi|"
    r"tema|potensi|wisata|pemberdayaan|kesempatan\s+belajar)\b",
    re.I,
)
MANAJEMEN_FALSE = re.compile(
    r"^\s+(?:waktu|sumber\s+daya|divisi|proyek|risiko|kegiatan|acara|"
    r"organisasi|data|keuangan)\b",
    re.I,
)
SCOPE = re.compile(r"\b(?:prodi|program\s+studi|jurusan|mahasiswa)\b", re.I)


def _index(catalog):
    names, aliases = [], {}
    for entry in catalog or []:
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        if name not in names:
            names.append(name)
        for alias in [name] + list(entry.get("aliases") or []):
            alias = str(alias).strip()
            key = alias.casefold()
            if not alias or len(key) < 3 or key in {"ti", "it"}:
                continue
            aliases.setdefault(key, set()).add(name)
    pairs = [
        (key, next(iter(targets)))
        for key, targets in aliases.items()
        if len(targets) == 1
    ]
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    return names, pairs


def _clauses(text):
    text = unicodedata.normalize("NFKC", text or "")
    for line in text.splitlines():
        for part in re.split(r"(?<=[.!?;])\s+", line):
            if part.strip():
                yield part.strip()


def _matches(clause, pairs):
    found, taken = [], []
    folded = clause.casefold()
    for key, name in pairs:
        if key not in folded:
            continue
        pattern = r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![A-Za-z0-9])"
        for match in re.finditer(pattern, clause, re.I):
            start, end = match.span()
            if any(start < te and ts < end for ts, te in taken):
                continue
            if name == "Manajemen" and MANAJEMEN_FALSE.match(clause[end:]):
                continue
            if FALSE.search(clause[:start]) and not SCOPE.search(clause):
                continue
            taken.append((start, end))
            found.append((start, end, name))
    found.sort()
    return found


def enrich(item, catalog):
    """Return canonical program arrays from explicit, scoped text evidence."""
    text = item if isinstance(item, str) else (
        item.get("body") or item.get("text") or item.get("title") or ""
    )
    names, pairs = _index(catalog)
    required, preferred, excluded, mentioned = set(), set(), set(), set()
    for clause in _clauses(text):
        matches = _matches(clause, pairs)
        all_neg = bool(ALL_NEG.search(clause))
        if not matches:
            continue
        for _, _, name in matches:
            mentioned.add(name)
        if not (REQ.search(clause) or PREF.search(clause) or NEG.search(clause) or NEG_AFTER.search(clause)):
            continue
        negs = list(NEG.finditer(clause))
        for start, end, name in matches:
            neg_before = any(n.end() <= start for n in negs)
            neg_after = bool(NEG_AFTER.search(clause[end:]))
            if neg_before or neg_after:
                if all_neg and re.search(r"\bkecuali\b", clause[:start], re.I):
                    required.add(name)
                else:
                    excluded.add(name)
            elif PREF.search(clause):
                preferred.add(name)
            elif REQ.search(clause):
                required.add(name)
    required -= excluded | preferred
    preferred -= excluded
    return {
        "requiredPrograms": sorted(required),
        "preferredPrograms": sorted(preferred),
        "excludedPrograms": sorted(excluded),
        "mentionedPrograms": sorted(mentioned),
    }
