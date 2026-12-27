"""Static 2027 directory. No private material crosses the build boundary."""

from cohort import prepare, CATALOG
from export_data import export, WIB
from pathlib import Path
from datetime import datetime, date, timezone
import argparse, hashlib, json, html, re, shutil, calendar
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
import os
BASE = os.environ.get("KKN_BASE","https://kkn.example.org").rstrip("/")
months = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
labels = dict(
    open="Dibuka", future="Segera buka", closed="Ditutup", unknown="Cek jadwal"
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
)


def icon(k):
    return f'<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="{icons[k]}"/></svg>'


def e(s):
    return html.escape(str(s or ""))


def day(s):
    if not s:
        return "Belum tercantum"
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
    if i["status"] == "closed":
        return "closed"
    if (
        i["starts"]
        and i["starts"] > today
        and i["kind"] in ("recruitment", "extension", "initiator")
    ):
        return "future"
    return "open" if i["status"] == "open" else "unknown"


def save(i):
    return f'<button class="save" data-id="{i["latestId"]}" aria-label="Simpan {e(i["title"])}" aria-pressed="false">{icon("save")}</button>'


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
        or "Lokasi belum tertera"
    )


def card(i):
    return f'<article class="entry"><a class="team" href="{href(i)}">{e(i["title"])}</a><small>{e(place(i))}</small><small>{day(i["deadline"])}</small>{save(i)}</article>'


def page(route, title, main, view=""):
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
    canon = BASE + route if route != "404.html" else BASE + "/404.html"
    if route != "404.html":
        urls.append(canon)
    target.write_text(
        f'''<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} · Temu KKN</title><meta name="description" content="Cari tim KKN-PPM UGM 2027, telusuri lokasi, persyaratan dan jadwal rekrutmen."><link rel="canonical" href="{canon}"><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/assets/{css}"><script defer src="/assets/{js}"></script></head><body data-view="{view}"><a class="skip" href="#content">Ke isi utama</a><header><div class="wrap top"><a class="brand" href="/">{logo}Temu KKN</a><nav>{nav}</nav><span class="edition">UGM <b>2027</b></span></div></header><main class="wrap" id="content">{main}</main><footer class="wrap"><span>Independen · Ekstraksi otomatis · Bukan situs resmi UGM</span><a href="/tentang/">Data dan sumber</a></footer><div role="status" id="toast"></div></body></html>'''
    )


def option(k, label, values, first=None):
    return (
        f'<label>{label}<select id="{k}"><option value="">{first or "Semua"}</option>'
        + "".join(f"<option>{e(v)}</option>" for v in sorted(set(values)) if v)
        + "</select></label>"
    )


def filters():
    return f"""<dialog id="filters" aria-labelledby="fh"><div class="dialogHead"><h2 id="fh">Filter tim</h2><button data-close aria-label="Tutup">×</button></div><div class="scroll">
 <label>Program studi<input id="prodi" list="programs" placeholder="Contoh: ELINS" type="search"></label><datalist id="programs">{"".join(f'<option value="{e(x["name"])}" data-faculty="{e(x["faculty"])}" data-aliases="{e("|".join(x["aliases"]))}">{e(", ".join(x["aliases"]))}</option>' for x in CATALOG)}</datalist>
 {option("period","Periode",[str(i["period"]) for i in items if i["period"]])}
 {option("faculty","Fakultas atau sekolah",[x["faculty"] for x in CATALOG])}
 <label>Kecocokan prodi<select id="fit"><option value="">Semua kecocokan</option><option value="explicit">Prodi disebut</option><option value="preferred">Diutamakan</option><option value="all">Semua prodi</option><option value="unknown">Belum jelas</option><option value="excluded">Dikecualikan</option></select></label>
 <label class="tick"><input type="checkbox" id="exact"> Hanya yang menyebut prodi ini</label>
 {option("cluster", "Klaster", [v for i in items for v in i["clusters"]])}
 {option("role", "Divisi", [v for i in items for v in i["roles"]])}
 <label>Kota, kabupaten, atau desa<input type="search" id="area" placeholder="Contoh: Tabanan"></label>
 {option("region", "Wilayah", [i["region"] or "" for i in items])}
 {option("kind", "Jenis pengumuman", [i["kindLabel"] for i in items])}
 {option("range", "Tenggat", ["Hari ini", "3 hari", "7 hari"])}
 {option("topic", "Isi panduan", [v for i in items for v in i["topics"]])}
 {"".join(f'<label class="tick"><input id="{k}" type="checkbox"> {v}</label>' for k, v in [("apply", "Ada tautan daftar"), ("poster", "Ada kutipan poster"), ("guide", "Ada panduan"), ("read", "Ada kutipan panduan"), ("ai", "Kutipan")])}</div>
 <div class="dialogFoot"><button id="reset">Reset</button><button class="primary" id="done" data-close>Tampilkan hasil</button></div></dialog>"""


def toolbar():
    return f"""<div class="toolbar"><label class="search">{icon("search")}<input type="search" id="q" aria-label="Cari tim" placeholder="Cari tim, prodi, atau daerah"></label>
 {option("province", "Provinsi", [i["province"] or "Belum terpetakan" for i in items], "Semua provinsi")}
 <button id="quickProdi">Prodi</button><button id="toggle">{icon("filter")} Filter</button></div>
 <div id="chips"></div><div class="statuses" id="statuses"></div>{filters()}"""


def directory(saved):
    tracker = (
        '<label class="tracker">Status saya <select id="stage"><option value="">Semua status</option></select></label>'
        if saved
        else ""
    )
    intro = "Tersimpan" if saved else "Temukan tim KKN-mu"
    count_today = sum(i["deadline"] == today for i in opened)
    context = f'{len(opened)} dibuka · <a href="/tenggat/">{count_today} berakhir hari ini</a>'
    art = '<svg class="terrain" viewBox="0 0 440 100" fill="none" stroke="currentColor" aria-hidden="true">' + ''.join(f'<path d="M-10 {x*6+5} C100 {x*6+65} 155 {-130+x*10} 260 {x*9-48} S370 {155-x*3} 460 {x*7-35}"/>' for x in range(20)) + '</svg>' 
    return f"""<div class="heading mast">{"" if saved else art}<h1>{intro}</h1><small>{"Di browser ini" if saved else context}</small></div>{toolbar()}
 {tracker}<div id="compare"></div><div class="split"><section id="matches"><div class="sort"><b id="count" aria-live="polite">KKN 2027</b><select id="sort" aria-label="Urutkan"><option value="">Tenggat terdekat</option><option value="new">Terbaru</option><option value="name">Nama A–Z</option></select></div>
 <div id="list">{"" if saved else "".join(map(card, opened))}</div><button id="more" hidden>Tampilkan lagi</button></section>
 <section id="preview" aria-label="Detail tim"></section></div>"""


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


from profile import detail as render_detail

def detail(i):
    return render_detail(i, globals())

def atlas():
    return f"""<div class="heading"><h1>Atlas KKN 2027</h1><small>Arsip rekrutmen · {stamp}</small></div>
 <div class="mapfilters">{option("period", "Periode", [str(i["period"]) for i in items if i["period"]], "Semua periode")}{option("province", "Provinsi", [i["province"] or "Belum terpetakan" for i in items], "Seluruh Indonesia")}</div>
 <div id="statuses" class="statuses"></div><div id="metrics"></div>
 <section class="geo"><div class="mapbox"><div class="maptitle"><h2>Sebaran tim</h2><button id="clearMap">Seluruh Indonesia</button></div>
 <div id="map"></div><small id="legend">Luas lingkaran menunjukkan jumlah kelompok.</small></div><div id="ranking"></div></section>
 <div id="atlasActions"><a id="atlasResults" href="/">Lihat tim</a><a href="#history">Riwayat</a><a href="#official">KKN UGM</a></div>
 <section id="breakdown"></section>
 <section id="official"><div><small>UGM · Periode II 2026</small><h2>Pengabdian di 32 provinsi</h2>
 <p><strong>8.178</strong> mahasiswa</p>
 <a href="https://ugm.ac.id/id/berita/dari-aceh-hingga-papua-ugm-terjunkan-8-178-mahasiswa-kkn-mengabdi-ke-masyarakat/" rel="noopener noreferrer">Laporan resmi UGM, 20 Juni 2026 ↗</a></div>
 <dl><dt>Unit lokasi</dt><dd>298</dd><dt>Kecamatan</dt><dd>274</dd><dt>Kabupaten/kota</dt><dd>132</dd></dl></section><section id="history"><h2>Riwayat pengumuman</h2><div class="historyTools"><input id="find" type="search" aria-label="Cari riwayat" placeholder="Cari tim atau provinsi"><label class="tick"><input type="checkbox" id="reposts"> Sertakan unggahan ulang</label><strong id="found" aria-live="polite"></strong></div><small>Terbit · Tim · Provinsi · Status terkini · Tenggat unggahan</small><div id="archive"></div></section>
 <small>Kelompok dihitung dari tautan rekrutmen dan pengumuman berulang. Waktu buka hanya dari tanggal eksplisit. <a href="/tentang/">Metode dan batas peta</a></small>"""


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


if __name__ == "__main__":
    from collections import defaultdict

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--db", default=str(ROOT / "engine/data/radar.sqlite")
    )
    args = ap.parse_args()
    out = Path(args.out)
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
    utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    today = datetime.now(WIB).date().isoformat()
    data = export(args.db)
    stamp = (
        day(data["sourceUpdatedAt"])
        + " · "
        + (data["sourceUpdatedAt"] or "")[11:16]
        + " WIB"
    )
    groups = defaultdict(list)
    urls = []
    for i in data["items"]:
        prepare(i)
        i["starts"] = opening(i)
        i["status"] = status(i)
        groups[i["latestId"]].append(i)
    for group in groups.values():
        group.sort(key=lambda x: x["publishedAt"] or "", reverse=True)
    items = [i for i in data["items"] if i["year"] == 2027 and i["latestId"] == i["id"]]
    if not items:
        raise ValueError("Empty cohort")
    opened = [i for i in items if i["status"] == "open"]
    page("/", "Cari tim KKN UGM 2027", directory(False), "search")
    page("/tersimpan/", "Tersimpan", directory(True), "saved")
    page("/statistik/", "Atlas KKN 2027", atlas(), "atlas")
    page("/tenggat/", "Agenda", calendar_view(), "calendar")
    page(
        "/tentang/",
        "Sumber",
        f"""<section class="paper about"><h1>Data dan sumber</h1><p>Temu KKN adalah direktori independen dari pengumuman <a href="https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D">Biro Jodoh KKN-PPM UGM</a>. Bukan situs resmi UGM.</p><h2>Cakupan</h2><p>Direktori dan atlas memuat angkatan 2027 yang teridentifikasi dari arsip. Pengumuman berulang dikelompokkan. Tanggal, persyaratan, dan lokasi diekstrak otomatis. Jam kosong perlu dikonfirmasi. Kutipan dapat berasal dari OCR atau transkripsi visual. Periksa panduan asli sebelum mendaftar.</p><p>Peta menunjukkan provinsi, bukan koordinat desa. Batas disederhanakan dari <a href="https://github.com/ardian28/GeoJson-Indonesia-38-Provinsi">Ardian Saputra Hasibuan, sumber BIG</a> · <a href="/assets/legal/provinces.txt">Lisensi MIT</a>.</p><h2>Privasi</h2><p>Tim dan status lamaran tersimpan di browser ini. Mengubah status tidak mengirim formulir. Sampaikan koreksi kepada pengelola saluran sumber.</p></section>""",
    )
    page(
        "404.html",
        "Tidak ditemukan",
        '<h1>Halaman tidak ditemukan</h1><a href="/">Cari tim</a>',
    )
    for i in data["items"]:
        page(href(i), i["title"], detail(i), "detail")
    aliases = {
        i["id"]: i["latestId"] for i in data["items"] if i["latestId"] != i["id"]
    }
    rows = [
        {
            k: v
            for k, v in i.items()
            if k
            not in {"body", "posterFacts", "links", "sourceUrl", "guideFacts", "team", "deadlineRaw"}
        }
        for i in items
    ]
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
    )
    for f in ["healthz", "release.json"]:
        (out / f).write_text(json.dumps(meta))
    print(meta)
