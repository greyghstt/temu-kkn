"""Markup for the /tersimpan/ decision dashboard.

Integration hook for D2c (src/build_site.py): replace the legacy Saved branch
inside ``directory(saved)`` with::

    if saved:
        from saved_view import render as render_saved
        return render_saved(globals())

The shared IDs (#q #province #prodi #programs #filters #toggle #chips
#statuses #matches #count #sort #list #more #compare #stage) stay intact.
"""


def render(ctx):
    e = ctx["e"]
    icon = ctx["icon"]
    CATALOG = ctx["CATALOG"]
    items = ctx["items"]
    option = ctx["option"]
    field = ctx["field"]
    datalist = "".join(
        f'<option value="{e(x["name"])}" data-faculty="{e(x["faculty"])}" '
        f'data-degree="{e(x["degree"])}" data-aliases="{e("|".join(x["aliases"]))}">'
        f'{e(", ".join(x["aliases"]))}</option>'
        for x in CATALOG
    )
    provinces = [i["province"] or "Belum terpetakan" for i in items]
    return f"""<div class="heading mast saved-heading">
 <div><h1>Tersimpan</h1></div>
 <small class="saved-privacy">Disimpan di browser ini</small>
</div>
<div class="saved-dashboard">
 <section class="saved-summary" id="savedSummary" aria-label="Ringkasan tersimpan"></section>
 <div class="saved-controls">
  <div class="toolbar">
   <label class="search">{icon("search")}<input type="search" id="q" aria-label="Cari tim tersimpan" placeholder="Cari tim, prodi, atau daerah"></label>
   {field("province", "Provinsi", provinces, "Semua provinsi")}
   <label class="field field-prodi"><span>Program studi</span><input id="prodi" list="programs" placeholder="Cari prodi" type="search" autocomplete="off"></label>
   <button type="button" id="toggle" aria-haspopup="dialog" aria-controls="filters">{icon("filter")} Filter</button>
  </div>
  <datalist id="programs">{datalist}</datalist>
  <div id="chips"></div>
  <div class="statuses" id="statuses" role="group" aria-label="Status rekrutmen"></div>
  <div class="saved-controls-row">
   <label class="tracker">Status lamaran <select id="stage"><option value="">Semua status</option></select></label>
  </div>
 </div>
 <div id="compare" class="comparison"></div>
 <section id="matches" class="saved-matches">
  <div class="sort"><b id="count" aria-live="polite">Tim tersimpan</b><label>Urutkan <select id="sort" aria-label="Urutkan"><option value="">Paling relevan</option><option value="relevance">Kecocokan prodi</option><option value="deadline">Tenggat terdekat</option><option value="new">Terbaru</option><option value="name">Nama A–Z</option></select></label></div>
  <div id="list" class="saved-grid"></div>
  <button type="button" id="more" hidden>Tampilkan lagi</button>
 </section>
 <section id="savedOrphans" class="saved-orphans" aria-label="Tim arsip" hidden></section>
 <noscript><p class="saved-noscript">Tersimpan membutuhkan JavaScript dan penyimpanan browser.</p></noscript>
 <dialog id="filters" class="filter-dialog" aria-labelledby="fh">
  <div class="dialogHead"><h2 id="fh">Filter lanjutan</h2><button type="button" data-close aria-label="Tutup">×</button></div>
  <div class="scroll">
   <fieldset class="filter-group"><legend>Akademik</legend>
    {option("faculty", "Fakultas atau sekolah", [x["faculty"] for x in CATALOG])}
    {option("cluster", "Klaster", ["Agro", "Medika", "Saintek", "Soshum"])}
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
    {option("topic", "Isi panduan", [v for i in items for v in i["topics"]])}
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
 </dialog>
</div>"""
