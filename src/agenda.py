"""Agenda view: structured team events, campus dates, month/week/list, RFC5545 export."""

from datetime import date, datetime, timedelta, timezone
import calendar
import re

SRC = "https://s2ikk.fkkmk.ugm.ac.id/wp-content/uploads/sites/576/2026/06/266-2026_KEPTOR_KALENDER_AKADEMIK.pdf"
CAMPUS = [
    ("2027-02-01", "2027-02-05", "Registrasi daring KKN periode I dan II", SRC),
    ("2027-04-11", "2027-05-30", "Operasional KKN periode I", SRC),
    ("2027-06-19", "2027-08-07", "Operasional KKN periode II", SRC),
]
WD = "Sen Sel Rab Kam Jum Sab Min".split()
WIB = timezone(timedelta(hours=7))
EVENT_LABELS = {
    "registration_open": "Pendaftaran dibuka",
    "registration_close": "Tenggat pendaftaran",
    "screening": "Seleksi berkas",
    "interview": "Wawancara",
    "results": "Pengumuman hasil",
    "briefing": "Pembekalan",
    "deployment": "Pelaksanaan / penerjunan",
    "campus": "Agenda kampus",
}
EVENT_ORDER = {
    "registration_open": 0,
    "registration_close": 1,
    "screening": 2,
    "interview": 3,
    "results": 4,
    "briefing": 5,
    "deployment": 6,
    "campus": 7,
}
SOURCE_LABELS = {
    "announcement": "Pengumuman publik",
    "guide": "Panduan",
    "poster": "Poster",
    "campus": "Kalender akademik UGM",
}
SOURCE_PRIORITY = {"announcement": 0, "guide": 1, "poster": 2}
STATUS_LABELS = {
    "open": "Dibuka",
    "future": "Akan dibuka",
    "contact": "Kontak langsung",
    "info": "Pengumuman tim",
    "closed": "Ditutup",
    "unknown": "Cek jadwal",
    "verify": "Cek jadwal",
}


def _valid_date(value):
    value = str(value or "").strip()[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _parse_at(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WIB)
    return dt


def _clock_wib(value):
    dt = _parse_at(value)
    if not dt:
        return ""
    return dt.astimezone(WIB).strftime("%H:%M")


def _tz_note(tz):
    tz = str(tz or "").strip()
    if not tz or tz.upper() in {"WIB", "UTC+7", "ASIA/JAKARTA", "+07:00"}:
        return ""
    return " · zona asli " + tz


def _event_expiry(ev):
    if ev["kind"] == "registration_open":
        return ""
    end = ev.get("endDate") or ""
    if end and end != ev["date"]:
        return end + "T23:59:59+07:00"
    if ev.get("at"):
        return ev["at"]
    return ev["date"] + "T23:59:59+07:00"


def _team_events(item):
    raw = []
    for event in item.get("events") or []:
        if not isinstance(event, dict):
            continue
        kind = str(event.get("kind") or "").strip()
        day_value = str(event.get("date") or "").strip()[:10]
        if not kind or not _valid_date(day_value):
            continue
        end_value = str(event.get("endDate") or "").strip()[:10] or None
        if end_value and (not _valid_date(end_value) or end_value < day_value):
            end_value = None
        at = str(event.get("at") or "").strip() or None
        if at and _parse_at(at) is None:
            at = None
        precision = str(event.get("precision") or "").strip()
        if precision not in {"date", "minute"}:
            precision = "minute" if at else "date"
        if not at:
            precision = "date"
        source = str(event.get("source") or "announcement").strip()
        if source not in SOURCE_PRIORITY:
            source = "announcement"
        raw.append(
            {
                "kind": kind,
                "date": day_value,
                "endDate": end_value,
                "at": at,
                "timezone": str(event.get("timezone") or "").strip() or None,
                "precision": precision,
                "source": source,
                "revised": bool(event.get("revised")),
            }
        )

    has_open = any(e["kind"] == "registration_open" for e in raw)
    has_close = any(e["kind"] == "registration_close" for e in raw)
    starts = str(item.get("starts") or "").strip()[:10]
    deadline = str(item.get("deadline") or "").strip()[:10]
    if not has_open and _valid_date(starts):
        raw.append(
            {
                "kind": "registration_open",
                "date": starts,
                "endDate": deadline if _valid_date(deadline) and deadline >= starts else None,
                "at": None,
                "timezone": None,
                "precision": "date",
                "source": "announcement",
                "revised": False,
            }
        )
    if not has_close and _valid_date(deadline):
        at = str(item.get("deadlineAt") or "").strip() or None
        if at and _parse_at(at) is None:
            at = None
        raw.append(
            {
                "kind": "registration_close",
                "date": deadline,
                "endDate": None,
                "at": at,
                "timezone": None,
                "precision": "minute" if at else "date",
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
    # A revised extension deadline supersedes the old close date for the team.
    if any(e["kind"] == "registration_close" and e["revised"] for e in events):
        events = [
            e
            for e in events
            if e["kind"] != "registration_close" or (e["date"] == deadline if _valid_date(deadline) else e["revised"])
        ]
    events.sort(
        key=lambda e: (
            e["date"],
            e["endDate"] or "",
            EVENT_ORDER.get(e["kind"], 99),
            e["at"] or "",
            e["kind"],
        )
    )
    return events


def _unique_id(base, used):
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", str(base or "event")).strip("-") or "event"
    candidate = base
    n = 2
    while candidate in used:
        candidate = f"{base}-{n}"
        n += 1
    used.add(candidate)
    return candidate


def _build_events(items, href):
    events = []
    used = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id") or "").strip()
        if not item_id:
            continue
        title = str(item.get("title") or "Nama tim belum tersedia")
        for ev in _team_events(item):
            eid = _unique_id(f"{item_id}-{ev['kind']}-{ev['date']}", used)
            events.append(
                {
                    "id": eid,
                    "scope": "team",
                    "kind": ev["kind"],
                    "label": EVENT_LABELS.get(
                        ev["kind"],
                        ev["kind"].replace("_", " ").strip().capitalize() or "Acara",
                    ),
                    "date": ev["date"],
                    "end": ev["endDate"] or "",
                    "at": ev["at"] or "",
                    "timezone": ev["timezone"] or "",
                    "precision": ev["precision"],
                    "revised": bool(ev["revised"]),
                    "source": ev["source"],
                    "title": title,
                    "teamId": item_id,
                    "href": href(item),
                    "location": str(item.get("location") or ""),
                    "province": str(item.get("province") or ""),
                    "status": str(item.get("status") or "unknown"),
                    "kindLabel": str(item.get("kindLabel") or ""),
                    "ics": f"/tenggat/{eid}.ics",
                    "expiry": _event_expiry(ev),
                    "sourceUrl": "",
                    "applyUrl": str(item.get("applyUrl") or ""),
                    "_item": item,
                }
            )
    for idx, (start, end, title, src) in enumerate(CAMPUS, 1):
        eid = f"campus-{idx}"
        used.add(eid)
        events.append(
            {
                "id": eid,
                "scope": "campus",
                "kind": "campus",
                "label": "Agenda kampus",
                "date": start,
                "end": end,
                "at": "",
                "timezone": "",
                "precision": "date",
                "revised": False,
                "source": "campus",
                "title": title,
                "teamId": "",
                "href": "",
                "location": "Universitas",
                "province": "",
                "status": "",
                "kindLabel": "Agenda kampus",
                "ics": f"/tenggat/{eid}.ics",
                "expiry": end + "T23:59:59+07:00",
                "sourceUrl": src if src and src.startswith("https://") else "",
                "applyUrl": "",
                "_item": None,
            }
        )
    events.sort(
        key=lambda ev: (
            ev["date"],
            ev["end"] or "",
            EVENT_ORDER.get(ev["kind"], 99),
            ev["at"] or "",
            ev["title"],
        )
    )
    return events


def _ics_escape(value):
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fold_line(line):
    out = []
    cur = ""
    cur_len = 0
    for ch in line:
        size = len(ch.encode("utf-8"))
        if cur_len + size > 75:
            out.append(cur)
            cur = " " + ch
            cur_len = 1 + size
        else:
            cur += ch
            cur_len += size
    out.append(cur)
    return "\r\n".join(out)


def _ics_utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _ics_date(value):
    return date.fromisoformat(value).strftime("%Y%m%d")


def _event_summary(ev):
    if ev["scope"] == "campus":
        return ev["title"]
    return f"{ev['label']}: {ev['title']}"


def _event_time_text(ev):
    if ev["scope"] == "campus":
        return "Agenda universitas"
    end = ev.get("end") or ""
    at = ev.get("at") or ""
    if end and end != ev["date"]:
        base = f"{ev['date']} sampai {end}"
        if at:
            clock = _clock_wib(at)
            if clock:
                prefix = "mulai " if ev["kind"] == "registration_open" else "hingga "
                return base + " · " + prefix + clock + " WIB" + _tz_note(ev.get("timezone"))
        return base
    if at:
        clock = _clock_wib(at)
        if clock:
            return clock + " WIB" + _tz_note(ev.get("timezone"))
    return ""


def _tentative(ev):
    return (ev.get("scope") == "team" and ev.get("status") in ("unknown", "verify")
            and ev.get("kind") in ("registration_open", "registration_close"))


def _ics_for_event(ev, base, utc_stamp):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Temu KKN//Agenda ID",
        "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:urn:temu-kkn:event:{ev['id']}",
        f"DTSTAMP:{utc_stamp}",
    ]
    if _tentative(ev):
        lines.append("STATUS:TENTATIVE")
    end = ev.get("end") or ""
    at_dt = _parse_at(ev.get("at"))
    timed = bool(
        at_dt
        and ev.get("precision") == "minute"
        and not (end and end != ev["date"])
    )
    if timed:
        start = at_dt
        finish = start + timedelta(hours=1)
        lines.append("DTSTART:" + _ics_utc(start))
        lines.append("DTEND:" + _ics_utc(finish))
    else:
        start_date = date.fromisoformat(ev["date"])
        last_date = date.fromisoformat(end) if end and end >= ev["date"] else start_date
        lines.append("DTSTART;VALUE=DATE:" + _ics_date(start_date.isoformat()))
        lines.append(
            "DTEND;VALUE=DATE:"
            + _ics_date((last_date + timedelta(days=1)).isoformat())
        )
    lines.append("SUMMARY:" + _ics_escape(_event_summary(ev)))
    url = base + ev["href"] if ev.get("href") else base + "/tenggat/"
    desc = []
    if ev["scope"] == "team":
        desc.append(ev["label"])
        desc.append(ev["title"])
        place = ", ".join(
            x for x in (ev.get("location"), ev.get("province")) if x
        )
        if place:
            desc.append("Lokasi: " + place)
        status = STATUS_LABELS.get(ev.get("status"), "Cek jadwal")
        desc.append("Status tim: " + status)
        if _tentative(ev):
            desc.append("Tanggal belum terkonfirmasi; periksa sumber sebelum membuat rencana.")
        if ev.get("revised"):
            desc.append("Jadwal berubah / perpanjangan.")
        desc.append("Waktu: " + _event_time_text(ev))
        desc.append("Sumber: " + SOURCE_LABELS.get(ev.get("source"), "Pengumuman publik"))
        desc.append("Profil: " + url)
    else:
        desc.append("Agenda kampus")
        desc.append(ev["title"])
        desc.append("Sumber: " + SOURCE_LABELS.get("campus", "Kalender akademik UGM"))
        if ev.get("sourceUrl"):
            desc.append("Sumber: " + ev["sourceUrl"])
    desc.append("Situs independen Temu KKN; periksa pengumuman asli.")
    lines.append("DESCRIPTION:" + _ics_escape("\n".join(desc)))
    lines.append("URL:" + url)
    place = (
        ", ".join(x for x in (ev.get("location"), ev.get("province")) if x)
        if ev["scope"] == "team"
        else "UGM"
    )
    if place:
        lines.append("LOCATION:" + _ics_escape(place))
    lines.extend(["END:VEVENT", "END:VCALENDAR"])
    return "\r\n".join(_fold_line(line) for line in lines) + "\r\n"


def _write_ics(ctx, events):
    out = ctx.get("out")
    if out is None:
        return
    base = str(ctx.get("BASE") or "https://kkn.greyghst.my.id").rstrip("/")
    utc_stamp = str(ctx.get("utc") or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    target = out / "tenggat"
    target.mkdir(parents=True, exist_ok=True)
    for ev in events:
        (target / (ev["id"] + ".ics")).write_bytes(
            _ics_for_event(ev, base, utc_stamp).encode("utf-8")
        )


def _when_text(ev, day):
    if ev["scope"] == "campus":
        if ev["end"] and ev["end"] != ev["date"]:
            return f"{day(ev['date'])}–{day(ev['end'])}"
        return day(ev["date"])
    end = ev.get("end") or ""
    at = ev.get("at") or ""
    if end and end != ev["date"]:
        base = f"{day(ev['date'])}–{day(end)}"
        if at:
            clock = _clock_wib(at)
            if clock:
                prefix = "mulai " if ev["kind"] == "registration_open" else "hingga "
                return base + " · " + prefix + clock + " WIB" + _tz_note(ev.get("timezone"))
        return base
    if at:
        clock = _clock_wib(at)
        if clock:
            return clock + " WIB" + _tz_note(ev.get("timezone"))
    return ""


def _event_html(ev, ctx):
    e, day, save = ctx["e"], ctx["day"], ctx.get("save")
    title = ev["title"]
    label = ev["label"]
    classes = "event campus" if ev["scope"] == "campus" else "event"
    attrs = {
        "data-event-id": ev["id"],
        "data-scope": ev["scope"],
        "data-kind": ev["kind"],
        "data-label": label,
        "data-date": ev["date"],
        "data-end": ev["end"],
        "data-at": ev["at"],
        "data-timezone": ev["timezone"],
        "data-precision": ev["precision"],
        "data-revised": "true" if ev["revised"] else "false",
        "data-title": title,
        "data-team-id": ev["teamId"],
        "data-href": ev["href"],
        "data-location": ev["location"],
        "data-province": ev["province"],
        "data-status": ev["status"],
        "data-kind-label": ev["kindLabel"],
        "data-ics": ev["ics"],
        "data-expiry": ev["expiry"],
        "data-source": ev["source"],
        "data-source-url": ev["sourceUrl"],
        "data-apply-url": ev["applyUrl"],
    }
    attr_html = " ".join(f'{k}="{e(v)}"' for k, v in attrs.items())
    badge = ' <span class="badge-change">Berubah</span>' if ev["revised"] else ""
    if ev["scope"] == "campus":
        source = (
            f'<a class="source" href="{e(ev["sourceUrl"])}" target="_blank" '
            f'rel="noopener noreferrer nofollow">Sumber kalender akademik ↗</a>'
            if ev["sourceUrl"]
            else ""
        )
        main = (
            f'<span class="eventTag">Kampus · Agenda universitas{badge}</span>'
            f'<strong>{e(title)}</strong>'
            f'<small class="eventMeta">{e(_when_text(ev, day))}</small>'
            f"{source}"
        )
        actions = (
            f'<button type="button" class="eventDetail" data-event-id="{e(ev["id"])}" '
            f'aria-label="Lihat detail {e(title)}">Detail</button>'
            f'<button type="button" class="ics" data-calendar aria-haspopup="dialog" '
            f'aria-label="Tambah {e(title)} ke kalender">Kalender</button>'
        )
    else:
        place = ", ".join(x for x in (ev["location"], ev["province"]) if x)
        status = STATUS_LABELS.get(ev["status"], "Cek jadwal")
        meta = " · ".join(x for x in (("Tanggal perlu dikonfirmasi" if _tentative(ev) else status), place) if x)
        main = (
            f'<span class="eventTag">{e(label)}{badge}</span>'
            f'<a href="{e(ev["href"])}">{e(title)}</a>'
            f'<small class="eventMeta">{e(meta)}</small>'
            f'<small class="when">{e(_when_text(ev, day))}</small>'
        )
        save_html = save(ev["_item"]) if callable(save) and ev.get("_item") else ""
        actions = (
            f'<button type="button" class="eventDetail" data-event-id="{e(ev["id"])}" '
            f'aria-label="Lihat detail {e(label)} {e(title)}">Detail</button>'
            + ('' if _tentative(ev) else
                f'<button type="button" class="ics" data-calendar aria-haspopup="dialog" '
                f'aria-label="Tambah {e(label)} {e(title)} ke kalender">Kalender</button>')
            + save_html
        )
    return (
        f'<div class="{classes}" {attr_html}>'
        f'<div class="eventMain">{main}</div>'
        f'<div class="eventActions">{actions}</div>'
        f"</div>"
    )


def _covers(ev, iso):
    return ev["date"] <= iso <= (ev["end"] or ev["date"])


def render(ctx):
    e, day, months = ctx["e"], ctx["day"], ctx["months"]
    items, today = ctx["items"], ctx["today"]
    events = _build_events(items, ctx["href"])
    _write_ics(ctx, events)
    page = ctx.get("page")
    if callable(page):
        for ev in events:
            source = ev.get("href") or ev.get("sourceUrl")
            link = f'<a class="primary" href="{e(source)}">{"Lihat tim" if ev["scope"] == "team" else "Sumber resmi"}</a>' if source else ""
            location = ", ".join(dict.fromkeys(x for x in (ev["location"], ev["province"]) if x))
            when = _when_text(ev, day)
            if ev["scope"] != "campus" and (not ev["end"] or ev["end"] == ev["date"]):
                when = day(ev["date"]) + (" · " + when if when else "")
            action = ('<p>Tanggal belum pasti. Cek pengumuman terbaru.</p>' if _tentative(ev) else
                      f'<p><a href="{e(ev["ics"])}" download>Unduh kalender (.ics)</a></p>')
            page("/tenggat/" + ev["id"] + "/", ev["title"],
                 f'<section class="paper about"><a class="back" href="/tenggat/">← Agenda</a><h1>{e(ev["title"])}</h1>'
                 f'<h2>{e(ev["label"])}</h2><p>{e(when)}</p>'
                 f'<p>{e(location)}</p><p>{link}</p>'
                 f'{action}</section>', "event")

    by_day = {}
    for ev in events:
        by_day.setdefault(ev["date"], []).append(_event_html(ev, ctx))
    sections = "".join(
        f'<section class="day" id="d{k}" data-day="{e(k)}"><h2><time datetime="{e(k)}">{e(day(k))}</time></h2>'
        + "".join(by_day[k])
        + "</section>"
        for k in sorted(by_day)
    )

    t = date.fromisoformat(today)

    def count(d):
        iso = d.isoformat()
        return sum(1 for ev in events if _covers(ev, iso))

    week = "".join(
        f'<button type="button" class="weekDay" data-day="{d.isoformat()}" aria-pressed="false" '
        f'aria-label="{e(day(d.isoformat()))} · {count(d)} acara"><span>{WD[d.weekday()]}</span>'
        f'<b>{d.day}</b><small>{count(d)}</small></button>'
        for d in (t + timedelta(days=n) for n in range(7))
    )
    y, m = t.year, t.month
    cells = []
    for d in calendar.Calendar().itermonthdates(y, m):
        if d.month != m:
            cells.append('<span class="pad" aria-hidden="true"></span>')
        else:
            iso, c = d.isoformat(), count(d)
            if c:
                cells.append(
                    f'<button type="button" class="has" data-day="{iso}" aria-pressed="false" '
                    f'aria-label="{e(day(iso))} · {c} acara">{d.day}<small>{c}</small></button>'
                )
            else:
                cells.append(
                    f'<button type="button" class="dayCell" data-day="{iso}" aria-pressed="false" '
                    f'aria-label="{e(day(iso))} · 0 acara">{d.day}</button>'
                )
    ranges = [("today", "Hari ini"), ("week", "7 hari"), ("month", "Bulan"), ("all", "Semua")]
    filters = [
        ("all", "Semua"),
        ("team", "Tim"),
        ("saved", "Tersimpan"),
        ("campus", "Kampus"),
    ]
    types = [("", "Semua jenis")] + [
        (k, EVENT_LABELS[k])
        for k in EVENT_ORDER
        if k != "campus" and any(ev["kind"] == k for ev in events)
    ]
    if any(ev["kind"] == "campus" for ev in events):
        types.append(("campus", "Agenda kampus"))
    range_html = "".join(
        f'<button type="button" role="tab" id="rt-{k}" data-range="{k}" aria-controls="agendaList" '
        f'aria-selected="{"true" if k == "week" else "false"}" tabindex="{"0" if k == "week" else "-1"}">{v}</button>'
        for k, v in ranges
    )
    filter_html = "".join(
        f'<button type="button" role="tab" id="ft-{k}" data-filter="{k}" aria-controls="agendaList" '
        f'aria-selected="{"true" if k == "all" else "false"}" tabindex="{"0" if k == "all" else "-1"}">{v}</button>'
        for k, v in filters
    )
    type_html = "".join(
        f'<option value="{e(k)}">{e(v)}</option>' for k, v in types
    )
    month = (
        f'<aside class="monthPanel" id="monthPanel" aria-label="Kalender bulan">'
        f'<div class="monthHead"><button type="button" id="prevMonth" aria-label="Bulan sebelumnya">‹</button>'
        f'<h2 id="monthTitle">{months[m - 1]} {y}</h2>'
        f'<button type="button" id="nextMonth" aria-label="Bulan berikutnya">›</button></div>'
        f'<div class="month" id="monthGrid">'
        + "".join(f"<small>{w}</small>" for w in WD)
        + "".join(cells)
        + "</div></aside>"
    )
    return (
        f'<div class="agendaPage">'
        f'<div class="heading mast"><h1>Agenda</h1><small id="agendaRange">KKN 2027 · WIB</small></div>'
        f'<div class="agendaBar"><div class="tabs" role="tablist" aria-label="Rentang agenda">{range_html}</div>'
        f'<div class="tabs" role="tablist" aria-label="Saring agenda">{filter_html}</div>'
        f'<label class="agendaType"><span>Jenis acara</span><select id="agendaType">{type_html}</select></label></div>'
        f'<div class="weekStrip" id="weekStrip" aria-label="Tujuh hari WIB">{week}</div>'
        f'<div class="agendaGrid"><div class="agendaMain">'
        f'<p id="agendaEmpty" class="agendaEmpty" hidden></p>'
        f'<section id="agendaList" class="agendaList" aria-live="polite">'
        f'{sections or "<p>Belum ada tanggal aktif.</p>"}</section>'
        f'<section id="agendaHistory" class="agendaHistory" hidden>'
        f'<h2>Riwayat</h2><div id="agendaHistoryList"></div></section>'
        f'</div>{month}</div>'
        f"</div>"
    )
