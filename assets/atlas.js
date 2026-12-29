/* Atlas infographic: interactive 38-province map, weekly two-series trend,
   cluster x region heatmap, and paginated searchable history.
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
  const addDays = (iso, n) => {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  };
  const weekStart = (iso) => {
    const d = new Date(iso + "T00:00:00Z");
    const offset = (d.getUTCDay() + 6) % 7;
    d.setUTCDate(d.getUTCDate() - offset);
    return d.toISOString().slice(0, 10);
  };
  const fmtIso = (iso, opts) =>
    new Intl.DateTimeFormat(
      "id-ID",
      Object.assign({ timeZone: "UTC" }, opts),
    ).format(new Date(iso + "T00:00:00Z"));
  const shortDate = (iso) => fmtIso(iso, { day: "numeric", month: "short" });
  const longDate = (iso) =>
    fmtIso(iso, { day: "numeric", month: "short", year: "numeric" });
  const weekRange = (start) =>
    longDate(start) + " – " + longDate(addDays(start, 6));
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
  const bubbleRadius = (n) => Math.min(26, 4 + 3 * Math.sqrt(n));
  const levelOf = (count, max) => {
    if (!count) return 0;
    if (max <= 1) return 4;
    return Math.min(4, Math.max(1, Math.ceil((count / max) * 4)));
  };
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
      ["Tim unik", rows.length],
      ["Unggahan", rows.reduce((n, i) => n + (i.repeatCount || 0), 0)],
      ["Provinsi terisi", countBy(rows, (i) => i.province).length],
      ["Tim dengan panduan", rows.filter((i) => i.guideUrl).length],
      ["Tim dengan kutipan", rows.filter((i) => i.guideAnalyzed).length],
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
    const ids = new Set(rows.map((i) => i.id));
    const dates = history
      .filter((h) => h && ids.has(h.latestId) && wibDate(h.publishedAt))
      .map((h) => wibDate(h.publishedAt))
      .sort();
    const period = dates.length
      ? dates[0] === dates[dates.length - 1]
        ? longDate(dates[0])
        : longDate(dates[0]) + " – " + longDate(dates[dates.length - 1])
      : "belum tersedia";
    const mapped = rows.filter((i) => i.province).length;
    const unmapped = rows.length - mapped;
    const unknown = rows.filter((i) => i.status === "unknown").length;
    const filled = countBy(rows, (i) => i.province).length;
    el.textContent =
      "Periode pengamatan unggahan: " +
      period +
      " (WIB) · " +
      filled +
      " dari 38 provinsi terisi · " +
      mapped +
      " tim terpetakan, " +
      unmapped +
      " belum terpetakan · " +
      unknown +
      " tim berstatus Cek jadwal.";
  }

  function renderLegend(totals, maxCount, selected) {
    const legend = $("#legend");
    if (!legend) return;
    legend.replaceChildren();
    const ranges = new Map();
    for (let c = 0; c <= maxCount; c++) {
      const lv = levelOf(c, maxCount);
      if (!ranges.has(lv)) ranges.set(lv, [c, c]);
      else ranges.get(lv)[1] = c;
    }
    const scale = node("div", "legendBlock");
    scale.setAttribute("role", "group");
    scale.setAttribute("aria-label", "Legenda warna jumlah tim unik");
    scale.append(node("span", "legendTitle", "Tim unik"));
    const swatches = node("span", "legendScale");
    for (const [lv, [lo, hi]] of [...ranges.entries()].sort(
      (a, b) => a[0] - b[0],
    )) {
      const item = node("span", "legendItem");
      const sw = node("span", "legendSwatch lvl-" + lv);
      sw.setAttribute("aria-hidden", "true");
      const textLabel = lo === hi ? String(lo) : lo + "–" + hi;
      item.append(sw, node("span", "", textLabel));
      swatches.append(item);
    }
    scale.append(swatches);
    legend.append(scale);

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
      : "Warna dan luas lingkaran menunjukkan jumlah tim unik per provinsi.";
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
    const posts = postCounts.get(selected) || 0;
    panel.append(node("h2", "", selected));
    const stats = node("div", "panelStats");
    stats.append(
      node("span", "", count + " tim unik"),
      node("span", "", posts + " unggahan"),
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
      const opened = scoped.filter((i) => i.status === "open").length;
      const deadlines = scoped
        .map((i) => i.deadline)
        .filter(Boolean)
        .sort();
      panel.append(
        node(
          "p",
          "panelNote",
          opened +
            " dibuka · tenggat terdekat " +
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
        " tim unik, " +
        (postCounts.get(name) || 0) +
        " unggahan";
      const readout = () => $("#legendReadout");
      const restore = () => {
        const r = readout();
        if (!r) return;
        r.textContent = v.province
          ? v.province + " · " + (totals.get(v.province) || 0) + " tim unik"
          : "Warna dan luas lingkaran menunjukkan jumlah tim unik per provinsi.";
      };
      for (const g of shapes) {
        const name = g.name;
        const count = totals.get(name) || 0;
        const p = makeSvg("path", {
          d: g.d,
          class:
            "prov lvl-" +
            levelOf(count, maxCount) +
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
    for (const [name, count] of regionCounts) {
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
          " tim unik" +
          (postCounts.get(name)
            ? ", " + postCounts.get(name) + " unggahan"
            : ""),
      );
      b.append(node("span", "rankName", name), node("b", "", String(count)));
      ranking.append(b);
    }
  }

  function renderTrend(rows, history) {
    const section = node("section", "atlasStory trendStory");
    section.setAttribute("aria-labelledby", "atlasTrendTitle");
    const head = node("div", "storyHead");
    const titleWrap = node("div");
    const title = node("h2", "", "Tren mingguan publikasi");
    title.id = "atlasTrendTitle";
    titleWrap.append(
      title,
      node(
        "p",
        "storyNote",
        "Dua seri dalam WIB: semua unggahan dan kemunculan pertama tiap tim. Minggu kosong di dalam rentang bernilai 0; minggu di luar rentang tidak ditampilkan.",
      ),
    );
    const legend = node("div", "trendLegend");
    const keyAll = node("span", "trendKey");
    keyAll.append(node("i", "trendLineKey all"), node("span", "", "Semua unggahan"));
    const keyFirst = node("span", "trendKey");
    keyFirst.append(
      node("i", "trendLineKey first"),
      node("span", "", "Tim pertama muncul"),
    );
    legend.append(keyAll, keyFirst);
    head.append(titleWrap, legend);
    section.append(head);

    const ids = new Set(rows.map((i) => i.id));
    const scoped = history.filter(
      (h) => h && ids.has(h.latestId) && wibDate(h.publishedAt),
    );
    if (!scoped.length) {
      section.append(
        node(
          "p",
          "storyEmpty",
          "Belum ada riwayat publikasi untuk pilihan ini.",
        ),
      );
      return section;
    }
    const dates = scoped.map((h) => wibDate(h.publishedAt)).sort();
    const weeks = [];
    for (
      let w = weekStart(dates[0]);
      w <= weekStart(dates[dates.length - 1]);
      w = addDays(w, 7)
    )
      weeks.push(w);
    const allMap = new Map();
    for (const h of scoped) {
      const w = weekStart(wibDate(h.publishedAt));
      allMap.set(w, (allMap.get(w) || 0) + 1);
    }
    const earliest = new Map();
    for (const h of scoped) {
      const t = Date.parse(h.publishedAt);
      const prev = earliest.get(h.latestId);
      if (!prev || t < prev.t)
        earliest.set(h.latestId, {
          t,
          w: weekStart(wibDate(h.publishedAt)),
        });
    }
    const firstMap = new Map();
    for (const { w } of earliest.values())
      firstMap.set(w, (firstMap.get(w) || 0) + 1);
    const maxVal = Math.max(
      1,
      ...weeks.map((w) =>
        Math.max(allMap.get(w) || 0, firstMap.get(w) || 0),
      ),
    );
    const yStep = Math.max(1, Math.ceil(maxVal / 4));
    const yTop = yStep * 4;
    const W = 720,
      H = 250,
      L = 42,
      R = 18,
      T = 18,
      B = 42;
    const plotW = W - L - R,
      plotH = H - T - B;
    const xAt = (i) =>
      weeks.length === 1 ? L + plotW / 2 : L + (i / (weeks.length - 1)) * plotW;
    const yAt = (val) => T + plotH - (val / yTop) * plotH;
    const chart = makeSvg("svg", {
      viewBox: "0 0 " + W + " " + H,
      class: "trendChart",
      role: "img",
      "aria-label":
        "Grafik garis mingguan " +
        weeks.length +
        " minggu: " +
        scoped.length +
        " unggahan dan " +
        earliest.size +
        " kemunculan pertama tim.",
    });
    const desc = makeSvg("desc", {});
    desc.textContent =
      "Sumbu mendatar minggu publikasi WIB; sumbu tegak jumlah. Dua garis: semua unggahan dan tim pertama muncul.";
    chart.append(desc);
    for (let t = 0; t <= 4; t++) {
      const val = t * yStep;
      const y = yAt(val);
      chart.append(
        makeSvg("line", {
          x1: L,
          x2: L + plotW,
          y1: y,
          y2: y,
          class: "gridLine",
        }),
      );
      const yLabel = makeSvg("text", {
        x: L - 8,
        y: y + 4,
        "text-anchor": "end",
        class: "axisLabel",
      });
      yLabel.textContent = String(val);
      chart.append(yLabel);
    }
    chart.append(
      makeSvg("line", {
        x1: L,
        x2: L,
        y1: T,
        y2: T + plotH,
        class: "axisLine",
      }),
      makeSvg("line", {
        x1: L,
        x2: L + plotW,
        y1: T + plotH,
        y2: T + plotH,
        class: "axisLine",
      }),
    );
    const yTitle = makeSvg("text", {
      x: 8,
      y: 12,
      class: "axisTitle",
    });
    yTitle.textContent = "Jumlah";
    chart.append(yTitle);
    const xTitle = makeSvg("text", {
      x: L + plotW,
      y: H - 6,
      "text-anchor": "end",
      class: "axisTitle",
    });
    xTitle.textContent = "Minggu publikasi (WIB)";
    chart.append(xTitle);
    const labelStep = Math.max(1, Math.ceil(weeks.length / 6));
    weeks.forEach((w, i) => {
      if (i !== 0 && i !== weeks.length - 1 && i % labelStep !== 0) return;
      const xLabel = makeSvg("text", {
        x: xAt(i),
        y: T + plotH + 18,
        "text-anchor": "middle",
        class: "axisLabel",
      });
      xLabel.textContent = shortDate(w);
      chart.append(xLabel);
    });
    const series = [
      { key: "all", map: allMap, cls: "all", label: "unggahan" },
      { key: "first", map: firstMap, cls: "first", label: "tim pertama muncul" },
    ];
    for (const s of series) {
      const pts = weeks.map((w, i) => [
        xAt(i),
        yAt(s.map.get(w) || 0),
      ]);
      if (pts.length > 1) {
        const line = makeSvg("polyline", {
          points: pts.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" "),
          class: "trendLine " + s.cls,
        });
        chart.append(line);
      }
      weeks.forEach((w, i) => {
        const val = s.map.get(w) || 0;
        const dot = makeSvg("circle", {
          cx: xAt(i),
          cy: yAt(val),
          r: 3.6,
          class: "trendPoint " + s.cls,
        });
        const tip = makeSvg("title", {});
        tip.textContent =
          weekRange(w) + " · " + val + " " + s.label;
        dot.append(tip);
        chart.append(dot);
      });
    }
    section.append(chart);
    const details = node("details", "trendData");
    details.append(node("summary", "", "Lihat angka per minggu"));
    const ul = node("ul", "trendList");
    for (const w of weeks) {
      const li = node("li");
      li.append(
        node("span", "", weekRange(w)),
        node(
          "b",
          "",
          (allMap.get(w) || 0) +
            " unggahan · " +
            (firstMap.get(w) || 0) +
            " tim pertama",
        ),
      );
      ul.append(li);
    }
    details.append(ul);
    section.append(details);
    section.append(
      node(
        "p",
        "storyNote",
        scoped.length +
          " unggahan untuk " +
          rows.length +
          " tim pada filter ini; " +
          weeks.length +
          " minggu teramati.",
      ),
    );
    return section;
  }

  function renderMatrix(rows, v, currentTab) {
    const section = node("section", "atlasStory matrixStory");
    section.setAttribute("aria-labelledby", "atlasMatrixTitle");
    const head = node("div", "storyHead");
    const titleWrap = node("div");
    const title = node("h2", "", "Wilayah × klaster");
    title.id = "atlasMatrixTitle";
    titleWrap.append(
      title,
      node(
        "p",
        "storyNote",
        "Jumlah tim unik per wilayah dan klaster. Pilih angka untuk membuka direktori terfilter.",
      ),
    );
    head.append(titleWrap);
    section.append(head);
    const matrixRows = rows.filter(
      (i) =>
        i &&
        i.region &&
        Array.isArray(i.clusters) &&
        i.clusters.some((c) => c),
    );
    const excluded = rows.length - matrixRows.length;
    const coverage =
      matrixRows.length +
      " dari " +
      rows.length +
      " tim memiliki wilayah dan klaster" +
      (excluded
        ? " · " +
          excluded +
          " tim tanpa wilayah/klaster tidak termasuk matriks"
        : "");
    if (!matrixRows.length) {
      section.append(
        node(
          "p",
          "storyEmpty",
          "Belum ada tim dengan wilayah dan klaster pada pilihan ini. " +
            coverage +
            ".",
        ),
      );
    } else {
      const regionList = countBy(matrixRows, (i) => i.region).map(
        ([name]) => name,
      );
      const clusterList = countBy(matrixRows, (i) => i.clusters).map(
        ([name]) => name,
      );
      const cellCounts = new Map();
      const rowTotals = new Map();
      const colTotals = new Map();
      let maxCell = 0;
      for (const i of matrixRows) {
        rowTotals.set(i.region, (rowTotals.get(i.region) || 0) + 1);
        const seen = new Set();
        for (const c of i.clusters) {
          if (!c || seen.has(c)) continue;
          seen.add(c);
          const k = i.region + "\u0000" + c;
          const next = (cellCounts.get(k) || 0) + 1;
          cellCounts.set(k, next);
          colTotals.set(c, (colTotals.get(c) || 0) + 1);
          if (next > maxCell) maxCell = next;
        }
      }
      const homeUrl = (region, cluster) => {
        const q = new URLSearchParams();
        q.set("status", currentTab || "all");
        if (v.period) q.set("period", String(v.period));
        if (v.province) q.set("province", String(v.province));
        q.set("region", region);
        q.set("cluster", cluster);
        return "/?" + q.toString();
      };
      const wrap = node("div", "matrixWrap");
      wrap.tabIndex = 0;
      wrap.setAttribute("role", "region");
      wrap.setAttribute("aria-label", "Matriks wilayah dan klaster");
      const table = node("table", "matrix heatmap");
      table.append(node("caption", "", coverage));
      const thead = node("thead");
      const headRow = node("tr");
      const corner = node("th", "", "Wilayah");
      corner.setAttribute("scope", "col");
      headRow.append(corner);
      for (const c of clusterList) {
        const th = node("th", "", c);
        th.setAttribute("scope", "col");
        headRow.append(th);
      }
      const totalHead = node("th", "", "Total");
      totalHead.setAttribute("scope", "col");
      headRow.append(totalHead);
      thead.append(headRow);
      table.append(thead);
      const tbody = node("tbody");
      for (const region of regionList) {
        const tr = node("tr");
        const th = node("th", "", region);
        th.setAttribute("scope", "row");
        tr.append(th);
        for (const cluster of clusterList) {
          const n = cellCounts.get(region + "\u0000" + cluster) || 0;
          const td = node("td");
          if (n) {
            const a = link(
              String(n),
              homeUrl(region, cluster),
              "matrixCell heat-" + levelOf(n, maxCell),
            );
            a.setAttribute(
              "aria-label",
              region + " × " + cluster + ": " + n + " tim unik",
            );
            td.append(a);
          } else {
            const span = node("span", "matrixCell isZero", "0");
            span.setAttribute(
              "aria-label",
              region + " × " + cluster + ": 0 tim unik",
            );
            td.append(span);
          }
          tr.append(td);
        }
        tr.append(node("td", "matrixTotal", String(rowTotals.get(region) || 0)));
        tbody.append(tr);
      }
      table.append(tbody);
      const tfoot = node("tfoot");
      const footRow = node("tr");
      const footHead = node("th", "", "Total");
      footHead.setAttribute("scope", "row");
      footRow.append(footHead);
      for (const c of clusterList)
        footRow.append(node("td", "", String(colTotals.get(c) || 0)));
      footRow.append(node("td", "", String(matrixRows.length)));
      tfoot.append(footRow);
      table.append(tfoot);
      wrap.append(table);
      section.append(wrap);
      section.append(
        node(
          "p",
          "storyNote matrixCoverage",
          "Cakupan: " +
            coverage +
            ". Satu tim dapat masuk beberapa klaster; total dihitung dari ID unik.",
        ),
      );
    }
    const regionCounts = countBy(rows, (i) => i.region).slice(0, 3);
    if (regionCounts.length) {
      const p = node("p", "topRegions");
      p.append(node("span", "", "Pulau teratas: "));
      regionCounts.forEach(([name, n], idx) => {
        const q = new URLSearchParams({ status: currentTab || "all" });
        if (v.period) q.set("period", String(v.period));
        if (v.province) q.set("province", String(v.province));
        q.set("region", name);
        if (idx) p.append(node("span", "", " · "));
        p.append(link(name + " (" + n + ")", "/?" + q.toString()));
      });
      section.append(p);
    }
    return section;
  }

  function renderBreakdown(rows, v, history, currentTab) {
    const box = $("#breakdown");
    if (!box) return;
    box.replaceChildren(
      renderTrend(rows, history),
      renderMatrix(rows, v, currentTab),
    );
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
    const maxCount = regionCounts.reduce((m, [, n]) => Math.max(m, n), 0);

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

    renderBreakdown(rows, v, history, currentTab);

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
