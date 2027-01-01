"""Full-page team profile renderer. Public projection only."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
import re
from urllib.parse import urlsplit

from contacts import public_contacts, wa_url
from export_data import ALIASES, scrub
from profile_copy import format_divisions, format_facts

WIB = timezone(timedelta(hours=7))
SOURCE_PRIORITY = {"announcement": 0, "guide": 1, "poster": 2}
TOPIC_MAP = {
    "prodi": "Prodi",
    "divisi": "Divisi",
    "berkas": "Berkas",
    "jadwal": "Jadwal",
    "syarat": "Syarat",
    "biaya": "Biaya",
    "profil": "Profil",
    "tema": "Tema",
    "program kerja": "Program kerja",
    "lokasi": "Lokasi",
}
NEW_TOPICS = {"Profil", "Tema", "Program kerja", "Lokasi"}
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
SCOPE_LABELS = {
    "program": "Prodi",
    "cluster": "Klaster",
    "faculty": "Fakultas/sekolah",
    "division": "Divisi",
    "round": "Putaran",
    "cohort": "Angkatan",
}
EVENT_LABELS = {
    "registration_open": "Pendaftaran dibuka",
    "registration_close": "Tenggat pendaftaran",
    "screening": "Seleksi berkas",
    "interview": "Wawancara",
    "results": "Pengumuman hasil",
    "briefing": "Pembekalan",
    "deployment": "Pelaksanaan / penerjunan",
}
GROUP_LABELS = {
    "required": "Wajib",
    "preferred": "Diutamakan",
    "all": "Terbuka untuk semua",
    "excluded": "Tidak diterima",
    "unspecified": "Belum disebut",
    "unknown": "Tidak diketahui",
}
GROUP_ORDER = ["required", "preferred", "all", "excluded", "unspecified", "unknown"]
METHOD_LABELS = {
    "vision": "Transkripsi visual",
    "text": "Teks PDF",
    "ocr": "OCR",
}


def _e(value):
    return escape(str(value or ""), quote=True)


def _clean(value):
    return scrub(str(value)) if value not in (None, "") else ""


def _norm(value):
    return " ".join(str(value or "").casefold().split())


def _fact_body(topic, text):
    s = _clean(text).strip()
    if topic in NEW_TOPICS:
        s = FACT_LABEL.sub("", s, count=1).strip()
    return s


def _meaningful_fact_text(topic, text):
    body = _fact_body(topic, text)
    if len(body) < 3 or not re.search(r"[A-Za-z0-9]", body):
        return False
    return not GENERIC_FACT.fullmatch(body.strip(" .!?;:-–—"))


def _fact_bodies(facts, topic):
    bodies = []
    seen = set()
    for fact in facts.get(topic) or []:
        raw = fact.get("text") or ""
        if not _meaningful_fact_text(topic, raw):
            continue
        body = _fact_body(topic, raw)
        key = _norm(body)
        if not key or key in seen:
            continue
        seen.add(key)
        bodies.append(body)
    return bodies


def _province_duplicate(loc, prov):
    if not loc or not prov:
        return False
    loc_l = loc.casefold()
    prov_l = prov.casefold()
    if prov_l in loc_l:
        return True
    names = {prov_l}
    for alias, canon in ALIASES.items():
        if canon.casefold() == prov_l:
            names.add(alias.casefold())
    parts = re.split(r"[,/()]", loc)
    if len(parts) > 1 and parts[-1].strip().casefold() in names:
        return True
    for name in sorted(names, key=len, reverse=True):
        match = re.search(r"(?:^|[\s,/(])" + re.escape(name) + r"$", loc_l)
        if not match:
            continue
        prefix = loc_l[: match.start()].strip()
        if re.search(r"\b(?:kota|kabupaten|kecamatan|desa)$", prefix):
            continue
        return True
    return False


def _safe_https(url):
    if not isinstance(url, str):
        return ""
    url = url.strip()
    if not url.startswith("https://") or any(c in url for c in ' \t\r\n"<>'):
        return ""
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or "@" in parsed.netloc:
            return ""
    except ValueError:
        return ""
    return url


def _host(url):
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def _valid_date(value):
    try:
        date.fromisoformat(str(value)[:10])
        return True
    except (TypeError, ValueError):
        return False


def _day(value, ctx):
    if not value:
        return ""
    raw = str(value)[:10]
    fn = ctx.get("day")
    if callable(fn):
        try:
            return fn(raw)
        except Exception:
            pass
    return raw


def _time_wib(value):
    if not value:
        return ""
    raw = str(value).strip()
    if "T" not in raw and " " not in raw:
        return ""
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=WIB)
        return dt.astimezone(WIB).strftime("%H:%M")
    except (TypeError, ValueError):
        return ""


def _section(section_id, title, body):
    return f'<section id="{_e(section_id)}"><h2>{_e(title)}</h2>{body}</section>'


def _canon_topic(topic):
    raw = str(topic or "").strip()
    return TOPIC_MAP.get(raw.casefold(), raw or "Lainnya")


def _facts(item):
    out = {}
    order = []
    for source_key, label in (("guideFacts", "Panduan"), ("posterFacts", "Poster")):
        for fact in item.get(source_key) or []:
            if not isinstance(fact, dict):
                continue
            topic = _clean(fact.get("topic")).strip()
            text = _clean(fact.get("text") or fact.get("quote")).strip()
            if not topic or not text:
                continue
            canon = _canon_topic(topic)
            if canon in NEW_TOPICS and not _meaningful_fact_text(canon, text):
                continue
            key = _norm(text)
            if not key:
                continue
            if key not in out:
                out[key] = {
                    "topic": canon,
                    "text": text,
                    "sources": [],
                }
                order.append(key)
            source = label
            if source_key == "guideFacts":
                page = fact.get("page")
                if page not in (None, ""):
                    source += f" hal. {page}"
            if source not in out[key]["sources"]:
                out[key]["sources"].append(source)
    by_topic = {}
    for key in order:
        fact = out[key]
        by_topic.setdefault(fact["topic"], []).append(fact)
    return by_topic


def _fact_list(items):
    if not items:
        return ""
    rows = []
    for fact in items:
        rows.append(f'<li><p>{_e(fact["text"])}</p></li>')
    return '<ul class="fact-list">' + "".join(rows) + "</ul>"


def _state(item, ctx):
    get = item.get
    item_id = get("id")
    latest = get("latestId") or item_id
    fresh = latest == item_id
    year = get("year")
    raw = str(get("status") or "").casefold()
    deadline = get("deadline") or ""
    deadline_at = get("deadlineAt") or ""
    starts = get("starts") or ""
    labels = ctx.get("labels") or {}
    if not fresh:
        key, label = "alias", "Versi lama"
    elif year != 2027:
        key, label = "archive", "Arsip"
    elif raw == "open" and deadline:
        key, label = "open", labels.get("open", "Dibuka")
    elif raw == "future":
        key, label = "future", labels.get("future", "Akan dibuka")
    elif raw in ("contact","info"):
        key, label = raw, labels.get(raw, "Kontak langsung" if raw=="contact" else "Pengumuman tim")
    elif raw == "closed":
        key, label = "closed", labels.get("closed", "Ditutup")
    elif raw == "verify":
        key, label = "verify", labels.get("verify", "Periksa jadwal")
    else:
        key, label = "unknown", labels.get("unknown", "Cek jadwal")
    active = bool(fresh and year == 2027 and key == "open" and deadline)
    return {
        "key": key,
        "label": label,
        "fresh": fresh,
        "latest": latest,
        "active": active,
        "deadline": deadline,
        "deadlineAt": deadline_at,
        "starts": starts,
    }


def _deadline_phrase(deadline, deadline_at, ctx):
    date_text = _day(deadline, ctx)
    clock = _time_wib(deadline_at)
    if clock:
        return f"{date_text} · {clock} WIB"
    return date_text


def _due_text(item, state, ctx):
    key = state["key"]
    deadline = state["deadline"]
    deadline_at = state["deadlineAt"]
    starts = state["starts"]
    if key == "alias":
        return "Status dan tenggat mengikuti versi terbaru."
    if key == "archive":
        year = item.get("year")
        if deadline:
            return "Tenggat " + _deadline_phrase(deadline, deadline_at, ctx)
        return "Arsip" + (f" {year}" if year else "")
    if key == "open":
        return "Tenggat " + _deadline_phrase(deadline, deadline_at, ctx)
    if key == "future":
        parts = []
        if starts:
            parts.append("Mulai " + _day(starts, ctx))
        if deadline:
            parts.append("Tenggat " + _deadline_phrase(deadline, deadline_at, ctx))
        return " · ".join(parts) if parts else ("Pengumuman " + _day(item["publishedAt"], ctx) + " · Jadwal belum diumumkan" if item.get("publishedAt") else "Jadwal pendaftaran belum diumumkan")
    if key == "contact":
        return "Tenggat pendaftaran belum diumumkan." if item.get("applyUrl") else "Periksa ketersediaan melalui narahubung di pengumuman."
    if key == "info":
        return "Belum ada informasi pendaftaran dalam pengumuman ini."
    if key == "closed":
        if item.get("scheduleNote"):return item["scheduleNote"]
        if deadline:
            return "Tenggat " + _deadline_phrase(deadline, deadline_at, ctx)
        return "Tenggat belum diketahui"
    if deadline:
        return "Tenggat belum pasti · " + _day(deadline, ctx)
    events = [ev for ev in item.get("events") or [] if isinstance(ev, dict)]
    closes = [ev for ev in events if ev.get("kind") == "registration_close"]
    if len({ev.get("date") for ev in closes if ev.get("date")}) > 1:
        return "Ada tanggal pendaftaran yang berbeda. Cek pengumuman terbaru."
    if events:
        return "Tenggat pendaftaran belum pasti."
    return "Jadwal belum diketahui."


def _calendar_action(item, state):
    if not state["active"]:
        return ""
    when = state["deadlineAt"] or state["deadline"]
    if not when:
        return ""
    return (
        f'<a class="ics" href="/oprec/{_e(item.get("id"))}.ics" '
        f'data-title="{_e(_clean(item.get("title")))}" data-when="{_e(when)}" download>Kalender</a>'
    )


def _save_button(item, ctx):
    latest = item.get("latestId") or item.get("id")
    title = _clean(item.get("title")) or "tim"
    icon_fn = ctx.get("icon")
    svg = ""
    if callable(icon_fn):
        try:
            svg = icon_fn("save")
        except Exception:
            svg = ""
    if not svg:
        svg = (
            '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24">'
            '<path d="M5 3h14v18l-7-4-7 4z"/></svg>'
        )
    return (
        f'<button type="button" class="save" data-id="{_e(latest)}" '
        f'aria-label="Simpan {_e(title)}" aria-pressed="false">{svg}'
        '<span class="save-label save-label-on">Simpan</span>'
        '<span class="save-label save-label-off">Tersimpan</span></button>'
    )


def _share_button():
    return '<button type="button" class="share" aria-label="Bagikan tautan tim">Bagikan</button>'


def _action_link(url, label, cls=""):
    safe = _safe_https(url)
    if not safe:
        return ""
    attr = f' class="{_e(cls)}"' if cls else ""
    return (
        f'<a{attr} href="{_e(safe)}" target="_blank" '
        f'rel="noopener noreferrer nofollow">{_e(label)} ↗</a>'
    )


def _contacts_group(item, ctx):
    if item.get("year") != 2027:
        return ""
    contacts = public_contacts(item.get("contacts"))
    if not contacts:
        return ""
    icon_fn = ctx.get("icon")
    icon_html = icon_fn("whatsapp") if callable(icon_fn) else ""
    total = len(contacts)
    roles = [contact.get("role") for contact in contacts]
    cluster_layout = total > 1 and all(roles)
    generic_total = sum(1 for role in roles if not role)
    has_cluster = any(roles)
    if total == 1:
        layout = "single"
        caption = "1 CP"
    elif cluster_layout:
        layout = "cluster"
        caption = f"{total} CP per klaster"
    elif not has_cluster:
        layout = "generic"
        caption = f"{total} CP"
    else:
        layout = "mixed"
        caption = f"{total} CP"
    role_counts = Counter(role for role in roles if role)
    role_seen = Counter()
    generic_index = 0
    buttons = []
    for contact, role in zip(contacts, roles):
        if role:
            role_seen[role] += 1
            label = (
                f"{role} {role_seen[role]}"
                if role_counts[role] > 1
                else role
            )
            spoken = f"Chat CP {label} via WhatsApp"
        elif total == 1:
            label = "Chat"
            spoken = "Chat CP via WhatsApp"
        else:
            generic_index += 1
            if has_cluster:
                label = "Tim" if generic_total == 1 else f"Tim {generic_index}"
                spoken = f"Chat CP {label} via WhatsApp"
            else:
                label = f"CP {generic_index}"
                spoken = f"Chat CP {generic_index} via WhatsApp"
        buttons.append(
            f'<a class="cp-button" href="{_e(wa_url(contact["wa"]))}" '
            'target="_blank" rel="noopener noreferrer nofollow" '
            f'aria-label="{_e(spoken)}">{icon_html}'
            f'<span>{_e(label)}</span></a>'
        )
    return (
        '<div class="cp-wrap">'
        '<span class="action-divider" aria-hidden="true"></span>'
        f'<div class="cp-group" data-cp-layout="{layout}" role="group" '
        'aria-label="Kontak CP via WhatsApp">'
        f'<span class="cp-label">{_e(caption)}</span>'
        '<div class="cp-buttons">' + "".join(buttons) + "</div></div>"
        "</div>"
    )


def _actions(item, state, ctx):
    key = state["key"]
    fresh = state["fresh"]
    latest = state["latest"]
    apply_url = _safe_https(item.get("applyUrl"))
    guide_url = _safe_https(item.get("guideUrl"))
    parts = []
    if not fresh:
        parts.append(
            f'<a class="primary" href="/oprec/{_e(latest)}/">Versi terbaru →</a>'
        )
    elif key == "open" and apply_url:
        parts.append(_action_link(apply_url, "Daftar", "primary"))
    elif key in ("unknown", "verify", "contact") and apply_url:
        parts.append(_action_link(apply_url, "Periksa pendaftaran", "primary"))
    elif key == "closed":
        parts.append('<a class="primary" href="/?status=open">Cari tim serupa</a>')
        parts.append('<a class="secondary" href="#asli">Cek pengumuman</a>')
    elif key in ("future", "unknown", "verify", "archive", "contact", "info"):
        parts.append('<a class="primary" href="#asli">Cek pengumuman</a>')
    if fresh and key == "open" and not apply_url:
        parts.append('<a class="primary" href="#asli">Cek pengumuman</a>')
    if guide_url:
        parts.append(_action_link(guide_url, "Panduan asli", "secondary"))
    parts.append(_save_button(item, ctx))
    parts.append(_share_button())
    contacts = _contacts_group(item, ctx)
    return (
        '<div class="actions">'
        '<div class="action-buttons">' + "".join(parts) + "</div>"
        + contacts
        + "</div>"
    )


def _switch(has_divisi, has_program=False):
    links = [("#ringkas", "Ringkasan")]
    links.extend([
        ("#prodi", "Prodi"),
        ("#jadwal", "Jadwal"),
        ("#syarat", "Syarat"),
        ("#berkas", "Berkas"),
    ])
    if has_divisi:
        links.append(("#divisi", "Divisi"))
    if has_program:
        links.append(("#program", "Program kerja"))
    links.extend([("#asli", "Pengumuman"), ("#sumber", "Sumber")])
    return (
        '<nav class="switch" aria-label="Bagian profil">'
        + "".join(f'<a href="{href}">{_e(label)}</a>' for href, label in links)
        + "</nav>"
    )


def _overview(item, state, ctx, switch_html, facts=None):
    facts = facts or {}
    get = item.get
    kicker_parts = []
    kind_label = _clean(get("kindLabel"))
    if kind_label:
        kicker_parts.append(f"<span>{_e(kind_label)}</span>")
    published = get("publishedAt")
    if published:
        kicker_parts.append(
            f'<span>Diunggah <time datetime="{_e(str(published)[:10])}">'
            f"{_e(_day(published, ctx))}</time></span>"
        )
    kicker = (
        '<div class="kicker">' + "".join(kicker_parts) + "</div>"
        if kicker_parts
        else ""
    )
    title = _clean(get("title")) or "Nama tim belum tersedia"
    alias_note = ""
    if not state["fresh"]:
        alias_note = (
            '<p class="alias-note">Halaman ini versi lama. '
            f'<a href="/oprec/{_e(state["latest"])}/">Buka versi terbaru →</a></p>'
        )
    loc = _clean(get("location"))
    prov = _clean(get("province"))
    duplicate_province = _province_duplicate(loc, prov)
    if duplicate_province:
        prov = ""
    place_text = ""
    place_fn = ctx.get("place")
    if callable(place_fn) and not duplicate_province:
        try:
            place_text = _clean(place_fn(item))
        except Exception:
            place_text = ""
    if not place_text:
        place_text = ", ".join(x for x in (loc, prov) if x) or "Lokasi belum diketahui"
    pin = ""
    icon_fn = ctx.get("icon")
    if callable(icon_fn):
        try:
            pin = icon_fn("pin")
        except Exception:
            pin = ""
    meta = []
    if get("period"):
        meta.append(f"Periode {_e(get('period'))}")
    if get("year"):
        meta.append(_e(get("year")))
    meta_line = (
        f'<div class="meta-line">{" · ".join(meta)}</div>'
        if meta
        else ''
    )
    due_text = _due_text(item, state, ctx)
    calendar = _calendar_action(item, state)
    due = (
        f'<div class="due due-{_e(state["key"])}"><b>{_e(state["label"])}</b>'
        f"<span>{_e(due_text)}</span>{calendar}</div>"
    )
    actions = _actions(item, state, ctx)
    theme = _clean(get("theme")).strip()
    if theme and not _meaningful_fact_text("Tema", theme):
        theme = ""
    if not theme:
        theme_bodies = _fact_bodies(facts, "Tema")
        theme = theme_bodies[0] if theme_bodies else ""
    overview_rows = [("Tema", theme)] if theme else []
    # Academic eligibility belongs to its dedicated section, not duplicate composition labels.
    overview_dl = (
        '<dl class="overview-facts">'
        + "".join(
            f"<dt>{_e(key)}</dt><dd>{_e(value)}</dd>"
            for key, value in overview_rows
        )
        + "</dl>"
    ) if overview_rows else ""
    profile_summary = _clean(get("profileSummary")).strip()
    if profile_summary and not _meaningful_fact_text("Profil", profile_summary):
        profile_summary = ""

    summary_html = (
        f'<p class="profile-summary">{_e(profile_summary)}</p>'
        if profile_summary
        else ""
    )
    theme_facts = facts.get("Tema") or []
    theme_notes = ""
    if theme_facts and (
        len(theme_facts) > 1
        or (
            theme
            and _norm(_fact_body("Tema", theme_facts[0]["text"])) != _norm(theme)
        )
    ):
        theme_notes = (
            '<div class="fact-group"><h3>Tema lainnya</h3>'
            + _fact_list(theme_facts)
            + "</div>"
        )
    location_facts = facts.get("Lokasi") or []
    location_notes = (
        '<div class="fact-group"><h3>Rincian lokasi</h3>'
        + _fact_list(location_facts)
        + "</div>"
        if location_facts and any(_norm(_fact_body("Lokasi", f["text"])) not in _norm(place_text) for f in location_facts)
        else ""
    )
    return (
        '<section id="ringkas" class="profile-overview" aria-labelledby="profile-title">'
        f"{kicker}<h1 id=\"profile-title\">{_e(title)}</h1>{alias_note}"
        f'<div class="place">{pin}{_e(place_text)}</div>{meta_line}{due}{actions}'
        f"{summary_html}{overview_dl}{theme_notes}{location_notes}{switch_html}</section>"
    )


def _timeline_events(item, state):
    raw = []
    for event in item.get("events") or []:
        if not isinstance(event, dict):
            continue
        kind = str(event.get("kind") or "").strip()
        day_value = str(event.get("date") or "").strip()[:10]
        if not kind or not _valid_date(day_value):
            continue
        end_value = str(event.get("endDate") or "").strip()[:10] or None
        if end_value and not _valid_date(end_value):
            end_value = None
        at = str(event.get("at") or "").strip() or None
        raw.append(
            {
                "kind": kind,
                "date": day_value,
                "endDate": end_value,
                "at": at,
                "timezone": str(event.get("timezone") or "").strip() or None,
                "precision": str(event.get("precision") or "").strip()
                or ("minute" if at else "date"),
                "source": str(event.get("source") or "announcement").strip()
                or "announcement",
                "revised": bool(event.get("revised")),
            }
        )
    has_open = any(e["kind"] == "registration_open" for e in raw)
    has_close = any(e["kind"] == "registration_close" for e in raw)
    if not has_open and state["starts"] and _valid_date(state["starts"]):
        raw.append(
            {
                "kind": "registration_open",
                "date": state["starts"][:10],
                "endDate": None,
                "at": None,
                "timezone": None,
                "precision": "date",
                "source": "announcement",
                "revised": False,
            }
        )
    if not has_close and state["deadline"] and _valid_date(state["deadline"]):
        raw.append(
            {
                "kind": "registration_close",
                "date": state["deadline"][:10],
                "endDate": None,
                "at": state["deadlineAt"] or None,
                "timezone": None,
                "precision": "minute" if state["deadlineAt"] else "date",
                "source": "announcement",
                "revised": False,
            }
        )
    best = {}
    for event in raw:
        key = (
            event["kind"],
            event["date"],
            event["endDate"],
            event["at"],
            event["precision"],
            event["revised"],
        )
        old = best.get(key)
        if old is None or SOURCE_PRIORITY.get(event["source"], 9) < SOURCE_PRIORITY.get(
            old["source"], 9
        ):
            best[key] = event
    events = list(best.values())
    timed = {
        (e["kind"], e["date"], e["endDate"], e["revised"])
        for e in events
        if e["at"]
    }
    events = [
        e
        for e in events
        if e["at"] or (e["kind"], e["date"], e["endDate"], e["revised"]) not in timed
    ]
    if state.get("deadline") and any(e["kind"]=="registration_close" and e["revised"] for e in events):
        events=[e for e in events if e["kind"]!="registration_close" or e["date"]==state["deadline"]]
    order = {
        "registration_open": 0,
        "registration_close": 1,
        "screening": 2,
        "interview": 3,
        "results": 4,
        "briefing": 5,
        "deployment": 6,
    }
    events.sort(
        key=lambda e: (
            e["date"],
            e["endDate"] or "",
            order.get(e["kind"], 99),
            e["at"] or "",
            e["kind"],
        )
    )
    return events


def _event_label(kind):
    return EVENT_LABELS.get(kind, _clean(kind).replace("_", " ").strip().capitalize() or "Acara")


def _event_date_html(event, ctx):
    start = _day(event["date"], ctx)
    if event["endDate"] and event["endDate"] != event["date"]:
        end = _day(event["endDate"], ctx)
        return (
            f'<time datetime="{_e(event["date"])}">{_e(start)}</time> – '
            f'<time datetime="{_e(event["endDate"])}">{_e(end)}</time>'
        )
    return f'<time datetime="{_e(event["date"])}">{_e(start)}</time>'


def _event_time_html(event):
    if event["at"]:
        clock = _time_wib(event["at"])
        if clock:
            zone = event.get("timezone")
            note = (
                f" · waktu setempat {zone}"
                if zone and str(zone).upper() != "WIB"
                else ""
            )
            return f'<small class="timeline-time">{_e(clock)} WIB{_e(note)}</small>'
    return ''


def _timeline_section(item, state, ctx, facts):
    events = _timeline_events(item, state)
    rows = []
    for event in events:
        badges = []
        if event["revised"]:
            badges.append('<span class="badge badge-change">Berubah</span>')
        if event["kind"] == "registration_close" and state["key"] in ("verify", "unknown"):
            badges.append('<span class="badge badge-warn">Perlu dicek</span>')
        rows.append(
            '<li class="timeline-item">'
            f'<div class="timeline-date">{_event_date_html(event, ctx)}</div>'
            f'<div class="timeline-body"><strong>{_e(_event_label(event["kind"]))}</strong>'
            f'{"".join(badges)}{_event_time_html(event)}</div></li>'
        )
    timeline_html = (
        '<ol class="timeline">' + "".join(rows) + "</ol>"
        if rows
        else '<p class="empty">Jadwal belum jelas. Periksa pengumuman asli.</p>'
    )
    warning = (
        '<p class="empty">Jadwal belum pasti. '
        "Periksa pengumuman asli sebelum mendaftar.</p>"
        if state["key"] == "verify" or (state["key"] == "unknown" and events)
        else ""
    )
    notes = facts.get("Jadwal") or []
    notes_html = (
        '<div class="timeline-notes"><h3>Rincian jadwal</h3>'
        + _fact_list(notes)
        + "</div>"
        if notes
        else ""
    )
    return _section("jadwal", "Jadwal", warning + timeline_html + notes_html)


def _scope_label(scope):
    return SCOPE_LABELS.get(scope, scope.replace("_", " ").strip().capitalize() or "Lingkup")


def _evidence_label(evidence):
    if not isinstance(evidence, dict):
        return ""
    source = str(evidence.get("source") or "announcement").casefold()
    if source == "guide":
        page = evidence.get("page")
        return "Panduan" + (f" hal. {page}" if page not in (None, "") else "")
    if source == "poster":
        return "Poster"
    return "Pengumuman"


def _eligibility_section(item, facts):
    rules = []
    seen = set()

    def add(scope, target, rule, order=None, evidence=None):
        scope = str(scope or "program").casefold()
        if scope not in ("program", "faculty", "cluster"):
            return
        target = _clean(target).strip() if target not in (None, "") else None
        rule = str(rule or "").casefold()
        if rule not in {
            "required",
            "preferred",
            "all",
            "excluded",
            "unspecified",
            "unknown",
            "mentioned",
        }:
            rule = "unknown"
        key = (scope, _norm(target), rule)
        if key in seen:
            return
        seen.add(key)
        rules.append(
            {
                "scope": scope,
                "target": target,
                "rule": rule,
                "order": order,
                "evidence": evidence if isinstance(evidence, dict) else None,
            }
        )

    for rule in item.get("eligibilityRules") or []:
        if isinstance(rule, dict):
            add(
                rule.get("scope"),
                rule.get("target"),
                rule.get("rule"),
                rule.get("order"),
                rule.get("evidence"),
            )
    for program in item.get("requiredPrograms") or []:
        add("program", program, "required")
    for program in item.get("preferredPrograms") or []:
        add("program", program, "preferred")
    for program in item.get("excludedPrograms") or []:
        add("program", program, "excluded")
    if item.get("allPrograms"):
        add("program", None, "all")
    for program in item.get("mentionedPrograms") or []:
        add("program", program, "mentioned")
    for program in item.get("programs") or []:
        add("program", program, "mentioned")
    decisive = {"required", "preferred", "all", "excluded", "unspecified", "unknown"}
    if not any(rule["rule"] in decisive for rule in rules):
        add("program", None, "unspecified")

    groups = {key: [] for key in GROUP_ORDER}
    for rule in rules:
        if rule["rule"] in groups:
            groups[rule["rule"]].append(rule)

    parts = []
    for rule_key in GROUP_ORDER:
        group = groups[rule_key]
        if not group:
            continue
        rows = []
        evidence_rows = []
        if rule_key in ("unspecified", "unknown"):
            continue
        elif rule_key == "all":
            for rule in group:
                scope, target = rule["scope"], rule["target"]
                if scope == "program" and not target:
                    text = "Semua prodi dapat mendaftar."
                elif scope == "cluster" and target:
                    text = f"Semua prodi dalam klaster {target} dapat mendaftar."
                elif scope == "cluster":
                    text = "Semua klaster dapat mendaftar."
                else:
                    text = f"{_scope_label(scope)} {target or ''} dapat mendaftar.".strip()
                rows.append(f'<p class="elig-plain">{_e(text)}</p>')
        else:
            for scope, label in (("program", "Program studi"), ("cluster", "Klaster"), ("faculty", "Fakultas")):
                targets = list(dict.fromkeys(r["target"] for r in group if r["scope"] == scope and r["target"]))
                if targets:
                    rows.append(f'<div class="elig-scope"><h4>{label}</h4><ul class="elig-names">'+
                                "".join(f"<li>{_e(t)}</li>" for t in targets)+"</ul></div>")
        for rule in group:
            evidence = rule.get("evidence")
            if isinstance(evidence, dict):
                quote = _clean(evidence.get("quote")).strip().replace("*", "")
                if quote:
                    evidence_rows.append((quote, _evidence_label(evidence)))
        evidence_seen = set()
        evidence_items = []
        for quote, source in evidence_rows:
            key = _norm(quote)
            if key in evidence_seen:
                continue
            evidence_seen.add(key)
            evidence_items.append(
                f'<li><p class="quote">“{_e(quote)}”</p><small>{_e(source)}</small></li>'
            )
        evidence_html = ""
        if evidence_items:
            evidence_html = (
                f'<details class="evidence"><summary>Lihat sumber ({len(evidence_items)})</summary>'
                f'<ul>{"".join(evidence_items)}</ul></details>'
            )
        parts.append(
            f'<div class="elig-group elig-{rule_key}"><h3>{_e(GROUP_LABELS[rule_key])}</h3>'
            f'<div class="elig-scope-list">{"".join(rows)}</div>{evidence_html}</div>'
        )
    body = "".join(parts) or '<p class="empty">Belum ada ketentuan prodi yang jelas.</p>'
    return _section("prodi", "Ketentuan prodi", body)


def _berkas_section(facts):
    berkas = facts.get("Berkas") or []
    body = _fact_list(berkas) if berkas else '<p class="empty">Belum ada informasi.</p>'
    return _section("berkas", "Berkas pendaftaran", body)


def _divisi_section(item, facts):
    roles = [_clean(r) for r in (item.get("roles") or []) if r]
    profile = item.get("semanticProfile") or {}
    divisions = format_divisions(profile.get("divisions"))
    parts = []
    needed = list(dict.fromkeys(r.get("target") for r in item.get("eligibilityRules") or []
        if r.get("scope") == "division" and r.get("rule") in ("required", "preferred") and r.get("target")))
    if needed:
        parts.append('<div class="division-needs"><h3>Divisi yang dibutuhkan</h3><ul class="elig-names">'+
                     "".join(f"<li>{_e(r)}</li>" for r in needed)+"</ul></div>")
    if divisions:
        for division in divisions:
            name = division["name"]["text"]
            duties = _fact_list(division.get("duties") or [])
            reqs = _fact_list(division.get("requirements") or [])
            body = (("<h4>Tugas</h4>" + duties) if duties else "") + (("<h4>Syarat divisi</h4>" + reqs) if reqs else "")
            parts.append(f'<details class="division"><summary>{_e(name)}</summary>{body}</details>' if body else f'<div class="division division-name">{_e(name)}</div>')
    elif roles:
        parts.append('<ul class="tags">' + "".join(f"<li>{_e(role)}</li>" for role in roles) + "</ul>")
    return _section("divisi", "Divisi", "".join(parts)) if parts else ""


def _program_section(item, facts):
    source = facts.get("Program kerja") or [
        {"text": plan} for plan in item.get("programPlans") or []
    ]
    plans = format_facts("programs", source)
    plans = [fact for fact in plans if _meaningful_fact_text("Program kerja", fact["text"])]
    return _section("program", "Program kerja", _fact_list(plans)) if plans else ""


def _history(item, ctx):
    groups = ctx.get("groups") or {}
    latest = item.get("latestId") or item.get("id")
    group = groups.get(latest, []) if isinstance(groups, dict) else []
    href_fn = ctx.get("href")
    rows = []
    for version in group:
        if not isinstance(version, dict):
            continue
        version_id = version.get("id")
        if not version_id or version_id == item.get("id"):
            continue
        if callable(href_fn):
            try:
                url = href_fn(version)
            except Exception:
                url = f"/oprec/{version_id}/"
        else:
            url = f"/oprec/{version_id}/"
        date_text = (
            _day(version.get("publishedAt"), ctx)
            if version.get("publishedAt")
            else "Tanggal belum tercatat"
        )
        kind = _clean(version.get("kindLabel"))
        label = date_text + (f" · {kind}" if kind else "")
        rows.append(
            f'<li><a href="{_e(url)}"><span>{_e(label)}</span>'
            "<span>Lihat versi →</span></a></li>"
        )
    if not rows:
        return ""
    return (
        f'<details class="history"><summary>Riwayat pengumuman ({len(rows)})</summary>'
        f'<ul>{"".join(rows)}</ul></details>'
    )


def _sources_section(item, ctx, facts):
    links = []
    seen = set()

    def add_source(url, label):
        safe = _safe_https(url)
        if not safe or safe in seen:
            return
        seen.add(safe)
        host = _host(safe)
        links.append(
            f'<li><a href="{_e(safe)}" target="_blank" rel="noopener noreferrer nofollow">'
            f'<span class="source-copy"><span>{_e(label)}</span><span class="source-host">{_e(host)}</span></span><span class="source-arrow" aria-hidden="true">↗</span></a></li>'
        )

    add_source(item.get("sourceUrl"), "Pengumuman asli")
    add_source(item.get("guideUrl"), "Panduan asli")
    add_source(item.get("applyUrl"), "Formulir pendaftaran")
    number = 1
    for url in item.get("links") or []:
        safe = _safe_https(url)
        if not safe or safe in seen:
            continue
        add_source(safe, f"Tautan pendukung {number}")
        number += 1
    links_html = (
        '<ul class="source-list">' + "".join(links) + "</ul>"
        if links
        else '<p class="empty">Tautan sumber belum tersedia.</p>'
    )
    provenance_rows = []
    for topic_facts in facts.values():
        for fact in topic_facts:
            source = " · ".join(fact.get("sources") or [])
            if not source:
                continue
            provenance_rows.append(
                f'<li><p>{_e(fact["text"])}</p>'
                f'<small class="fact-source">{_e(source)}</small></li>'
            )
    provenance = (
        f'<details class="fact-provenance"><summary>Sumber informasi '
        f"({len(provenance_rows)})</summary>"
        f'<ul class="fact-list">{"".join(provenance_rows)}</ul></details>'
        if provenance_rows
        else ""
    )
    auto = ""
    history = _history(item, ctx)
    return _section(
        "sumber",
        "Sumber",
        '<span id="panduan" class="anchor-target" aria-hidden="true"></span>'
        + links_html
        + provenance
        + auto
        + history,
    )


def detail(item, ctx):
    if not isinstance(item, dict):
        item = {}
    ctx = ctx or {}
    state = _state(item, ctx)
    if state["active"] and callable(ctx.get("create_ics")):
        ctx["create_ics"](item)
    semantic = item.get("semanticProfile")
    facts = {}
    if isinstance(semantic, dict):
        for category, key in (("Syarat","requirements"),("Berkas","documents"),("Program kerja","programs")):
            facts[category] = format_facts(key, semantic.get(key, []))
    # Do not turn ungrouped guidebook snippets into applicant-facing claims.
    # Preserve the raw source and link below, and show only typed profile facts.
    divisi = _divisi_section(item, facts)
    program = _program_section(item, facts)
    switch_html = _switch(bool(divisi), bool(program))
    overview = _overview(item, state, ctx, switch_html, facts)
    timeline = _timeline_section(item, state, ctx, facts)
    syarat_facts = facts.get("Syarat") or []
    other_facts = facts.get("Lainnya") or []
    syarat_parts = []
    if syarat_facts:
        syarat_parts.append(_fact_list(syarat_facts))
    if other_facts:
        syarat_parts.append(
            '<div class="fact-group"><h3>Catatan lain</h3>'
            + _fact_list(other_facts)
            + "</div>"
        )
    syarat_body = (
        "".join(syarat_parts)
        if syarat_parts
        else '<p class="empty">Syarat belum diketahui.</p>'
    )
    syarat = _section("syarat", "Syarat", syarat_body)
    berkas = _berkas_section(facts)
    prodi = _eligibility_section(item, facts)
    body = _clean(item.get("body")).replace("*", "").strip()
    asli_body = (
        f'<div class="original">{_e(body)}</div>'
        if body
        else '<p class="empty">Teks pengumuman belum tersedia.</p>'
    )
    asli = _section("asli", "Pengumuman asli", asli_body)
    sumber = _sources_section(item, ctx, facts)
    until = state["deadlineAt"] or (
        state["deadline"] + "T23:59:59+07:00" if state["deadline"] else ""
    )
    article = (
        f'<article class="paper profile" data-team="{_e(item.get("id"))}" '
        f'data-start-date="{_e(state["starts"])}" data-until="{_e(until)}">'
        + overview
        + prodi
        + timeline
        + syarat
        + berkas
        + divisi
        + program
        + asli
        + sumber
        + "</article>"
    )
    return '<a class="back" href="/">← Semua tim</a>' + article
