"use strict";
const $ = (s) => document.querySelector(s),
  all = (s) => Array.from(document.querySelectorAll(s));
const view = document.body.dataset.view,
  atlas = view === "atlas",
  saved = view === "saved";
const key = "indeks-kkn-tersimpan",
  progress = "indeks-kkn-status",
  params = new URLSearchParams(location.search);
const states = {
  open: "Dibuka",
  future: "Segera buka",
  unknown: "Cek jadwal",
  closed: "Ditutup",
  all: "Semua",
};
const stages = [
  "Dipertimbangkan",
  "Siapkan berkas",
  "Sudah daftar",
  "Wawancara",
  "Diterima",
  "Tidak lanjut",
];
const text = (s) =>
  String(s || "")
    .normalize("NFKC")
    .toLowerCase()
    .trim();
const day = (s) =>
  s
    ? new Intl.DateTimeFormat("id-ID", {
        day: "numeric",
        month: "short",
        timeZone: "Asia/Jakarta",
      }).format(new Date(s))
    : "Cek jadwal";
const path = (i) => "/oprec/" + i.id + "/";
const node = (tag, cls = "", s) => {
  let a = document.createElement(tag);
  if (cls) a.className = cls;
  if (s != null) a.textContent = s;
  return a;
};
const link = (s, url, cls) => {
  let a = node("a", cls, s);
  a.href = url;
  return a;
};
const btn = (s, fn, cls) => {
  let b = node("button", cls, s);
  b.onclick = fn;
  return b;
};
function read(k, f) {
  try {
    let v = JSON.parse(localStorage.getItem(k));
    return v && typeof v === "object" && Array.isArray(v) === Array.isArray(f)
      ? v
      : f;
  } catch {
    return f;
  }
}
let timer;
function notice(s) {
  $("#toast").textContent = s;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").textContent = ""), 2300);
}
function store(k, v) {
  try {
    localStorage.setItem(k, JSON.stringify(v));
    return true;
  } catch {
    notice("Browser tidak mengizinkan penyimpanan");
    return false;
  }
}
let items = [],
  aliases = {},
  selection = params.get("tim"),
  request = 0,
  limit = 25,
  geometry = [];
let tab = params.get("status") || (atlas || saved ? "all" : "open");
if (!Object.hasOwn(states, tab)) tab = "all";
const canonical = (x) => (Object.hasOwn(aliases, x) ? aliases[x] : x);
const ids = () => new Set(read(key, []).map(canonical));
function paint() {
  const bag = ids();
  for (const b of all(".save")) {
    const on = bag.has(canonical(b.dataset.id));
    b.setAttribute("aria-pressed", on);
    b.title = on ? "Hapus dari tersimpan" : "Simpan tim";
  }
}
const bookmark = document.querySelector("nav a:last-child svg");
function saveButton(i) {
  const b = node("button", "save");
  b.dataset.id = i.id;
  b.setAttribute("aria-label", "Simpan " + i.title);
  b.append(bookmark.cloneNode(true));
  return b;
}
function update() {
  if (saved && items.length) render();
  paint();
}
window.addEventListener("storage", update);
window.addEventListener("pageshow", update);
document.addEventListener("click", async (ev) => {
  const b = ev.target.closest(".save");
  if (b) {
    let bag = ids(),
      id = canonical(b.dataset.id),
      had = bag.has(id);
    had ? bag.delete(id) : bag.add(id);
    if (store(key, [...bag]))
      notice(had ? "Dihapus dari tersimpan" : "Tim disimpan");
    update();
    return;
  }
  if (ev.target.closest(".share")) {
    const href =
      location.origin +
      "/oprec/" +
      ev.target.closest(".paper").dataset.team +
      "/";
    try {
      await navigator.clipboard.writeText(href);
      notice("Tautan disalin");
    } catch {
      prompt("Salin tautan", href);
    }
  }
  const a = ev.target.closest(".switch a");
  if (a) {
    ev.preventDefault();
    const target = a.closest(".paper").querySelector(a.hash);
    if (!target) return;
    if (target.tagName === "DETAILS") target.open = true;
    target.scrollIntoView({ block: "start" });
    if (view === "detail") history.replaceState(null, "", a.hash);
  }
});
paint();
function expiry() {
  for (const event of all(".event[data-expiry]"))
    if (Date.parse(event.dataset.expiry) <= Date.now()) {
      const add = event.querySelector("[download]");
      if (add) add.replaceWith(node("small", "", "Ditutup"));
    }
  for (const box of all("[data-start-date]")) {
    if (
      Date.now() >= Date.parse(box.dataset.startDate + "T00:00:00+07:00") &&
      box.querySelector(".due b")?.textContent === "Segera buka"
    ) {
      box.querySelector(".due b").textContent = "Periksa pembukaan";
    }
  }
  for (const box of all("[data-until]"))
    if (
      Date.parse(box.dataset.until) <= Date.now() &&
      box.querySelector(".due")
    ) {
      if (
        ["Dibuka", "Periksa pembukaan", "Segera buka"].includes(
          box.querySelector(".due b").textContent,
        )
      ) {
        box.querySelector(".due b").textContent = "Ditutup";
        box.querySelectorAll("a.primary,[download]").forEach((a) => a.remove());
      }
    }
  const today = Math.floor((Date.now() + 25200000) / 86400000);
  let dirty = false;
  for (const i of items) {
    const old = i.status;
    if (
      i.deadline &&
      i.daysLeft !== Math.floor(Date.parse(i.deadline) / 86400000) - today
    )
      dirty = true;
    if (i.deadline)
      i.daysLeft = Math.floor(Date.parse(i.deadline) / 86400000) - today;
    if (i.status === "future" && Date.parse(i.starts) / 86400000 <= today)
      i.status = i.deadline ? "open" : "unknown";
    if (
      i.status === "open" &&
      (i.daysLeft < 0 || Date.parse(i.deadlineAt) <= Date.now())
    )
      i.status = "closed";
    if (old !== i.status) dirty = true;
  }
  return dirty;
}
expiry();
setInterval(() => {
  if (expiry() && $("#statuses")) render();
}, 30000);
if (view === "detail" && document.referrer) {
  const ref = new URL(document.referrer);
  if (
    ref.origin === location.origin &&
    ["/", "/tersimpan/", "/statistik/", "/tenggat/"].includes(ref.pathname)
  ) {
    $(".back").href = ref.href;
    $(".back").textContent = "← Kembali";
  }
}
const names = atlas
  ? ["period", "province"]
  : [
      "q",
      "period",
      "province",
      "area",
      "region",
      "role",
      "prodi",
      "faculty",
      "fit",
      "exact",
      "cluster",
      "kind",
      "range",
      "poster",
      "guide",
      "read",
      "apply",
      "ai",
      "topic",
      "sort",
      ...(saved ? ["stage"] : []),
    ];
const field = (k) => document.getElementById(k);
const val = (k) => {
  const f = field(k);
  return f ? (f.type === "checkbox" ? f.checked : f.value) : "";
};
function set(k, v) {
  const a = field(k);
  if (!a) return;
  if (a.type === "checkbox") a.checked = !!v;
  else a.value = v || "";
}
const options = new Map();
for (const o of Array.from($("#programs")?.options || [])) {
  for (const name of [o.value, ...(o.dataset.aliases || "").split("|")])
    if (name) options.set(text(name), o);
}
const programOption = (q) => options.get(text(q));
const programFaculty = (p) => programOption(p)?.dataset.faculty || "";
function matches(i, v) {
  if (v.period && String(i.period) !== v.period) return false;
  if (v.province && (i.province || "Belum terpetakan") !== v.province)
    return false;
  if (atlas) return true;
  if (
    v.q &&
    !text(v.q)
      .split(/\s+/)
      .every(
        (w) =>
          i.search.includes(w) ||
          (w === "elins" && i.search.includes("elektronika dan instrumentasi")),
      )
  )
    return false;
  const programs = i.programs || [],
    preferred = i.preferredPrograms || [],
    excluded = i.excludedPrograms || [],
    allPrograms = !!i.allPrograms;
  let hit = null;
  if ((v.prodi || "").trim()) {
    const opt = programOption(v.prodi);
    const t = opt
      ? text(opt.value)
      : text(v.prodi) === "elins"
        ? "elektronika dan instrumentasi"
        : text(v.prodi);
    const known = !!opt;
    hit = (p) => (known ? text(p) === t : text(p).includes(t));
    if (
      !v.fit &&
      (excluded.some(hit) || !(programs.some(hit) || (!v.exact && allPrograms)))
    )
      return false;
  }
  if (v.faculty) {
    const fac = text(v.faculty);
    const inFac = (p) => text(programFaculty(p)) === fac;
    if (!allPrograms && !programs.some(inFac) && !preferred.some(inFac))
      return false;
  }
  if (v.fit) {
    const hasProdi = !!hit;
    const inList = (list) => (hasProdi ? list.some(hit) : list.length > 0);
    if (v.fit === "explicit") {
      if (!inList(programs)) return false;
    } else if (v.fit === "preferred") {
      if (!inList(preferred)) return false;
    } else if (v.fit === "all") {
      if (!allPrograms || (hasProdi && excluded.some(hit))) return false;
    } else if (v.fit === "unknown") {
      if (
        hasProdi
          ? programs.some(hit) ||
            preferred.some(hit) ||
            excluded.some(hit) ||
            allPrograms
          : programs.length ||
            preferred.length ||
            excluded.length ||
            allPrograms
      )
        return false;
    } else if (v.fit === "excluded") {
      if (!inList(excluded)) return false;
    }
  }
  return (
    (!v.exact || (hit ? programs.some(hit) : programs.length > 0)) &&
    (!v.area ||
      text([i.location, i.province].join(" ")).includes(text(v.area))) &&
    (!v.region || v.region === i.region) &&
    (!v.role || i.roles.includes(v.role)) &&
    (!v.cluster || i.clusters.includes(v.cluster)) &&
    (!v.kind || i.kindLabel === v.kind) &&
    (!v.topic || i.topics.includes(v.topic)) &&
    (!v.range ||
      (i.status === "open" && i.daysLeft <= (parseInt(v.range) || 0))) &&
    (!v.poster || i.hasPoster) &&
    (!v.guide || i.guideUrl) &&
    (!v.read || i.guideAnalyzed) &&
    (!v.ai || i.hermes) &&
    (!v.apply || i.applyUrl)
  );
}
function sync() {
  const query = new URLSearchParams();
  for (const k of names)
    if (!["q","area","stage","find"].includes(k) && val(k)) query.set(k, val(k) === true ? "1" : val(k));
  query.set("status", tab);
  if (selection && !atlas && !matchMedia("(max-width:820px)").matches)
    query.set("tim", selection);
  if (location.search !== "?" + query)
    history.replaceState(null, "", "?" + query);
}
function change() {
  selection = null;
  limit = 25;
  render();
}
function reset() {
  for (const k of names) set(k, "");
  change();
}
function entry(i) {
  const r = node("article", "entry"),
    a = link(i.title, path(i), "team");
  const loc = [
    i.location,
    i.province && !text(i.location).includes(text(i.province))
      ? i.province
      : "",
  ]
    .filter(Boolean)
    .join(", ");
  const meta = node("div", "rowmeta");
  const time = node(
    "span",
    i.status === "open" && i.daysLeft < 2 ? "urgent" : "",
    i.status === "open"
      ? i.daysLeft === 0
        ? "Hari ini"
        : i.daysLeft === 1
          ? "Besok"
          : day(i.deadline)
      : i.status === "future"
        ? "Mulai " + day(i.starts)
        : i.status === "closed" && i.deadline
          ? "Tutup " + day(i.deadline)
          : states[i.status],
  );
  meta.append(time);
  if (i.allPrograms) meta.append(node("span", "", "Semua prodi"));
  else if (i.clusters.length)
    meta.append(
      node(
        "span",
        "",
        i.clusters.length === 4 ? "Semua klaster" : i.clusters.join(" · "),
      ),
    );
  if (i.guideUrl) meta.append(node("span", "", "Panduan"));
  r.append(
    a,
    saveButton(i),
    node("small", "", loc || "Lokasi belum tertera"),
    meta,
  );
  if (saved) {
    const stage = node("select", "stage");
    for (const t of stages) stage.add(new Option(t, t));
    stage.setAttribute("aria-label", "Status " + i.title);
    const local = stageMap;
    stage.value = local[i.id] || stages[0];
    stage.onchange = () => {
      if (store(progress, { ...stageMap, [i.id]: stage.value })) {
        notice("Status disimpan di browser ini");
        stageMap[i.id] = stage.value;
        if (val("stage")) render();
        else {
          const open = $("#compare details")?.open;
          compare(visibleSaved);
          if (open && $("#compare details")) $("#compare details").open = true;
        }
      } else stage.value = local[i.id] || stages[0];
    };
    r.append(stage);
  }
  a.onclick = (ev) => {
    if (ev.detail === 0 || ev.altKey) return;
    if (
      matchMedia("(max-width: 820px)").matches ||
      ev.ctrlKey ||
      ev.metaKey ||
      ev.shiftKey
    )
      return;
    ev.preventDefault();
    selection = i.id;
    sync();
    preview(i);
    highlight();
  };
  r.dataset.row = i.id;
  return r;
}
function highlight() {
  for (const r of all("[data-row]"))
    r.classList.toggle("selected", r.dataset.row === selection);
}
const cache = new Map();
async function preview(i) {
  const box = $("#preview"),
    token = ++request;
  if (!i || matchMedia("(max-width:820px)").matches) {
    box.replaceChildren();
    delete box.dataset.id;
    return;
  }
  if (box.dataset.id === i.id && box.querySelector(".paper")) return;
  box.dataset.id = i.id;
  box.replaceChildren(node("p", "loading", "Memuat profil…"));
  try {
    if (!cache.has(i.id)) {
      const response = await fetch(path(i));
      if (!response.ok) throw Error();
      const doc = new DOMParser().parseFromString(
        await response.text(),
        "text/html",
      );
      const paper = doc.querySelector(".paper");
      if (!paper || paper.dataset.team !== i.id) throw Error();
      const title = paper.querySelector("h1");
      title.replaceWith(node("h2", "name", title.textContent));
      cache.set(i.id, paper);
    }
    if (token !== request) return;
    box.replaceChildren(cache.get(i.id).cloneNode(true));
    box.scrollTop = 0;
    paint();
    expiry();
  } catch {
    if (token === request) {
      delete box.dataset.id;
      box.replaceChildren(link("Buka halaman tim →", path(i)));
    }
  }
}
const comparing = new Set();
function compare(rows) {
  const wrap = $("#compare");
  wrap.replaceChildren();
  if (rows.length < 2) return;
  const d = node("details"),
    sc = node("div", "tablewrap"),
    table = node("table");
  const choices = node("fieldset", "choices");
  choices.append(node("legend", "", "Pilih 2–4 tim"));
  const summary = node("summary", "", "Bandingkan tim");
  d.append(summary, choices);
  const selected = rows.filter((i) => comparing.has(i.id));
  if (!selected.length) for (const i of rows.slice(0, 2)) selected.push(i);
  comparing.clear();
  for (const i of selected) comparing.add(i.id);
  for (const item of rows) {
    const label = node("label", "tick"),
      check = node("input");
    check.type = "checkbox";
    check.checked = comparing.has(item.id);
    check.onchange = () => {
      if (check.checked && comparing.size >= 4) {
        check.checked = false;
        notice("Maksimal empat tim");
        return;
      }
      if (!check.checked && comparing.size === 1) {
        check.checked = true;
        notice("Pilih tim pengganti dahulu");
        return;
      }
      check.checked ? comparing.add(item.id) : comparing.delete(item.id);
      const pos = choices.scrollTop;
      compare(rows);
      wrap.querySelector("details").open = true;
      wrap
        .querySelectorAll("input")
        [rows.indexOf(item)].focus({ preventScroll: true });
      wrap.querySelector("fieldset").scrollTop = pos;
    };
    label.append(check, item.title);
    choices.append(label);
  }
  summary.textContent = "Bandingkan tim (" + selected.length + "/4)";
  if (selected.length < 2) {
    wrap.append(d);
    return;
  }
  sc.setAttribute("aria-label", "Perbandingan tim");
  sc.setAttribute("role", "region");
  for (const [k, fn] of Object.entries({
    Tim: (i) => i.title,
    Lokasi: (i) => i.location || i.province,
    Periode: (i) => i.period,
    Tahap: (i) => stageMap[i.id] || stages[0],
    Status: (i) => states[i.status],
    Tenggat: (i) =>
      day(i.deadline) +
      (i.deadlineAt ? " · " + i.deadlineAt.slice(11, 16) + " WIB" : ""),
    Divisi: (i) => i.roles.join(", "),
    Prodi: (i) => (i.allPrograms ? "Semua prodi" : i.programs.join(", ")),
    Kecuali: (i) => i.excludedPrograms.join(", "),
    Panduan: (i) => i.topics.join(", "),
  })) {
    const tr = node("tr");
    tr.append(node("th", "", k));
    for (const i of selected) tr.append(node("td", "", fn(i) || "—"));
    table.append(tr);
  }
  sc.tabIndex = 0;
  sc.append(table);
  d.append(sc);
  wrap.append(d);
}
let stageMap = {},
  visibleSaved = [];
function render() {
  if (saved) {
    const local = read(progress, {});
    stageMap = Object.fromEntries(
      Object.entries(local)
        .filter(([, v]) => stages.includes(v))
        .map(([k, v]) => [
          canonical(k),
          stages.includes(local[canonical(k)]) ? local[canonical(k)] : v,
        ]),
    );
  }
  const v = Object.fromEntries(names.map((k) => [k, val(k)])),
    bag = ids();
  const base = items.filter(
    (i) =>
      (!saved ||
        (bag.has(i.id) &&
          (!v.stage || v.stage === (stageMap[i.id] || stages[0])))) &&
      matches(i, v),
  );
  for (const b of all("[data-status]")) {
    const k = b.dataset.status;
    b.setAttribute("aria-pressed", tab === k);
    b.replaceChildren(
      states[k],
      node(
        "span",
        "",
        k === "all" ? base.length : base.filter((i) => i.status === k).length,
      ),
    );
  }
  let rows = base.filter((i) => tab === "all" || i.status === tab);
  if (atlas) {
    sync();
    draw(rows, v);
    return;
  }
  if (v.sort === "name")
    rows.sort((a, b) => a.title.localeCompare(b.title, "id"));
  else if (v.sort === "new")
    rows.sort((a, b) =>
      String(b.publishedAt).localeCompare(String(a.publishedAt)),
    );
  else
    rows.sort((a, b) => {
      const key = (i) =>
        i.status === "future"
          ? i.starts
          : i.deadlineAt || (i.deadline || "9999") + "T23:59:59";
      const order = { open: 0, future: 1, unknown: 2, closed: 3 };
      return (
        order[a.status] - order[b.status] ||
        (a.status === "closed" ? -1 : 1) * key(a).localeCompare(key(b))
      );
    });
  const chips = $("#chips");
  chips.replaceChildren();
  for (const [k, x] of Object.entries(v))
    if (x && !["q", "sort"].includes(k)) {
      const t =
        x === true
          ? field(k).parentNode.textContent.trim()
          : k === "period"
            ? "Periode " + x
            : x;
      chips.append(
        btn(t + " ×", () => {
          set(k, "");
          change();
        }),
      );
    }
  if (chips.childElementCount) chips.append(btn("Reset", reset, "reset"));
  $("#count").textContent = rows.length + " hasil";
  $("#done").textContent = "Tampilkan " + rows.length + " hasil";
  $("#more").hidden = limit >= rows.length;
  if (saved) {
    visibleSaved = rows;
    compare(rows);
    document.body.classList.toggle("no-saved", !bag.size);
  }
  const picked = rows.find((i) => i.id === canonical(selection));
  if (picked) limit = Math.max(limit, rows.indexOf(picked) + 1);
  selection = picked?.id;
  const list = $("#list");
  list.replaceChildren(...rows.slice(0, limit).map(entry));
  if (!rows.length) {
    list.append(
      node(
        "h3",
        "",
        saved && !bag.size ? "Belum ada tim tersimpan" : "Tidak ada hasil",
      ),
    );
    list.append(
      saved && !bag.size
        ? link("Cari tim →", "/")
        : btn("Lihat semua", () => {
            tab = "all";
            reset();
          }),
    );
  }
  sync();
  highlight();
  preview(picked);
  if (
    !picked &&
    !saved &&
    rows.length &&
    matchMedia("(min-width:821px)").matches
  ) {
    const pane = node("aside", "explore");
    pane.append(node("h2", "", "Jelajahi wilayah"));
    for (const [name, count] of [...counts(rows, (i) => i.province)]
      .filter(([name]) => name)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6)) {
      const a = link(
        name,
        "/?status=" + tab + "&province=" + encodeURIComponent(name),
      );
      a.onclick = (event) => {
        event.preventDefault();
        set("province", name);
        change();
      };
      a.append(node("span", "", count + " →"));
      pane.append(a);
    }
    pane.append(link("Buka Atlas 2027 ↗", "/statistik/"));
    $("#preview").replaceChildren(pane);
  }
  paint();
}
function counts(rows, fn) {
  const m = new Map();
  for (const row of rows)
    for (const label of new Set([fn(row)].flat().filter(Boolean)))
      m.set(label, (m.get(label) || 0) + 1);
  return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "id"));
}
function svg(t, attrs) {
  const a = document.createElementNS("http://www.w3.org/2000/svg", t);
  for (const [k, v] of Object.entries(attrs)) a.setAttribute(k, v);
  return a;
}
function draw(rows, v) {
  const scope = items.filter(
    (i) =>
      matches(i, { period: v.period }) && (tab === "all" || tab === i.status),
  );
  const missing = "Belum terpetakan",
    regions = counts(scope, (i) => i.province || missing),
    totals = new Map(regions);
  const metrics = $("#metrics");
  metrics.replaceChildren();
  for (const [s, n] of [
    ["Kelompok tim", rows.length],
    ["Pengumuman", rows.reduce((n, i) => n + i.repeatCount, 0)],
    ["Provinsi", counts(rows, (i) => i.province).length],
    ["Tim dengan panduan", rows.filter((i) => i.guideUrl).length],
    ["Tim dengan kutipan", rows.filter((i) => i.guideAnalyzed).length],
  ]) {
    const el = node("div");
    el.append(node("strong", "", n), node("small", "", s));
    metrics.append(el);
  }
  function select(name) {
    set("province", v.province === name ? "" : name);
    render();
  }
  const legend = $("#legend"),
    caption =
      "Luas titik = jumlah kelompok · " +
      (totals.get(missing) || 0) +
      " tanpa provinsi";
  const label = (n) => n + " · " + (totals.get(n) || 0) + " kelompok";
  const restore = () =>
    (legend.textContent = v.province ? label(v.province) : caption);
  restore();
  $("#clearMap").onclick = () => select("");
  const map = svg("svg", { viewBox: "0 0 960 390", "aria-hidden": "true" });
  const ranking = $("#ranking");
  ranking.replaceChildren();
  for (const [n, count] of regions) {
    const b = btn(n, () => {
      select(n);
      Array.from(ranking.children)
        .find((x) => x.dataset.name === n)
        ?.focus({ preventScroll: true });
    });
    b.dataset.name = n;
    b.append(node("b", "", count));
    b.setAttribute("aria-pressed", v.province === n);
    ranking.append(b);
  }
  function wire(el, n) {
    const title = svg("title", {});
    title.textContent = label(n);
    el.append(title);
    el.onmouseenter = () => (legend.textContent = label(n));
    el.onmouseleave = restore;
    if (totals.has(n)) el.onclick = () => select(n);
    else el.classList.add("unmapped");
    if (n === v.province) el.classList.add("picked");
    map.append(el);
  }
  for (const g of geometry) wire(svg("path", { d: g.d }), g.name);
  for (const [name, count] of regions) {
    const g = geometry.find((x) => x.name === name);
    if (!g) continue;
    wire(
      svg("circle", { cx: g.xy[0], cy: g.xy[1], r: 5 * Math.sqrt(count) }),
      name,
    );
  }
  for (const [name, x, y] of [
    ["Sumatra", 135, 59],
    ["Jawa", 323, 340],
    ["Kalimantan", 389, 232],
    ["Sulawesi", 568, 78],
    ["Papua", 861, 135],
    ["Nusa Tenggara", 548, 359],
  ]) {
    const label = svg("text", {
      x,
      y,
      "text-anchor": "middle",
      "pointer-events": "none",
    });
    label.textContent = name;
    map.append(label);
  }
  $("#map").replaceChildren(map);
  const url = new URLSearchParams({ status: tab });
  if (v.province) url.set("province", v.province);
  if (v.period) url.set("period", v.period);
  $("#atlasResults").href = "/?" + url;
  $("#atlasResults").textContent = "Lihat " + rows.length + " kelompok →";
  atlasStories(rows, v);
  const archive = $("#archive");
  function display() {
    const scope = new Map(rows.map((i) => [i.id, i]));
    const list = (
      $("#reposts").checked
        ? historyRows.filter((i) => scope.has(i.latestId))
        : rows
    ).filter((i) =>
      text([i.title, i.province, i.kindLabel].join(" ")).includes(
        text($("#find").value),
      ),
    );
    $("#found").textContent = list.length + " hasil";
    archive.replaceChildren();
    for (const i of list.sort((a, b) =>
      String(b.publishedAt).localeCompare(String(a.publishedAt)),
    )) {
      const r = link("", path(i), "record");
      r.append(
        node("span", "", i.publishedAt?.slice(0, 10) || "—"),
        node(
          "b",
          "",
          i.title +
            (i.repeatCount > 1
              ? " · " + i.repeatCount + " kali"
              : " · " + i.kindLabel),
        ),
        node("span", "", i.province || "—"),
        node("span", "", states[scope.get(i.latestId).status]),
        node("span", "", i.deadline || "—"),
      );
      archive.append(r);
    }
    if (!list.length)
      archive.append(node("p", "", "Tidak ada hasil untuk filter ini."));
  }
  $("#find").oninput = display;
  $("#reposts").onchange = display;
  display();
}
let historyRows = [];
async function start() {
  if (!$("#statuses")) {
    if (document.querySelector(".save") && ids().size) {
      const response = await fetch("/data.json");
      if (response.ok) {
        aliases = (await response.json()).aliases;
        paint();
      }
    }
    return;
  }
  const [data, geo, past] = await Promise.all(
    ["/data.json", ...(atlas ? ["/provinces.json", "/history.json"] : [])].map(
      async (url) => {
        const r = await fetch(url);
        if (!r.ok) throw Error(url);
        return r.json();
      },
    ),
  );
  items = data.items;
  aliases = data.aliases;
  geometry = geo || [];
  historyRows = past || [];
  if (saved && params.has("stage")) params.delete("stage");
  if (saved) for (const x of stages) $("#stage").add(new Option(x, x));
  for (const k of names) {
    const f = field(k);
    if (params.has(k)) set(k, params.get(k));
    if (f) f.oninput = change;
  }
  for (const k of ["open", "future", "closed", "unknown", "all"]) {
    const b = btn("", () => {
      tab = k;
      change();
    });
    b.dataset.status = k;
    $("#statuses").append(b);
  }
  if (!atlas) {
    const openFilters = () => {
      const dialog = $("#filters");
      if (!dialog.open) dialog.showModal();
      $("#prodi").focus();
    };
    $("#toggle").onclick = openFilters;
    $("#quickProdi")?.addEventListener("click", openFilters);
    for (const b of all("[data-close]"))
      b.onclick = () => $("#filters").close();
    $("#reset").onclick = reset;
    $("#more").onclick = () => {
      limit += 25;
      render();
      all(".team")[limit - 25]?.focus();
    };
    matchMedia("(max-width:820px)").onchange = render;
  }
  expiry();
  if (!params.has("status") && !items.some((i) => i.status === "open"))
    tab = "all";
  render();
}
start().catch(() => {
  notice("Data tidak dapat dimuat");
  $("#statuses")?.append(btn("Coba lagi", () => location.reload()));
});
