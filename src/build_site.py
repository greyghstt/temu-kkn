"""Static 2027 directory. No private material crosses the build boundary."""

from cohort import prepare, CATALOG
from contacts import public_contacts
from domain_snapshot import write_snapshot
from export_data import export, WIB
from pathlib import Path
from datetime import datetime, date, timezone, timedelta
import argparse, hashlib, json, html, re, shutil, calendar
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://kkn.greyghst.my.id"
months = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
labels = dict(
    open="Dibuka",
    future="Akan dibuka",
    contact="Kontak langsung",
    info="Pengumuman tim",
    closed="Ditutup",
    unknown="Cek jadwal",
    verify="Cek jadwal",
)
logo = '<svg viewBox="0 0 32 32" fill="#174eb6" aria-hidden="true"><path d="M1 4h30v6H19v19h-6V10H1z"/><path d="M2 14h7v7H2zm21 0h7v7h-7z"/></svg>'
icons = dict(
    search="M20 20l-5-5 M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0",
    atlas="M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16M15 5v16",
    date="M4 5h16v16H4zM4 10h16M8 3v4M16 3v4M8 14h2M14 14h2",
    save="M5 3h14v18l-7-4-7 4z",
    filter="M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z",
    pin="M12 22S4 15 4 9a8 8 0 0 1 16 0c0 6-8 13-8 13 M15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    book="M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20",
    whatsapp="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8z M9 10.5c0 4 2.5 6.5 6.5 6.5",
)


def icon(k):
    return f'<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="{icons[k]}"/></svg>'


def e(s):
    return html.escape(str(s or ""))


def day(s):
    if not s:
        return "Belum ada informasi"
    d = date.fromisoformat(s[:10])
    return f"{d.day} {months[d.month - 1]} {d.year}"


def opening(i):
    # Require an explicit opening date. Never substitute a publication date.
    m = re.search(
        r"(?im)(?:pendaftaran dibuka (?:mulai )?|mulai pendaftaran\s*[:–-]?\s*|pembukaan pendaftaran\s*[:–-]?\s*)(\d{1,2})\s+([a-z]{3})[a-z]*\s+(20\d\d)",
        i["body"],
    )
    if m:
        try:
            d = date(
                int(m[3]),
                [s.lower() for s in months].index(m[2].lower()) + 1,
                int(m[1]),
            )
            if not i["deadline"] or d.isoformat() <= i["deadline"]:
                return d.isoformat()
        except ValueError:
            pass


def status(i):
    """Map domain status to the public UI without guessing evidence.

    D1's ``verify`` means the schedule needs checking; the UI exposes it as
    ``unknown`` ("Cek jadwal"). Closed stays closed, and an explicit future
    opening date only becomes ``future`` for an otherwise open recruitment.
    """
    raw = i.get("status")
    if raw == "closed":
        return "closed"
    if raw == "verify":
        return "unknown"
    if raw in ("future","contact","info"):
        return raw
    if raw == "open":
        if (
            i.get("starts")
            and i["starts"] > today
            and i.get("kind") in ("recruitment", "extension", "initiator")
        ):
            return "future"
        return "open"
    return "unknown"


def save(i):
    title = i.get("title") or "Nama tim belum tersedia"
    return f'<button type="button" class="save" data-id="{e(i["latestId"])}" aria-label="Simpan {e(title)}" aria-pressed="false">{icon("save")}</button>'


def href(i):
    return "/oprec/" + i["id"] + "/"


def ext(u, t, c=""):
    return (
        f'<a class="{c}" href="{e(u)}" target="_blank" rel="noopener noreferrer nofollow">{t} ↗</a>'
        if u and u.startswith("https://")
        else ""
    )


def place(i):
    a, b = i["location"], i["province"]
    return (
        ", ".join(
            filter(None, [a, b if b and b.lower() not in (a or "").lower() else None])
        )
        or "Lokasi belum diketahui"
    )


def eligibility_rows(i):
    rows = []
    if i.get("allPrograms"):
        rows.append(("", "Terbuka untuk semua prodi"))
    for rule, key, label in (("required","requiredPrograms","Wajib"),("preferred","preferredPrograms","Diutamakan"),("excluded","excludedPrograms","Tidak diterima")):
        values = []
        programs = list(dict.fromkeys(i.get(key) or []))
        def brief(items):
            return ", ".join(items[:2]) + (f" +{len(items)-2}" if len(items)>2 else "")
        if programs:values.append(brief(programs))
        for scope, prefix in (("cluster","Klaster"),("faculty","Fakultas")):
            names=list(dict.fromkeys(re.sub(r"^(fakultas|klaster) ","",r["target"],flags=re.I) for r in i.get("eligibilityRules") or [] if r.get("rule")==rule and r.get("scope")==scope and r.get("target")))
            if names:values.append(prefix+" "+(", ".join(names) if scope=="cluster" else brief(names)))
        if values:rows.append((label, " · ".join(values)))
    if not rows:rows.append(("", "Ketentuan prodi belum diketahui" if any(r.get("rule")=="unknown" for r in i.get("eligibilityRules") or []) else "Ketentuan prodi belum disebut"))
    return rows

def eligibility_summary(i):
    return " · ".join((label+": " if label else "")+value for label,value in eligibility_rows(i))

def card_eligibility(i):
    return '<div class="eligibility">'+''.join('<div class="elig-row">'+(f'<span class="elig-label">{e(label)}</span>' if label else '')+f'<span class="elig-value">{e(value)}</span></div>' for label,value in eligibility_rows(i))+'</div>'


def deadline_label(i):
    st = i.get("status")
    if st == "future":
        return "Mulai " + day(i["starts"]) if i.get("starts") else "Jadwal belum diumumkan"
    if st == "closed" and i.get("deadline"):
        return "Tutup " + day(i["deadline"])
    if st == "open" and i.get("deadline"):
        clock = (
            " · " + i["deadlineAt"][11:16] + " WIB"
            if i.get("deadlineAt")
            else ""
        )
        return "Tenggat " + day(i["deadline"]) + clock
    return labels.get(st, "Cek jadwal")


def card(i):
    st = i.get("status", "unknown")
    title = i.get("title") or "Nama tim belum tersedia"
    return (
        f'<article class="team-card" data-row="{e(i["id"])}" data-status="{e(st)}">'
        f'<div class="team-card-head"><a class="team" href="{href(i)}">{e(title)}</a>{save(i)}</div>'
        f'<p class="place">{e(place(i))}</p>'
        f'<p class="team-meta"><span class="status status-{e(st)}">{e(labels.get(st, "Cek jadwal"))}</span>'
        + (f'<span class="deadline">{e(deadline_label(i))}</span>' if deadline_label(i)!=labels.get(st,"Cek jadwal") else "")
        + (f'<span class="meta-detail">Periode {e(i["period"])}</span>' if i.get("period") else "")
        + ('<span class="meta-detail">Panduan</span>' if i.get("guideUrl") else "")
        + "</p>"
        + card_eligibility(i) + "</article>"
    )


def page(route, title, main, view="", canonical=None):
    nav = "".join(
        f'<a href="{p}"'
        + (' aria-current="page"' if route == p else "")
        + f">{icon(k)}{s}</a>"
        for p, k, s in [
            ("/", "search", "Beranda"),
            ("/statistik/", "atlas", "Atlas"),
            ("/tenggat/", "date", "Agenda"),
            ("/tersimpan/", "save", "Tersimpan"),
        ]
    )
    target = (
        out / route.strip("/") / "index.html" if route != "404.html" else out / route
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    canon = BASE + (canonical or route) if route != "404.html" else BASE + "/404.html"
    if route != "404.html" and not canonical:
        urls.append(canon)
    tab_title = "Temu KKN" if route == "/" else f"{title} | Temu KKN"
    target.write_text(
        f'''<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(tab_title)}</title><meta name="description" content="Cari tim KKN-PPM UGM 2027, telusuri lokasi, persyaratan dan jadwal rekrutmen."><link rel="canonical" href="{canon}"><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/assets/{css}"><script defer src="/assets/{js}"></script></head><body data-view="{view}"><a class="skip" href="#content">Ke isi utama</a><header><div class="wrap top"><a class="brand" href="/">{logo}Temu KKN</a><nav aria-label="Navigasi utama">{nav}</nav></div></header><main class="wrap" id="content">{main}</main><footer class="wrap"><a href="/tentang/">Tentang Temu KKN</a></footer><div role="status" id="toast"></div></body></html>'''
    )


def option(k, label, values, first=None):
    return (
        f'<label>{label}<select id="{k}"><option value="">{first or "Semua"}</option>'
        + "".join(f"<option>{e(v)}</option>" for v in sorted({v for v in values if v}))
        + "</select></label>"
    )


def field(k, label, values, first=None):
    return (
        f'<label class="field"><span>{e(label)}</span><select id="{k}"><option value="">{e(first or "Semua")}</option>'
        + "".join(f"<option>{e(v)}</option>" for v in sorted({v for v in values if v}))
        + "</select></label>"
    )


def filters():
    # Legacy filter dialog kept for the Saved view until D2b.
    return f"""<dialog id="filters" aria-labelledby="fh"><div class="dialogHead"><h2 id="fh">Filter tim</h2><button data-close aria-label="Tutup">×</button></div><div class="scroll">
 <label>Program studi<input id="prodi" list="programs" placeholder="Cari prodi" type="search"></label><datalist id="programs">{"".join(f'<option value="{e(x["name"])}" data-faculty="{e(x["faculty"])}" data-degree="{e(x["degree"])}" data-aliases="{e("|".join(x["aliases"]))}">{e(", ".join(x["aliases"]))}</option>' for x in CATALOG)}</datalist>
 {option("period","Periode",[str(i["period"]) for i in items if i["period"]])}
 {option("faculty","Fakultas atau sekolah",[x["faculty"] for x in CATALOG])}
 <label>Kecocokan prodi<select id="fit"><option value="">Semua kecocokan</option><option value="explicit">Prodi disebut</option><option value="preferred">Diutamakan</option><option value="all">Semua prodi</option><option value="unknown">Belum jelas</option><option value="excluded">Tidak diterima</option></select></label>
 <label class="tick"><input type="checkbox" id="exact"> Hanya prodi yang disebut secara langsung</label>
 {option("cluster", "Klaster", ["Agro", "Medika", "Saintek", "Soshum"])}
 {option("role", "Divisi", [v for i in items for v in i["roles"]])}
 <label>Kota, kabupaten, atau desa<input type="search" id="area" placeholder="Contoh: Tabanan"></label>
 {option("region", "Wilayah", [i["region"] or "" for i in items])}
 {option("kind", "Jenis pengumuman", [i["kindLabel"] for i in items])}
 {option("range", "Tenggat", ["Hari ini", "3 hari", "7 hari"])}
 {option("topic", "Tema program", [i.get("theme") for i in items])}
 {"".join(f'<label class="tick"><input id="{k}" type="checkbox"> {v}</label>' for k, v in [("apply", "Ada formulir pendaftaran"), ("poster", "Ada kutipan poster"), ("guide", "Ada panduan"), ("read", "Ada kutipan panduan"), ("ai", "Kutipan")])}</div>
 <div class="dialogFoot"><button id="reset">Reset</button><button class="primary" id="done" data-close>Tampilkan hasil</button></div></dialog>"""


def toolbar():
    # Legacy toolbar kept for the Saved view until D2b.
    return f"""<div class="toolbar"><label class="search">{icon("search")}<input type="search" id="q" aria-label="Cari tim" placeholder="Cari tim, prodi, atau daerah"></label>
 {option("province", "Provinsi", [i["province"] or "Belum terpetakan" for i in items], "Semua provinsi")}
 <button id="quickProdi">Prodi</button><button id="toggle">{icon("filter")} Filter</button></div>
 <div id="chips"></div><div class="statuses" id="statuses"></div>{filters()}"""


def filters_home():
    return f"""<dialog id="filters" class="filter-dialog" aria-labelledby="fh">
 <div class="dialogHead"><h2 id="fh">Filter lanjutan</h2><button type="button" data-close aria-label="Tutup">×</button></div>
 <div class="scroll">
  <fieldset class="filter-group"><legend>Akademik</legend>
   {option("faculty", "Fakultas atau sekolah", [x["faculty"] for x in CATALOG])}
   {option("cluster", "Klaster", [v for i in items for v in i["clusters"]])}
   {option("degree", "Jenjang", ["S1", "D4"])}
  </fieldset>
  <fieldset class="filter-group" id="eligibility"><legend>Ketentuan prodi</legend>
   <label class="tick"><input type="checkbox" name="eligibility" value="required"> Wajib</label>
   <label class="tick"><input type="checkbox" name="eligibility" value="preferred"> Diutamakan</label>
   <label class="tick"><input type="checkbox" name="eligibility" value="all"> Terbuka untuk semua</label>
   <label class="tick"><input type="checkbox" name="eligibility" value="mentioned"> Disebut, tanpa ketentuan jelas</label>
   <label class="tick"><input type="checkbox" name="eligibility" value="unspecified"> Belum disebut</label>
   <label class="tick"><input type="checkbox" name="eligibility" value="unknown"> Tidak diketahui</label>
   <label class="tick"><input type="checkbox" name="eligibility" value="excluded"> Tidak diterima</label>
   <label class="tick"><input type="checkbox" id="exact"> Hanya prodi yang disebut secara langsung</label>
  </fieldset>
  <fieldset class="filter-group"><legend>Periode</legend>
   {option("period", "Periode", [str(i["period"]) for i in items if i["period"]])}
  </fieldset>
  <fieldset class="filter-group"><legend>Wilayah</legend>
   {option("region", "Wilayah", [i["region"] or "" for i in items])}
   <label>Kota, kabupaten, atau desa<input type="search" id="area" placeholder="Contoh: Tabanan"></label>
  </fieldset>
  <fieldset class="filter-group"><legend>Divisi</legend>
   {option("role", "Divisi", [v for i in items for v in i["roles"]])}
  </fieldset>
  <fieldset class="filter-group"><legend>Tenggat</legend>
   {option("range", "Tenggat", ["Hari ini", "3 hari", "7 hari"])}
  </fieldset>
  <fieldset class="filter-group"><legend>Jenis dan tema</legend>
   {option("kind", "Jenis pengumuman", [i["kindLabel"] for i in items])}
   {option("topic", "Tema program", [i.get("theme") for i in items])}
  </fieldset>
  <fieldset class="filter-group"><legend>Panduan dan jadwal</legend>
   <label class="tick"><input type="checkbox" id="guide"> Ada panduan</label>
   <label class="tick"><input type="checkbox" id="schedule"> Ada jadwal</label>
  </fieldset>
  <fieldset class="filter-group"><legend>Formulir</legend>
   <label class="tick"><input type="checkbox" id="apply"> Ada formulir pendaftaran</label>
  </fieldset>
 </div>
 <div class="dialogFoot"><button type="button" data-close>Batalkan</button><button type="button" id="reset">Reset semua</button><button type="button" class="primary" id="done" data-close>Tampilkan hasil</button></div>
</dialog>"""


def toolbar_home():
    datalist = "".join(
        f'<option value="{e(x["name"])}" data-faculty="{e(x["faculty"])}" data-degree="{e(x["degree"])}" data-aliases="{e("|".join(x["aliases"]))}">{e(", ".join(x["aliases"]))}</option>'
        for x in CATALOG
    )
    return f"""<div class="toolbar">
 <label class="search">{icon("search")}<input type="search" id="q" aria-label="Cari tim" placeholder="Cari tim, prodi, atau daerah"></label>
 {field("province", "Provinsi", [i["province"] or "Belum terpetakan" for i in items], "Semua provinsi")}
 <label class="field field-prodi"><span>Program studi</span><input id="prodi" list="programs" placeholder="Cari prodi" type="search" autocomplete="off"></label>
 <button type="button" id="toggle" aria-haspopup="dialog" aria-controls="filters">{icon("filter")} Filter</button>
 </div>
 <datalist id="programs">{datalist}</datalist>"""


def directory_home():
    today_date = date.fromisoformat(today)
    week_end = (today_date + timedelta(days=7)).isoformat()
    count_today = sum(i.get("deadline") == today for i in opened)
    count_week = sum(
        1
        for i in opened
        if i.get("deadline") and today <= i["deadline"] <= week_end
    )
    provinces = len({i["province"] for i in items if i.get("province")})
    uploads = sum(i.get("repeatCount", 1) for i in items)
    initial = opened or items
    count_text = (
        f"{len(opened)} tim dibuka" if opened else f"{len(items)} tim"
    )
    cards = "".join(map(card, initial))
    return f"""<section class="hero">
 <div class="hero-copy">
  <h1>Cari tim KKN</h1>
  <p>KKN-PPM UGM 2027</p>
 </div>
 <dl class="hero-metrics">
  <div><dt>Dibuka</dt><dd><a href="/?status=open">{len(opened)}</a></dd></div>
  <div><dt>Tenggat hari ini</dt><dd><a href="/tenggat/">{count_today}</a></dd></div>
  <div><dt>Tenggat 7 hari</dt><dd><a href="/?status=open&amp;range=7%20hari">{count_week}</a></dd></div>
  <div><dt>Provinsi</dt><dd><a href="/statistik/">{provinces}</a></dd></div>
 </dl>
</section>
{toolbar_home()}
<div class="statuses" id="statuses" role="group" aria-label="Status rekrutmen"></div>
<div id="chips"></div>
<div id="compare"></div>
<section id="matches" class="matches">
 <div class="sort"><b id="count" aria-live="polite">{count_text}</b><label>Urutkan <select id="sort" aria-label="Urutkan"><option value="">Paling relevan</option><option value="relevance">Kecocokan prodi</option><option value="deadline">Tenggat terdekat</option><option value="new">Terbaru</option><option value="name">Nama A–Z</option></select></label></div>
 <div id="list" class="results-grid">{cards}</div>
 <button type="button" id="more" hidden>Tampilkan lagi</button>
</section>
{filters_home()}"""


def directory(saved):
    if not saved:
        return directory_home()
    from saved_view import render
    return render(globals())


def create_ics(i):
    start = "DTSTART;VALUE=DATE:" + i["deadline"].replace("-", "")
    if i["deadlineAt"]:
        start = (
            datetime.fromisoformat(i["deadlineAt"])
            .astimezone(timezone.utc)
            .strftime("DTSTART:%Y%m%dT%H%M%SZ")
        )
    title = re.sub(r"[\r\n;,\\]", " ", i["title"])
    text = f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Temu KKN//ID\r\nBEGIN:VEVENT\r\nUID:urn:temu-kkn:{i['id']}\r\nDTSTAMP:{utc}\r\n{start}\r\nSUMMARY:Tenggat {title}\r\nURL:{BASE}{href(i)}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    (out / "oprec" / (i["id"] + ".ics")).write_bytes(text.encode())


def detail(i):
    from profile import detail as render_detail
    return render_detail(i, globals())

def atlas():
    from atlas_next import render
    return render(globals())


def calendar_view():
    from agenda import render
    return render(globals())


def asset(name):
    raw = (ROOT / "assets" / name).read_bytes()
    if name == "site.js":
        for script in sorted((ROOT/"assets").glob("*.js")):
            if script.name != name:
                raw += b"\n;\n"+script.read_bytes()
    if name == "site.css":
        for file in sorted((ROOT/"assets").glob("*.css")):
            if file.name != name:
                raw += b"\n"+file.read_bytes()
    f = Path(name)
    v = f.stem + "-" + hashlib.sha256(raw).hexdigest()[:12] + f.suffix
    (out / "assets" / v).write_bytes(raw)
    return v


def _export(db_path):
    """Call export_data.export with a narrow province-lookup compatibility shim.

    export_data.geo currently looks up ``name.title()`` / ``name.upper()`` in
    PROVINCES, which misses acronym provinces such as DI Yogyakarta and DKI
    Jakarta. The shim only adds temporary lookup aliases and restores them.
    """
    import export_data
    provinces = export_data.PROVINCES
    added = {}
    for name, canonical in list(provinces.items()):
        for variant in (name.title(), name.upper()):
            if variant not in provinces:
                added[variant] = canonical
    provinces.update(added)
    try:
        return export(db_path)
    finally:
        for key in added:
            provinces.pop(key, None)


def _validate_snapshot_path(out_dir, snapshot):
    out_res = out_dir.resolve()
    snap_res = snapshot.resolve()
    if (
        snap_res == out_res
        or out_res in snap_res.parents
        or snap_res in out_res.parents
    ):
        raise ValueError("private snapshot must be outside public output")
    if snapshot.exists() and snapshot.is_dir():
        raise ValueError("--snapshot must be a file path")


def _assert_no_private_snapshot(out_dir, snapshot):
    _validate_snapshot_path(out_dir, snapshot)
    if snapshot.stat().st_mode & 0o077:
        raise ValueError("private snapshot must not be group/world accessible")
    snap_res = snapshot.resolve()
    for f in out_dir.rglob("*"):
        if not f.is_file():
            continue
        if f.resolve() == snap_res:
            raise ValueError("private snapshot found in public output")
        if f.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
            raise ValueError(f"database file in public output: {f}")
        with open(f, "rb") as handle:
            if handle.read(16) == b"SQLite format 3\x00":
                raise ValueError(f"SQLite data in public output: {f}")


if __name__ == "__main__":
    from collections import defaultdict

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument(
        "--snapshot",
        default=None,
        help="Optional private SQLite domain snapshot path outside --out",
    )
    args = ap.parse_args()
    out = Path(args.out)
    snapshot = Path(args.snapshot) if args.snapshot else None
    if out.exists():
        raise FileExistsError(f"output directory already exists: {out}")
    if snapshot is not None:
        try:
            _validate_snapshot_path(out, snapshot)
        except ValueError as exc:
            raise SystemExit(str(exc))
        snapshot.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    today = datetime.now(WIB).date().isoformat()
    data = _export(args.db)
    stamp = (
        day(data["sourceUpdatedAt"])
        + " · "
        + (data["sourceUpdatedAt"] or "")[11:16]
        + " WIB"
    )
    groups = defaultdict(list)
    urls = []
    raw_status = {}
    for i in data["items"]:
        groups[i["latestId"]].append(i)
    from semantic import apply as apply_semantic, source_context, merge_groups, cached as cached_semantic, bind_inputs, verified_previous
    sem_root = Path(args.db).resolve().parent
    sem_context = source_context(sem_root)
    bind_inputs(data["items"],sem_context[0],sem_context[1])
    for group in groups.values():
        group.sort(key=lambda x: x["publishedAt"] or "", reverse=True)
        apply_semantic(group, sem_root, sem_context)
    pre_sizes={uid:len(g) for uid,g in groups.items()}
    groups = merge_groups(groups)
    for uid,group in groups.items():
        if len(group)>pre_sizes.get(uid,0) and (cached_semantic(group,sem_root,canonical=True) is not None or verified_previous(group,sem_root,sem_context,canonical=True) is not None):
            apply_semantic(group,sem_root,sem_context,canonical=True)
        for i in group:
            prepare(i)
            raw_status[id(i)] = i.get("status")
    if sem_context[0]: sem_context[0].close()
    # Validate and write the private snapshot from prepared canonical + alias
    # items before any public output is created.
    if snapshot is not None:
        write_snapshot(data["items"], snapshot)
    for i in data["items"]:
        # D1 starts/events are authoritative; only map status for the UI.
        i["status"] = status(i)
    items = [i for i in data["items"] if i["year"] == 2027 and i["latestId"] == i["id"]]
    if not items:
        raise ValueError("Empty cohort")
    opened = [i for i in items if i["status"] == "open"]
    out.mkdir(parents=True)
    (out / "oprec").mkdir()
    for sub in ("fonts", "legal"):
        shutil.copytree(ROOT / "assets" / sub, out / "assets" / sub)
    css = asset("site.css")
    js = asset("site.js")
    shutil.copyfile(ROOT / "assets/provinces.json", out / "provinces.json")
    (out / "favicon.svg").write_text(
        logo.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
    )
    page("/", "Cari tim", directory(False), "search")
    page("/tersimpan/", "Tersimpan", directory(True), "saved")
    page("/statistik/", "Atlas", atlas(), "atlas")
    page("/tenggat/", "Agenda", calendar_view(), "calendar")
    page(
        "/tentang/",
        "Tentang",
        """<section class="paper about"><h1>Tentang Temu KKN</h1><p>Temu KKN membantu mahasiswa UGM mencari tim KKN-PPM tahun 2027. Temu KKN dikelola secara independen, bukan oleh UGM.</p><h2>Sumber informasi</h2><p>Informasi berasal dari pesan, poster, dan panduan yang dibagikan melalui <a href="https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D">Biro Jodoh KKN-PPM UGM</a>. Pengumuman dari tim yang sama digabung agar lebih mudah dibaca.</p><p>Informasi dapat berubah. Periksa pengumuman asli sebelum mendaftar.</p><h2>Privasi</h2><p>Tim yang kamu simpan, status pendaftaran, dan catatan tersimpan di browser yang kamu gunakan. Tidak perlu membuat akun.</p><p class="map-credit">Peta provinsi: <a href="https://github.com/ardian28/GeoJson-Indonesia-38-Provinsi">data BIG, oleh Ardian Saputra Hasibuan</a> · <a href="/assets/legal/provinces.txt">Lisensi MIT</a>.</p></section>""",
    )
    page(
        "404.html",
        "Tidak ditemukan",
        '<h1>Halaman tidak ditemukan</h1><a href="/">Cari tim</a>',
    )
    for i in data["items"]:
        canonical = next((x for x in groups[i["latestId"]] if x["id"] == i["latestId"]), i)
        detail_item = canonical
        if raw_status.get(id(canonical)) == "verify":
            detail_item = dict(canonical, status="verify")
        page(href(i), detail_item["title"], detail(detail_item), "detail", canonical=href(canonical) if i["id"] != canonical["id"] else None)
        if i["id"] != canonical["id"]:
            src = out / "oprec" / (canonical["id"] + ".ics")
            if src.is_file():
                shutil.copyfile(src, out / "oprec" / (i["id"] + ".ics"))
    canonical_ids = {i["id"] for i in items}
    cohort_items = [i for i in data["items"] if i["year"] == 2027]
    if any(i["latestId"] not in canonical_ids for i in cohort_items):
        raise ValueError("Cohort alias points to missing canonical item")
    aliases = {
        i["id"]: i["latestId"]
        for i in cohort_items
        if i["latestId"] != i["id"]
    }
    if any(target not in canonical_ids for target in aliases.values()):
        raise ValueError("Alias target missing from cohort")
    # Public index is an allowlist, not a dump of the extraction schema.
    fields = {
        "id", "latestId", "title", "location", "province", "region", "roles",
        "theme", "profileSummary", "programPlans", "period", "year", "kind",
        "kindLabel", "deadline", "deadlineAt", "starts", "events", "status", "recruitmentMode", "scheduleNote",
        "daysLeft", "publishedAt", "hasLink", "applyUrl", "guideUrl",
        "programs", "excludedPrograms", "requiredPrograms", "preferredPrograms",
        "mentionedPrograms", "clusters", "mentionedClusters", "allPrograms",
        "guideMethod", "guidePages", "guideAnalyzed", "hasPoster", "hermes",
        "topics", "repeatCount", "search",
    }
    rows = []
    for i in items:
        row = {k: v for k, v in i.items() if k in fields}
        row["contacts"] = public_contacts(i.get("contacts"))
        row["eligibilityRules"] = [
            {k: v for k, v in rule.items() if k in {"scope", "target", "rule", "order"}}
            for rule in i.get("eligibilityRules", []) if isinstance(rule, dict)
        ]
        rows.append(row)
    history = [
        {
            k: i[k]
            for k in [
                "id",
                "latestId",
                "publishedAt",
                "deadline",
                "title",
                "province",
                "kindLabel",
            ]
        }
        for i in data["items"]
        if i["year"] == 2027
    ]
    assert len(history) == sum(i["repeatCount"] for i in items)
    (out / "history.json").write_text(
        json.dumps(history, ensure_ascii=False, separators=(",", ":"))
    )
    (out / "data.json").write_text(
        json.dumps(
            dict(items=rows, aliases=aliases, generatedAt=data["generatedAt"]),
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    (out / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: " + BASE + "/sitemap.xml\n"
    )
    (out / "sitemap.xml").write_text(
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join("<url><loc>" + u + "</loc></url>" for u in urls)
        + "</urlset>"
    )
    sig = hashlib.sha256()
    for f in sorted(out.rglob("*")):
        if f.is_file():
            sig.update(f.relative_to(out).as_posix().encode() + b"\0" + f.read_bytes())
    meta = dict(
        ok=True,
        total=sum(i["year"] == 2027 for i in data["items"]),
        entries=len(items),
        open=len(opened),
        archivedDetails=len(data["items"]),
        generatedAt=data["generatedAt"],
        sourceUpdatedAt=data["sourceUpdatedAt"],
        hash=sig.hexdigest()[:16],
        quality=dict(
            fullProfiles=sum(i.get("semanticStatus")=="model" for i in items),
            identityOnly=sum(i.get("semanticStatus")=="identity" for i in items),
            provisionalProfiles=sum(i.get("semanticStatus")=="provisional" for i in items),
            localFallback=sum(i.get("semanticStatus","local")=="local" for i in items),
            unnamed=sum(i["title"].startswith("KKN · ") or i["title"]=="Nama tim belum diketahui" for i in items),
            deadlineUnknown=sum(i.get("status")=="unknown" for i in items),
        ),
    )
    for f in ["healthz", "release.json"]:
        (out / f).write_text(json.dumps(meta))
    if snapshot is not None:
        _assert_no_private_snapshot(out, snapshot)
    print(meta)
