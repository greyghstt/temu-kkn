(() => {
  "use strict";
  const WIB_OFFSET = 25200000;
  const SOURCE_LABELS = {
    announcement: "Pengumuman publik",
    guide: "Panduan",
    poster: "Poster",
    campus: "Kalender akademik UGM",
  };
  const STATUS_LABELS = {
    open: "Dibuka",
    future: "Segera buka",
    closed: "Ditutup",
    unknown: "Cek jadwal",
    verify: "Cek jadwal",
  };
  const encoder = new TextEncoder();
  let box = null,
    trigger = null;

  function pad(n) {
    return String(n).padStart(2, "0");
  }
  function validDate(iso) {
    return (
      /^\d{4}-\d{2}-\d{2}$/.test(iso || "") &&
      !isNaN(Date.parse(iso + "T00:00:00Z"))
    );
  }
  function addDay(iso) {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + 1);
    return d.toISOString().slice(0, 10);
  }
  function dateOnly(iso) {
    return String(iso || "").replace(/-/g, "");
  }
  function utcStamp(d) {
    return d
      .toISOString()
      .replace(/[-:]/g, "")
      .replace(/\.\d{3}Z$/, "Z");
  }
  function wibClock(d) {
    const t = new Date(d.getTime() + WIB_OFFSET);
    return pad(t.getUTCHours()) + ":" + pad(t.getUTCMinutes());
  }
  function formatDate(iso) {
    if (!validDate(iso)) return iso || "";
    return new Intl.DateTimeFormat("id-ID", {
      day: "numeric",
      month: "long",
      year: "numeric",
      timeZone: "UTC",
    }).format(new Date(iso + "T00:00:00Z"));
  }
  function formatDateRange(ev) {
    if (ev.end && ev.end !== ev.date && validDate(ev.end))
      return formatDate(ev.date) + "–" + formatDate(ev.end);
    return formatDate(ev.date);
  }
  function tzNote(tz) {
    tz = String(tz || "").trim();
    if (!tz || /^(WIB|UTC\+7|ASIA\/JAKARTA|\+07:00)$/i.test(tz)) return "";
    return " · zona asli " + tz;
  }
  function escapeIcs(value) {
    return String(value || "")
      .replace(/\r\n/g, "\n")
      .replace(/\r/g, "\n")
      .replace(/\\/g, "\\\\")
      .replace(/;/g, "\\;")
      .replace(/,/g, "\\,")
      .replace(/\n/g, "\\n");
  }
  function foldLine(line) {
    const out = [];
    let cur = "",
      curLen = 0;
    for (const ch of line) {
      const size = encoder.encode(ch).length;
      if (curLen + size > 75) {
        out.push(cur);
        cur = " " + ch;
        curLen = 1 + size;
      } else {
        cur += ch;
        curLen += size;
      }
    }
    out.push(cur);
    return out.join("\r\n");
  }
  function normalize(raw) {
    const ev = Object.assign({}, raw || {});
    ev.id = ev.id || ev.eventId || "";
    ev.scope = ev.scope || "team";
    ev.kind = ev.kind || "registration_close";
    ev.label =
      ev.label ||
      (ev.scope === "campus" ? "Agenda kampus" : "Tenggat pendaftaran");
    ev.title = ev.title || "Tim";
    if (!ev.date && ev.when) ev.date = String(ev.when).slice(0, 10);
    if (!ev.at && ev.when && String(ev.when).length > 10)
      ev.at = String(ev.when);
    if (!ev.date && ev.at) ev.date = String(ev.at).slice(0, 10);
    if (!validDate(ev.date)) {
      const d = ev.at ? new Date(ev.at) : new Date();
      if (isFinite(d.valueOf()))
        ev.date = new Date(d.getTime() + WIB_OFFSET).toISOString().slice(0, 10);
    }
    ev.end = ev.end || "";
    ev.at = ev.at || "";
    ev.precision = ev.precision || (ev.at ? "minute" : "date");
    ev.timezone = ev.timezone || "";
    ev.href = ev.href || "";
    ev.ics = ev.ics || "";
    ev.teamId = ev.teamId || "";
    ev.source =
      ev.source || (ev.scope === "campus" ? "campus" : "announcement");
    ev.location = ev.location || "";
    ev.province = ev.province || "";
    ev.status = ev.status || "";
    ev.sourceUrl = ev.sourceUrl || "";
    ev.revised = ev.revised === true || ev.revised === "true";
    return ev;
  }
  function fromEventEl(el) {
    const d = el.dataset;
    return normalize({
      id: d.eventId,
      scope: d.scope,
      kind: d.kind,
      label: d.label,
      date: d.date,
      end: d.end,
      at: d.at,
      timezone: d.timezone,
      precision: d.precision,
      revised: d.revised === "true",
      source: d.source,
      title: d.title,
      teamId: d.teamId,
      href: d.href,
      location: d.location,
      province: d.province,
      status: d.status,
      kindLabel: d.kindLabel,
      ics: d.ics,
      expiry: d.expiry,
      sourceUrl: d.sourceUrl,
      applyUrl: d.applyUrl,
    });
  }
  function fromDataset(d) {
    return normalize({
      id: d.id || d.eventId,
      scope: d.scope,
      kind: d.kind,
      label: d.label,
      date: d.date,
      end: d.end,
      at: d.at,
      when: d.when,
      timezone: d.timezone,
      precision: d.precision,
      revised: d.revised === "true",
      source: d.source,
      title: d.title,
      teamId: d.teamId,
      href: d.href,
      location: d.location,
      province: d.province,
      status: d.status,
      ics: d.ics,
      sourceUrl: d.sourceUrl,
    });
  }
  function isAllDay(ev) {
    if (!ev.at) return true;
    if (ev.precision === "date") return true;
    if (ev.end && ev.end !== ev.date) return true;
    const d = new Date(ev.at);
    return !isFinite(d.valueOf());
  }
  function startEnd(ev) {
    if (isAllDay(ev)) {
      const last =
        ev.end && validDate(ev.end) && ev.end >= ev.date ? ev.end : ev.date;
      return {
        allDay: true,
        startDate: ev.date,
        endDateExclusive: addDay(last),
      };
    }
    const start = new Date(ev.at);
    return {
      allDay: false,
      start,
      end: new Date(start.getTime() + 3600000),
    };
  }
  function summary(ev) {
    if (ev.scope === "campus") return ev.title;
    return ev.label ? ev.label + ": " + ev.title : ev.title;
  }
  function publicUrl(ev) {
    if (ev.href && /^https:\/\//.test(ev.href)) return ev.href;
    if (ev.href && ev.href.charAt(0) === "/")
      return location.origin + ev.href;
    return location.origin + "/tenggat/";
  }
  function timeText(ev) {
    const se = startEnd(ev);
    if (se.allDay) {
      const range = formatDateRange(ev);
      if (ev.scope === "campus") return range + " · agenda kampus";
      return range + " · sepanjang hari (jam belum diumumkan)";
    }
    return (
      formatDate(ev.date) +
      " · " +
      wibClock(se.start) +
      " WIB" +
      tzNote(ev.timezone)
    );
  }
  function googleUrl(ev) {
    const se = startEnd(ev);
    const dates = se.allDay
      ? dateOnly(se.startDate) + "/" + dateOnly(se.endDateExclusive)
      : utcStamp(se.start) + "/" + utcStamp(se.end);
    const params = new URLSearchParams({
      action: "TEMPLATE",
      text: summary(ev),
      dates: dates,
      details: publicUrl(ev) + "\nSitus independen Temu KKN.",
    });
    return "https://calendar.google.com/calendar/render?" + params.toString();
  }
  function buildIcs(ev) {
    const se = startEnd(ev);
    const uid =
      ev.ics && ev.ics.indexOf("/tenggat/") === 0
        ? "urn:temu-kkn:event:" + (ev.id || "acara")
        : "urn:temu-kkn:" + (ev.teamId || ev.id || "acara");
    const lines = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//Temu KKN//Agenda ID",
      "CALSCALE:GREGORIAN",
      "BEGIN:VEVENT",
      "UID:" + uid,
      "DTSTAMP:" + utcStamp(new Date()),
    ];
    if (se.allDay) {
      lines.push("DTSTART;VALUE=DATE:" + dateOnly(se.startDate));
      lines.push("DTEND;VALUE=DATE:" + dateOnly(se.endDateExclusive));
    } else {
      lines.push("DTSTART:" + utcStamp(se.start));
      lines.push("DTEND:" + utcStamp(se.end));
    }
    lines.push("SUMMARY:" + escapeIcs(summary(ev)));
    const desc = [];
    if (ev.scope === "team") {
      desc.push(ev.label || "Acara tim");
      desc.push(ev.title);
      const place = [ev.location, ev.province].filter(Boolean).join(", ");
      if (place) desc.push("Lokasi: " + place);
      if (ev.status)
        desc.push(
          "Status tim: " + (STATUS_LABELS[ev.status] || "Cek jadwal"),
        );
      if (ev.revised) desc.push("Jadwal berubah / perpanjangan.");
      desc.push(
        "Waktu: " +
          (se.allDay
            ? "Jam belum diumumkan"
            : wibClock(se.start) + " WIB" + tzNote(ev.timezone)),
      );
      desc.push(
        "Sumber: " + (SOURCE_LABELS[ev.source] || "Pengumuman publik"),
      );
    } else {
      desc.push("Agenda kampus");
      desc.push(ev.title);
      desc.push("Sumber: Kalender akademik UGM");
    }
    desc.push("Profil: " + publicUrl(ev));
    desc.push("Situs independen Temu KKN; periksa pengumuman asli.");
    lines.push("DESCRIPTION:" + escapeIcs(desc.join("\n")));
    lines.push("URL:" + publicUrl(ev));
    const place =
      ev.scope === "team"
        ? [ev.location, ev.province].filter(Boolean).join(", ")
        : "UGM";
    if (place) lines.push("LOCATION:" + escapeIcs(place));
    lines.push("END:VEVENT", "END:VCALENDAR");
    return lines.map(foldLine).join("\r\n") + "\r\n";
  }
  function filename(ev) {
    if (ev.ics && /\.ics$/.test(ev.ics)) {
      const base = ev.ics.split("/").pop();
      if (base) return base;
    }
    const id = String(ev.id || "acara").replace(/[^A-Za-z0-9_-]+/g, "-");
    return "temu-kkn-" + id + ".ics";
  }
  function downloadIcs(ev) {
    const blob = new Blob([buildIcs(ev)], {
      type: "text/calendar;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename(ev);
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function ensureDialog() {
    if (box) return box;
    box = document.createElement("dialog");
    box.id = "calendar-choice";
    box.className = "calendarDialog";
    box.setAttribute("aria-labelledby", "calendar-heading");
    box.addEventListener("close", () => {
      if (trigger && trigger.isConnected) trigger.focus();
      trigger = null;
    });
    document.body.append(box);
    return box;
  }
  function openCalendar(raw, source) {
    const ev = normalize(raw);
    const dialog = ensureDialog();
    if (dialog.open) dialog.close();
    trigger = source || document.activeElement;
    dialog.replaceChildren();
    const h2 = document.createElement("h2");
    h2.id = "calendar-heading";
    h2.textContent =
      ev.scope === "campus"
        ? "Tambahkan agenda kampus"
        : "Tambahkan ke kalender";
    const p1 = document.createElement("p");
    p1.className = "calendarSummary";
    p1.textContent = summary(ev);
    const p2 = document.createElement("p");
    p2.className = "calendarWhen";
    p2.textContent = timeText(ev);
    const google = document.createElement("a");
    google.href = googleUrl(ev);
    google.target = "_blank";
    google.rel = "noopener noreferrer";
    google.textContent = "Buka Google Calendar";
    const file = document.createElement("a");
    file.href = ev.ics || "/tenggat/" + (ev.id || "acara") + ".ics";
    file.download = filename(ev);
    file.textContent = "Unduh .ics";
    file.addEventListener("click", (e) => {
      e.preventDefault();
      downloadIcs(ev);
    });
    const note = document.createElement("small");
    note.textContent =
      (isAllDay(ev)
        ? "Acara sepanjang hari karena jam belum diumumkan. "
        : "") + "Salinan satu kali; perubahan jadwal tidak tersinkron otomatis.";
    const close = document.createElement("button");
    close.type = "button";
    close.textContent = "Tutup";
    close.addEventListener("click", () => dialog.close());
    dialog.append(h2, p1, p2, google, file, note, close);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
  }
  function convertProfileAnchors() {
    document
      .querySelectorAll("a.ics[data-when][download]")
      .forEach(function (a) {
        const href = a.getAttribute("href") || "";
        const when = a.dataset.when || "";
        const title = a.dataset.title || "tim";
        const idMatch = href.match(/\/oprec\/([^/.]+)/);
        const id = idMatch ? idMatch[1] : "";
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ics";
        btn.textContent = "Kalender";
        btn.setAttribute(
          "aria-label",
          "Tambahkan tenggat " + title + " ke kalender",
        );
        btn.setAttribute("aria-haspopup", "dialog");
        btn.dataset.calendar = "";
        btn.dataset.title = title;
        btn.dataset.when = when;
        btn.dataset.date = when.slice(0, 10);
        btn.dataset.at = when.length > 10 ? when : "";
        btn.dataset.precision = when.length > 10 ? "minute" : "date";
        btn.dataset.label = "Tenggat pendaftaran";
        btn.dataset.kind = "registration_close";
        btn.dataset.scope = "team";
        btn.dataset.id = id;
        btn.dataset.teamId = id;
        btn.dataset.ics = href;
        btn.dataset.href = href.replace(/\.ics$/, "/");
        btn.dataset.source = "announcement";
        a.replaceWith(btn);
      });
  }
  document.addEventListener("click", (e) => {
    const triggerEl =
      e.target.closest && e.target.closest("[data-calendar]");
    if (!triggerEl) return;
    e.preventDefault();
    const eventEl = triggerEl.closest(".event");
    const raw = eventEl
      ? fromEventEl(eventEl)
      : fromDataset(triggerEl.dataset);
    openCalendar(raw, triggerEl);
  });
  document.addEventListener("kkn:calendar", (e) => {
    if (e.detail) openCalendar(e.detail, document.activeElement);
  });
  window.KKNCalendar = {
    open: (raw) => openCalendar(raw, document.activeElement),
    buildIcs: (raw) => buildIcs(normalize(raw)),
  };
  convertProfileAnchors();
  window.addEventListener("pageshow", convertProfileAnchors);
})();
