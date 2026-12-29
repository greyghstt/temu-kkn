(function () {
  "use strict";
  var root = document.getElementById("agendaList");
  if (!root) return;
  var KEY = "indeks-kkn-tersimpan";
  var MONTHS = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split(" ");
  var DAYS = "Min Sen Sel Rab Kam Jum Sab".split(" ");
  var KIND_ORDER = {
    registration_open: 0,
    registration_close: 1,
    screening: 2,
    interview: 3,
    results: 4,
    briefing: 5,
    deployment: 6,
    campus: 7,
  };
  var SOURCE_LABELS = {
    announcement: "Pengumuman publik",
    guide: "Panduan",
    poster: "Poster",
    campus: "Kalender akademik UGM",
  };
  var STATUS_FALLBACK = {
    open: "Dibuka",
    future: "Segera buka",
    closed: "Ditutup",
    unknown: "Cek jadwal",
    verify: "Cek jadwal",
  };
  var state = { range: "week", filter: "all", type: "", day: null, month: null };
  var params = new URLSearchParams(location.search);
  var requestedDay = params.get("date");
  if (/^\d{4}-\d{2}-\d{2}$/.test(requestedDay || "") && validDate(requestedDay)) {
    state.day = requestedDay;
    state.month = requestedDay.slice(0, 7);
    state.range = "month";
  }
  var qFilter = params.get("filter");
  if (["all", "team", "saved", "campus"].indexOf(qFilter) >= 0)
    state.filter = qFilter;
  var qRange = params.get("range");
  if (["today", "week", "month", "all"].indexOf(qRange) >= 0)
    state.range = qRange;

  var events = Array.from(root.querySelectorAll(".event")).map(function (el) {
    var d = el.dataset;
    return {
      id: d.eventId || "",
      scope: d.scope || "team",
      kind: d.kind || "team",
      label: d.label || "",
      date: d.date || "",
      end: d.end || d.date || "",
      at: d.at || "",
      timezone: d.timezone || "",
      precision: d.precision || (d.at ? "minute" : "date"),
      revised: d.revised === "true",
      source: d.source || "announcement",
      title: d.title || "",
      teamId: d.teamId || "",
      href: d.href || "",
      location: d.location || "",
      province: d.province || "",
      status: d.status || "",
      kindLabel: d.kindLabel || "",
      ics: d.ics || "",
      expiry: d.expiry || "",
      sourceUrl: d.sourceUrl || "",
      applyUrl: d.applyUrl || "",
    };
  });
  var qType = params.get("type");
  if (qType && events.some(function (ev) { return ev.kind === qType; }))
    state.type = qType;
  else if (qType === null && state.filter !== "campus" && !requestedDay && events.some(ev => ev.kind === "registration_close")) state.type = "registration_close";
  events.sort(compareEvents);
  var eventsById = {};
  events.forEach(function (ev) {
    if (ev.id) eventsById[ev.id] = ev;
  });
  root.replaceChildren();

  var savedIds = new Set(),
    aliasMap = {},
    aliasPromise = null;
  var detailDialog = null,
    detailTrigger = null,
    lastStateKey = "";

  function validDate(iso) {
    return (
      /^\d{4}-\d{2}-\d{2}$/.test(iso || "") &&
      !isNaN(Date.parse(iso + "T00:00:00Z"))
    );
  }
  function todayIso() {
    return new Date(Date.now() + 25200000).toISOString().slice(0, 10);
  }
  function addDays(iso, n) {
    var d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  function lastDayOfMonth(ym) {
    var y = parseInt(ym.slice(0, 4), 10),
      m = parseInt(ym.slice(5, 7), 10);
    return ym + "-" + String(new Date(Date.UTC(y, m, 0)).getUTCDate()).padStart(2, "0");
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
  function parseAt(ev) {
    if (!ev.at) return null;
    var d = new Date(ev.at);
    return isFinite(d.valueOf()) ? d : null;
  }
  function tzNote(tz) {
    tz = String(tz || "").trim();
    if (!tz || /^(WIB|UTC\+7|ASIA\/JAKARTA|\+07:00)$/i.test(tz)) return "";
    return " · zona asli " + tz;
  }
  function clockText(ev) {
    var d = parseAt(ev);
    if (!d) return "";
    var t = new Date(d.getTime() + 25200000);
    var clock =
      String(t.getUTCHours()).padStart(2, "0") +
      ":" +
      String(t.getUTCMinutes()).padStart(2, "0");
    return clock + " WIB" + tzNote(ev.timezone);
  }
  function isRange(ev) {
    return !!(ev.end && ev.end !== ev.date);
  }
  function whenText(ev) {
    if (ev.scope === "campus") {
      return isRange(ev)
        ? formatDay(ev.date) + "–" + formatDay(ev.end)
        : formatDay(ev.date);
    }
    var clock = clockText(ev);
    if (isRange(ev)) {
      var base = formatDay(ev.date) + "–" + formatDay(ev.end);
      if (clock)
        return (
          base +
          " · " +
          (ev.kind === "registration_open" ? "mulai " : "hingga ") +
          clock
        );
      return base;
    }
    return clock || "";
  }
  function expiryMs(ev) {
    if (ev.kind === "registration_open") return null;
    if (ev.expiry) {
      var t = Date.parse(ev.expiry);
      if (isFinite(t)) return t;
    }
    if (isRange(ev)) return Date.parse(ev.end + "T23:59:59+07:00");
    if (ev.at) {
      var t2 = Date.parse(ev.at);
      if (isFinite(t2)) return t2;
    }
    return Date.parse(ev.date + "T23:59:59+07:00");
  }
  function isPast(ev, now) {
    if (
      ev.scope === "team" &&
      ev.status === "closed" &&
      (ev.kind === "registration_open" || ev.kind === "registration_close")
    )
      return true;
    if (ev.kind === "registration_open") {
      var end = ev.end || ev.date;
      return Date.parse(end + "T23:59:59+07:00") < now;
    }
    var exp = expiryMs(ev);
    return exp != null && exp <= now;
  }
  function tentative(ev) {
    return ev.scope === "team" && ["unknown","verify"].includes(ev.status) && ["registration_open","registration_close"].includes(ev.kind);
  }
  function canCalendar(ev, now) {
    if (tentative(ev)) return false;
    if (
      ev.scope === "team" &&
      ev.status === "closed" &&
      (ev.kind === "registration_open" || ev.kind === "registration_close")
    )
      return false;
    return !isPast(ev, now);
  }
  function covers(ev, iso) {
    return ev.date <= iso && iso <= (ev.end || ev.date);
  }
  function overlaps(ev, start, end) {
    return ev.date <= end && (ev.end || ev.date) >= start;
  }
  function statusLabel(status) {
    if (typeof states !== "undefined" && states && states[status])
      return states[status];
    return STATUS_FALLBACK[status] || "Cek jadwal";
  }
  function sourceLabel(source) {
    return SOURCE_LABELS[source] || "Pengumuman publik";
  }
  function eventStatus(ev, now) {
    if (tentative(ev)) return "Tanggal perlu dikonfirmasi";
    if (
      ev.scope === "team" &&
      ev.status === "closed" &&
      (ev.kind === "registration_open" || ev.kind === "registration_close")
    )
      return "Ditutup";
    if (isPast(ev, now)) {
      if (ev.kind === "registration_close") return "Ditutup";
      if (ev.kind === "registration_open") return "Sudah dibuka";
      return "Sudah lewat";
    }
    if (covers(ev, todayIso())) return "Hari ini";
    return "Akan datang";
  }
  function closedLabel(ev, now) {
    if (tentative(ev)) return "Perlu konfirmasi";
    if (
      ev.scope === "team" &&
      ev.status === "closed" &&
      (ev.kind === "registration_open" || ev.kind === "registration_close")
    )
      return "Ditutup";
    if (isPast(ev, now)) {
      if (ev.kind === "registration_close") return "Ditutup";
      if (ev.kind === "registration_open") return "Sudah dibuka";
      return "Sudah lewat";
    }
    return "Ditutup";
  }
  function compareEvents(a, b) {
    return (
      a.date.localeCompare(b.date) ||
      (a.end || "").localeCompare(b.end || "") ||
      (KIND_ORDER[a.kind] == null ? 99 : KIND_ORDER[a.kind]) -
        (KIND_ORDER[b.kind] == null ? 99 : KIND_ORDER[b.kind]) ||
      (a.at || "").localeCompare(b.at || "") ||
      a.title.localeCompare(b.title)
    );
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
    return Object.prototype.hasOwnProperty.call(aliasMap, id)
      ? aliasMap[id]
      : id;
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
        aliasMap = d.aliases || {};
        refreshSaved();
      })
      .catch(function () {});
    return aliasPromise;
  }
  function candidate(ev) {
    if (state.filter === "campus" && ev.scope !== "campus") return false;
    if (state.filter === "team" && ev.scope !== "team") return false;
    if (
      state.filter === "saved" &&
      (ev.scope !== "team" || !savedIds.has(canon(ev.teamId)))
    )
      return false;
    if (state.type && ev.kind !== state.type) return false;
    return true;
  }
  function countDay(candidates, iso) {
    var n = 0;
    candidates.forEach(function (ev) {
      if (covers(ev, iso)) n++;
    });
    return n;
  }
  function setData(el, ev) {
    el.dataset.eventId = ev.id;
    el.dataset.scope = ev.scope;
    el.dataset.kind = ev.kind;
    el.dataset.label = ev.label;
    el.dataset.date = ev.date;
    el.dataset.end = ev.end;
    el.dataset.at = ev.at;
    el.dataset.timezone = ev.timezone;
    el.dataset.precision = ev.precision;
    el.dataset.revised = ev.revised ? "true" : "false";
    el.dataset.title = ev.title;
    el.dataset.teamId = ev.teamId;
    el.dataset.href = ev.href;
    el.dataset.location = ev.location;
    el.dataset.province = ev.province;
    el.dataset.status = ev.status;
    el.dataset.kindLabel = ev.kindLabel;
    el.dataset.ics = ev.ics;
    el.dataset.expiry = ev.expiry;
    el.dataset.source = ev.source;
    el.dataset.sourceUrl = ev.sourceUrl;
    el.dataset.applyUrl = ev.applyUrl;
  }
  function makeSaveButton(ev) {
    try {
      if (typeof saveButton === "function")
        return saveButton({ id: ev.teamId, title: ev.title });
    } catch (e) {}
    var b = document.createElement("button");
    b.type = "button";
    b.className = "save";
    b.dataset.id = ev.teamId;
    b.dataset.title = ev.title;
    b.setAttribute("aria-label", "Simpan " + ev.title);
    b.setAttribute("aria-pressed", "false");
    b.textContent = "Simpan";
    return b;
  }
  function eventNode(ev, now) {
    var el = document.createElement("div");
    el.className = "event" + (ev.scope === "campus" ? " campus" : "");
    setData(el, ev);
    var main = document.createElement("div");
    main.className = "eventMain";
    var tag = document.createElement("span");
    tag.className = "eventTag";
    tag.textContent =
      ev.scope === "campus" ? "Kampus · Agenda universitas" : ev.label;
    if (ev.revised) {
      tag.append(document.createTextNode(" "));
      var badge = document.createElement("span");
      badge.className = "badge-change";
      badge.textContent = "Berubah";
      tag.append(badge);
    }
    main.append(tag);
    if (ev.scope === "campus") {
      var strong = document.createElement("strong");
      strong.textContent = ev.title;
      main.append(strong);
    } else {
      var a = document.createElement("a");
      a.href = ev.href;
      a.textContent = ev.title;
      main.append(a);
    }
    var meta = document.createElement("small");
    meta.className = "eventMeta";
    if (ev.scope === "campus") {
      meta.textContent = whenText(ev) + " · " + eventStatus(ev, now);
    } else {
      var place = [ev.location, ev.province && !(ev.location || "").toLowerCase().includes(ev.province.toLowerCase()) ? ev.province : ""].filter(Boolean).join(", ");
      meta.textContent = [
        statusLabel(ev.status),
        eventStatus(ev, now),
        place,
      ]
        .filter(Boolean)
        .join(" · ");
    }
    main.append(meta);
    if (ev.scope !== "campus") {
      var when = document.createElement("small");
      when.className = "when";
      when.textContent = whenText(ev);
      if (when.textContent) main.append(when);
    }
    if (ev.scope === "campus" && ev.sourceUrl) {
      var src = document.createElement("a");
      src.className = "source";
      src.href = ev.sourceUrl;
      src.target = "_blank";
      src.rel = "noopener noreferrer nofollow";
      src.textContent = "Sumber kalender akademik ↗";
      main.append(src);
    }
    var actions = document.createElement("div");
    actions.className = "eventActions";
    var detail = document.createElement("button");
    detail.type = "button";
    detail.className = "eventDetail";
    detail.dataset.eventId = ev.id;
    detail.textContent = "Detail";
    detail.setAttribute(
      "aria-label",
      "Lihat detail " +
        (ev.scope === "campus" ? ev.title : ev.label + " " + ev.title),
    );
    actions.append(detail);
    if (canCalendar(ev, now)) {
      var cal = document.createElement("button");
      cal.type = "button";
      cal.className = "ics";
      cal.dataset.calendar = "";
      cal.setAttribute("aria-haspopup", "dialog");
      cal.textContent = "Kalender";
      cal.setAttribute(
        "aria-label",
        "Tambah " +
          (ev.scope === "campus" ? ev.title : ev.label + " " + ev.title) +
          " ke kalender",
      );
      actions.append(cal);
    } else {
      var closed = document.createElement("small");
      closed.className = "eventClosed";
      closed.textContent = closedLabel(ev, now);
      actions.append(closed);
    }
    if (ev.scope === "team") actions.append(makeSaveButton(ev));
    el.append(main, actions);
    return el;
  }
  function renderGroups(container, list, forcedDate, rangeStart, now, history) {
    var groups = {};
    list.forEach(function (ev) {
      var key =
        forcedDate ||
        (rangeStart && ev.date < rangeStart && ev.end >= rangeStart
          ? rangeStart
          : ev.date);
      (groups[key] = groups[key] || []).push(ev);
    });
    var keys = Object.keys(groups).sort();
    if (history) keys.reverse();
    keys.forEach(function (key) {
      var sec = document.createElement("section");
      sec.className = "day";
      sec.id = (history ? "h" : "d") + key;
      sec.dataset.day = key;
      var h2 = document.createElement("h2");
      var time = document.createElement("time");
      time.dateTime = key;
      time.textContent = formatDay(key);
      h2.append(time);
      sec.append(h2);
      groups[key].forEach(function (ev) {
        sec.append(eventNode(ev, now));
      });
      container.append(sec);
    });
  }
  function buildWeek(candidates, now) {
    var strip = document.getElementById("weekStrip");
    if (!strip) return;
    strip.replaceChildren();
    var t = todayIso();
    for (var i = 0; i < 7; i++) {
      var iso = addDays(t, i),
        d = new Date(iso + "T00:00:00Z"),
        c = countDay(candidates, iso);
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
  function buildMonth(candidates, now) {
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
      pad.setAttribute("aria-hidden", "true");
      grid.append(pad);
    }
    for (var d = 1; d <= days; d++) {
      var iso = ym + "-" + String(d).padStart(2, "0"),
        c = countDay(candidates, iso);
      var el = document.createElement("button");
      el.type = "button";
      el.className = c ? "has" : "dayCell";
      el.dataset.day = iso;
      el.setAttribute("aria-pressed", state.day === iso ? "true" : "false");
      el.setAttribute("aria-label", formatDay(iso) + " · " + c + " acara");
      el.textContent = String(d);
      if (c) {
        var sm = document.createElement("small");
        sm.textContent = String(c);
        el.append(sm);
      }
      el.addEventListener("click", function () {
        var day = this.dataset.day;
        state.day = state.day === day ? null : day;
        render();
        var again = grid.querySelector('[data-day="' + day + '"]');
        if (again) again.focus();
      });
      grid.append(el);
    }
  }
  function showEmpty(text, href, linkText) {
    var empty = document.getElementById("agendaEmpty");
    if (!empty) return;
    empty.replaceChildren();
    empty.hidden = false;
    empty.append(document.createTextNode(text + (linkText ? " " : "")));
    if (linkText) {
      var a = document.createElement("a");
      a.href = href;
      a.textContent = linkText;
      empty.append(a);
    }
  }
  function nextUpcoming(candidates, now) {
    return candidates
      .filter(function (ev) {
        return !isPast(ev, now);
      })
      .sort(compareEvents)[0];
  }
  function render() {
    refreshSaved();
    var now = Date.now(),
      today = todayIso();
    var candidates = events.filter(candidate);
    var empty = document.getElementById("agendaEmpty");
    if (empty) {
      empty.hidden = true;
      empty.replaceChildren();
    }
    var history = document.getElementById("agendaHistory"),
      historyList = document.getElementById("agendaHistoryList");
    if (history) history.hidden = true;
    if (historyList) historyList.replaceChildren();
    root.replaceChildren();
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
    var typeSel = document.getElementById("agendaType");
    if (typeSel && typeSel.value !== state.type) typeSel.value = state.type;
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
    buildWeek(candidates, now);
    buildMonth(candidates, now);
    if (state.filter === "saved" && !savedIds.size) {
      showEmpty("Belum ada tim tersimpan.", "/", "Cari tim →");
    } else if (state.filter === "saved" && !candidates.length) {
      showEmpty("Tim tersimpan belum punya jadwal.");
    } else if (state.day) {
      var dayMatches = candidates
        .filter(function (ev) {
          return covers(ev, state.day);
        })
        .sort(compareEvents);
      if (dayMatches.length) {
        renderGroups(root, dayMatches, state.day, null, now, false);
      } else {
        var nextDay = nextUpcoming(candidates, now);
        if (nextDay) {
          renderGroups(root, [nextDay], null, null, now, false);
          showEmpty("Tidak ada acara pada tanggal ini. Berikutnya:");
        } else {
          showEmpty("Tidak ada acara pada tanggal ini.");
        }
      }
    } else if (state.range !== "all") {
      var rangeStart, rangeEnd;
      if (state.range === "today") {
        rangeStart = today;
        rangeEnd = today;
      } else if (state.range === "week") {
        rangeStart = today;
        rangeEnd = addDays(today, 6);
      } else {
        var ym = state.month || today.slice(0, 7);
        rangeStart = ym + "-01";
        rangeEnd = lastDayOfMonth(ym);
      }
      var matched = candidates
        .filter(function (ev) {
          return !isPast(ev, now) && overlaps(ev, rangeStart, rangeEnd);
        })
        .sort(compareEvents);
      if (matched.length) {
        renderGroups(root, matched, null, rangeStart, now, false);
      } else {
        var next = nextUpcoming(candidates, now);
        if (next) {
          renderGroups(root, [next], null, null, now, false);
          showEmpty("Tidak ada acara pada rentang ini. Berikutnya:");
        } else {
          showEmpty("Belum ada acara pada rentang ini.");
        }
      }
    } else {
      var upcoming = candidates
        .filter(function (ev) {
          return !isPast(ev, now);
        })
        .sort(compareEvents);
      var past = candidates
        .filter(function (ev) {
          return isPast(ev, now);
        })
        .sort(function (a, b) {
          return compareEvents(b, a);
        });
      if (upcoming.length) {
        renderGroups(root, upcoming, null, null, now, false);
      } else {
        showEmpty(
          past.length
            ? "Tidak ada acara mendatang. Lihat riwayat di bawah."
            : "Belum ada acara.",
        );
      }
      if (past.length && history && historyList) {
        history.hidden = false;
        renderGroups(historyList, past, null, null, now, true);
      }
    }
    if (typeof paint === "function") paint();
  }
  function wireTabs(selector, attr, key) {
    var tabs = Array.from(document.querySelectorAll(selector));
    tabs.forEach(function (tab, idx) {
      tab.addEventListener("click", function () {
        state[key] = tab.dataset[attr];
        state.day = null;
        if (key === "range" && state.range === "month" && !state.month)
          state.month = todayIso().slice(0, 7);
        if (key === "filter" && state.filter === "campus") { state.range = "all"; state.type = ""; }
        if (key === "filter" && state.filter === "saved")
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
    state.range = "month";
    render();
  }
  function ensureDetailDialog() {
    if (detailDialog) return detailDialog;
    detailDialog = document.createElement("dialog");
    detailDialog.id = "event-detail";
    detailDialog.className = "eventDialog";
    detailDialog.setAttribute("aria-labelledby", "event-detail-title");
    detailDialog.addEventListener("close", function () {
      if (detailTrigger && detailTrigger.isConnected) detailTrigger.focus();
      detailTrigger = null;
    });
    document.body.append(detailDialog);
    return detailDialog;
  }
  function fact(dl, label, value) {
    var dt = document.createElement("dt");
    dt.textContent = label;
    var dd = document.createElement("dd");
    if (value instanceof Node) dd.append(value);
    else dd.textContent = value;
    dl.append(dt, dd);
  }
  function openDetail(ev) {
    detailTrigger = document.activeElement;
    var dialog = ensureDetailDialog();
    var now = Date.now();
    dialog.replaceChildren();
    var head = document.createElement("div");
    head.className = "dialogHead";
    var h2 = document.createElement("h2");
    h2.id = "event-detail-title";
    h2.textContent = ev.title;
    var close = document.createElement("button");
    close.type = "button";
    close.className = "dialogClose";
    close.setAttribute("aria-label", "Tutup");
    close.textContent = "×";
    close.addEventListener("click", function () {
      dialog.close();
    });
    head.append(h2, close);
    var body = document.createElement("div");
    body.className = "eventDialogBody";
    var kicker = document.createElement("p");
    kicker.className = "eventDialogKicker";
    kicker.textContent =
      (ev.scope === "campus" ? "Agenda kampus · Agenda universitas" : ev.label) +
      (ev.revised ? " · Berubah" : "");
    body.append(kicker);
    var dl = document.createElement("dl");
    dl.className = "eventFacts";
    fact(dl, "Jenis", ev.scope === "campus" ? "Agenda kampus" : ev.label);
    fact(
      dl,
      "Tanggal",
      formatDay(ev.date) + (isRange(ev) ? "–" + formatDay(ev.end) : ""),
    );
    var timeText;
    if (ev.scope === "campus") timeText = "Agenda universitas";
    else {
      var clock = clockText(ev);
      if (isRange(ev)) {
        timeText = clock
          ? (ev.kind === "registration_open" ? "Mulai " : "Hingga ") + clock
          : "Jam belum diumumkan";
      } else timeText = clock || "Jam belum diumumkan";
    }
    fact(dl, "Waktu", timeText);
    fact(
      dl,
      "Presisi",
      ev.precision === "minute" && !isRange(ev)
        ? "Tanggal dan jam"
        : "Tanggal saja",
    );
    if (ev.scope === "team") {
      var team = document.createElement("span");
      var link = document.createElement("a");
      link.href = ev.href;
      link.textContent = ev.title;
      team.append(link);
      var place = [ev.location, ev.province && !(ev.location || "").toLowerCase().includes(ev.province.toLowerCase()) ? ev.province : ""].filter(Boolean).join(", ");
      if (place) team.append(document.createTextNode(" · " + place));
      fact(dl, "Tim", team);
      fact(
        dl,
        "Status",
        statusLabel(ev.status) + " · " + eventStatus(ev, now),
      );
      fact(dl, "Sumber", sourceLabel(ev.source));
    } else {
      fact(dl, "Agenda", "Agenda universitas");
      fact(dl, "Status", eventStatus(ev, now));
      var srcWrap = document.createElement("span");
      srcWrap.textContent = sourceLabel(ev.source);
      if (ev.sourceUrl) {
        srcWrap.append(document.createTextNode(" · "));
        var srcLink = document.createElement("a");
        srcLink.href = ev.sourceUrl;
        srcLink.target = "_blank";
        srcLink.rel = "noopener noreferrer nofollow";
        srcLink.textContent = "Kalender akademik UGM ↗";
        srcWrap.append(srcLink);
      }
      fact(dl, "Sumber", srcWrap);
    }
    body.append(dl);
    if (ev.revised) {
      var change = document.createElement("p");
      change.className = "eventDialogNote";
      change.textContent =
        "Jadwal ini ditandai berubah atau diperpanjang. Periksa pengumuman terbaru tim.";
      body.append(change);
    }
    var actions = document.createElement("div");
    actions.className = "eventDialogActions";
    if (ev.scope === "team") {
      var closed =
        ev.status === "closed" ||
        (ev.kind === "registration_close" && isPast(ev, now));
      if (closed) {
        var similar = document.createElement("a");
        similar.href = "/?status=open";
        similar.className = "primary";
        similar.textContent = "Cari tim serupa";
        actions.append(similar);
      } else if (
        ev.status === "open" &&
        ev.applyUrl &&
        /^https:\/\//.test(ev.applyUrl)
      ) {
        var apply = document.createElement("a");
        apply.href = ev.applyUrl;
        apply.className = "primary";
        apply.target = "_blank";
        apply.rel = "noopener noreferrer nofollow";
        apply.textContent = "Buka formulir ↗";
        actions.append(apply);
      }
      var teamLink = document.createElement("a");
      teamLink.href = ev.href;
      teamLink.textContent = "Lihat tim";
      actions.append(teamLink);
    }
    if (canCalendar(ev, now)) {
      var cal = document.createElement("button");
      cal.type = "button";
      cal.className = "ics";
      cal.textContent = "Tambah ke kalender";
      cal.addEventListener("click", function () {
        document.dispatchEvent(
          new CustomEvent("kkn:calendar", { detail: ev }),
        );
      });
      actions.append(cal);
    }
    var eventLink = document.createElement("a");
    eventLink.href = "/tenggat/" + encodeURIComponent(ev.id) + "/";
    eventLink.textContent = "Buka halaman acara";
    actions.append(eventLink);
    var closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.textContent = "Tutup";
    closeBtn.addEventListener("click", function () {
      dialog.close();
    });
    actions.append(closeBtn);
    body.append(actions);
    dialog.append(head, body);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
  }
  function refreshCounts() {
    var candidates = events.filter(candidate);
    var now = Date.now();
    buildWeek(candidates, now);
    buildMonth(candidates, now);
  }
  wireTabs("[data-range]", "range", "range");
  wireTabs("[data-filter]", "filter", "filter");
  var typeSel = document.getElementById("agendaType");
  if (typeSel)
    typeSel.addEventListener("change", function () {
      state.type = typeSel.value;
      render();
    });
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
    var detailBtn = ev.target.closest && ev.target.closest(".eventDetail");
    if (detailBtn) {
      var evt = eventsById[detailBtn.dataset.eventId];
      if (evt) openDetail(evt);
      return;
    }
    if (ev.target.closest && ev.target.closest(".save")) {
      setTimeout(function () {
        refreshSaved();
        if (state.filter === "saved") render();
        else {
          refreshCounts();
          if (typeof paint === "function") paint();
        }
      }, 0);
    }
  });
  window.addEventListener("storage", function (ev) {
    if (!ev.key || ev.key === KEY) {
      refreshSaved();
      render();
    }
  });
  window.addEventListener("pageshow", function () {
    refreshSaved();
    render();
  });
  setInterval(function () {
    var now = Date.now();
    var key =
      todayIso() +
      "|" +
      events
        .map(function (ev) {
          return isPast(ev, now) ? "1" : "0";
        })
        .join("");
    if (key !== lastStateKey) {
      lastStateKey = key;
      render();
    }
  }, 30000);
  refreshSaved();
  if (savedIds.size) loadAliases().then(render);
  render();
  lastStateKey =
    todayIso() +
    "|" +
    events
      .map(function (ev) {
        return isPast(ev, Date.now()) ? "1" : "0";
      })
      .join("");
})();
