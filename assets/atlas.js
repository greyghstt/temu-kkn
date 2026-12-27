/* Atlas stories: weekly publication heat strip, 7-day deadlines, region × cluster matrix. */
function atlasStories(rows, v) {
  rows = Array.isArray(rows) ? rows : [];
  v = v || {};
  const breakdown = document.getElementById("breakdown");
  if (!breakdown) return;
  breakdown.replaceChildren();
  if (!rows.length) {
    breakdown.append(
      node("p", "storyEmpty", "Tidak ada data untuk pilihan ini."),
    );
    return;
  }
  const currentTab = typeof tab !== "undefined" ? tab : "all";
  const history =
    typeof historyRows !== "undefined" && Array.isArray(historyRows)
      ? historyRows
      : [];
  const WIB_OFFSET = 25200000;
  const wibDate = (value) => {
    const t = Date.parse(value);
    if (!Number.isFinite(t)) return "";
    return new Date(t + WIB_OFFSET).toISOString().slice(0, 10);
  };
  const todayIso = () =>
    new Date(Date.now() + WIB_OFFSET).toISOString().slice(0, 10);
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
  const fmt = (iso, opts) =>
    new Intl.DateTimeFormat(
      "id-ID",
      Object.assign({ timeZone: "UTC" }, opts),
    ).format(new Date(iso + "T00:00:00Z"));
  const shortDate = (iso) => fmt(iso, { day: "numeric", month: "short" });
  const longDate = (iso) =>
    fmt(iso, { day: "numeric", month: "short", year: "numeric" });
  const weekday = (iso) => fmt(iso, { weekday: "short" });
  const fullWeekday = (iso) => fmt(iso, { weekday: "long" });
  const monthShort = (iso) => fmt(iso, { month: "short" });
  const dayNumber = (iso) => fmt(iso, { day: "numeric" });
  const weekRange = (start) =>
    longDate(start) + " – " + longDate(addDays(start, 6));
  const scope = new Set(rows.map((i) => i.id));
  const scopedHistory = history.filter(
    (h) => h && scope.has(h.latestId) && wibDate(h.publishedAt),
  );
  const today = todayIso();
  const currentWeek = weekStart(today);

  const heatSection = node("section", "atlasStory heatStory");
  heatSection.setAttribute("aria-labelledby", "atlasHeatTitle");
  const heatHead = node("div", "storyHead");
  const heatTitleWrap = node("div");
  const heatTitle = node("h2", "", "Kapan tim muncul?");
  heatTitle.id = "atlasHeatTitle";
  heatTitleWrap.append(
    heatTitle,
    node(
      "p",
      "storyNote",
      "Unggahan publikasi per minggu dalam WIB. Minggu di luar rentang data tidak ditampilkan.",
    ),
  );
  const modeWrap = node("div", "heatModes");
  modeWrap.setAttribute("role", "group");
  modeWrap.setAttribute("aria-label", "Mode publikasi");
  const allBtn = btn("Semua unggahan", () => setMode("all"));
  const firstBtn = btn("Tim pertama muncul", () => setMode("first"));
  allBtn.type = "button";
  firstBtn.type = "button";
  modeWrap.append(allBtn, firstBtn);
  heatHead.append(heatTitleWrap, modeWrap);
  const heatLegend = node("div", "heatLegend");
  heatLegend.append(node("span", "", "Sedikit"));
  for (let i = 0; i <= 4; i++)
    heatLegend.append(node("span", "heatSwatch heat-" + i));
  heatLegend.append(node("span", "", "Banyak"));
  const heatStrip = node("div", "heatStrip");
  heatStrip.setAttribute("role", "group");
  heatStrip.setAttribute("aria-label", "Minggu publikasi");
  const heatCoverage = node("p", "storyNote");
  const heatDetail = node("div", "heatDetail");
  heatDetail.setAttribute("aria-live", "polite");
  heatSection.append(heatHead, heatLegend, heatStrip, heatCoverage, heatDetail);

  let mode = "all";
  let selectedWeek = null;
  let heatData = null;

  function activePosts() {
    if (mode === "first") {
      const earliest = new Map();
      for (const h of scopedHistory) {
        const prev = earliest.get(h.latestId);
        if (!prev || Date.parse(h.publishedAt) < Date.parse(prev.publishedAt))
          earliest.set(h.latestId, h);
      }
      return Array.from(earliest.values());
    }
    return scopedHistory.slice();
  }
  function computeHeat() {
    const posts = activePosts();
    if (!posts.length)
      return {
        posts,
        weeks: [],
        counts: new Map(),
        max: 0,
        min: "",
        maxDate: "",
      };
    const dates = posts
      .map((h) => wibDate(h.publishedAt))
      .filter(Boolean)
      .sort();
    const min = dates[0];
    const maxDate = dates[dates.length - 1];
    const countsByWeek = new Map();
    for (const h of posts) {
      const d = wibDate(h.publishedAt);
      if (!d) continue;
      const w = weekStart(d);
      countsByWeek.set(w, (countsByWeek.get(w) || 0) + 1);
    }
    const weeks = [];
    for (let w = weekStart(min); w <= weekStart(maxDate); w = addDays(w, 7))
      weeks.push(w);
    let max = 0;
    for (const w of weeks) max = Math.max(max, countsByWeek.get(w) || 0);
    return { posts, weeks, counts: countsByWeek, max, min, maxDate };
  }
  function heatLevel(count, max) {
    if (!count) return 0;
    if (max <= 1) return 4;
    return Math.min(4, Math.max(1, Math.ceil((count / max) * 4)));
  }
  function renderHeatDetail() {
    heatDetail.replaceChildren();
    if (!heatData || !heatData.posts.length) return;
    if (!selectedWeek) {
      heatDetail.append(
        node(
          "p",
          "storyNote",
          "Pilih satu minggu untuk melihat unggahan pada minggu itu.",
        ),
      );
      return;
    }
    const list = heatData.posts
      .filter((h) => weekStart(wibDate(h.publishedAt)) === selectedWeek)
      .sort((a, b) => Date.parse(b.publishedAt) - Date.parse(a.publishedAt));
    heatDetail.append(
      node(
        "h3",
        "",
        "Minggu " + weekRange(selectedWeek) + " · " + list.length + " unggahan",
      ),
    );
    if (!list.length) {
      heatDetail.append(
        node("p", "storyNote", "Tidak ada unggahan pada minggu ini."),
      );
      return;
    }
    const ul = node("ul", "heatList");
    for (const h of list) {
      const li = node("li");
      const a = link(
        h.title || "Tim tanpa nama",
        "/oprec/" + encodeURIComponent(h.id) + "/",
      );
      const meta = [shortDate(wibDate(h.publishedAt)), h.kindLabel, h.province]
        .filter(Boolean)
        .join(" · ");
      li.append(a, node("span", "heatMeta", meta));
      ul.append(li);
    }
    heatDetail.append(ul);
  }
  function selectWeek(w) {
    selectedWeek = selectedWeek === w ? null : w;
    for (const b of Array.from(heatStrip.children)) {
      b.setAttribute(
        "aria-pressed",
        b.dataset.week === selectedWeek ? "true" : "false",
      );
    }
    renderHeatDetail();
  }
  function renderHeat() {
    allBtn.setAttribute("aria-pressed", mode === "all" ? "true" : "false");
    firstBtn.setAttribute("aria-pressed", mode === "first" ? "true" : "false");
    heatData = computeHeat();
    if (selectedWeek && !heatData.weeks.includes(selectedWeek))
      selectedWeek = null;
    heatStrip.replaceChildren();
    if (!heatData.posts.length) {
      heatCoverage.textContent = "Belum ada data publikasi untuk pilihan ini.";
      renderHeatDetail();
      return;
    }
    for (const w of heatData.weeks) {
      const count = heatData.counts.get(w) || 0;
      const cls =
        "heatCell heat-" +
        heatLevel(count, heatData.max) +
        (w === currentWeek ? " isCurrent" : "");
      const b = btn("", () => selectWeek(w), cls);
      b.type = "button";
      b.dataset.week = w;
      b.setAttribute("aria-pressed", selectedWeek === w ? "true" : "false");
      b.setAttribute(
        "aria-label",
        "Minggu " + weekRange(w) + " · " + count + " unggahan",
      );
      b.append(
        node("span", "heatWeek", shortDate(w)),
        node("b", "", String(count)),
      );
      heatStrip.append(b);
    }
    const currentInRange = heatData.weeks.includes(currentWeek);
    heatCoverage.textContent =
      "Rentang data: " +
      longDate(heatData.min) +
      " – " +
      longDate(heatData.maxDate) +
      " (WIB). " +
      heatData.weeks.length +
      " minggu teramati; minggu tanpa unggahan di dalam rentang ditandai 0." +
      (currentInRange ? " Minggu ini ditandai." : "");
    renderHeatDetail();
  }
  function setMode(next) {
    if (mode === next) return;
    mode = next;
    selectedWeek = null;
    renderHeat();
  }

  const deadlineSection = node("section", "atlasStory deadlineStory");
  deadlineSection.setAttribute("aria-labelledby", "atlasDeadlineTitle");
  const deadlineHead = node("div", "storyHead");
  const deadlineTitleWrap = node("div");
  const deadlineTitle = node("h2", "", "Tenggat 7 hari");
  deadlineTitle.id = "atlasDeadlineTitle";
  const deadlineEnd = addDays(today, 6);
  deadlineTitleWrap.append(
    deadlineTitle,
    node(
      "p",
      "storyNote",
      longDate(today) +
        " – " +
        longDate(deadlineEnd) +
        " · WIB · pilih tanggal untuk membuka Agenda",
    ),
  );
  deadlineHead.append(
    deadlineTitleWrap,
    link("Agenda →", "/tenggat/", "storyLink"),
  );
  const deadlineStrip = node("div", "deadlineStrip");
  const deadlineCounts = new Map(counts(rows, (i) => i.deadline));
  let deadlineTotal = 0;
  for (let n = 0; n < 7; n++) {
    const iso = addDays(today, n);
    const c = deadlineCounts.get(iso) || 0;
    deadlineTotal += c;
    const cls =
      "deadlineDay" + (c ? " has" : "") + (iso === today ? " today" : "");
    const a = link("", "/tenggat/?date=" + encodeURIComponent(iso), cls);
    a.setAttribute(
      "aria-label",
      fullWeekday(iso) +
        ", " +
        longDate(iso) +
        " · " +
        c +
        " tenggat · buka Agenda",
    );
    a.append(
      node("span", "", weekday(iso)),
      node("b", "", dayNumber(iso)),
      node("span", "", monthShort(iso)),
      node("strong", "", String(c)),
    );
    deadlineStrip.append(a);
  }
  deadlineSection.append(deadlineStrip);
  deadlineSection.append(
    node(
      "p",
      "storyNote",
      deadlineTotal
        ? "Angka di bawah tanggal adalah jumlah kelompok dengan tenggat pada hari itu."
        : "Tidak ada tenggat dalam 7 hari pada pilihan ini.",
    ),
  );

  const matrixSection = node("section", "atlasStory matrixStory");
  matrixSection.setAttribute("aria-labelledby", "atlasMatrixTitle");
  const matrixHead = node("div", "storyHead");
  const matrixTitleWrap = node("div");
  const matrixTitle = node("h2", "", "Wilayah × klaster");
  matrixTitle.id = "atlasMatrixTitle";
  matrixTitleWrap.append(
    matrixTitle,
    node(
      "p",
      "storyNote",
      "Jumlah kelompok unik. Pilih sel untuk membuka direktori terfilter.",
    ),
  );
  matrixHead.append(matrixTitleWrap);
  matrixSection.append(matrixHead);
  const matrixRows = rows.filter(
    (i) =>
      i && i.region && Array.isArray(i.clusters) && i.clusters.some((c) => c),
  );
  const excluded = rows.length - matrixRows.length;
  function homeUrl(region, cluster) {
    const q = new URLSearchParams();
    q.set("status", currentTab || "all");
    if (v.period) q.set("period", String(v.period));
    if (v.province) q.set("province", String(v.province));
    q.set("region", region);
    q.set("cluster", cluster);
    return "/?" + q.toString();
  }
  if (!matrixRows.length) {
    matrixSection.append(
      node(
        "p",
        "storyNote",
        "Belum ada kelompok dengan wilayah dan klaster pada pilihan ini.",
      ),
    );
  } else {
    const regionList = counts(matrixRows, (i) => i.region).map(
      ([name]) => name,
    );
    const clusterList = counts(matrixRows, (i) => i.clusters).map(
      ([name]) => name,
    );
    const cellCounts = new Map();
    const rowTotals = new Map();
    const colTotals = new Map();
    for (const i of matrixRows) {
      rowTotals.set(i.region, (rowTotals.get(i.region) || 0) + 1);
      const seen = new Set();
      for (const c of i.clusters) {
        if (!c || seen.has(c)) continue;
        seen.add(c);
        const k = i.region + "\u0000" + c;
        cellCounts.set(k, (cellCounts.get(k) || 0) + 1);
        colTotals.set(c, (colTotals.get(c) || 0) + 1);
      }
    }
    const wrap = node("div", "matrixWrap");
    wrap.tabIndex = 0;
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", "Matriks wilayah dan klaster");
    const table = node("table", "matrix");
    table.append(
      node(
        "caption",
        "",
        matrixRows.length +
          " kelompok dengan wilayah dan klaster" +
          (excluded
            ? " · " + excluded + " tanpa wilayah/klaster tidak ditampilkan"
            : ""),
      ),
    );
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
        const a = link(
          String(n),
          homeUrl(region, cluster),
          "matrixCell" + (n ? "" : " isZero"),
        );
        a.setAttribute(
          "aria-label",
          region + " × " + cluster + ": " + n + " kelompok",
        );
        td.append(a);
        tr.append(td);
      }
      tr.append(node("td", "", String(rowTotals.get(region) || 0)));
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
    matrixSection.append(wrap);
    matrixSection.append(
      node(
        "p",
        "storyNote",
        "Satu kelompok dapat masuk beberapa klaster; total dihitung dari ID unik." +
          (excluded
            ? " " +
              excluded +
              " kelompok tanpa wilayah atau klaster tidak termasuk matriks."
            : ""),
      ),
    );
  }
  const provinceCounts = counts(
    rows,
    (i) => i.province || "Belum terpetakan",
  ).filter(([name]) => name !== "Belum terpetakan");
  if (provinceCounts.length) {
    const peak = provinceCounts[0][1];
    const leaders = provinceCounts
      .filter(([, n]) => n === peak)
      .map(([name]) => name + " (" + peak + ")");
    const shown = leaders.slice(0, 3);
    matrixSection.append(
      node(
        "p",
        "storyNote",
        "Provinsi terbanyak: " +
          shown.join(", ") +
          (leaders.length > shown.length
            ? ", dan " + (leaders.length - shown.length) + " lainnya"
            : "") +
          ".",
      ),
    );
  }

  breakdown.append(heatSection, deadlineSection, matrixSection);
  renderHeat();
}

(function () {
  if (typeof draw !== "function" || typeof atlasStories !== "function") return;
  var baseDraw = draw;
  try {
    draw = function (rows, v) {
      baseDraw(rows, v);
      var box = document.getElementById("breakdown");
      if (
        box &&
        !box.querySelector(".atlasStory") &&
        !box.querySelector(".storyEmpty")
      )
        atlasStories(rows, v);
    };
  } catch (e) {}
})();
