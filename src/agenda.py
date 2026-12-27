"""Agenda view: WIB day groups, week/month controls, saved and campus schedules."""

from datetime import date, timedelta
import calendar

SRC = "https://s2ikk.fkkmk.ugm.ac.id/wp-content/uploads/sites/576/2026/06/266-2026_KEPTOR_KALENDER_AKADEMIK.pdf"
CAMPUS = [
    ("2027-02-01", "2027-02-05", "Registrasi daring KKN periode I dan II", SRC),
    ("2027-04-11", "2027-05-30", "Operasional KKN periode I", SRC),
    ("2027-06-19", "2027-08-07", "Operasional KKN periode II", SRC),
]
WD = "Sen Sel Rab Kam Jum Sab Min".split()


def render(ctx):
    e, save, href, day, months = ctx["e"], ctx["save"], ctx["href"], ctx["day"], ctx["months"]
    items, today = ctx["items"], ctx["today"]
    events = []
    for i in items:
        if i["status"] not in ("future", "open"):
            continue
        k = i["starts"] if i["status"] == "future" else i["deadline"]
        if not k:
            continue
        exp = i["deadlineAt"] or (k + "T23:59:59+07:00")
        if i["status"] == "future":
            action, label = '<span class="future">Mulai</span>', "Pendaftaran dibuka"
        else:
            action = f'<a class="ics" href="/oprec/{e(i["id"])}.ics" data-title="{e(i["title"])}" data-when="{e(i.get("deadlineAt") or i["deadline"])}" download>Kalender</a>'
            label = "Tenggat pendaftaran"
        clock = i["deadlineAt"][11:16]+" WIB" if i["deadlineAt"] and i["status"]=="open" else "Jam belum diumumkan"
        prov = f'<small>{e(i["province"])}</small>' if i.get("province") else ""
        html = (
            f'<div class="event" data-expiry="{e(exp)}" data-date="{e(k)}" data-kind="team" '
            f'data-id="{e(i["id"])}" data-status="{e(i["status"])}">'
            f'<div class="eventMain"><span class="eventTag">{label}</span>'
            f'<a href="{href(i)}">{e(i["title"])}</a>{prov}'
            f'<small class="when">{e(clock)}</small></div>'
            f'<div class="eventActions">{action}{save(i)}</div></div>'
        )
        events.append((k, k, html))
    for start, end, title, src in CAMPUS:
        link = (
            f'<a class="source" href="{e(src)}" target="_blank" rel="noopener noreferrer nofollow">Sumber kalender akademik ↗</a>'
            if src and src.startswith("https://")
            else ""
        )
        html = (
            f'<div class="event campus" data-date="{e(start)}" data-end="{e(end)}" data-kind="campus">'
            f'<div class="eventMain"><span class="eventTag">Kampus · Agenda universitas</span>'
            f'<strong>{e(title)}</strong><small>{e(day(start))}–{e(day(end))}</small>{link}</div></div>'
        )
        events.append((start, end, html))
    by_day = {}
    for start, end, html in events:
        by_day.setdefault(start, []).append(html)
    sections = "".join(
        f'<section class="day" id="d{k}" data-day="{e(k)}"><h2><time datetime="{e(k)}">{e(day(k))}</time></h2>'
        + "".join(by_day[k])
        + "</section>"
        for k in sorted(by_day)
    )
    t = date.fromisoformat(today)

    def count(d):
        iso = d.isoformat()
        return sum(1 for start, end, _ in events if start <= iso <= end)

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
            cells.append('<span class="pad"></span>')
        else:
            iso, c = d.isoformat(), count(d)
            if c:
                cells.append(
                    f'<a href="#d{iso}" class="has" data-day="{iso}" aria-label="{e(day(iso))} · {c} acara">'
                    f'{d.day}<small>{c}</small></a>'
                )
            else:
                cells.append(f'<span class="dayCell" data-day="{iso}">{d.day}</span>')
    ranges = [("today", "Hari ini"), ("week", "7 hari"), ("month", "Bulan"), ("all", "Semua")]
    filters = [("all", "Semua"), ("saved", "Tersimpan"), ("campus", "Kampus")]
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
        f'<div class="heading mast"><h1>Agenda</h1><small id="agendaRange">KKN 2027 · WIB</small></div>'
        f'<div class="agendaBar"><div class="tabs" role="tablist" aria-label="Rentang agenda">{range_html}</div>'
        f'<div class="tabs" role="tablist" aria-label="Saring agenda">{filter_html}</div></div>'
        f'<div class="weekStrip" id="weekStrip" aria-label="Tujuh hari WIB">{week}</div>'
        f'<div class="agendaGrid"><section id="agendaList" class="agendaList" aria-live="polite">'
        f'<p id="agendaEmpty" class="agendaEmpty" hidden></p>'
        f'{sections or "<p>Belum ada tanggal aktif.</p>"}</section>{month}</div>'
        f'<p class="agendaNote">Tanggal dan jam dalam WIB. Jadwal tanpa jam ditandai “Jam belum diumumkan”. '
        f'<a href="/tentang/">Sumber dan metode</a></p>'
    )
