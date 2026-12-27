(() => {
  const triggers = document.querySelectorAll("a[data-when][download]");
  if (!triggers.length || typeof HTMLDialogElement === "undefined") return;
  const box = document.createElement("dialog");
  box.id = "calendar-choice";
  box.setAttribute("aria-labelledby", "calendar-heading");
  const row = (tag, label) => {
    const el = document.createElement(tag);
    el.textContent = label;
    box.append(el);
    return el;
  };
  row("h2", "Tambahkan tenggat").id = "calendar-heading";
  const info = row("p", "");
  const google = row("a", "Buka Google Calendar");
  google.target = "_blank";
  google.rel = "noopener noreferrer";
  const file = row("a", "Unduh untuk Apple Calendar atau Outlook (.ics)");
  file.download = "";
  row("small", "Perubahan jadwal tim perlu diperbarui sendiri di kalendermu.");
  const cancel = row("button", "Tutup");
  cancel.onclick = () => box.close();
  document.body.append(box);
  const dateText = (d) =>
    d
      .toISOString()
      .replace(/[-:]/g, "")
      .replace(/\.\d+Z$/, "Z");
  for (const a of triggers) {
    const { title, when } = a.dataset;
    const start = new Date(when);
    if (!Number.isFinite(start.valueOf())) continue;
    const allDay = when.length === 10;
    const end = new Date(start.valueOf() + (allDay ? 86400000 : 60000));
    const format = (d) => dateText(d).slice(0, allDay ? 8 : 16);
    const button = document.createElement("button");
    button.className = "ics";
    button.textContent = "Kalender";
    button.setAttribute(
      "aria-label",
      "Tambahkan tenggat " + title + " ke kalender",
    );
    button.setAttribute("aria-haspopup", "dialog");
    button.onclick = () => {
      info.textContent =
        title +
        " · " +
        new Intl.DateTimeFormat("id-ID", {
          dateStyle: "long",
          timeZone: "Asia/Jakarta",
          ...(allDay ? {} : { timeStyle: "short" }),
        }).format(start) +
        (allDay ? " · Jam belum diumumkan" : " WIB");
      file.href = a.href;
      const link = new URL(a.href);
      link.pathname = link.pathname.replace(/\.ics$/, "/");
      google.href =
        "https://calendar.google.com/calendar/render?" +
        new URLSearchParams({
          action: "TEMPLATE",
          text: "Tenggat " + title,
          dates: format(start) + "/" + format(end),
          details: link.href,
          ctz: "Asia/Jakarta",
        });
      box.showModal();
    };
    a.replaceWith(button);
  }
})();
