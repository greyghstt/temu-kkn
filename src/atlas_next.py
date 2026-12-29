"""Atlas view: observed 2027 recruitment infographic.

Public projection only. The page is a static shell; assets/atlas.js renders
the map, recruitment indicators, academic needs, roles and paginated history
from data.json, history.json and provinces.json. Official UGM 2026 context is
kept in a separate labelled section and is never mixed with observed 2027
counts.
"""


def _option(e, key, label, values, first):
    vals = sorted({str(v) for v in values if v})
    return (
        f'<label>{e(label)}<select id="{e(key)}">'
        f'<option value="">{e(first)}</option>'
        + "".join(f'<option value="{e(v)}">{e(v)}</option>' for v in vals)
        + "</select></label>"
    )


def render(ctx):
    e = ctx["e"]
    items = ctx.get("items") or []
    stamp = ctx.get("stamp") or ""
    option = ctx.get("option")
    if not callable(option):
        option = lambda k, label, values, first=None: _option(
            e, k, label, values, first or "Semua"
        )
    periods = [str(i.get("period")) for i in items if i.get("period")]
    provinces = [i.get("province") or "Belum terpetakan" for i in items]
    period_select = option("period", "Periode", periods, "Semua periode")
    province_select = option(
        "province", "Provinsi", provinces, "Seluruh Indonesia"
    )
    return f"""<div class="heading atlasHead">
 <div class="atlasHeadMain">
  <h1>Atlas KKN 2027</h1>
  <p class="atlasLede">Sebaran lokasi, periode pelaksanaan, dan kebutuhan tim.</p>
 </div>
 <div class="atlasHeadMeta"><span>Diperbarui {e(stamp)}</span></div>
</div>
<div class="atlasControls">
 <div class="mapfilters">{period_select}{province_select}</div>
 <div id="statuses" class="statuses" role="group" aria-label="Status rekrutmen"></div>
</div>
<div id="metrics" class="atlasMetrics" aria-label="Ringkasan rekrutmen"></div>
<p id="atlasContext" class="atlasContext"></p>
<section class="geo atlasGeo" aria-label="Peta sebaran tim per provinsi">
 <div class="mapbox">
  <div class="maptitle"><div><h2>Sebaran tim KKN</h2><p class="mapSub">Pilih provinsi untuk melihat tim dan peluang yang tersedia.</p></div><button id="clearMap" type="button">Seluruh Indonesia</button></div>
  <div id="map" class="atlasMap" role="region" aria-label="Peta interaktif provinsi"><p class="mapFallback">Peta interaktif memerlukan JavaScript. Daftar provinsi tetap tersedia di direktori.</p></div>
  <div id="legend" class="atlasLegend"></div>
 </div>
 <aside class="atlasSide" aria-label="Panel provinsi dan peringkat">
  <div id="provincePanel" class="provincePanel" aria-live="polite"></div>
  <div class="rankingHead"><h2>Provinsi teratas</h2><span>tim terdata</span></div>
  <div id="ranking" class="atlasRanking"></div>
 </aside>
</section>
<div id="atlasActions" class="atlasActions">
 <a id="atlasResults" href="/">Lihat tim di direktori</a>

</div>
<section class="atlasPeriods" aria-labelledby="periodTitle">
 <div class="periodHead"><div><h2 id="periodTitle">Periode KKN-PPM 2027</h2><p>Rentang pelaksanaan yang diumumkan UGM, bukan tanggal rekrutmen tim.</p></div><a href="https://kkn.ugm.ac.id/2026/12/14/input-data-usulan-calon-tema-dan-lokasi-kkn-ppm-ugm-tahun-2027-sampai-tanggal-9-januari-2027/" target="_blank" rel="noopener noreferrer">Sumber UGM ↗</a></div>
 <div id="periodOverview" class="periodOverview"></div>
 <p id="periodUnknown" class="periodUnknown"></p>
</section>
<section id="breakdown" class="atlasBreakdown" aria-label="Statistik rekrutmen dan kebutuhan tim"></section>
<section id="atlasSchedule" class="atlasSchedule" aria-labelledby="atlasScheduleTitle"><div id="scheduleStats"></div></section>
<details id="official" class="officialDetails"><summary>Referensi pelaksanaan KKN UGM periode II 2026</summary><section class="officialContext" aria-labelledby="officialTitle">
 <div>
  <small>Konteks resmi UGM · Periode II 2026</small>
  <h2 id="officialTitle">Pengabdian di 32 provinsi</h2>
  <p><strong>8.178</strong> mahasiswa</p>
  <p class="officialNote">Data resmi periode II 2026.</p>
  <a href="https://ugm.ac.id/id/berita/dari-aceh-hingga-papua-ugm-terjunkan-8-178-mahasiswa-kkn-mengabdi-ke-masyarakat/" target="_blank" rel="noopener noreferrer nofollow">Laporan resmi UGM, 20 Juni 2026 ↗</a>
 </div>
 <dl><dt>Unit lokasi</dt><dd>298</dd><dt>Kecamatan</dt><dd>274</dd><dt>Kabupaten/kota</dt><dd>132</dd></dl>
</section></details>
<details class="atlasArchive"><summary>Arsip pengumuman 2027</summary><section id="history" class="atlasHistory" aria-labelledby="historyTitle">
 <div class="historyHead"><div><h2 id="historyTitle">Riwayat pengumuman 2027</h2></div></div>
 <div class="historyTools">
  <label class="histSearch">Cari riwayat<input id="find" type="search" placeholder="Nama tim, provinsi, jenis" autocomplete="off"></label>
  <label class="histField">Jenis<select id="histKind"><option value="">Semua jenis</option></select></label>
  <label class="histField">Tanggal terbit<input id="histDate" type="date"></label>
  <label class="tick"><input type="checkbox" id="reposts"> Sertakan unggahan ulang</label>
  <strong id="found" aria-live="polite"></strong>
 </div>
 <div id="archive"></div>
 <button id="archiveMore" class="archiveMore" type="button" hidden>Tampilkan lagi</button>
</section></details>
"""
