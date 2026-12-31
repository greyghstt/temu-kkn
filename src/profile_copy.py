"""Deterministic, lossless removal of presentation wrappers from typed facts.

Only display text changes. Source references and quotes are never rewritten.
Do not infer a division's identity from a broad role category.
"""
import re

DIVISION_PREFIX = re.compile(
    r"^(?:nama\s+divisi\s*(?:adalah\b|[:：])|divisi\s+ini\s+bernama\b|"
    r"divisi\s+bernama\b|divisi\s*[:：]|divisi\s+(?=[^\d]))\s*", re.I
)
PROGRAM_PREFIX = re.compile(
    r"^(?:(?:fokus\s+(?:program(?:\s+kerja)?|program\s+kerja\s+tim)|program\s+kerja)"
    r"\s+(?:mencakup|meliputi|berfokus\s+pada)\s+|"
    r"fokus\s+program(?:\s+kerja)?\s*[:：]\s*)"
    r"(?:(?:sektor|bidang)\s+)?", re.I
)
FIELD_PREFIX = {
    "duties": r"^(?:tugas(?:\s+(?:divisi|pokok|utama))?|tupoksi|job\s*desc(?:ription)?)\s*[:：]\s*",
    "requirements": r"^(?:syarat|persyaratan|kriteria|kualifikasi)(?:\s+(?:umum|khusus|divisi))?\s*[:：]\s*",
    "documents": r"^(?:berkas|dokumen)(?:\s+pendaftaran)?\s*[:：]\s*",
}
_GENERIC_DIVISION = re.compile(r"^(?:nama\s+divisi(?:\s+adalah)?|divisi|belum\s+diketahui|tidak\s+disebutkan?)$", re.I)


def _label(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().strip(" .")


def _initial(value):
    return value[:1].upper() + value[1:] if value else value


def copy_key(value):
    """Case/punctuation-insensitive exact label, not a fuzzy role match."""
    return " ".join(re.findall(r"\w+", str(value or "").casefold()))


def division_label(value):
    text = _label(value)
    # The model can nest a wrapper (e.g. 'Nama divisi adalah Divisi DDD').
    while True:
        cleaned = DIVISION_PREFIX.sub("", text, count=1).strip(" .:：")
        if cleaned == text:
            break
        text = cleaned
    return _initial(text) if text and not _GENERIC_DIVISION.fullmatch(text) else ""


def program_label(value):
    text = _label(value)
    text = PROGRAM_PREFIX.sub("", text, count=1).strip(" .:：")
    return _initial(text)


def fact_label(field, value):
    if field == "programs":
        return program_label(value)
    text = str(value or "").strip()
    if field in FIELD_PREFIX:
        text = re.sub(FIELD_PREFIX[field], "", text, count=1, flags=re.I).strip()
        text = re.sub(r"^\d{1,2}[.)]\s+", "", text)
        return _initial(text)
    return text


def format_facts(field, facts):
    result, seen = [], set()
    for fact in facts or []:
        if not isinstance(fact, dict):
            continue
        text = fact_label(field, fact.get("text"))
        key = copy_key(text)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(dict(fact, text=text))
    return result


def format_divisions(divisions):
    """Merge identical display names only; retain distinct scoped details."""
    result = {}
    for division in divisions or []:
        if not isinstance(division, dict) or not isinstance(division.get("name"), dict):
            continue
        name = division_label(division["name"].get("text"))
        key = copy_key(name)
        if not key:
            continue
        if key not in result:
            result[key] = dict(division, name=dict(division["name"], text=name), duties=[], requirements=[])
        for field in ("duties", "requirements"):
            result[key][field] = format_facts(field, result[key][field] + (division.get(field) or []))
    return list(result.values())


# Copy-only guidance: it does not change source interpretation, so it must
# not invalidate every previously validated fingerprint.
PROFILE_COPY_INSTRUCTION = """
Format tampilan: name pada divisions harus hanya nama divisi, misalnya
"Bendahara", "Desain, Dokumentasi, Dekorasi", atau "LokoTrans", tanpa
"Nama divisi adalah", "Divisi ini bernama", atau kalimat pembuka. Tulis
programs sebagai bidang/program spesifik, misalnya "Pariwisata" atau
"Digitalisasi ekonomi", bukan "Fokus program kerja mencakup ...". Tugas,
syarat, dan berkas langsung ke isi, tanpa label berulang, angka daftar,
atau komentar tentang proses ekstraksi. Pertahankan informasi spesifik,
tingkat kewajiban, nama resmi, ref dan quote asli.
"""
