(() => {
  "use strict";
  const B = document.body;
  if (B.dataset.view !== "saved") return;
  const L = document.getElementById("list");
  if (!L) return;
  const S = "indeks-kkn-tersimpan",
    K = "indeks-kkn-saved-v1",
    C = ["Formulir", "CV", "Portofolio", "Syarat lain"],
    M = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split(" ");
  let st = null,
    al = {},
    meta = new Map(),
    pend = null,
    ready = false,
    loaded = false;
  const mk = (t, c, x) => {
    const e = document.createElement(t);
    if (c) e.className = c;
    if (x != null) e.textContent = x;
    return e;
  };
  const bar = mk("div", "saved-bar"),
    note = mk("p", "saved-notice"),
    ub = mk("div", "saved-undo");
  note.setAttribute("role", "status");
  note.hidden = true;
  ub.setAttribute("role", "status");
  ub.hidden = true;
  bar.append(note, ub);
  L.parentNode.insertBefore(bar, L.nextSibling);
  const warn = () => {
    note.textContent = "Penyimpanan browser diblokir; perubahan sementara.";
    note.hidden = false;
  };
  const load = () => {
    if (st) return st;
    try {
      const x = JSON.parse(localStorage.getItem(K));
      st =
        x && typeof x === "object" && x.teams && typeof x.teams === "object"
          ? x
          : { v: 1, teams: {} };
    } catch {
      warn();
      st = { v: 1, teams: {} };
    }
    return st;
  };
  const save = () => {
    try {
      localStorage.setItem(K, JSON.stringify(load()));
      note.hidden = true;
      return true;
    } catch {
      warn();
      return false;
    }
  };
  const canon = (id) => al[id] || id;
  const team = (id) => {
    id = canon(id);
    const s = load();
    let t = s.teams[id];
    if (!t || typeof t !== "object") t = s.teams[id] = {};
    if (typeof t.note !== "string") t.note = "";
    if (!t.checks || typeof t.checks !== "object") t.checks = {};
    return t;
  };
  const saved = () => {
    try {
      const v = JSON.parse(localStorage.getItem(S));
      return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
    } catch {
      return [];
    }
  };
  const writeSaved = (a) => {
    try {
      localStorage.setItem(S, JSON.stringify(a));
      return true;
    } catch {
      return false;
    }
  };
  const empty = () => B.classList.toggle("saved-empty", saved().length === 0);
  const fmt = (s) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || "");
    return m ? +m[3] + " " + M[+m[2] - 1] + " " + m[1] : s || "belum tercantum";
  };
  const cur = (e, id) => {
    if (loaded) {
      const m = meta.get(canon(id));
      return m ? m.deadline || "" : "";
    }
    const t = (
      e.querySelector(".rowmeta span:first-child")?.textContent || ""
    ).trim();
    return /^(Hari ini|Besok|Cek jadwal)$/.test(t) ? "" : t;
  };
  const deadline = (e, id) => {
    if (!ready || !loaded || !meta.has(canon(id))) return;
    const c = cur(e, id),
      t = team(id);
    let f = "";
    if (c && !t.deadline) {
      t.deadline = c;
      save();
    } else if (c && loaded && !/^\d{4}-/.test(t.deadline)) {
      t.deadline = c;
      save();
    } else if (c && t.deadline !== c) {
      f = t.deadline;
      t.changedFrom = f;
      t.deadline = c;
      save();
    } else if (!c && t.deadline) {
      f = t.deadline;
      t.changedFrom = f;
      t.deadline = "";
      save();
    } else if (t.changedFrom && t.changedFrom !== c) f = t.changedFrom;
    else if (t.changedFrom === c) {
      t.changedFrom = "";
      save();
    }
    let x = e.querySelector(".saved-change");
    if (f) {
      if (!x) {
        x = mk("p", "saved-change");
        const g = e.querySelector(".stage");
        g ? e.insertBefore(x, g) : e.append(x);
      }
      x.textContent =
        "Tenggat berubah: " + fmt(f) + " → " + (c ? fmt(c) : "belum tercantum");
    } else if (x) x.remove();
  };
  const refresh = () => {
    for (const e of L.querySelectorAll(".entry")) {
      const id = e.dataset.row || e.querySelector(".save")?.dataset.id;
      if (id) deadline(e, id);
    }
  };
  const enhance = () => {
    for (const e of L.querySelectorAll(".entry")) {
      if (e.dataset.se) continue;
      const id = e.dataset.row || e.querySelector(".save")?.dataset.id;
      if (!id) continue;
      e.dataset.se = 1;
      const t = team(id),
        x = mk("div", "saved-extra"),
        d = mk("details", "saved-more"),
        f = mk("div", "saved-fields"),
        nl = mk("label", "saved-note"),
        ta = mk("textarea");
      d.append(mk("summary", "", "Catatan & daftar pribadi"));
      nl.append("Catatan");
      ta.rows = 2;
      ta.maxLength = 500;
      ta.placeholder = "Catatan singkat (lokal)";
      ta.dataset.n = id;
      ta.value = t.note;
      nl.append(ta);
      const fs = mk("fieldset", "saved-checks");
      fs.append(mk("legend", "", "Berkas"));
      for (const it of C) {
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
      d.append(f);
      x.append(d);
      e.append(x);
      deadline(e, id);
    }
  };
  const showUndo = () => {
    ub.replaceChildren();
    const s = mk("span", "", "Tim dihapus."),
      bt = mk("button", "saved-undo-btn", "Urungkan");
    bt.type = "button";
    bt.onclick = undo;
    ub.append(s, bt);
    ub.hidden = false;
  };
  const undo = () => {
    if (!pend) return;
    const { id, idx } = pend,
      a = saved();
    if (!a.includes(id)) {
      a.splice(Math.min(idx, a.length), 0, id);
      if (!writeSaved(a)) {
        note.textContent = "Penyimpanan browser diblokir.";
        note.hidden = false;
        return;
      }
    }
    pend = null;
    ub.hidden = true;
    ub.replaceChildren();
    try {
      window.dispatchEvent(new StorageEvent("storage", { key: S }));
    } catch {
      window.dispatchEvent(new Event("storage"));
    }
    empty();
  };
  L.addEventListener("click", (e) => {
    const b = e.target.closest(".save");
    if (!b) return;
    const en = b.closest(".entry"),
      id = en?.dataset.row || b.dataset.id;
    if (!id) return;
    const a = saved(),
      i = a.indexOf(id);
    pend = { id, idx: i < 0 ? a.length : i };
    setTimeout(() => {
      if (pend && !saved().includes(id)) showUndo();
      else pend = null;
    }, 0);
  });
  L.addEventListener("input", (e) => {
    const t = e.target.closest("[data-n]");
    if (!t) return;
    team(t.dataset.n).note = t.value.slice(0, 500);
    save();
  });
  L.addEventListener("change", (e) => {
    const c = e.target.closest("[data-c]");
    if (!c) return;
    team(c.dataset.t).checks[c.dataset.c] = c.checked;
    save();
  });
  window.addEventListener("storage", (e) => {
    if (e.key === K) {
      st = null;
      enhance();
    }
    empty();
  });
  new MutationObserver(() => {
    enhance();
    empty();
  }).observe(L, { childList: true, subtree: true });
  empty();
  enhance();
  try {
    fetch("/data.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) {
          loaded = true;
          al = d.aliases && typeof d.aliases === "object" ? d.aliases : {};
          for (const i of d.items || []) if (i && i.id) meta.set(i.id, i);
          const s = load();
          for (const k of Object.keys(s.teams)) {
            const c = canon(k);
            if (c !== k) {
              if (!s.teams[c]) s.teams[c] = s.teams[k];
              delete s.teams[k];
              save();
            }
          }
        }
        ready = true;
        enhance();
        refresh();
      })
      .catch(() => {
        ready = true;
        refresh();
      });
  } catch {
    ready = true;
    refresh();
  }
})();
