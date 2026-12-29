(() => {
  "use strict";
  const B = document.body;
  if (B.dataset.view !== "saved") return;
  const L = document.getElementById("list");
  if (!L) return;
  const S = "indeks-kkn-tersimpan",
    K = "indeks-kkn-saved-v1",
    P = "indeks-kkn-status",
    CHECKS = ["Formulir", "CV", "Portofolio", "Syarat lain"],
    STAGES = [
      "Dipertimbangkan",
      "Siapkan berkas",
      "Sudah daftar",
      "Wawancara",
      "Diterima",
      "Tidak lanjut",
    ],
    STATES = {
      open: "Dibuka",
      future: "Segera buka",
      unknown: "Cek jadwal",
      closed: "Ditutup",
    },
    MONTHS = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split(" ");
  let st = null,
    al = {},
    meta = new Map(),
    loaded = false,
    ready = false,
    blocked = false,
    pend = null,
    lastRows = [],
    compareOpen = false,
    renderingCompare = false;
  let memSaved = [],
    memState = { v: 1, teams: {}, compare: [] },
    memProgress = {};

  const mk = (t, c, x) => {
    const e = document.createElement(t);
    if (c) e.className = c;
    if (x != null) e.textContent = x;
    return e;
  };
  const fmt = (s) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || "");
    return m ? +m[3] + " " + MONTHS[+m[2] - 1] + " " + m[1] : s || "belum tercantum";
  };
  const todayIso = () => new Date(Date.now() + 25200000).toISOString().slice(0, 10);
  const addDays = (iso, n) => {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  };
  const canon = (id) => {
    let x = String(id || ""),
      guard = 0;
    const seen = new Set();
    while (Object.prototype.hasOwnProperty.call(al, x) && !seen.has(x) && guard++ < 8) {
      seen.add(x);
      x = al[x];
    }
    return x;
  };

  const note = mk("p", "saved-notice");
  note.setAttribute("role", "status");
  note.hidden = true;
  const ub = mk("div", "saved-undo");
  ub.setAttribute("role", "status");
  ub.hidden = true;
  const bar = mk("div", "saved-bar");
  bar.append(note, ub);

  const warn = (msg) => {
    note.textContent =
      msg || "Penyimpanan browser diblokir; perubahan sementara tidak disimpan.";
    note.hidden = false;
  };
  const toast = (msg) => {
    try {
      if (typeof notice === "function") notice(msg);
    } catch {}
  };
  const readRaw = (key) => {
    try {
      return localStorage.getItem(key);
    } catch {
      blocked = true;
      warn();
      return undefined;
    }
  };
  const writeRaw = (key, value) => {
    try {
      localStorage.setItem(key, value);
      if (blocked) {
        blocked = false;
        note.hidden = true;
      }
      return true;
    } catch {
      blocked = true;
      warn();
      return false;
    }
  };
  const loadState = () => {
    if (st) return st;
    const raw = readRaw(K);
    let x = null;
    if (raw === undefined) x = memState;
    else if (raw) {
      try {
        x = JSON.parse(raw);
      } catch {
        x = null;
      }
    }
    st =
      x && typeof x === "object" && x.teams && typeof x.teams === "object"
        ? x
        : { v: 1, teams: {} };
    if (!Array.isArray(st.compare)) st.compare = [];
    memState = st;
    return st;
  };
  const saveState = () => {
    memState = loadState();
    const ok = writeRaw(K, JSON.stringify(memState));
    if (ok) note.hidden = true;
    return ok;
  };
  const saved = () => {
    const raw = readRaw(S);
    let v;
    if (raw === undefined) v = memSaved;
    else {
      try {
        v = JSON.parse(raw);
      } catch {
        v = [];
      }
    }
    if (!Array.isArray(v)) v = [];
    v = v.filter((x) => typeof x === "string" && x);
    memSaved = v;
    return v;
  };
  const canonSaved = () => {
    const out = [];
    for (const id of saved()) {
      const c = canon(id);
      if (c && !out.includes(c)) out.push(c);
    }
    return out;
  };
  const writeSaved = (a) => {
    const out = [];
    for (const id of a || []) {
      if (typeof id === "string" && id && !out.includes(id)) out.push(id);
    }
    memSaved = out;
    const ok = writeRaw(S, JSON.stringify(out));
    if (ok) note.hidden = true;
    return ok;
  };
  const progress = () => {
    const raw = readRaw(P);
    let v;
    if (raw === undefined) v = memProgress;
    else {
      try {
        v = JSON.parse(raw);
      } catch {
        v = {};
      }
    }
    if (!v || typeof v !== "object" || Array.isArray(v)) v = {};
    memProgress = v;
    return v;
  };
  const writeProgress = (v) => {
    memProgress = v && typeof v === "object" ? v : {};
    const ok = writeRaw(P, JSON.stringify(memProgress));
    if (ok) note.hidden = true;
    return ok;
  };
  const team = (id) => {
    id = canon(id);
    const s = loadState();
    let t = s.teams[id];
    if (!t || typeof t !== "object") t = s.teams[id] = {};
    if (typeof t.note !== "string") t.note = "";
    if (!t.checks || typeof t.checks !== "object") t.checks = {};
    return t;
  };
  const compareSel = () => {
    const s = loadState();
    if (!Array.isArray(s.compare)) s.compare = [];
    const out = [];
    for (const id of s.compare) {
      const c = canon(id);
      if (c && !out.includes(c)) out.push(c);
    }
    return out.slice(0, 4);
  };
  const setCompare = (ids) => {
    const s = loadState();
    const out = [];
    for (const id of ids || []) {
      const c = canon(id);
      if (c && !out.includes(c)) out.push(c);
    }
    s.compare = out.slice(0, 4);
    saveState();
    syncCompareChecks();
    renderCompare(lastRows);
    renderSummary();
  };

  const setupShell = () => {
    const heading = document.querySelector(".heading.mast");
    if (heading) {
      const small = heading.querySelector("small");
      if (small) small.textContent = "Hanya di browser ini";
      if (!heading.querySelector(".saved-lede")) {
        const h1 = heading.querySelector("h1");
        const lede = mk(
          "p",
          "saved-lede",
          "Tim pilihan, progres, catatan, dan perbandingan di browser ini.",
        );
        if (h1) h1.insertAdjacentElement("afterend", lede);
        else heading.append(lede);
      }
    }
    let dash = document.querySelector(".saved-dashboard");
    if (!dash) {
      dash = mk("div", "saved-dashboard");
      const anchor = heading || L;
      anchor.insertAdjacentElement("afterend", dash);
      for (const sel of [
        ".toolbar",
        "#chips",
        "#statuses",
        ".tracker",
        "#compare",
        "#matches",
        "#filters",
      ]) {
        const el = document.querySelector(sel);
        if (el && !dash.contains(el)) dash.append(el);
      }
    }
    const toolbar = dash.querySelector(".toolbar") || document.querySelector(".toolbar");
    const prodi = document.getElementById("prodi");
    const programs = document.getElementById("programs");
    if (prodi && toolbar && !toolbar.contains(prodi)) {
      const old = prodi.closest("label");
      const label = mk("label", "field field-prodi");
      label.append(mk("span", "", "Prodi"), prodi);
      if (old && old.parentNode) old.remove();
      else prodi.remove();
      const toggle = toolbar.querySelector("#toggle");
      if (toggle) toolbar.insertBefore(label, toggle);
      else toolbar.append(label);
    }
    if (programs && toolbar && !toolbar.contains(programs)) {
      toolbar.insertAdjacentElement("afterend", programs);
    }
    const lists = Array.from(document.querySelectorAll("#programs"));
    for (let i = 1; i < lists.length; i++) lists[i].remove();
    const quick = document.getElementById("quickProdi");
    if (quick) quick.remove();
    const preview = document.getElementById("preview");
    if (preview) preview.remove();
    const compare = document.getElementById("compare");
    if (compare) compare.classList.add("comparison");
    L.classList.add("saved-grid");
    const matches = document.getElementById("matches");
    if (matches) matches.classList.add("saved-matches");
    if (!document.getElementById("stage")) {
      const row = mk("div", "saved-controls-row");
      const tracker = mk("label", "tracker");
      tracker.append("Status saya ");
      const sel = mk("select");
      sel.id = "stage";
      sel.append(new Option("Semua status", ""));
      tracker.append(sel);
      row.append(tracker);
      dash.append(row);
    }
    let summary = document.getElementById("savedSummary");
    if (!summary) {
      summary = mk("section", "saved-summary");
      summary.id = "savedSummary";
      summary.setAttribute("aria-label", "Ringkasan tersimpan");
      dash.prepend(summary);
    }
    if (!dash.contains(bar)) summary.insertAdjacentElement("afterend", bar);
    let orphans = document.getElementById("savedOrphans");
    if (!orphans) {
      orphans = mk("section", "saved-orphans");
      orphans.id = "savedOrphans";
      orphans.setAttribute("aria-label", "Tim arsip");
      orphans.hidden = true;
      const m = document.getElementById("matches");
      if (m && m.parentNode === dash) m.insertAdjacentElement("afterend", orphans);
      else dash.append(orphans);
    }
    if (!document.getElementById("filters")) {
      const d = mk("dialog", "filter-dialog");
      d.id = "filters";
      d.setAttribute("aria-labelledby", "fh");
      const head = mk("div", "dialogHead");
      const h2 = mk("h2", "", "Filter lanjutan");
      h2.id = "fh";
      const close = mk("button", "", "×");
      close.type = "button";
      close.dataset.close = "";
      close.setAttribute("aria-label", "Tutup");
      head.append(h2, close);
      const scroll = mk("div", "scroll");
      const foot = mk("div", "dialogFoot");
      const reset = mk("button", "", "Reset semua");
      reset.type = "button";
      reset.id = "reset";
      const done = mk("button", "primary", "Tampilkan hasil");
      done.type = "button";
      done.id = "done";
      done.dataset.close = "";
      foot.append(reset, done);
      d.append(head, scroll, foot);
      dash.append(d);
    }
  };

  const eligSummary = (i) => {
    const rules = Array.isArray(i.eligibilityRules) ? i.eligibilityRules : [];
    const targets = (rule) =>
      rules
        .filter((r) => r && r.scope === "program" && r.rule === rule && r.target)
        .map((r) => String(r.target));
    const uniq = (a) => [...new Set(a.filter(Boolean))];
    const req = uniq([...(i.requiredPrograms || []), ...targets("required")]);
    const pref = uniq([...(i.preferredPrograms || []), ...targets("preferred")]);
    const exc = uniq([...(i.excludedPrograms || []), ...targets("excluded")]);
    const mentioned = uniq([
      ...(i.mentionedPrograms || []),
      ...(i.programs || []),
      ...targets("mentioned"),
    ]);
    const all =
      !!i.allPrograms ||
      rules.some((r) => r && r.scope === "program" && !r.target && r.rule === "all");
    const unknown = rules.some(
      (r) => r && r.rule === "unknown" && (r.scope === "program" || !r.scope),
    );
    const unspecified = rules.some(
      (r) => r && r.rule === "unspecified" && (r.scope === "program" || !r.scope),
    );
    const short = (list) =>
      list.slice(0, 2).join(", ") + (list.length > 2 ? " +" + (list.length - 2) : "");
    const parts = [];
    if (req.length) parts.push("Wajib: " + short(req));
    if (pref.length) parts.push("Diutamakan: " + short(pref));
    if (all) parts.push("Terbuka untuk semua");
    if (exc.length) parts.push("Dikecualikan: " + short(exc));
    if (unknown) parts.push("Tidak diketahui");
    if (unspecified && !parts.length) parts.push("Belum disebut");
    if (!parts.length && mentioned.length) parts.push("Prodi tertentu: " + short(mentioned));
    return parts.join(" · ") || "Belum disebut";
  };
  const costText = (i) => {
    const c = i.cost;
    if (c === 0 || c === "0") return "Gratis";
    if (typeof c === "string") {
      const t = c.trim();
      if (!t) return "Belum diketahui";
      if (/^(gratis|free|rp\s*0|0)$/i.test(t)) return "Gratis";
      return t;
    }
    if (typeof c === "number") return c > 0 ? "Rp" + c.toLocaleString("id-ID") : "Gratis";
    if (c && typeof c === "object") {
      const s = c.label || c.text || c.amount || "";
      if (s) return costText({ cost: s });
    }
    return "Belum diketahui";
  };
  const docsText = (i) => {
    const d = i.documents || i.requirements || i.berkas;
    if (Array.isArray(d)) return d.filter(Boolean).join(", ") || "Belum tercantum";
    if (typeof d === "string" && d.trim()) return d.trim();
    if (i.guideUrl) return "Panduan tersedia";
    return "Belum tercantum";
  };
  const deadlineCompare = (i) => {
    if (!i.deadline) return i.status === "unknown" ? "Cek jadwal" : "Belum tercantum";
    let s = fmt(i.deadline);
    if (i.deadlineAt) s += " · " + String(i.deadlineAt).slice(11, 16) + " WIB";
    return s;
  };

  const deadline = (e, id) => {
    if (!loaded) return;
    const m = meta.get(canon(id));
    if (!m) return;
    const c = m.deadline || "";
    const t = team(id);
    let f = "";
    if (c && !t.deadline) {
      t.deadline = c;
      saveState();
    } else if (c && t.deadline && !/^\d{4}-/.test(t.deadline)) {
      t.deadline = c;
      saveState();
    } else if (c && t.deadline !== c) {
      f = t.deadline;
      t.changedFrom = f;
      t.deadline = c;
      saveState();
    } else if (!c && t.deadline) {
      f = t.deadline;
      t.changedFrom = f;
      t.deadline = "";
      saveState();
    } else if (t.changedFrom && t.changedFrom !== c) f = t.changedFrom;
    else if (t.changedFrom === c) {
      t.changedFrom = "";
      saveState();
    }
    let x = e.querySelector(".saved-change");
    const text = f
      ? "Tenggat berubah: " + fmt(f) + " → " + (c ? fmt(c) : "belum tercantum")
      : "";
    if (text) {
      if (!x) {
        x = mk("p", "saved-change");
        const g = e.querySelector(".stage");
        g ? e.insertBefore(x, g) : e.append(x);
      }
      if (x.textContent !== text) x.textContent = text;
    } else if (x) x.remove();
  };

  const updateCardProgress = (e, id) => {
    const t = team(id);
    const n = CHECKS.filter((c) => t.checks[c]).length;
    const badge = e.querySelector(".saved-progress-badge");
    const next = "Berkas " + n + "/" + CHECKS.length;
    if (badge && badge.textContent !== next) badge.textContent = next;
    const cmp = e.querySelector(".saved-card-tools [data-compare]");
    if (cmp) cmp.checked = compareSel().includes(canon(id));
  };

  const enhanceEntry = (e, id) => {
    if (!e || !id) return;
    id = canon(id);
    if (e.dataset.se) {
      updateCardProgress(e, id);
      return;
    }
    e.dataset.se = "1";
    const t = team(id);
    const extra = mk("div", "saved-extra");
    const d = mk("details", "saved-more");
    d.append(mk("summary", "", "Catatan & daftar pribadi"));
    const f = mk("div", "saved-fields");
    const nl = mk("label", "saved-note");
    nl.append("Catatan");
    const ta = mk("textarea");
    ta.rows = 2;
    ta.maxLength = 500;
    ta.placeholder = "Catatan singkat (hanya di browser ini)";
    ta.dataset.n = id;
    ta.value = t.note;
    nl.append(ta);
    const fs = mk("fieldset", "saved-checks");
    fs.append(mk("legend", "", "Berkas"));
    for (const it of CHECKS) {
      const l = mk("label"),
        cb = mk("input"),
        sp = mk("span", "", it);
      cb.type = "checkbox";
      cb.dataset.c = it;
      cb.dataset.t = id;
      cb.checked = !!t.checks[it];
      l.append(cb, sp);
      fs.append(l);
    }
    f.append(nl, fs);
    d.append(f, mk("p", "saved-local-note", "Catatan dan checklist hanya tersimpan di browser ini."));
    extra.append(d);
    const tools = mk("div", "saved-card-tools");
    const cmpLabel = mk("label", "saved-compare");
    const cmp = mk("input");
    cmp.type = "checkbox";
    cmp.dataset.compare = id;
    cmp.checked = compareSel().includes(id);
    cmpLabel.append(cmp, mk("span", "", "Bandingkan"));
    const badge = mk("span", "saved-progress-badge");
    tools.append(cmpLabel, badge);
    e.append(extra, tools);
    updateCardProgress(e, id);
    deadline(e, id);
  };

  const fallbackEntry = (i) => {
    const r = mk("article", "entry team-card");
    r.dataset.row = i.id;
    const head = mk("div", "card-head");
    const a = mk("a", "team", i.title || "Nama tim belum tersedia");
    a.href = "/oprec/" + encodeURIComponent(i.id) + "/";
    const save = mk("button", "save");
    save.type = "button";
    save.dataset.id = i.id;
    save.dataset.title = i.title || "tim";
    save.setAttribute("aria-label", "Hapus " + (i.title || "tim") + " dari tersimpan");
    save.setAttribute("aria-pressed", "true");
    save.textContent = "Hapus";
    head.append(a, save);
    const loc =
      [i.location, i.province && !String(i.location || "").toLowerCase().includes(String(i.province).toLowerCase()) ? i.province : ""]
        .filter(Boolean)
        .join(", ") || "Lokasi belum tertera";
    const place = mk("small", "place", loc);
    const metaRow = mk("div", "rowmeta");
    metaRow.append(
      mk("span", "", deadlineCompare(i)),
      mk("span", "status status-" + (i.status || "unknown"), STATES[i.status] || "Cek jadwal"),
    );
    if (i.period) metaRow.append(mk("span", "", "Periode " + i.period));
    const elig = mk("p", "elig", eligSummary(i));
    r.append(head, place, metaRow, elig);
    const stage = mk("select", "stage");
    for (const s of STAGES) stage.add(new Option(s, s));
    stage.setAttribute("aria-label", "Status " + (i.title || "tim"));
    const prog = progress();
    stage.value = STAGES.includes(prog[i.id]) ? prog[i.id] : STAGES[0];
    stage.onchange = () => {
      const next = { ...progress(), [i.id]: stage.value };
      if (writeProgress(next)) {
        note.hidden = true;
        renderSummary();
        renderCompare(lastRows);
      }
    };
    r.append(stage);
    return r;
  };

  const orphanCard = (id) => {
    const e = mk("article", "entry team-card saved-orphan");
    e.dataset.row = id;
    const head = mk("div", "card-head");
    head.append(mk("h3", "team", "Tim tidak lagi tersedia"));
    const rm = mk("button", "save", "Hapus");
    rm.type = "button";
    rm.dataset.id = id;
    rm.dataset.title = "tim arsip";
    rm.setAttribute("aria-label", "Hapus tim arsip dari tersimpan");
    rm.setAttribute("aria-pressed", "true");
    head.append(rm);
    e.append(head, mk("p", "place", "Data tim tidak lagi tersedia di direktori."));
    const stage = mk("select", "stage");
    for (const s of STAGES) stage.add(new Option(s, s));
    stage.dataset.orphan = "1";
    stage.setAttribute("aria-label", "Status tim arsip");
    const prog = progress();
    stage.value = STAGES.includes(prog[id]) ? prog[id] : STAGES[0];
    e.append(stage);
    const t = team(id);
    const extra = mk("div", "saved-extra");
    const d = mk("details", "saved-more");
    d.append(mk("summary", "", "Catatan & daftar pribadi"));
    const f = mk("div", "saved-fields");
    const nl = mk("label", "saved-note");
    nl.append("Catatan");
    const ta = mk("textarea");
    ta.rows = 2;
    ta.maxLength = 500;
    ta.placeholder = "Catatan singkat (hanya di browser ini)";
    ta.dataset.n = id;
    ta.value = t.note;
    nl.append(ta);
    const fs = mk("fieldset", "saved-checks");
    fs.append(mk("legend", "", "Berkas"));
    for (const it of CHECKS) {
      const l = mk("label"),
        cb = mk("input"),
        sp = mk("span", "", it);
      cb.type = "checkbox";
      cb.dataset.c = it;
      cb.dataset.t = id;
      cb.checked = !!t.checks[it];
      l.append(cb, sp);
      fs.append(l);
    }
    f.append(nl, fs);
    d.append(f, mk("p", "saved-local-note", "Catatan dan checklist hanya tersimpan di browser ini."));
    extra.append(d);
    e.append(extra);
    return e;
  };

  const renderSummary = () => {
    const summary = document.getElementById("savedSummary");
    if (!summary) return;
    const ids = canonSaved();
    if (!ids.length) {
      summary.replaceChildren();
      return;
    }
    const prog = progress();
    const stageCounts = Object.fromEntries(STAGES.map((s) => [s, 0]));
    let readyCount = 0,
      changed = 0,
      near = 0,
      next = null;
    for (const id of ids) {
      const t = team(id);
      const stage = STAGES.includes(prog[id]) ? prog[id] : STAGES[0];
      stageCounts[stage]++;
      if (CHECKS.every((c) => t.checks[c])) readyCount++;
      if (t.changedFrom) changed++;
      const m = meta.get(id);
      if (m && m.status === "open" && m.deadline) {
        const d = String(m.deadline).slice(0, 10);
        if (d >= todayIso() && d <= addDays(todayIso(), 7)) near++;
        if (!next || d < next.deadline) next = { id, title: m.title || "Tim", deadline: d };
      }
    }
    summary.replaceChildren();
    const stats = mk("div", "saved-stats");
    const stat = (n, label) => {
      const d = mk("div", "saved-stat");
      d.append(mk("strong", "", String(n)), mk("span", "", label));
      return d;
    };
    stats.append(
      stat(ids.length, "Tim tersimpan"),
      stat(readyCount, "Berkas siap"),
      stat(near, "Tenggat ≤7 hari"),
    );
    const progBox = mk("div", "saved-progress");
    progBox.append(mk("h2", "", "Progres lamaran"));
    const ol = mk("ol", "saved-stage-list");
    for (const s of STAGES) {
      const li = mk("li", stageCounts[s] ? "has" : "");
      li.append(mk("span", "", s), mk("b", "", String(stageCounts[s])));
      ol.append(li);
    }
    progBox.append(ol);
    const foot = mk("div", "saved-summary-foot");
    if (next) {
      const p = mk("p", "saved-next");
      p.append("Tenggat terdekat: " + fmt(next.deadline) + " · ");
      const a = mk("a", "", next.title);
      a.href = "/oprec/" + encodeURIComponent(next.id) + "/";
      p.append(a);
      foot.append(p);
    }
    if (changed) foot.append(mk("p", "saved-changed-count", changed + " tim memiliki perubahan tenggat."));
    summary.append(
      stats,
      progBox,
      foot,
      mk("p", "saved-privacy-note", "Tersimpan hanya di browser ini. Tidak ada akun atau sinkronisasi."),
    );
  };

  const renderOrphans = () => {
    const box = document.getElementById("savedOrphans");
    if (!box) return;
    const ids = canonSaved();
    const orphans = loaded ? ids.filter((id) => !meta.has(id)) : [];
    if (!orphans.length) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    box.hidden = false;
    box.replaceChildren();
    const head = mk("div", "saved-orphans-head");
    head.append(
      mk("h2", "", "Tim arsip"),
      mk("p", "", "Tim ini tidak lagi ada di data terbaru. Catatan dan checklist tetap tersimpan di browser ini."),
    );
    const grid = mk("div", "saved-grid saved-orphan-grid");
    for (const id of orphans) grid.append(orphanCard(id));
    box.append(head, grid);
  };

  const availableTeams = (rows) => {
    const ids = canonSaved();
    if (loaded) {
      const out = [];
      for (const id of ids) {
        const m = meta.get(id);
        if (m) out.push(m);
      }
      return out;
    }
    if (Array.isArray(rows)) {
      return rows.filter((i) => i && i.id && ids.includes(canon(i.id)));
    }
    return [];
  };

  const renderCompare = (rows) => {
    const wrap = document.getElementById("compare");
    if (!wrap || renderingCompare) return;
    renderingCompare = true;
    try {
      wrap.classList.add("comparison");
      const teams = availableTeams(rows);
      const allSel = compareSel();
      const sel = allSel.filter((id) => teams.some((t) => canon(t.id) === id));
      if (loaded && sel.length !== allSel.length) {
        const s = loadState();
        s.compare = sel;
        saveState();
      }
      const open = wrap.querySelector("details")?.open ?? compareOpen;
      wrap.replaceChildren();
      if (teams.length < 2) {
        compareOpen = false;
        return;
      }
      const d = mk("details", "comparison-panel");
      d.open = open;
      d.addEventListener("toggle", () => {
        compareOpen = d.open;
      });
      d.append(mk("summary", "", "Bandingkan tim (" + sel.length + "/4)"));
      const choices = mk("fieldset", "choices");
      choices.append(mk("legend", "", "Pilih 2–4 tim untuk dibandingkan"));
      for (const item of teams) {
        const id = canon(item.id);
        const label = mk("label", "tick");
        const check = mk("input");
        check.type = "checkbox";
        check.checked = sel.includes(id);
        check.dataset.compare = id;
        check.onchange = () => {
          let cur = compareSel();
          if (check.checked) {
            if (cur.length >= 4) {
              check.checked = false;
              toast("Maksimal empat tim");
              return;
            }
            if (!cur.includes(id)) cur.push(id);
          } else {
            cur = cur.filter((x) => x !== id);
          }
          setCompare(cur);
          const again = Array.from(wrap.querySelectorAll("input[data-compare]")).find(
            (el) => el.dataset.compare === id,
          );
          if (again) again.focus({ preventScroll: true });
        };
        label.append(check, mk("span", "", item.title || "Nama tim belum tersedia"));
        choices.append(label);
      }
      d.append(choices);
      if (sel.length < 2) {
        d.append(mk("p", "comparison-hint", "Pilih minimal dua tim untuk melihat perbandingan."));
        wrap.append(d);
        return;
      }
      const selected = sel
        .map((id) => teams.find((t) => canon(t.id) === id))
        .filter(Boolean);
      const sc = mk("div", "tablewrap comparison-table-wrap");
      sc.setAttribute("role", "region");
      sc.setAttribute("aria-label", "Perbandingan tim tersimpan");
      sc.tabIndex = 0;
      const table = mk("table", "comparison-table");
      table.append(mk("caption", "", "Perbandingan " + selected.length + " tim tersimpan"));
      const thead = mk("thead"),
        hr = mk("tr");
      hr.append(mk("th", "", "Aspek"));
      for (const i of selected) {
        const th = mk("th");
        th.scope = "col";
        const a = mk("a", "", i.title || "Nama tim belum tersedia");
        a.href = "/oprec/" + encodeURIComponent(i.id) + "/";
        th.append(a);
        hr.append(th);
      }
      thead.append(hr);
      table.append(thead);
      const tbody = mk("tbody");
      const prog = progress();
      const rowsDef = [
        [
          "Lokasi",
          (i) =>
            [i.location, i.province && !String(i.location || "").toLowerCase().includes(String(i.province).toLowerCase()) ? i.province : ""]
              .filter(Boolean)
              .join(", ") || "Belum tertera",
        ],
        ["Periode", (i) => (i.period ? "Periode " + i.period : "Belum tercantum")],
        ["Kelayakan", (i) => eligSummary(i)],
        ["Biaya", (i) => costText(i)],
        ["Divisi", (i) => (i.roles || []).join(", ") || "Belum tercantum"],
        ["Tenggat", (i) => deadlineCompare(i)],
        ["Dokumen", (i) => docsText(i)],
        ["Status", (i) => STATES[i.status] || "Cek jadwal"],
        ["Tahap", (i) => (STAGES.includes(prog[canon(i.id)]) ? prog[canon(i.id)] : STAGES[0])],
      ];
      for (const [label, fn] of rowsDef) {
        const vals = selected.map((i) => String(fn(i) || "—"));
        const diff = new Set(vals).size > 1;
        const tr = mk("tr", diff ? "is-diff" : "is-same");
        const th = mk("th", "", label);
        th.scope = "row";
        tr.append(th);
        for (const v of vals) tr.append(mk("td", "", v));
        tbody.append(tr);
      }
      table.append(tbody);
      sc.append(table);
      d.append(sc);
      wrap.append(d);
    } finally {
      renderingCompare = false;
    }
  };

  const syncCompareChecks = () => {
    const sel = compareSel();
    for (const cb of document.querySelectorAll(".saved-card-tools [data-compare]")) {
      cb.checked = sel.includes(canon(cb.dataset.compare));
    }
  };

  const empty = () => {
    const n = canonSaved().length;
    B.classList.toggle("saved-empty", n === 0);
    B.classList.toggle("no-saved", n === 0);
  };

  const ensureEmptyState = () => {
    if (canonSaved().length) return;
    if (L.querySelector(".saved-empty-state")) return;
    const box = mk("div", "saved-empty-state");
    box.append(
      mk("h3", "", "Belum ada tim tersimpan"),
      mk("p", "", "Simpan tim dari direktori untuk membandingkan pilihan dan mencatat progres di browser ini."),
    );
    const a = mk("a", "primary", "Cari tim");
    a.href = "/";
    box.append(a);
    L.replaceChildren(box);
  };

  const renderTemporaryList = () => {
    if (!blocked || !memSaved.length) return;
    const label = mk("p", "saved-temp-label", "Daftar sementara — penyimpanan browser diblokir.");
    const cards = [];
    for (const raw of memSaved) {
      const id = canon(raw);
      const m = meta.get(id);
      if (m) {
        const card = fallbackEntry(m);
        enhanceEntry(card, id);
        cards.push(card);
      } else {
        cards.push(orphanCard(id));
      }
    }
    L.replaceChildren(label, ...cards);
  };

  const enhanceAll = () => {
    for (const e of L.querySelectorAll(".entry")) {
      const id = e.dataset.row || e.querySelector(".save")?.dataset.id;
      if (id) enhanceEntry(e, id);
    }
  };

  const refreshAll = () => {
    const ids = canonSaved();
    empty();
    renderSummary();
    renderOrphans();
    renderCompare(lastRows);
    syncCompareChecks();
    if (!ids.length) ensureEmptyState();
    if (blocked && memSaved.length) renderTemporaryList();
  };

  const showUndo = () => {
    ub.replaceChildren();
    const s = mk("span", "", "Tim dihapus.");
    const bt = mk("button", "saved-undo-btn", "Urungkan");
    bt.type = "button";
    bt.onclick = undo;
    ub.append(s, bt);
    ub.hidden = false;
  };
  const undo = () => {
    if (!pend) return;
    const { id, idx, compare } = pend;
    const a = canonSaved();
    if (!a.includes(id)) {
      a.splice(Math.min(idx, a.length), 0, id);
      writeSaved(a);
    }
    if (compare) {
      const cur = compareSel();
      if (!cur.includes(id) && cur.length < 4) setCompare([...cur, id]);
    }
    pend = null;
    ub.hidden = true;
    ub.replaceChildren();
    try {
      window.dispatchEvent(new StorageEvent("storage", { key: S }));
    } catch {
      window.dispatchEvent(new Event("storage"));
    }
    refreshAll();
  };

  const migrateAliases = () => {
    const rawSaved = saved();
    const canonS = [];
    for (const id of rawSaved) {
      const c = canon(id);
      if (c && !canonS.includes(c)) canonS.push(c);
    }
    if (
      canonS.length !== rawSaved.length ||
      canonS.some((x, i) => x !== rawSaved[i])
    ) {
      writeSaved(canonS);
    }
    const s = loadState();
    let changed = false;
    for (const k of Object.keys(s.teams)) {
      const c = canon(k);
      if (c !== k) {
        const src = s.teams[k];
        if (!s.teams[c]) s.teams[c] = src;
        else {
          const dst = s.teams[c];
          if (!dst.note && src && src.note) dst.note = src.note;
          if (src && src.checks) {
            dst.checks = dst.checks || {};
            for (const [ck, cv] of Object.entries(src.checks)) {
              if (!(ck in dst.checks)) dst.checks[ck] = cv;
            }
          }
          if (!dst.deadline && src && src.deadline) dst.deadline = src.deadline;
          if (!dst.changedFrom && src && src.changedFrom) dst.changedFrom = src.changedFrom;
        }
        delete s.teams[k];
        changed = true;
      }
    }
    const cmp = Array.isArray(s.compare) ? s.compare.map(canon) : [];
    const uniq = [];
    for (const id of cmp) {
      if (canonS.includes(id) && !uniq.includes(id)) uniq.push(id);
    }
    if (JSON.stringify(uniq) !== JSON.stringify(s.compare || [])) {
      s.compare = uniq.slice(0, 4);
      changed = true;
    }
    if (changed) saveState();
    const p = progress();
    let pChanged = false;
    const np = {};
    for (const [k, v] of Object.entries(p)) {
      const c = canon(k);
      if (c !== k) pChanged = true;
      if (!(c in np) || STAGES.includes(v)) np[c] = v;
    }
    if (pChanged) writeProgress(np);
  };

  const hookSite = () => {
    if (typeof window.entry === "function" && !window.entry.__savedHooked) {
      const orig = window.entry;
      const wrapped = function (i) {
        let e;
        try {
          e = orig(i);
        } catch {
          e = fallbackEntry(i);
        }
        if (e && i && i.id) enhanceEntry(e, i.id);
        return e;
      };
      wrapped.__savedHooked = true;
      window.entry = wrapped;
    }
    if (typeof window.compare === "function" && !window.compare.__savedHooked) {
      const wrapped = function (rows) {
        lastRows = Array.isArray(rows) ? rows : [];
        renderCompare(lastRows);
      };
      wrapped.__savedHooked = true;
      window.compare = wrapped;
    }
  };

  setupShell();
  empty();
  refreshAll();

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".save");
    if (!b) return;
    const en = b.closest(".entry");
    const id = canon(en?.dataset.row || b.dataset.id);
    if (!id) return;
    const a = canonSaved();
    const idx = a.indexOf(id);
    pend = { id, idx: idx < 0 ? a.length : idx, compare: compareSel().includes(id) };
    if (blocked) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      writeSaved(a.filter((x) => x !== id));
      const s = loadState();
      s.compare = compareSel().filter((x) => x !== id);
      saveState();
      showUndo();
      refreshAll();
      return;
    }
    setTimeout(() => {
      if (pend && !canonSaved().includes(id)) showUndo();
      else pend = null;
    }, 0);
  });

  const dash = document.querySelector(".saved-dashboard") || document;
  dash.addEventListener("input", (ev) => {
    const t = ev.target.closest("[data-n]");
    if (!t) return;
    team(t.dataset.n).note = t.value.slice(0, 500);
    saveState();
  });
  dash.addEventListener("change", (ev) => {
    const c = ev.target.closest("[data-c]");
    if (c) {
      team(c.dataset.t).checks[c.dataset.c] = c.checked;
      saveState();
      const card = c.closest(".entry");
      if (card) updateCardProgress(card, c.dataset.t);
      renderSummary();
      return;
    }
    const cmp = ev.target.closest("[data-compare]");
    if (cmp && !cmp.closest("#compare")) {
      let cur = compareSel();
      const id = canon(cmp.dataset.compare);
      if (cmp.checked) {
        if (cur.length >= 4) {
          cmp.checked = false;
          toast("Maksimal empat tim");
          return;
        }
        if (!cur.includes(id)) cur.push(id);
      } else {
        cur = cur.filter((x) => x !== id);
      }
      setCompare(cur);
      return;
    }
    const stage = ev.target.closest(".stage");
    if (stage) {
      const card = stage.closest(".entry");
      const id = canon(card?.dataset.row || stage.dataset.t);
      if (stage.dataset.orphan === "1" && id) {
        const next = { ...progress(), [id]: stage.value };
        if (writeProgress(next)) {
          toast("Status disimpan di browser ini");
          renderSummary();
          renderCompare(lastRows);
        }
      } else {
        renderSummary();
        renderCompare(lastRows);
      }
    }
  });

  window.addEventListener("storage", (e) => {
    if (!e.key || [S, K, P].includes(e.key)) {
      st = null;
      refreshAll();
      enhanceAll();
    }
  });
  window.addEventListener("pageshow", () => {
    st = null;
    refreshAll();
    enhanceAll();
  });

  new MutationObserver(() => {
    if (blocked && memSaved.length) {
      if (!L.querySelector(".saved-temp-label")) renderTemporaryList();
      return;
    }
    enhanceAll();
    if (!canonSaved().length) ensureEmptyState();
  }).observe(L, { childList: true, subtree: true });

  const compareEl = document.getElementById("compare");
  if (compareEl) {
    new MutationObserver(() => {
      if (renderingCompare) return;
      if (compareEl.querySelector(".comparison-panel")) return;
      if (compareEl.children.length) renderCompare(lastRows);
    }).observe(compareEl, { childList: true });
  }

  if (document.readyState === "complete") hookSite();
  else document.addEventListener("DOMContentLoaded", hookSite, { once: true });
  setTimeout(hookSite, 0);

  try {
    fetch("/data.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) {
          loaded = true;
          al = d.aliases && typeof d.aliases === "object" ? d.aliases : {};
          for (const i of d.items || []) if (i && i.id) meta.set(i.id, i);
          migrateAliases();
        }
        ready = true;
        refreshAll();
        enhanceAll();
      })
      .catch(() => {
        ready = true;
        refreshAll();
      });
  } catch {
    ready = true;
    refreshAll();
  }
})();
