"""Structured WhatsApp contacts explicitly listed as team narahubung.

Only numbers adjacent to an explicit CP/narahubung/hubungi/WA label in a
team's public recruitment announcement are extracted. Body text remains
scrubbed; arbitrary phone numbers, emails, and social handles are not
published. Structured contacts are validated again before build output.
"""

import re
import unicodedata

MAX_CONTACTS = 6
MAX_NAME = 40
MAX_ROLE = 45

PHONE_RE = re.compile(
    r"(?<![\d+])(?:\+?62[\s.\-–—]*|0)8(?:[\s.()\-–—/]{0,3}\d){7,12}(?!\d)"
)
LABEL_RE = re.compile(
    r"(?i)\b(?:narahubung|narahubungan|contact\s*person|kontak\s*person|"
    r"contact\s*us|\bcp\b|\bpc\b|hubungi|menghubungi|whatsapp?|whats\s*app|"
    r"\bwa\b|kirim(?:kan)?\s+cv|mengirimkan\s+cv)\b"
)
PHONE_ICON_RE = re.compile(r"[\U0001f4de\u260e\u260f\U0001f4f2\U0001f4f1]")
WA_MARK_RE = re.compile(
    r"(?i)\b(?:wa|whatsapp|hp|telp|phone|kontak|contact|cp|narahubung)\b"
)
CLUSTER = r"(?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks)"
ROLE_RE = re.compile(
    r"(?i)(?:klaster\s*)?(?:" + CLUSTER + r")"
    r"(?:\s*(?:(?:&|dan|,|/|-)\s*)?(?:klaster\s*)?(?:" + CLUSTER + r"))*"
)
ROLE_TOKEN_RE = re.compile(r"(?i)\b(Saintek|Agro|Medika|Soshum|Umum|Agrokompleks)\b")
PUBLIC_ROLE_RE = re.compile(
    r"^(?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks)"
    r"(?: & (?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks))*$"
)
NAME_RE = re.compile(
    r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’.\-]*"
    r"(?:\s+[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’.\-]*){0,4}$"
)
WA_RE = re.compile(r"^628[1-9]\d{7,10}$")
STOP_NAMES = {
    "narahubung", "narahubungan", "contact", "person", "contact person",
    "kontak person", "cp", "pc", "wa", "whatsapp", "hubungi", "klaster",
    "saintek", "agro", "medika", "soshum", "umum", "agrokompleks", "tim",
    "kkn", "tim kkn", "info", "admin", "pendaftaran",
}
STOP_WORDS = STOP_NAMES | {
    "menghubungi", "hubungi", "kontak", "nomor", "langsung", "boleh",
    "bisa", "saja", "ya", "yaa", "kak", "kakak", "silakan", "untuk", "bagi",
    "yang", "jika", "ada", "daftar", "klik", "link", "formulir", "lebih",
    "lanjut", "dengan", "dan", "atau", "di", "ke", "dari",
}


def normalize_text(value):
    text = unicodedata.normalize("NFKC", value or "")
    text = text.replace("\u00a0", " ").replace("\u200b", "").replace("\u2060", " ")
    for char in "\u2010\u2011\u2012\u2013\u2014\u2015":
        text = text.replace(char, "-")
    return text


def normalize_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("62"):
        local = "0" + digits[2:]
    elif digits.startswith("0"):
        local = digits
    else:
        return None
    if not re.fullmatch(r"08[1-9]\d{7,11}", local):
        return None
    if not 10 <= len(local) <= 13 or len(set(local)) < 5:
        return None
    return local


def wa_from_local(local):
    return "62" + local[1:]


def wa_url(wa):
    if not isinstance(wa, str) or not WA_RE.fullmatch(wa):
        raise ValueError("Invalid WhatsApp number")
    return "https://wa.me/" + wa


def role_from_text(text):
    if not text:
        return None
    found = []
    for match in ROLE_TOKEN_RE.finditer(text):
        token = match.group(1).title()
        if token not in found:
            found.append(token)
    if not found:
        return None
    role = " & ".join(found)
    return role if len(role) <= MAX_ROLE else None


def _clean_side(text):
    text = re.sub(r"https?://(?:www\.)?wa\.me/+", " ", text, flags=re.I)
    text = re.sub(r"(?:www\.)?wa\.me/+", " ", text, flags=re.I)
    for char in "*_~`":
        text = text.replace(char, " ")
    text = re.sub(r"[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d]", " ", text)
    text = re.sub(r"^\s*(?:\(\d+\)|\d+[.)])\s*", " ", text)
    text = re.sub(r"^\s*[-•·>]\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _strip_headers(text):
    text = re.sub(
        r"(?i)^(?:narahubung|narahubungan|contact\s*person|kontak\s*person|"
        r"contact\s*us|contact|\bcp\b|\bpc\b|hubungi|menghubungi|whatsapp?|"
        r"whats\s*app|\bwa\b)\s*[:：]?\s*",
        "",
        text,
    ).strip()
    text = re.sub(
        r"(?i)\s*\(\s*(?:wa|whatsapp|hp|telp|phone)\s*\)\s*[:：]?\s*$",
        "",
        text,
    ).strip()
    return text


def _strip_role_noise(text):
    if not text:
        return ""

    def repl(match):
        inner = match.group(1)
        if role_from_text(inner) or WA_MARK_RE.search(inner):
            return " "
        return match.group(0)

    text = re.sub(r"[\(\[\{]([^)\]\}]{1,60})[\)\]\}]", repl, text)
    text = ROLE_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip(" :：-–—()[]{},;/")


def _candidate_name(text):
    text = _clean_side(text)
    text = _strip_headers(text)
    text = re.sub(r"(?i)\(\s*(?:wa|whatsapp|hp|telp|phone)\s*\)", " ", text)
    text = _strip_role_noise(text)
    if not text:
        return None
    parts = [part.strip() for part in re.split(r"[/|]", text) if part.strip()]
    for part in reversed(parts):
        part = re.sub(r"(?i)^(?:nama\s*[:=]?\s*)", "", part)
        part = _strip_role_noise(part)
        part = re.sub(r"\s+", " ", part).strip(" :：-–—()[]{},;/")
        if not part or re.search(r"\d|@|https?://", part):
            continue
        lowered = part.casefold()
        if lowered in STOP_NAMES:
            continue
        if any(word in STOP_WORDS for word in lowered.split()):
            continue
        if not NAME_RE.fullmatch(part) or not 2 <= len(part) <= MAX_NAME:
            continue
        return part.title() if part.islower() else part
    return None


def _parse_line(line, positions, previous_line):
    results = []
    for idx, (start, end, local) in enumerate(positions):
        prev_end = positions[idx - 1][1] if idx > 0 else 0
        next_start = positions[idx + 1][0] if idx + 1 < len(positions) else len(line)
        left = _clean_side(line[prev_end:start])
        right = _clean_side(line[end:next_start])
        name = None
        segments = [left] + [
            item for item in re.split(r"\s*(?:[:：]|-{1,2})\s*", left)
        ]
        for segment in segments:
            name = _candidate_name(segment)
            if name:
                break
        if not name:
            match = re.match(r"\s*[\(\[\{]([^)\]\}]{1,60})[\)\]\}]", right)
            if match:
                name = _candidate_name(match.group(1))
            if not name:
                for segment in re.split(r"\s*(?:-{1,2}|[:：])\s*", right):
                    name = _candidate_name(segment)
                    if name:
                        break
            if not name:
                name = _candidate_name(right)
        role = role_from_text(right) or role_from_text(left)
        usable_previous = (
            previous_line
            and len(previous_line) <= 120
            and not PHONE_RE.search(previous_line)
            and not re.search(r"(?i)https?://", previous_line)
        )
        if usable_previous and (not name or not role):
            prev_name = _candidate_name(previous_line)
            prev_role = role_from_text(previous_line)
            if not name and prev_name:
                name = prev_name
            if not role and prev_role:
                role = prev_role
        results.append(
            {"name": name, "role": role, "wa": wa_from_local(local)}
        )
    return results


def extract_contacts(body):
    """Extract explicit narahubung contacts from a raw announcement body."""
    lines = [line.strip() for line in normalize_text(body).splitlines()]

    def label_before(index):
        seen = 0
        for cursor in range(index, -1, -1):
            line = lines[cursor]
            if not line:
                continue
            if LABEL_RE.search(line):
                return True
            if cursor < index:
                seen += 1
                if seen >= 4:
                    break
            if re.match(r"^[^\w\s]*(?:━|─|—|-{3,}|_{3,})", line):
                break
        return False

    contacts = []
    seen = set()
    for index, line in enumerate(lines):
        if not line:
            continue
        matches = list(PHONE_RE.finditer(line))
        if not matches:
            continue
        is_contact = (
            bool(LABEL_RE.search(line))
            or bool(PHONE_ICON_RE.search(line))
            or bool(re.search(r"(?i)wa\.me", line))
            or label_before(index)
        )
        if not is_contact:
            continue
        positions = []
        for match in matches:
            local = normalize_phone(match.group(0))
            if local:
                positions.append((match.start(), match.end(), local))
        if not positions:
            continue
        previous = ""
        for cursor in range(index - 1, -1, -1):
            if lines[cursor]:
                previous = lines[cursor]
                break
        for contact in _parse_line(line, positions, previous):
            if contact["wa"] in seen:
                continue
            seen.add(contact["wa"])
            contacts.append(contact)
            if len(contacts) >= MAX_CONTACTS:
                return contacts
    return contacts


def public_contacts(value):
    """Validate and narrow structured contacts for public output."""
    if not value:
        return []
    if not isinstance(value, list):
        raise ValueError("Invalid contacts payload")
    contacts = []
    seen = set()
    for entry in value:
        if not isinstance(entry, dict):
            raise ValueError("Invalid contact entry")
        wa = entry.get("wa")
        if not isinstance(wa, str) or not WA_RE.fullmatch(wa):
            raise ValueError("Invalid contact WhatsApp number")
        if wa in seen:
            continue
        seen.add(wa)
        name = entry.get("name")
        if name is not None:
            if not isinstance(name, str):
                raise ValueError("Invalid contact name")
            name = re.sub(r"\s+", " ", name).strip()
            if not name or len(name) > MAX_NAME or not NAME_RE.fullmatch(name):
                raise ValueError("Invalid contact name")
        role = entry.get("role")
        if role is not None:
            if not isinstance(role, str) or not PUBLIC_ROLE_RE.fullmatch(role):
                raise ValueError("Invalid contact role")
        contacts.append({"name": name, "role": role, "wa": wa})
        if len(contacts) >= MAX_CONTACTS:
            break
    return contacts
