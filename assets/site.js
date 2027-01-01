"use strict";
const $ = (s) => document.querySelector(s),
  all = (s) => Array.from(document.querySelectorAll(s));
const view = document.body.dataset.view,
  atlas = view === "atlas",
  saved = view === "saved";
const key = "indeks-kkn-tersimpan",
  progress = "indeks-kkn-status",
  scrollKey = "indeks-kkn-gulir",
  params = new URLSearchParams(location.search);
const states = {
  open: "Dibuka",
  future: "Akan dibuka",
  contact: "Kontak langsung",
  info: "Pengumuman tim",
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
const day = (s) => {
  if (!s) return "Cek jadwal";
  const d = new Date(s);
  if (!Number.isFinite(d.valueOf())) return "Cek jadwal";
  return new Intl.DateTimeFormat("id-ID", {
    day: "numeric",
    month: "short",
    timeZone: "Asia/Jakarta",
  }).format(d);
};
const path = (i) => "/oprec/" + encodeURIComponent(i.id) + "/";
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
  b.type = "button";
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
  const t = $("#toast");
  if (!t) return;
  t.textContent = s;
  clearTimeout(timer);
  timer = setTimeout(() => (t.textContent = ""), 2300);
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
  request = 0,
  limit = 25,
  geometry = [],
  historyRows = [],
  stageMap = {},
  visibleSaved = [],
  currentTarget = null,
  scrollTarget = null;
let tab = params.get("status") || (atlas || saved ? "all" : "open");
if (!Object.hasOwn(states, tab)) tab = "all";
const canonical = (x) => (Object.hasOwn(aliases, x) ? aliases[x] : x);
const ids = () => new Set(read(key, []).map(canonical));
function paint() {
  const bag = ids();
  for (const b of all(".save")) {
    const on = bag.has(canonical(b.dataset.id));
    b.setAttribute("aria-pressed", on ? "true" : "false");
    b.title = on ? "Hapus dari tersimpan" : "Simpan tim";
    b.classList.toggle("is-saved", on);
    if (b.dataset.title)
      b.setAttribute(
        "aria-label",
        (on ? "Hapus " : "Simpan ") +
          b.dataset.title +
          (on ? " dari tersimpan" : ""),
      );
  }
}
const bookmark = document.querySelector("nav a:last-child svg");
function saveButton(i) {
  const b = node("button", "save");
  b.type = "button";
  b.dataset.id = i.id;
  b.dataset.title = i.title || "tim";
  b.setAttribute("aria-label", "Simpan " + (i.title || "tim"));
  b.setAttribute("aria-pressed", "false");
  b.title = "Simpan tim";
  if (bookmark) b.append(bookmark.cloneNode(true));
  else b.append(node("span", "", "Simpan"));
  return b;
}
function update() {
  if (saved && items.length) render();
  paint();
}
window.addEventListener("storage", update);
window.addEventListener("pageshow", () => {
  update();
  loadScrollTarget();
  applyScroll();
});
function loadScrollTarget() {
  try {
    const s = JSON.parse(sessionStorage.getItem(scrollKey) || "null");
    if (
      s &&
      s.url === location.pathname + location.search &&
      typeof s.y === "number"
    )
      scrollTarget = s.y;
  } catch {}
}
function applyScroll() {
  if (scrollTarget == null) return;
  if ($("#statuses") && !items.length) return;
  const y = scrollTarget;
  scrollTarget = null;
  requestAnimationFrame(() => window.scrollTo(0, y));
}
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
    const paper = ev.target.closest(".paper");
    if (!paper) return;
    const href = location.origin + "/oprec/" + paper.dataset.team + "/";
    try {
      await navigator.clipboard.writeText(href);
      notice("Tautan disalin");
    } catch {
      prompt("Salin tautan", href);
    }
    return;
  }
  const a = ev.target.closest(".switch a");
  if (a) {
    ev.preventDefault();
    const paper = a.closest(".paper");
    if (!paper) return;
    const target = paper.querySelector(a.hash);
    if (!target) return;
    if (target.tagName === "DETAILS") target.open = true;
    target.scrollIntoView({ block: "start" });
    if (view === "detail") history.replaceState(null, "", a.hash);
    return;
  }
  const profile = ev.target.closest('a[href^="/oprec/"]');
  if (
    profile &&
    !ev.defaultPrevented &&
    !ev.metaKey &&
    !ev.ctrlKey &&
    !ev.shiftKey &&
    !ev.altKey &&
    ev.button === 0
  ) {
    try {
      sessionStorage.setItem(
        scrollKey,
        JSON.stringify({
          url: location.pathname + location.search,
          y: window.scrollY,
        }),
      );
    } catch {}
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
      box.querySelector(".due b")?.textContent === "Akan dibuka"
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
        ["Dibuka", "Periksa pembukaan", "Akan dibuka"].includes(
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
      (i.daysLeft < 0 ||
        (i.deadlineAt && Date.parse(i.deadlineAt) <= Date.now()))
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
  try {
    const ref = new URL(document.referrer);
    if (
      ref.origin === location.origin &&
      ["/", "/tersimpan/", "/statistik/", "/tenggat/"].includes(ref.pathname)
    ) {
      const back = $(".back");
      if (back) {
        back.href = ref.href;
        back.textContent = "← Kembali";
      }
    }
  } catch {}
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
      "eligibility",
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
      "degree",
      "schedule",
      "sort",
      ...(saved ? ["stage"] : []),
    ];
const field = (k) => document.getElementById(k);
const programIndex = new Map(),
  programAliases = new Map(),
  programFacultyMap = new Map(),
  programDegreeMap = new Map(),
  eligCache = new Map(),
  hayCache = new Map();
function eligInputs() {
  const list = [];
  const box = field("eligibility");
  if (box && (box.tagName === "SELECT" || box.tagName === "INPUT"))
    list.push(box);
  for (const el of all(
    '#eligibility input[type="checkbox"], #eligibility input[type="radio"], input[name="eligibility"]',
  ))
    if (!list.includes(el)) list.push(el);
  return list;
}
function eligValues() {
  const out = [];
  for (const el of eligInputs()) {
    if (el.type === "checkbox" || el.type === "radio") {
      if (el.checked && el.value) out.push(el.value);
    } else if (el.value) out.push(el.value);
  }
  return [...new Set(out)];
}
function setEligValues(values) {
  const wanted = new Set(values.map(String));
  for (const el of eligInputs()) {
    if (el.type === "checkbox" || el.type === "radio")
      el.checked = wanted.has(el.value);
    else if (el.tagName === "SELECT") el.value = values[0] || "";
    else el.value = values.join(",");
  }
}
const val = (k) => {
  if (k === "eligibility") return eligValues().join(",");
  const f = field(k);
  if (!f) return "";
  if (f.type === "checkbox") return f.checked;
  return f.value || "";
};
function set(k, v) {
  if (k === "eligibility") {
    setEligValues(
      String(v || "")
        .split(",")
        .filter(Boolean),
    );
    return;
  }
  const a = field(k);
  if (!a) return;
  if (a.type === "checkbox")
    a.checked = v === true || v === "1" || v === "true" || v === "on" || v === 1;
  else a.value = v == null ? "" : String(v);
}
function arr(x) {
  return Array.isArray(x)
    ? x.filter((v) => v != null && String(v).trim()).map(String)
    : [];
}
function uniq(list) {
  return [...new Set(list)];
}
function eligInfo(i) {
  const cacheKey = i.id || i;
  if (eligCache.has(cacheKey)) return eligCache.get(cacheKey);
  const rules = Array.isArray(i.eligibilityRules) ? i.eligibilityRules : [];
  const ruleTargets = (rule) =>
    rules
      .filter((r) => r && r.scope === "program" && r.rule === rule && r.target)
      .map((r) => String(r.target));
  const req = uniq([...arr(i.requiredPrograms), ...ruleTargets("required")]);
  const pref = uniq([...arr(i.preferredPrograms), ...ruleTargets("preferred")]);
  const exc = uniq([...arr(i.excludedPrograms), ...ruleTargets("excluded")]);
  const mentioned = uniq([
    ...arr(i.mentionedPrograms),
    ...arr(i.programs),
    ...ruleTargets("mentioned"),
  ]);
  const all =
    !!i.allPrograms ||
    rules.some(
      (r) => r && r.scope === "program" && !r.target && r.rule === "all",
    );
  const unknown = rules.some(
    (r) =>
      r &&
      r.rule === "unknown" &&
      (r.scope === "program" || !r.scope),
  );
  const unspecified = rules.some(
    (r) =>
      r &&
      r.rule === "unspecified" &&
      (r.scope === "program" || !r.scope),
  );
  const info = {
    req,
    pref,
    exc,
    mentioned,
    all,
    unknown,
    unspecified,
    scoped: rules.filter(r => r && ["faculty","cluster"].includes(r.scope) && (r.target || r.rule==="all") && ["required","preferred","excluded","all","mentioned"].includes(r.rule)),
    hasAny: !!(
      req.length ||
      pref.length ||
      exc.length ||
      mentioned.length ||
      all ||
      unknown ||
      unspecified || rules.some(r=>r && ["faculty","cluster"].includes(r.scope) && ["required","preferred","excluded","all","mentioned"].includes(r.rule))
    ),
  };
  eligCache.set(cacheKey, info);
  return info;
}
function buildProgramIndex() {
  programIndex.clear();
  programAliases.clear();
  programFacultyMap.clear();
  programDegreeMap.clear();
  hayCache.clear();
  const datalist = $("#programs");
  const opts = datalist ? Array.from(datalist.options || []) : [];
  for (const o of opts) {
    const name = o.value;
    if (!name) continue;
    const aliasesList = (o.dataset.aliases || "").split("|").filter(Boolean);
    programIndex.set(text(name), name);
    programAliases.set(text(name), aliasesList);
    for (const a of aliasesList) { const k = text(a); if (!programIndex.has(k)) programIndex.set(k, name); else if (programIndex.get(k) !== name) programIndex.set(k, null); }
    if (o.dataset.faculty)
      programFacultyMap.set(text(name), o.dataset.faculty);
    if (o.dataset.degree) programDegreeMap.set(text(name), o.dataset.degree);
  }
  for (const i of items) {
    const e = eligInfo(i);
    for (const p of [...e.req, ...e.pref, ...e.exc, ...e.mentioned]) {
      const k = text(p);
      if (!k) continue;
      if (!programIndex.has(k)) programIndex.set(k, p);
      const canon = programIndex.get(k);
      if (!programAliases.has(text(canon)))
        programAliases.set(text(canon), []);
    }
  }
}
function canonProgram(p) {
  const k = text(p);
  return programIndex.get(k) || String(p || "").trim();
}
function resolveProgram(q) {
  const raw = String(q || "").trim();
  if (!raw) return null;
  const k = text(raw);
  if (programIndex.get(k))
    return { raw, name: programIndex.get(k), known: programDegreeMap.has(text(programIndex.get(k))) };
  if (k === "elins")
    return { raw, name: "Elektronika dan Instrumentasi", known: true };
  return { raw, name: raw, known: false };
}
function progMatch(p, target) {
  if (!target) return false;
  const cp = canonProgram(p),
    ct = text(cp),
    tt = text(target.name);
  if (!ct || !tt) return false;
  return ct === tt;
}
function programFaculty(p) {
  const canon = canonProgram(p);
  return (
    programFacultyMap.get(text(canon)) ||
    programFacultyMap.get(text(p)) ||
    ""
  );
}
function programDegree(p) {
  const canon = canonProgram(p);
  return (
    programDegreeMap.get(text(canon)) || programDegreeMap.get(text(p)) || ""
  );
}
// UGM KKN faculty clusters. Vocational school programmes are not assigned
// one cluster merely from their shared faculty; exact programme/faculty rules
// and explicit all-cluster statements remain usable for D4.
const clusterFaculties = new Map(Object.entries({
  "Saintek":["Teknik","Matematika dan Ilmu Pengetahuan Alam","Biologi","Geografi"],
  "Agro":["Pertanian","Peternakan","Kedokteran Hewan","Kehutanan","Teknologi Pertanian"],
  "Medika":["Kedokteran, Kesehatan Masyarakat, dan Keperawatan","Farmasi","Kedokteran Gigi"],
  "Soshum":["Ilmu Sosial dan Ilmu Politik","Ilmu Budaya","Ekonomika dan Bisnis","Hukum","Psikologi","Filsafat"]
}).flatMap(([cluster,faculties])=>faculties.map(f=>[text(f),cluster])));
function programCluster(p) { return clusterFaculties.get(text(programFaculty(p))) || ""; }
const positiveRelations = new Set(["required","preferred","all"]);
function relationDetail(i, target) {
  if (!target) return {rule:null};
  const e=eligInfo(i), hit=list=>list.some(p=>progMatch(p,target));
  const faculty=programFaculty(target.name), cluster=programCluster(target.name);
  const scoped=rule=>target.known && e.scoped.find(r=>r.rule===rule && (
    (r.scope==="faculty" && faculty && text(r.target).replace(/^fakultas /,"")===text(faculty).replace(/^fakultas /,"")) ||
    (r.scope==="cluster" && ((r.rule==="all" && !r.target) || (cluster && text(r.target).replace(/^kl[au]ster /,"")===text(cluster))))
  ));
  if(hit(e.exc))return {rule:"excluded",scope:"program",target:target.name};
  const exclusion=scoped("excluded");if(exclusion)return exclusion;
  for(const [rule,list] of [["required",e.req],["preferred",e.pref]])
    if(hit(list))return {rule,scope:"program",target:target.name};
  for(const rule of ["required","preferred"]){const r=scoped(rule);if(r)return r;}
  if(e.all && target.known)return {rule:"all",scope:"program"};
  const allScope=scoped("all");if(allScope)return allScope;
  if(hit(e.mentioned))return {rule:"mentioned",scope:"program",target:target.name};
  if(e.unknown)return {rule:"unknown"};
  if(e.unspecified || !e.hasAny)return {rule:"unspecified"};
  return {rule:"other"};
}
function relation(i,target) { return relationDetail(i,target).rule; }
function programRank(i,target) {
  const d=relationDetail(i,target), r=d.rule;
  if(r==="required") return d.scope==="program" ? 0 : 3;
  if(r==="preferred") return d.scope==="program" ? 1 : 4;
  if(r==="mentioned") return 2;
  if(r==="all") return d.scope!=="program" && d.target ? 5 : 6;
  if(r==="unspecified") return 7;
  if(r==="unknown") return 8;
  if(r==="excluded") return 9;
  return 10;
}
function explicitlyNamed(i,target) {
  const e=eligInfo(i), names=[...e.req,...e.pref,...e.exc,...e.mentioned];
  return target ? names.some(p=>progMatch(p,target)) : names.length>0;
}
function academicMatch(i,v,target) {
  const fits=[v.fit,...String(v.eligibility||"").split(",")].filter(Boolean).map(normalizeFit);
  if(v.exact && !explicitlyNamed(i,target))return false;
  const constrained=!!(v.faculty||v.degree||v.cluster);
  const dims=p=>(!v.faculty||text(programFaculty(p))===text(v.faculty)) &&
    (!v.degree||text(programDegree(p))===text(v.degree)) &&
    (!v.cluster||text(programCluster(p))===text(v.cluster));
  // Explicit advanced conditions replace the default positive match. Never
  // accept unspecified/unknown/other by default, including on status counts.
  const allowed=p=>fits.length ? fits.some(f=>matchFit(i,f,p)) : positiveRelations.has(relation(i,p));
  if(target) return (target.known || explicitlyNamed(i,target)) && (!constrained||dims(target.name)) && (
    v.exact && !fits.length ? ["required","preferred","all","mentioned"].includes(relation(i,target)) : allowed(target)
  );
  if(constrained) {
    // Every selected academic dimension must be satisfied by ONE programme.
    // Unknown data cannot invent a programme in a selected faculty/degree.
    return [...programDegreeMap.keys()].some(k=>{const p=resolveProgram(k);return p && dims(p.name) && (v.exact?explicitlyNamed(i,p):true) && allowed(p);});
  }
  return !fits.length || fits.some(f=>matchFit(i,f,null));
}
function normalizeFit(x) {
  const k = text(x);
  const map = {
    required: "required",
    wajib: "required",
    preferred: "preferred",
    diutamakan: "preferred",
    all: "all",
    semua: "all",
    terbuka: "all",
    unspecified: "unspecified",
    belum: "unspecified",
    "belum disebut": "unspecified",
    unknown: "unknown",
    "tidak diketahui": "unknown",
    excluded: "excluded",
    dikecualikan: "excluded",
    explicit: "explicit",
    mentioned: "mentioned",
    "prodi disebut": "explicit",
  };
  return map[k] || k;
}
function matchFit(i, f, target) {
  const e = eligInfo(i);
  if (target) {
    const rel = relation(i, target);
    if (f === "required") return rel === "required";
    if (f === "preferred") return rel === "preferred";
    if (f === "all") return rel === "all";
    if (f === "excluded") return rel === "excluded";
    if (f === "unspecified") return rel === "unspecified" || rel === "other";
    if (f === "unknown") return rel === "unknown";
    if (f === "mentioned") return rel === "mentioned";
    if (f === "explicit") return explicitlyNamed(i,target) && rel !== "excluded";
    return false;
  }
  if (f === "required") return e.req.length > 0 || e.scoped.some(r => r.rule === f);
  if (f === "preferred") return e.pref.length > 0 || e.scoped.some(r => r.rule === f);
  if (f === "all") return e.all || e.scoped.some(r=>r.rule==="all" && !r.target);
  if (f === "excluded") return e.exc.length > 0 || e.scoped.some(r => r.rule === f);
  if (f === "unspecified") return !e.hasAny || (e.unspecified && !e.req.length && !e.pref.length && !e.exc.length && !e.all && !e.scoped.some(r=>positiveRelations.has(r.rule)));
  if (f === "unknown") return e.unknown;
  if (f === "mentioned") return e.mentioned.some(p=>![...e.req,...e.pref,...e.exc].some(q=>canonProgram(q)===canonProgram(p)));
  if (f === "explicit") return explicitlyNamed(i,null);
  return false;
}
function haystack(i) {
  const cacheKey = i.id || i;
  if (hayCache.has(cacheKey)) return hayCache.get(cacheKey);
  const e = eligInfo(i);
  const parts = [
    i.title,
    i.location,
    i.province,
    i.theme,
    i.kindLabel,
    i.search,
    ...(i.roles || []),
    ...(i.clusters || []),
    ...(i.topics || []),
  ];
  for (const p of [...e.req, ...e.pref, ...e.exc, ...e.mentioned]) {
    parts.push(p);
    const canon = canonProgram(p);
    parts.push(canon);
    for (const a of programAliases.get(text(canon)) || []) parts.push(a);
  }
  const out = text(parts.filter(Boolean).join(" "));
  hayCache.set(cacheKey, out);
  return out;
}
function matches(i, v) {
  if (v.period && String(i.period) !== String(v.period)) return false;
  if (v.province && (i.province || "Belum terpetakan") !== v.province)
    return false;
  if (atlas) return true;
  if (v.q) {
    const tokens = text(v.q)
      .split(/\s+/)
      .filter(Boolean);
    if (tokens.length) {
      const hay = haystack(i);
      if (!tokens.every((w) => hay.includes(w))) return false;
    }
  }
  const target = resolveProgram(v.prodi);
  if (!academicMatch(i,v,target)) return false;
  if (
    v.area &&
    !text([i.location, i.province].join(" ")).includes(text(v.area))
  )
    return false;
  if (v.region && v.region !== i.region) return false;
  if (v.role && !(i.roles || []).includes(v.role)) return false;
  if (v.kind && i.kindLabel !== v.kind) return false;
  if (v.topic && i.theme !== v.topic && !(i.topics || []).includes(v.topic)) return false;
  if (v.range) {
    const n = {"Hari ini":0,"3 hari":3,"7 hari":7,"0":0,"3":3,"7":7}[v.range];
    if (n === undefined) return false;
    if (
      !(
        i.status === "open" &&
        typeof i.daysLeft === "number" &&
        i.daysLeft >= 0 &&
        i.daysLeft <= n
      )
    )
      return false;
  }
  if (v.poster && !i.hasPoster) return false;
  if (v.guide && !i.guideUrl) return false;
  if (v.read && !i.guideAnalyzed) return false;
  if (v.ai && !i.hermes) return false;
  if (v.apply && !i.applyUrl) return false;
  if (v.schedule && !(i.deadline || i.starts || (i.events || []).length))
    return false;
  return true;
}
function sync() {
  const query = new URLSearchParams();
  for (const k of names) {
    if (["stage", "find"].includes(k)) continue;
    const x = val(k);
    if (x === true) query.set(k, "1");
    else if (x) query.set(k, x);
  }
  query.set("status", tab);
  if (location.search !== "?" + query)
    history.replaceState(null, "", "?" + query);
}
function change() {
  limit = 25;
  render();
}
function reset() {
  for (const k of names) set(k, "");
  set("eligibility", "");
  change();
}
function captureFields() {
  const o = {};
  for (const k of names) o[k] = val(k);
  return o;
}
function restoreFields(o) {
  if (!o) return;
  for (const k of names) if (Object.hasOwn(o, k)) set(k, o[k]);
}
const filterNames = {
  q: "Cari",
  province: "Provinsi",
  prodi: "Prodi",
  period: "Periode",
  faculty: "Fakultas",
  fit: "Prodi",
  eligibility: "Ketentuan prodi",
  exact: "Hanya menyebut prodi",
  cluster: "Klaster",
  role: "Divisi",
  area: "Wilayah",
  region: "Pulau",
  kind: "Jenis",
  range: "Tenggat",
  topic: "Tema",
  apply: "Ada formulir",
  poster: "Ada poster",
  guide: "Ada panduan",
  read: "Ada panduan",
  ai: "Ada informasi",
  schedule: "Ada jadwal",
  degree: "Jenjang",
  stage: "Status lamaran",
};
const fitLabels = {
  required: "Wajib",
  preferred: "Diutamakan",
  all: "Terbuka untuk semua",
  unspecified: "Belum disebut",
  unknown: "Tidak diketahui",
  excluded: "Tidak diterima",
  explicit: "Prodi disebut",
  mentioned: "Disebut, tanpa ketentuan jelas",
  wajib: "Wajib",
  diutamakan: "Diutamakan",
  terbuka: "Terbuka untuk semua",
  belum: "Belum disebut",
  dikecualikan: "Tidak diterima",
};
function filterLabel(k, x) {
  const name = filterNames[k] || k;
  if (k === "q") return "Cari: " + x;
  if (x === true) return name;
  if (k === "fit" || k === "eligibility")
    return name + ": " + (fitLabels[text(x)] || x);
  return name + ": " + x;
}
function activeFilters(v) {
  const out = [];
  for (const k of names) {
    if (k === "sort") continue;
    if (k === "eligibility") {
      for (const x of String(v.eligibility || "")
        .split(",")
        .filter(Boolean))
        out.push({ key: k, value: x, label: filterLabel(k, x) });
      continue;
    }
    const x = v[k];
    if (x === true) out.push({ key: k, value: true, label: filterLabel(k, true) });
    else if (typeof x === "string" && x.trim())
      out.push({ key: k, value: x, label: filterLabel(k, x) });
  }
  return out;
}
function clearFilter(k, value) {
  if (k === "eligibility") {
    const vals = String(val("eligibility") || "")
      .split(",")
      .filter(Boolean)
      .filter((x) => x !== value);
    set("eligibility", vals.join(","));
  } else set(k, "");
  change();
}
function shortList(list) {
  const shown = list.slice(0, 2).join(", ");
  return list.length > 2 ? shown + " +" + (list.length - 2) : shown;
}
function eligibilitySummary(i, target) {
  const e = eligInfo(i);
  if (target) {
    const detail = relationDetail(i,target);
    const label = detail.scope==="cluster" && detail.target ? "Klaster "+detail.target : detail.scope==="faculty" ? "Fakultas "+detail.target : target.name;
    const rel = detail.rule;
    if (rel === "required") return label + " wajib";
    if (rel === "preferred") return label + " diutamakan";
    if (rel === "all") return detail.scope==="cluster" ? (detail.target ? "Terbuka untuk Klaster "+detail.target : "Terbuka untuk semua klaster") : "Terbuka untuk semua prodi";
    if (rel === "unspecified") return label + " belum disebut";
    if (rel === "unknown") return label + " tidak diketahui";
    if (rel === "excluded") return label + " dikecualikan";
    if (rel === "mentioned") return label + " disebut, belum tentu menjadi syarat";
    return label + " belum disebut";
  }
  return eligibilityRows(i).map(([label, value]) => label ? label + ": " + value : value).join(" · ");
}
function eligibilityRows(i) {
  const e = eligInfo(i), rows = [];
  if (e.all) rows.push(["", "Terbuka untuk semua prodi"]);
  else if(e.scoped.some(r=>r.rule==="all" && !r.target)) rows.push(["", "Terbuka untuk semua klaster"]);
  else {const clusters=e.scoped.filter(r=>r.scope==="cluster"&&r.rule==="all"&&r.target).map(r=>r.target);if(clusters.length)rows.push(["Terbuka untuk", "Klaster "+uniq(clusters).join(", ")]);}
  for (const [rule, label, programs] of [
    ["required","Wajib",e.req], ["preferred","Diutamakan",e.pref], ["excluded","Tidak diterima",e.exc]
  ]) {
    const values = [];
    if (programs.length) values.push(shortList(programs));
    for (const [scope, prefix] of [["cluster","Klaster"],["faculty","Fakultas"]]) {
      const names = uniq(e.scoped.filter(r=>r.rule===rule && r.scope===scope).map(r=>r.target.replace(/^(fakultas|klaster) /i,"")));
      if (names.length) values.push(prefix+" "+(scope==="cluster"?names.join(", "):shortList(names)));
    }
    if(values.length)rows.push([label,values.join(" · ")]);
  }
  if (!rows.length) rows.push(["",e.unknown?"Ketentuan prodi belum diketahui":"Ketentuan prodi belum disebut"]);
  return rows;
}
function renderEligibility(i, target) {
  const box = node("div","elig");
  for (const [label,value] of target?[["",eligibilitySummary(i,target)]]:eligibilityRows(i)){
    const row=node("div","elig-row");
    if(label)row.append(node("span","elig-label",label));
    row.append(node("span","elig-value",value));
    box.append(row);
  }
  return box;
}

function deadlineText(i) {
  if (i.status === "open") {
    if (i.daysLeft === 0) return "Tenggat hari ini";
    if (i.daysLeft === 1) return "Tenggat besok";
    return i.deadline ? "Tenggat " + day(i.deadline) : "Cek jadwal";
  }
  if (i.status === "future")
    return i.starts ? "Mulai " + day(i.starts) : "Jadwal belum diumumkan";
  if (i.status === "closed")
    return i.deadline ? "Tenggat " + day(i.deadline) : "Ditutup";
  return states[i.status] || "Cek jadwal";
}
function entry(i) {
  const r = node("article", "entry team-card");
  r.dataset.row = i.id;
  r.dataset.status = i.status || "unknown";
  const head = node("div", "card-head");
  const a = link(i.title || "Nama tim belum tersedia", path(i), "team");
  head.append(a, saveButton(i));
  const loc =
    [
      i.location,
      i.province && !text(i.location).includes(text(i.province))
        ? i.province
        : "",
    ]
      .filter(Boolean)
      .join(", ") || "Lokasi belum diketahui";
  const place = node("small", "place", loc);
  const meta = node("div", "rowmeta");
  const time = node(
    "span",
    i.status === "open" && typeof i.daysLeft === "number" && i.daysLeft < 2
      ? "deadline urgent"
      : "deadline",
    deadlineText(i),
  );
  const statusLabel = states[i.status] || "Cek jadwal";
  meta.append(node("span", "status status-" + i.status, statusLabel));
  if (time.textContent !== statusLabel) meta.append(time);
  if (i.period) meta.append(node("span", "meta-detail", "Periode " + i.period));
  if (i.guideUrl) meta.append(node("span", "meta-detail", "Panduan"));
  const elig = renderEligibility(i, currentTarget);
  r.append(head, place, meta, elig);
  if (saved) {
    const stage = node("select", "stage");
    for (const t of stages) stage.add(new Option(t, t));
    stage.setAttribute("aria-label", "Status " + (i.title || "tim"));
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
  return r;
}
const comparing = new Set();
function compare(rows) {
  const wrap = $("#compare");
  if (!wrap) return;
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
    label.append(check, item.title || "Nama tim belum tersedia");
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
    Divisi: (i) => (i.roles || []).join(", "),
    Prodi: (i) =>
      i.allPrograms
        ? "Semua prodi"
        : (i.programs || []).join(", ") ||
          (i.requiredPrograms || []).join(", "),
    Kecuali: (i) => (i.excludedPrograms || []).join(", "),
    Panduan: (i) => (i.topics || []).join(", "),
  })) {
    const tr = node("tr");
    tr.append(node("th", "", k));
    for (const i of selected) tr.append(node("td", "", fn(i) || "-"));
    table.append(tr);
  }
  sc.tabIndex = 0;
  sc.append(table);
  d.append(sc);
  wrap.append(d);
}
function defaultCompare(a, b) {
  const order = { open: 0, contact: 1, future: 2, info: 3, unknown: 4, closed: 5 };
  const keyOf = (i) =>
    i.status === "future"
      ? i.starts || "9999"
      : i.deadlineAt || (i.deadline || "9999") + "T23:59:59";
  return (
    (order[a.status] ?? 4) - (order[b.status] ?? 4) ||
    (a.status === "closed" ? -1 : 1) *
      String(keyOf(a)).localeCompare(String(keyOf(b)))
  );
}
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
  const v = Object.fromEntries(names.map((k) => [k, val(k)]));
  const bag = ids();
  const base = items.filter(
    (i) =>
      (!saved ||
        (bag.has(i.id) &&
          (!v.stage || v.stage === (stageMap[i.id] || stages[0])))) &&
      matches(i, v),
  );
  for (const b of all("#statuses button[data-status]")) {
    const k = b.dataset.status;
    const n =
      k === "all" ? base.length : base.filter((i) => i.status === k).length;
    b.hidden = k === "info" && n === 0 && tab !== "info";
    b.setAttribute("aria-pressed", tab === k ? "true" : "false");
    b.replaceChildren(states[k] || k, node("span", "", String(n)));
  }
  let rows = base.filter((i) => tab === "all" || i.status === tab);
  if (atlas) {
    sync();
    draw(rows, v);
    return;
  }
  if (v.sort === "name")
    rows.sort((a, b) =>
      String(a.title || "").localeCompare(String(b.title || ""), "id"),
    );
  else if (v.sort === "new")
    rows.sort((a, b) =>
      String(b.publishedAt || "").localeCompare(String(a.publishedAt || "")),
    );
  else if (v.sort === "deadline") rows.sort(defaultCompare);
  else if (v.prodi && (!v.sort || v.sort === "relevance")) {
    const target = resolveProgram(v.prodi);
    rows.sort(
      (a, b) =>
        programRank(a, target) - programRank(b, target) ||
        defaultCompare(a, b),
    );
  } else rows.sort(defaultCompare);
  const active = activeFilters(v);
  const chips = $("#chips");
  if (chips) {
    chips.replaceChildren();
    for (const f of active) {
      const b = btn(f.label + " ×", () => clearFilter(f.key, f.value), "chip");
      b.setAttribute("aria-label", "Hapus filter " + f.label);
      chips.append(b);
    }
    if (active.length) chips.append(btn("Hapus semua", reset, "reset"));
  }
  const count = $("#count");
  if (count) count.textContent = rows.length + " hasil";
  const done = $("#done");
  if (done) done.textContent = "Tampilkan hasil";
  const more = $("#more");
  if (more) {
    more.hidden = limit >= rows.length;
    more.textContent = "Tampilkan lagi";
  }
  if (saved) {
    visibleSaved = rows;
    compare(rows);
    document.body.classList.toggle("no-saved", !bag.size);
  }
  currentTarget = resolveProgram(v.prodi);
  const list = $("#list");
  if (list) {
    list.classList.add("results-grid");
    list.replaceChildren(...rows.slice(0, limit).map(entry));
    if (!rows.length) {
      if (saved && !bag.size) {
        list.append(
          node("h3", "", "Belum ada tim tersimpan"),
          link("Cari tim →", "/"),
        );
      } else {
        const box = node("div", "empty");
        box.append(
          node(
            "h3",
            "",
            saved
              ? "Tidak ada tim tersimpan yang cocok"
              : "Tidak ada tim yang cocok",
          ),
        );
        if (active.length) {
          box.append(node("p", "", "Coba hapus salah satu filter:"));
          const ul = node("ul", "loosen");
          const countWithout = (key, value) => {
            const v2 = { ...v };
            if (key === "eligibility") {
              v2.eligibility = String(v.eligibility || "")
                .split(",")
                .filter(Boolean)
                .filter((x) => x !== value)
                .join(",");
            } else v2[key] = "";
            return items.filter(
              (i) =>
                (!saved ||
                  (bag.has(i.id) &&
                    (!v2.stage ||
                      v2.stage === (stageMap[i.id] || stages[0])))) &&
                matches(i, v2) &&
                (tab === "all" || i.status === tab),
            ).length;
          };
          for (const f of active.slice(0, 6)) {
            const n = countWithout(f.key, f.value);
            const li = node("li");
            li.append(
              btn(
                "Hapus " + f.label + " (" + n + " hasil)",
                () => clearFilter(f.key, f.value),
                "loosen-btn",
              ),
            );
            ul.append(li);
          }
          box.append(ul);
        } else {
          box.append(
            node(
              "p",
              "",
              saved
                ? "Belum ada tim tersimpan."
                : "Belum ada tim pada status ini.",
            ),
          );
        }
        box.append(
          btn("Lihat semua", () => {
            tab = "all";
            reset();
          }),
        );
        list.append(box);
      }
    }
  }
  sync();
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
  if (metrics) {
    metrics.replaceChildren();
    for (const [s, n] of [
      ["Kelompok tim", rows.length],
      ["Pengumuman", rows.reduce((n, i) => n + (i.repeatCount || 0), 0)],
      ["Provinsi", counts(rows, (i) => i.province).length],
      ["Tim dengan panduan", rows.filter((i) => i.guideUrl).length],
      ["Tim dengan kutipan", rows.filter((i) => i.guideAnalyzed).length],
    ]) {
      const el = node("div");
      el.append(node("strong", "", n), node("small", "", s));
      metrics.append(el);
    }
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
    legend && (legend.textContent = v.province ? label(v.province) : caption);
  restore();
  const clearMap = $("#clearMap");
  if (clearMap) clearMap.onclick = () => select("");
  const shapes = Array.isArray(geometry)
    ? geometry.filter((g) => g && g.d && g.name)
    : [];
  const map = svg("svg", { viewBox: "0 0 960 390", "aria-hidden": "true" });
  const ranking = $("#ranking");
  if (ranking) {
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
  }
  function wire(el, n) {
    const title = svg("title", {});
    title.textContent = label(n);
    el.append(title);
    el.onmouseenter = () => legend && (legend.textContent = label(n));
    el.onmouseleave = restore;
    if (totals.has(n)) el.onclick = () => select(n);
    else el.classList.add("unmapped");
    if (n === v.province) el.classList.add("picked");
    map.append(el);
  }
  if (shapes.length) {
    for (const g of shapes) wire(svg("path", { d: g.d }), g.name);
    for (const [name, count] of regions) {
      const g = shapes.find((x) => x.name === name);
      if (!g || !Array.isArray(g.xy)) continue;
      wire(
        svg("circle", {
          cx: g.xy[0],
          cy: g.xy[1],
          r: 5 * Math.sqrt(count),
        }),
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
      const textLabel = svg("text", {
        x,
        y,
        "text-anchor": "middle",
        "pointer-events": "none",
      });
      textLabel.textContent = name;
      map.append(textLabel);
    }
  }
  const mapBox = $("#map");
  if (mapBox) {
    if (shapes.length) mapBox.replaceChildren(map);
    else
      mapBox.replaceChildren(
        node("p", "mapFallback", "Peta tidak tersedia; daftar wilayah tetap dapat digunakan."),
      );
  }
  const url = new URLSearchParams({ status: tab });
  if (v.province) url.set("province", v.province);
  if (v.period) url.set("period", v.period);
  const atlasResults = $("#atlasResults");
  if (atlasResults) {
    atlasResults.href = "/?" + url;
    atlasResults.textContent = "Lihat " + rows.length + " tim →";
  }
  if (typeof atlasStories === "function") atlasStories(rows, v);
  const archive = $("#archive"),
    find = $("#find"),
    reposts = $("#reposts"),
    found = $("#found");
  function display() {
    if (!archive) return;
    const scopeMap = new Map(rows.map((i) => [i.id, i]));
    const list = (
      reposts && reposts.checked
        ? historyRows.filter((i) => scopeMap.has(i.latestId))
        : rows
    ).filter((i) =>
      text([i.title, i.province, i.kindLabel].join(" ")).includes(
        text(find ? find.value : ""),
      ),
    );
    if (found) found.textContent = list.length + " hasil";
    archive.replaceChildren();
    for (const i of list.sort((a, b) =>
      String(b.publishedAt || "").localeCompare(String(a.publishedAt || "")),
    )) {
      const r = link("", path(i), "record");
      r.append(
        node("span", "", i.publishedAt?.slice(0, 10) || "-"),
        node(
          "b",
          "",
          i.title +
            (i.repeatCount > 1
              ? " · " + i.repeatCount + " kali"
              : " · " + i.kindLabel),
        ),
        node("span", "", i.province || "-"),
        node("span", "", states[scopeMap.get(i.latestId)?.status] || ""),
        node("span", "", i.deadline || "-"),
      );
      archive.append(r);
    }
    if (!list.length)
      archive.append(node("p", "", "Tidak ada hasil untuk filter ini."));
  }
  if (find) find.oninput = display;
  if (reposts) reposts.onchange = display;
  display();
}
async function loadJSON(url, fallback) {
  for (const candidate of [url, url.replace(/^\//, "")]) {
    try {
      const response = await fetch(candidate);
      if (response.ok) return await response.json();
    } catch {}
  }
  return fallback;
}
function syncCPRow() {
  const actions = document.querySelector(".actions");
  if (!actions) return;
  const wrap = actions.querySelector(".cp-wrap");
  const buttons = actions.querySelector(".action-buttons");
  if (!wrap || !buttons) {
    actions.classList.remove("is-cp-row");
    return;
  }
  const a = buttons.getBoundingClientRect();
  const b = wrap.getBoundingClientRect();
  actions.classList.toggle(
    "is-cp-row",
    b.top < a.bottom && b.bottom > a.top,
  );
}
async function start() {
  loadScrollTarget();
  if (!$("#statuses")) {
    syncCPRow();
    addEventListener("resize", syncCPRow, { passive: true });
    addEventListener("load", syncCPRow);
    if (document.fonts) document.fonts.ready.then(syncCPRow);
    if (document.querySelector(".save") && ids().size) {
      try {
        const data =
          (await loadJSON("/data.json", null)) || window.__KKN_DATA__;
        if (data && data.aliases && typeof data.aliases === "object") {
          aliases = data.aliases;
          paint();
        }
      } catch {}
    }
    return;
  }
  const data =
    (await loadJSON("/data.json", null)) || window.__KKN_DATA__;
  if (!data || !Array.isArray(data.items)) throw Error("data");
  const [geo, past] = await Promise.all([
    atlas ? loadJSON("/provinces.json", []) : [],
    atlas ? loadJSON("/history.json", []) : [],
  ]);
  items = data.items;
  aliases =
    data.aliases && typeof data.aliases === "object" ? data.aliases : {};
  geometry = Array.isArray(geo) ? geo : [];
  historyRows = Array.isArray(past) ? past : [];
  buildProgramIndex();
  const tim = params.get("tim");
  if (tim && !atlas && !saved) {
    location.replace(path({ id: canonical(tim) }));
    return;
  }
  if (saved) for (const x of stages) $("#stage")?.add(new Option(x, x));
  for (const k of names) {
    const f = field(k);
    if (params.has(k)) set(k, params.get(k));
    if (f && !f.closest("#filters")) f.oninput = change;
  }
  for (const k of ["open", "contact", "future", "info", "unknown", "closed", "all"]) {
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
      if (!dialog) return;
      if (!dialog.open) { dialogDraft = captureFields(); dialog.showModal(); }
      (
        dialog.querySelector("#prodi") ||
        dialog.querySelector("select, input")
      )?.focus();
    };
    const toggle = $("#toggle");
    if (toggle) toggle.onclick = openFilters;
    $("#quickProdi")?.addEventListener("click", openFilters);
    let dialogDraft = null;
    const dialog = $("#filters");
    const cancelDraft = () => {
      if (dialogDraft) restoreFields(dialogDraft);
      dialogDraft = null;
      dialog?.close();
    };
    dialog?.addEventListener("cancel", (ev) => { ev.preventDefault(); cancelDraft(); });
    for (const b of all("[data-close]")) b.onclick = () => {
      if (b.id === "done") { dialogDraft = null; dialog?.close(); change(); }
      else cancelDraft();
    };
    const resetBtn = $("#reset");
    if (resetBtn) resetBtn.onclick = () => {
      for (const k of names) if (field(k)?.closest("#filters")) set(k, "");
    };
    const more = $("#more");
    if (more)
      more.onclick = () => {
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
  applyScroll();
}
start().catch(() => {
  notice("Data tidak dapat dimuat");
  $("#statuses")?.append(btn("Coba lagi", () => location.reload()));
});
