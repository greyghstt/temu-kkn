/* Atlas infographic: location map, academic needs, periods and recruitment status.
   Uses site.js shared helpers/globals and replaces draw() for the atlas view. */
(function () {
  if (typeof draw !== "function") return;

  const MISSING = "Belum terpetakan";
  const WIB_OFFSET = 25200000;
  const PAGE = 25;
  let histLimit = PAGE;
  let histBound = false;
  let histState = null;
  let lastFilterKey = "";

  const countBy = (list, fn) => {
    if (typeof counts === "function") return counts(list, fn);
    const m = new Map();
    for (const row of list)
      for (const label of new Set([fn(row)].flat().filter(Boolean)))
        m.set(label, (m.get(label) || 0) + 1);
    return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "id"));
  };
  const makeSvg = (tag, attrs) => {
    if (typeof svg === "function") return svg(tag, attrs);
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, val] of Object.entries(attrs || {})) el.setAttribute(k, val);
    return el;
  };
  const wibDate = (value) => {
    const t = Date.parse(value);
    if (!Number.isFinite(t)) return "";
    return new Date(t + WIB_OFFSET).toISOString().slice(0, 10);
  };
  const wibTime = (value) => {
    const t = Date.parse(value);
    if (!Number.isFinite(t)) return "";
    return new Date(t + WIB_OFFSET).toISOString().slice(11, 16);
  };
  const fmtIso = (iso, opts) =>
    new Intl.DateTimeFormat(
      "id-ID",
      Object.assign({ timeZone: "UTC" }, opts),
    ).format(new Date(iso + "T00:00:00Z"));
  const longDate = (iso) =>
    fmtIso(iso, { day: "numeric", month: "short", year: "numeric" });
  const dateValue = (value) => {
    const iso = wibDate(value) || String(value || "").slice(0, 10);
    return /^\d{4}-\d{2}-\d{2}$/.test(iso) ? longDate(iso) : "—";
  };
  const dateTimeValue = (value) => {
    const iso = wibDate(value);
    if (!iso) return "—";
    const time = wibTime(value);
    return longDate(iso) + (time ? " · " + time + " WIB" : "");
  };
  const bubbleRadius = (n) => Math.min(26, 5 * Math.sqrt(n));
  const statusOrder = { open: 0, future: 1, unknown: 2, closed: 3 };
  const sortTeams = (list) =>
    list.slice().sort((a, b) => {
      const order =
        (statusOrder[a.status] ?? 4) - (statusOrder[b.status] ?? 4);
      if (order) return order;
      const da = a.deadline || "9999-12-31";
      const db = b.deadline || "9999-12-31";
      return da.localeCompare(db) || String(a.title || "").localeCompare(String(b.title || ""), "id");
    });

  function selectProvince(name) {
    set("province", name);
    render();
    const target = name
      ? Array.from(document.querySelectorAll("#ranking button")).find(
          (b) => b.dataset.name === name,
        ) ||
        Array.from(document.querySelectorAll("#map [data-name]")).find(
          (el) => el.dataset.name === name,
        )
      : $("#clearMap");
    if (target && typeof target.focus === "function")
      target.focus({ preventScroll: true });
  }

  function renderMetrics(rows) {
    const metrics = $("#metrics");
    if (!metrics) return;
    metrics.replaceChildren();
    const values = [
      ["Tim terdata", rows.length],
      ["Rekrutmen dibuka", rows.filter(i => i.status === "open").length],
      ["Provinsi terwakili", countBy(rows, i => i.province).length],
      ["Tenggat diketahui", rows.filter(i => i.deadline).length],
    ];
    for (const [label, n] of values) {
      const el = node("div");
      el.append(node("strong", "", String(n)), node("small", "", label));
      metrics.append(el);
    }
  }

  function renderContext(rows, history) {
    const el = $("#atlasContext");
    if (!el) return;
    if (!rows.length) {
      el.textContent =
        "Tidak ada tim pada filter ini. Longgarkan periode, status, atau provinsi.";
      return;
    }
    const mapped = rows.filter(i => i.province).length;
    el.textContent = mapped + " tim memiliki provinsi yang teridentifikasi. " +
      (rows.length - mapped) + " belum terpetakan. Data berdasarkan pengumuman yang terarsip, bukan daftar resmi seluruh unit UGM.";
  }

  function renderLegend(totals, maxCount, selected) {
    const legend = $("#legend");
    if (!legend) return;
    legend.replaceChildren();
    const bubbles = node("div", "legendBlock");
    bubbles.setAttribute("role", "group");
    bubbles.setAttribute("aria-label", "Legenda ukuran lingkaran jumlah tim unik");
    bubbles.append(node("span", "legendTitle", "Lingkaran"));
    const bubbleWrap = node("span", "legendBubbles");
    const sizes = maxCount <= 1 ? [1] : [...new Set([1, Math.max(1, Math.round(maxCount / 2)), maxCount])];
    for (const n of sizes) {
      const item = node("span", "legendItem");
      const dot = node("span", "legendBubble");
      const d = Math.max(8, Math.round(bubbleRadius(n) * 2));
      dot.style.width = d + "px";
      dot.style.height = d + "px";
      dot.setAttribute("aria-hidden", "true");
      item.append(dot, node("span", "", n + " tim"));
      bubbleWrap.append(item);
    }
    bubbles.append(bubbleWrap);
    legend.append(bubbles);

    const readout = node("p", "legendReadout");
    readout.id = "legendReadout";
    readout.textContent = selected
      ? selected +
        " · " +
        (totals.get(selected) || 0) +
        " tim unik"
      : "Ukuran lingkaran menunjukkan jumlah tim per provinsi.";
    legend.append(readout);
  }

  function renderPanel(rows, v, totals, postCounts, currentTab) {
    const panel = $("#provincePanel");
    if (!panel) return;
    panel.replaceChildren();
    const selected = v.province || "";
    if (!selected) {
      panel.append(
        node("h2", "", "Pilih provinsi"),
        node(
          "p",
          "panelNote",
          "Klik atau fokus pada peta, atau pilih dari daftar provinsi. Tim tanpa provinsi dipisahkan sebagai “Belum terpetakan”.",
        ),
      );
      const unmapped = totals.get(MISSING) || 0;
      if (unmapped) {
        const p = node("p", "panelUnmapped");
        p.append(
          node("strong", "", String(unmapped)),
          node("span", "", " tim belum terpetakan"),
        );
        panel.append(p);
      }
      return;
    }
    const count = totals.get(selected) || 0;
    panel.append(node("h2", "", selected));
    const stats = node("div", "panelStats");
    stats.append(
      node("span", "", count + " tim unik"),
      node("span", "", rows.filter(i => i.status === "open").length + " dibuka"),
    );
    panel.append(stats);
    if (selected === MISSING) {
      panel.append(
        node(
          "p",
          "panelNote",
          "Tim tanpa provinsi yang valid tidak dipetakan ke provinsi mana pun.",
        ),
      );
    } else {
      const scoped = rows.filter((i) => (i.province || MISSING) === selected);
      const deadlines = scoped.filter(i => i.status === "open")
        .map((i) => i.deadline)
        .filter(Boolean)
        .sort();
      panel.append(
        node(
          "p",
          "panelNote",
          "Tenggat aktif terdekat: " +
            (deadlines.length ? dateValue(deadlines[0]) : "belum tercantum"),
        ),
      );
      const top = sortTeams(scoped).slice(0, 3);
      if (top.length) {
        const ul = node("ul", "panelTeams");
        for (const i of top) {
          const li = node("li");
          li.append(link(i.title || "Nama tim belum tersedia", path(i)));
          li.append(
            node(
              "small",
              "",
              [
                states[i.status] || "Cek jadwal",
                i.deadline ? "Tenggat " + dateValue(i.deadline) : "",
              ]
                .filter(Boolean)
                .join(" · "),
            ),
          );
          ul.append(li);
        }
        panel.append(ul);
      }
    }
    const url = new URLSearchParams({ status: currentTab });
    if (v.period) url.set("period", String(v.period));
    url.set("province", selected);
    panel.append(
      link("Lihat semua di wilayah ini →", "/?" + url.toString(), "panelLink"),
    );
  }

  function renderMap(shapes, totals, postCounts, v, maxCount) {
    const mapBox = $("#map");
    if (!mapBox) return;
    if (!shapes.length) {
      mapBox.replaceChildren(
        node(
          "p",
          "mapFallback",
          "Peta tidak tersedia; daftar provinsi dan angka tetap dapat digunakan.",
        ),
      );
      return;
    }
    try {
      const map = makeSvg("svg", {
        viewBox: "0 0 960 390",
        role: "group",
        "aria-label": "Peta 38 provinsi Indonesia",
      });
      const label = (name) =>
        name +
        ": " +
        (totals.get(name) || 0) +
        " tim terdata";
      const readout = () => $("#legendReadout");
      const restore = () => {
        const r = readout();
        if (!r) return;
        r.textContent = v.province
          ? v.province + " · " + (totals.get(v.province) || 0) + " tim unik"
          : "Ukuran lingkaran menunjukkan jumlah tim per provinsi.";
      };
      for (const g of shapes) {
        const name = g.name;
        const count = totals.get(name) || 0;
        const p = makeSvg("path", {
          d: g.d,
          class:
            "prov lvl-0" +
            (name === v.province ? " picked" : ""),
          "data-name": name,
          tabindex: "0",
          role: "button",
          "aria-pressed": name === v.province ? "true" : "false",
          "aria-label": label(name),
        });
        const title = makeSvg("title", {});
        title.textContent = label(name);
        p.append(title);
        const show = () => {
          const r = readout();
          if (r) r.textContent = label(name);
        };
        p.addEventListener("mouseenter", show);
        p.addEventListener("mouseleave", restore);
        p.addEventListener("focus", show);
        p.addEventListener("blur", restore);
        p.addEventListener("click", () =>
          selectProvince(v.province === name ? "" : name),
        );
        p.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            selectProvince(v.province === name ? "" : name);
          }
        });
        map.append(p);
      }
      for (const g of shapes) {
        const name = g.name;
        const count = totals.get(name) || 0;
        if (!count || !Array.isArray(g.xy)) continue;
        const c = makeSvg("circle", {
          cx: g.xy[0],
          cy: g.xy[1],
          r: bubbleRadius(count),
          class: "bubble" + (name === v.province ? " picked" : ""),
          "aria-hidden": "true",
        });
        map.append(c);
      }
      for (const [name, x, y] of [
        ["Sumatra", 135, 59],
        ["Jawa", 323, 340],
        ["Kalimantan", 389, 232],
        ["Sulawesi", 568, 78],
        ["Papua", 861, 135],
        ["Nusa Tenggara", 548, 359],
      ]) {
        const t = makeSvg("text", {
          x,
          y,
          "text-anchor": "middle",
          class: "mapLabel",
          "aria-hidden": "true",
        });
        t.textContent = name;
        map.append(t);
      }
      mapBox.replaceChildren(map);
    } catch (err) {
      mapBox.replaceChildren(
        node(
          "p",
          "mapFallback",
          "Peta tidak tersedia; daftar provinsi dan angka tetap dapat digunakan.",
        ),
      );
    }
  }

  function renderRanking(regionCounts, postCounts, v) {
    const ranking = $("#ranking");
    if (!ranking) return;
    ranking.replaceChildren();
    if (!regionCounts.length) {
      ranking.append(
        node("p", "storyEmpty", "Belum ada wilayah pada filter ini."),
      );
      return;
    }
    for (const [name, count] of regionCounts.slice().sort((a,b) => (a[0] === MISSING) - (b[0] === MISSING))) {
      const b = btn("", () =>
        selectProvince(v.province === name ? "" : name),
      );
      b.dataset.name = name;
      b.className = "rankRow" + (name === MISSING ? " isUnmapped" : "");
      b.setAttribute("aria-pressed", v.province === name ? "true" : "false");
      b.setAttribute(
        "aria-label",
        name +
          ": " +
          count +
          " tim terdata",
      );
      b.append(node("span", "rankName", name), node("b", "", String(count)));
      ranking.append(b);
    }
  }

  function scopeLink(v, tabValue, extra = {}) {
    const q = new URLSearchParams({status: tabValue || "all"});
    if (v.period) q.set("period", String(v.period));
    if (v.province) q.set("province", v.province);
    for (const [k, x] of Object.entries(extra)) q.set(k, String(x));
    return "/?" + q.toString();
  }
  function story(title, note) {
    const section = node("section", "atlasStory");
    const head = node("div", "storyHead");
    head.append(node("h2", "", title), node("p", "storyNote", note));
    section.append(head);
    return section;
  }
  function bars(title, note, rows, hrefFor, tone) {
    const section = story(title, note);
    if (!rows.length) {
      section.append(node("p", "storyEmpty", "Belum ada data pada pilihan ini."));
      return section;
    }
    const max = Math.max(1, ...rows.map(r => r[1]));
    const list = node("ul", "atlasBars");
    for (const [label, value] of rows) {
      const row = node("li", "atlasBar");
      const head = node("div", "atlasBarHead");
      const href = hrefFor ? hrefFor(label) : null;
      head.append(href ? link(label, href) : node("span", "", label), node("strong", "", String(value)));
      const bar = node("meter", "atlasMeter " + (tone || ""));
      bar.min = 0; bar.max = max; bar.value = value;
      bar.setAttribute("aria-label", label + ": " + value + " tim");
      row.append(head, bar); list.append(row);
    }
    section.append(list);
    return section;
  }
  function renderPeriods(all, v, currentTab) {
    const box = $("#periodOverview"), unknown = $("#periodUnknown");
    if (!box || !unknown) return;
    box.replaceChildren();
    const scoped = all.filter(i => (!v.province || (i.province || MISSING) === v.province) && (currentTab === "all" || i.status === currentTab));
    for (const [period, months] of [["1","April–Mei"],["2","Juni–Agustus"],["3","Oktober–Desember"],["4","Desember–Februari"]]) {
      const n = scoped.filter(i => String(i.period) === period).length;
      const b = btn("", () => { set("period", v.period === period ? "" : period); render(); const again = $("#periodOverview [data-period='"+period+"']"); if (again) again.focus({preventScroll:true}); });
      b.className = "periodBlock" + (v.period === period ? " active" : "");
      b.dataset.period = period;
      b.setAttribute("aria-pressed", v.period === period ? "true" : "false");
      b.disabled = !Array.from($("#period").options).some(o => o.value === period);
      b.append(node("span", "periodName", "Periode " + period), node("strong", "periodMonths", months), node("span","periodCount",n + " tim terdata"));
      box.append(b);
    }
    const n = scoped.filter(i => !i.period || !["1","2","3","4"].includes(String(i.period))).length;
    unknown.textContent = n ? n + " tim belum memiliki periode yang teridentifikasi." : "";
  }
  function statusStory(counts, statuses, v, total) {
    const section = story("Status rekrutmen", "Seluruh tim pada wilayah dan periode yang dipilih.");
    const grid = node("div", "atlasStateGrid");
    for (const [label, value] of counts) {
      const key = statuses.find(s => s[0] === label)[1];
      const a = link("", scopeLink(v, key));
      a.className = "atlasStateTile atlasState-" + key;
      const pct = total ? Math.round(value / total * 100) : 0;
      const line = node("div", "atlasStateLine");
      line.append(node("strong", "", String(value)), node("small", "", total ? pct + "%" : "—"));
      a.append(node("span", "", label), line); grid.append(a);
    }
    section.append(grid);
    return section;
  }
  function renderBreakdown(rows, v, currentTab, allItems) {
    const box = $("#breakdown");
    if (!box) return;
    const preferred = countBy(rows, i => i.preferredPrograms || []).slice(0, 7);
    const roles = countBy(rows, i => i.roles || []).slice(0, 7);
    const clusters = countBy(rows, i => i.clusters || []);
    const statuses = [["Dibuka","open"],["Segera buka","future"],["Ditutup","closed"],["Cek jadwal","unknown"]];
    const base = allItems.filter(i => (!v.period || String(i.period) === String(v.period)) && (!v.province || (i.province || MISSING) === v.province));
    const stateCounts = statuses.map(([label,key]) => [label, base.filter(i => i.status === key).length]);
    box.replaceChildren(
      statusStory(stateCounts, statuses, v, base.length),
      bars("Klaster tercantum", rows.filter(i => i.clusters?.length).length + " tim menyebut klaster. Satu tim dapat mencantumkan lebih dari satu klaster.", clusters, label => scopeLink(v,currentTab,{cluster:label})),
      bars("Prodi diutamakan", rows.filter(i => i.preferredPrograms?.length).length + " tim menyebut prodi yang diutamakan. Bukan jumlah kursi atau syarat wajib.", preferred, null),
      bars("Divisi tercantum", rows.filter(i => i.roles?.length).length + " tim menyebut divisi. Angka bukan jumlah lowongan yang masih tersedia.", roles, label => scopeLink(v,currentTab,{role:label}))
    );
  }
  function renderSchedule(rows, v, currentTab) {
    const box = $("#scheduleStats");
    if (!box) return;
    const known = rows.filter(i => i.deadline).length;
    const partial = rows.filter(i => !i.deadline && i.events?.length).length;
    const missing = rows.length-known-partial;
    const title = node("h2", "", "Kelengkapan jadwal pendaftaran");
    title.id = "atlasScheduleTitle";
    const grid = node("div","scheduleGroups");
    for (const [n,label] of [[known,"Tenggat tercatat"],[partial,"Ada acara, tenggat belum pasti"],[missing,"Belum ada tanggal terstruktur"]]) {
      const el = node("div","scheduleGroup");
      el.append(node("strong","",String(n)),node("span","",label));grid.append(el);
    }
    const note = node("p","storyNote","Tanggal yang belum pasti tidak dianggap sebagai tenggat pendaftaran.");
    box.replaceChildren(title,grid,note,link("Buka agenda →","/tenggat/"));
  }

  function populateKinds(rows, history) {
    const sel = $("#histKind");
    if (!sel) return;
    const current = sel.value;
    const kinds = [
      ...new Set(
        [...history.map((h) => h && h.kindLabel), ...rows.map((i) => i.kindLabel)]
          .filter(Boolean)
          .map(String),
      ),
    ].sort((a, b) => a.localeCompare(b, "id"));
    sel.replaceChildren(
      new Option("Semua jenis", ""),
      ...kinds.map((k) => new Option(k, k)),
    );
    if (kinds.includes(current)) sel.value = current;
  }

  function displayArchive() {
    const archive = $("#archive");
    if (!archive || !histState) return;
    const { rows, history } = histState;
    const found = $("#found");
    const more = $("#archiveMore");
    const scopeMap = new Map(rows.map((i) => [i.id, i]));
    const repostsOn = !!($("#reposts") && $("#reposts").checked);
    const findQ = text(($("#find") && $("#find").value) || "");
    const kindQ = ($("#histKind") && $("#histKind").value) || "";
    const dateQ = ($("#histDate") && $("#histDate").value) || "";
    let list;
    if (repostsOn) {
      list = history
        .filter((h) => h && scopeMap.has(h.latestId))
        .map((h) => {
          const team = scopeMap.get(h.latestId) || {};
          return {
            id: h.latestId || h.id,
            title: team.title || h.title || "Nama tim belum tersedia",
            province: h.province || team.province || MISSING,
            publishedAt: h.publishedAt || "",
            deadline: h.deadline || "",
            kindLabel: h.kindLabel || team.kindLabel || "",
            status: team.status || "unknown",
          };
        });
    } else {
      list = rows.map((i) => ({
        id: i.id,
        title: i.title || "Nama tim belum tersedia",
        province: i.province || MISSING,
        publishedAt: i.publishedAt || "",
        deadline: i.deadline || "",
        kindLabel: i.kindLabel || "",
        status: i.status || "unknown",
      }));
    }
    list = list.filter((item) => {
      if (kindQ && item.kindLabel !== kindQ) return false;
      const d = wibDate(item.publishedAt);
      if (dateQ && d !== dateQ) return false;
      if (findQ) {
        const hay = text(
          [
            item.title,
            item.province,
            item.kindLabel,
            states[item.status] || "",
            d,
            item.deadline,
          ].join(" "),
        );
        if (!hay.includes(findQ)) return false;
      }
      return true;
    });
    list.sort(
      (a, b) =>
        String(b.publishedAt || "").localeCompare(String(a.publishedAt || "")) ||
        String(a.title || "").localeCompare(String(b.title || ""), "id"),
    );
    if (found) found.textContent = list.length + " hasil";
    archive.replaceChildren();
    if (!list.length) {
      archive.append(
        node("p", "archiveEmpty", "Tidak ada hasil untuk filter ini."),
      );
      if (more) more.hidden = true;
      return;
    }
    const page = list.slice(0, histLimit);
    for (const item of page) {
      const r = link(
        "",
        "/oprec/" + encodeURIComponent(item.id) + "/",
        "record",
      );
      const dateEl = node("span", "recDate");
      const time = node("time", "", dateTimeValue(item.publishedAt));
      if (item.publishedAt) time.dateTime = item.publishedAt;
      dateEl.append(node("small", "", "Terbit"), time);
      const titleEl = node("b", "recTitle", item.title);
      const provEl = node("span", "recProv", item.province);
      const statusEl = node(
        "span",
        "recStatus status-" + item.status,
        states[item.status] || "Cek jadwal",
      );
      const deadlineEl = node("span", "recDeadline");
      deadlineEl.append(
        node("small", "", "Tenggat"),
        node("span", "", item.deadline ? dateValue(item.deadline) : "—"),
      );
      const kindEl = node("span", "recKind", item.kindLabel || "—");
      r.append(dateEl, titleEl, provEl, statusEl, deadlineEl, kindEl);
      archive.append(r);
    }
    if (more) {
      const remaining = list.length - page.length;
      more.hidden = remaining <= 0;
      more.textContent =
        remaining > 0
          ? "Tampilkan lagi (" + remaining + " tersisa)"
          : "Tampilkan lagi";
    }
  }

  function bindHistory() {
    if (histBound) return;
    histBound = true;
    const reset = () => {
      histLimit = PAGE;
      displayArchive();
    };
    const find = $("#find");
    if (find) find.addEventListener("input", reset);
    const reposts = $("#reposts");
    if (reposts) reposts.addEventListener("change", reset);
    const kind = $("#histKind");
    if (kind) kind.addEventListener("change", reset);
    const date = $("#histDate");
    if (date) date.addEventListener("change", reset);
    const more = $("#archiveMore");
    if (more)
      more.addEventListener("click", () => {
        histLimit += PAGE;
        displayArchive();
      });
  }

  draw = function atlasDraw(rows, v) {
    rows = Array.isArray(rows) ? rows : [];
    v = v || {};
    const currentTab = typeof tab !== "undefined" ? tab : "all";
    const history =
      typeof historyRows !== "undefined" && Array.isArray(historyRows)
        ? historyRows
        : [];
    const geo =
      typeof geometry !== "undefined" && Array.isArray(geometry)
        ? geometry
        : [];
    const allItems =
      typeof items !== "undefined" && Array.isArray(items) ? items : [];
    const shapes = geo.filter((g) => g && g.d && g.name);

    const scope = allItems.filter((i) => {
      if (v.period && String(i.period) !== String(v.period)) return false;
      if (currentTab !== "all" && i.status !== currentTab) return false;
      return true;
    });
    const regionCounts = countBy(scope, (i) => i.province || MISSING);
    const totals = new Map(regionCounts);
    const postCounts = new Map();
    for (const i of scope) {
      const name = i.province || MISSING;
      postCounts.set(name, (postCounts.get(name) || 0) + (i.repeatCount || 0));
    }
    const maxCount = regionCounts.reduce((m, [name, n]) => name === MISSING ? m : Math.max(m, n), 0);

    renderMetrics(rows);
    renderContext(rows, history);
    renderLegend(totals, maxCount, v.province);
    renderPanel(rows, v, totals, postCounts, currentTab);
    renderMap(shapes, totals, postCounts, v, maxCount);
    renderRanking(regionCounts, postCounts, v);

    const clearMap = $("#clearMap");
    if (clearMap) {
      clearMap.onclick = () => selectProvince("");
      clearMap.setAttribute(
        "aria-label",
        v.province
          ? "Hapus filter provinsi dan tampilkan seluruh Indonesia"
          : "Tampilkan seluruh Indonesia",
      );
    }
    const url = new URLSearchParams({ status: currentTab });
    if (v.province) url.set("province", v.province);
    if (v.period) url.set("period", String(v.period));
    const atlasResults = $("#atlasResults");
    if (atlasResults) {
      atlasResults.href = "/?" + url.toString();
      atlasResults.textContent =
        "Lihat " + rows.length + " tim di direktori →";
    }

    renderPeriods(allItems, v, currentTab);
    renderBreakdown(rows, v, currentTab, allItems);
    renderSchedule(rows, v, currentTab);

    const filterKey = [currentTab, v.period || "", v.province || ""].join("|");
    if (filterKey !== lastFilterKey) {
      lastFilterKey = filterKey;
      histLimit = PAGE;
    }
    populateKinds(rows, history);
    histState = { rows, history };
    bindHistory();
    displayArchive();
  };
})();
