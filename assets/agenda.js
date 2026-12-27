(function () {
  "use strict";
  var root = document.getElementById("agendaList");
  if (!root) return;
  var KEY = "indeks-kkn-tersimpan";
  var state = { range: "week", filter: "all", day: null, month: null };
  const requestedDay = new URLSearchParams(location.search).get("date");
  if (
    /^\d{4}-\d{2}-\d{2}$/.test(requestedDay || "") &&
    !isNaN(Date.parse(requestedDay))
  ) {
    state.day = requestedDay;
    state.month = requestedDay.slice(0, 7);
    state.range = "month";
  }
  var savedIds = new Set(),
    aliases = {},
    aliasPromise = null;
  var events = Array.from(root.querySelectorAll(".event")).map(function (el) {
    return {
      el: el,
      date: el.dataset.date || "",
      end: el.dataset.end || el.dataset.date || "",
      kind: el.dataset.kind || "team",
      id: el.dataset.id || "",
    };
  });
  var sections = Array.from(root.querySelectorAll(".day"));
  var MONTHS = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split(" ");
  var DAYS = "Min Sen Sel Rab Kam Jum Sab".split(" ");
  function todayIso() {
    return new Date(Date.now() + 25200000).toISOString().slice(0, 10);
  }
  function addDays(iso, n) {
    var d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  function formatDay(iso) {
    return new Intl.DateTimeFormat("id-ID", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    }).format(new Date(iso + "T00:00:00Z"));
  }
  function monthLabel(ym) {
    return MONTHS[parseInt(ym.slice(5, 7), 10) - 1] + " " + ym.slice(0, 4);
  }
  function readSaved() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY));
      return Array.isArray(v) ? v : [];
    } catch (e) {
      return [];
    }
  }
  function canon(id) {
    return aliases[id] || id;
  }
  function refreshSaved() {
    savedIds = new Set(readSaved().map(canon));
  }
  function loadAliases() {
    if (aliasPromise) return aliasPromise;
    aliasPromise = fetch("/data.json")
      .then(function (r) {
        return r.ok ? r.json() : {};
      })
      .then(function (d) {
        aliases = d.aliases || {};
        refreshSaved();
      })
      .catch(function () {});
    return aliasPromise;
  }
  function covers(m, day) {
    return m.date <= day && day <= m.end;
  }
  function countDay(day) {
    var n = 0;
    events.forEach(function (m) {
      if (state.filter === "campus" && m.kind !== "campus") return;
      if (
        state.filter === "saved" &&
        (m.kind !== "team" || !savedIds.has(canon(m.id)))
      )
        return;
      if (covers(m, day)) n++;
    });
    return n;
  }
  function buildWeek() {
    var strip = document.getElementById("weekStrip");
    if (!strip) return;
    strip.replaceChildren();
    var t = todayIso();
    for (var i = 0; i < 7; i++) {
      var iso = addDays(t, i),
        d = new Date(iso + "T00:00:00Z"),
        c = countDay(iso);
      var b = document.createElement("button");
      b.type = "button";
      b.className = "weekDay";
      b.dataset.day = iso;
      b.setAttribute("aria-pressed", state.day === iso ? "true" : "false");
      b.setAttribute("aria-label", formatDay(iso) + " · " + c + " acara");
      var s = document.createElement("span");
      s.textContent = DAYS[d.getUTCDay()];
      var bb = document.createElement("b");
      bb.textContent = String(d.getUTCDate());
      var sm = document.createElement("small");
      sm.textContent = String(c);
      b.append(s, bb, sm);
      b.addEventListener("click", function () {
        var day = this.dataset.day;
        state.day = state.day === day ? null : day;
        render();
        var again = strip.querySelector('[data-day="' + day + '"]');
        if (again) again.focus();
      });
      strip.append(b);
    }
  }
  function buildMonth() {
    var grid = document.getElementById("monthGrid"),
      title = document.getElementById("monthTitle");
    if (!grid) return;
    var ym = state.month || todayIso().slice(0, 7);
    var y = parseInt(ym.slice(0, 4), 10),
      m = parseInt(ym.slice(5, 7), 10);
    if (title) title.textContent = monthLabel(ym);
    grid.replaceChildren();
    ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"].forEach(function (w) {
      var s = document.createElement("small");
      s.textContent = w;
      grid.append(s);
    });
    var start = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7;
    var days = new Date(Date.UTC(y, m, 0)).getUTCDate();
    for (var i = 0; i < start; i++) {
      var pad = document.createElement("span");
      pad.className = "pad";
      grid.append(pad);
    }
    for (var d = 1; d <= days; d++) {
      var iso = ym + "-" + String(d).padStart(2, "0"),
        c = countDay(iso),
        el;
      if (c) {
        el = document.createElement("button");
        el.type = "button";
        el.className = "has";
        el.dataset.day = iso;
        el.setAttribute("aria-pressed", String(state.day === iso));
        el.setAttribute("aria-label", formatDay(iso) + " · " + c + " acara");
        el.addEventListener("click", function () {
          var day = this.dataset.day;
          state.day = state.day === day ? null : day;
          render();
          var again = grid.querySelector('[data-day="' + day + '"]');
          if (again) again.focus();
        });
      } else {
        el = document.createElement("span");
        el.className = "dayCell";
        el.dataset.day = iso;
      }
      el.textContent = String(d);
      if (c) {
        var sm = document.createElement("small");
        sm.textContent = String(c);
        el.append(sm);
      }
      grid.append(el);
    }
  }
  function render() {
    refreshSaved();
    var today = todayIso(),
      visible = new Set(),
      note = "";
    var candidates = events.filter(function (m) {
      if (state.filter === "campus") return m.kind === "campus";
      if (state.filter === "saved")
        return m.kind === "team" && savedIds.has(canon(m.id));
      return true;
    });
    var matched = candidates.filter(function (m) {
      if (state.day) return covers(m, state.day);

      if (state.range === "today") return covers(m, today);
      if (state.range === "week") {
        var end = addDays(today, 6);
        return m.date <= end && m.end >= today;
      }
      if (state.range === "month") {
        var ym = state.month || today.slice(0, 7);
        return (
          m.date.slice(0, 7) === ym ||
          (m.date <= ym + "-31" && m.end >= ym + "-01")
        );
      }
      return true;
    });
    if (matched.length) {
      matched.forEach(function (m) {
        visible.add(m.el);
      });
    } else if (state.filter === "saved" && !savedIds.size) {
      note = "Belum ada tim tersimpan.";
    } else {
      var next = candidates
        .filter(function (m) {
          return m.end >= today;
        })
        .sort(function (a, b) {
          return a.date.localeCompare(b.date);
        })[0];
      if (next) {
        visible.add(next.el);
        note = "Tidak ada acara pada rentang ini. Berikutnya:";
      } else {
        note = "Belum ada acara pada rentang ini.";
      }
    }
    events.forEach(function (m) {
      m.el.hidden = !visible.has(m.el);
    });
    sections.forEach(function (sec) {
      sec.hidden = !Array.from(sec.querySelectorAll(".event")).some(
        function (el) {
          return !el.hidden;
        },
      );
    });
    var empty = document.getElementById("agendaEmpty");
    if (empty) {
      empty.replaceChildren();
      empty.hidden = !note;
      if (note) {
        empty.append(document.createTextNode(note + " "));
        if (state.filter === "saved" && !savedIds.size) {
          var a = document.createElement("a");
          a.href = "/";
          a.textContent = "Cari tim →";
          empty.append(a);
        }
      }
    }
    document.querySelectorAll("[data-range]").forEach(function (b) {
      var on = b.dataset.range === state.range;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll("[data-filter]").forEach(function (b) {
      var on = b.dataset.filter === state.filter;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
    });
    var grid = document.querySelector(".agendaGrid");
    if (grid) grid.classList.toggle("monthOpen", state.range === "month");
    var hr = document.getElementById("agendaRange");
    if (hr) {
      hr.textContent = state.day
        ? formatDay(state.day)
        : state.range === "today"
          ? "Hari ini · " + formatDay(today)
          : state.range === "week"
            ? "7 hari · " +
              formatDay(today) +
              "–" +
              formatDay(addDays(today, 6))
            : state.range === "month"
              ? "Bulan · " + monthLabel(state.month || today.slice(0, 7))
              : "Semua tanggal";
    }
    buildWeek();
    buildMonth();
  }
  function wireTabs(selector, attr, key) {
    var tabs = Array.from(document.querySelectorAll(selector));
    tabs.forEach(function (tab, idx) {
      tab.addEventListener("click", function () {
        state[key] = tab.dataset[attr];
        state.day = null;
        if (key === "filter" && state.filter === "campus") state.range = "all";
        if (key === "filter" && tab.dataset.filter === "saved")
          loadAliases().then(render);
        render();
      });
      tab.addEventListener("keydown", function (ev) {
        var i = idx,
          n = tabs.length;
        if (ev.key === "ArrowRight" || ev.key === "ArrowDown")
          i = (idx + 1) % n;
        else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp")
          i = (idx - 1 + n) % n;
        else if (ev.key === "Home") i = 0;
        else if (ev.key === "End") i = n - 1;
        else return;
        ev.preventDefault();
        tabs[i].focus();
        tabs[i].click();
      });
    });
  }
  function shiftMonth(delta) {
    state.day = null;
    var ym = state.month || todayIso().slice(0, 7);
    var y = parseInt(ym.slice(0, 4), 10),
      m = parseInt(ym.slice(5, 7), 10) + delta;
    if (m < 1) {
      m = 12;
      y--;
    }
    if (m > 12) {
      m = 1;
      y++;
    }
    state.month = String(y) + "-" + String(m).padStart(2, "0");
    render();
  }
  wireTabs("[data-range]", "range", "range");
  wireTabs("[data-filter]", "filter", "filter");
  var prev = document.getElementById("prevMonth"),
    next = document.getElementById("nextMonth");
  if (prev)
    prev.addEventListener("click", function () {
      shiftMonth(-1);
    });
  if (next)
    next.addEventListener("click", function () {
      shiftMonth(1);
    });
  document.addEventListener("click", function (ev) {
    if (ev.target.closest && ev.target.closest(".save")) {
      setTimeout(function () {
        refreshSaved();
        if (state.filter === "saved") render();
        else {
          buildWeek();
          buildMonth();
        }
      }, 0);
    }
  });
  window.addEventListener("storage", function (ev) {
    if (ev.key === KEY) {
      refreshSaved();
      render();
    }
  });
  window.addEventListener("pageshow", function () {
    refreshSaved();
    render();
  });
  refreshSaved();
  if (savedIds.size) loadAliases().then(render);
  render();
})();
