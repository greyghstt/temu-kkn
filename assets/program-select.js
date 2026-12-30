/* Searchable program picker built from the canonical datalist. Free text is
   deliberately preserved for courses not yet in the catalogue. */
(() => {
  const input = document.getElementById("prodi"), data = document.getElementById("programs");
  if (!input || !data || input.dataset.picker) return;
  const norm = s => String(s || "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim();
  const entries = [...data.options].filter(o => o.value).map(o => ({
    name: o.value, meta: [o.dataset.degree, o.dataset.faculty].filter(Boolean).join(" · "),
    aliases: (o.dataset.aliases || "").split("|").filter(Boolean), key: norm(o.value)
  })).sort((a,b) => a.name.localeCompare(b.name, "id"));
  if (!entries.length) return;
  const parent = document.createElement("span"), menu = document.createElement("span");
  parent.className = "program-control"; menu.className = "program-menu";
  menu.id = "program-suggestions"; menu.setAttribute("role", "listbox");
  menu.setAttribute("aria-label", "Pilihan program studi"); menu.hidden = true;
  input.before(parent); parent.append(input, menu);
  input.dataset.picker = "true"; input.removeAttribute("list");
  input.setAttribute("role", "combobox"); input.setAttribute("aria-label", "Program studi"); input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", menu.id); input.setAttribute("aria-expanded", "false");
  let matches = [], active = -1;
  function close() {
    menu.hidden = true; active = -1;
    input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant");
  }
  function position() {
    if (menu.hidden) return;
    const box = parent.getBoundingClientRect(), w = menu.getBoundingClientRect().width;
    menu.classList.toggle("align-end", box.left + w > innerWidth - 12 && box.right - w >= 12);
    // On narrow layouts align to viewport instead of letting a wide menu overflow.
    menu.style.translate = "";
    const corrected = menu.getBoundingClientRect();
    if (corrected.right > innerWidth - 12) menu.style.translate = (innerWidth - 12 - corrected.right) + "px";
    else if (corrected.left < 12) menu.style.translate = (12 - corrected.left) + "px";
    menu.classList.toggle("above", innerHeight - box.bottom < Math.min(228, menu.scrollHeight) && box.top > innerHeight - box.bottom);
  }
  function activate(i, scroll = false) {
    active = i;
    const options = menu.querySelectorAll('[role="option"]');
    options.forEach((el, j) => el.setAttribute("aria-selected", String(j === i)));
    if (i >= 0 && options[i]) {
      input.setAttribute("aria-activedescendant", options[i].id);
      if (scroll) options[i].scrollIntoView({block:"nearest"});
    } else input.removeAttribute("aria-activedescendant");
  }
  function choose(i) {
    if (!matches[i]) return;
    input.value = matches[i].name; close();
    input.dispatchEvent(new Event("input", {bubbles:true}));
    input.dispatchEvent(new Event("change", {bubbles:true}));
    input.focus({preventScroll:true}); close();
  }
  function open() {
    if (input.disabled) return;
    const query = norm(input.value);
    matches = entries.filter(e => !query || [e.key,norm(e.meta),...e.aliases.map(norm)].some(s => s.includes(query)));
    matches.sort((a,b) => Number(b.key === query || b.aliases.map(norm).includes(query))-Number(a.key === query || a.aliases.map(norm).includes(query)));
    menu.replaceChildren(); active = -1;
    matches.forEach((e, i) => {
      const row = document.createElement("span"), name = document.createElement("strong"), meta = document.createElement("small");
      row.className = "program-option"; row.id = menu.id + "-" + i;
      row.setAttribute("role","option"); row.setAttribute("aria-selected","false"); row.dataset.index = i;
      name.textContent = e.name; meta.textContent = e.meta;
      row.append(name, meta); menu.append(row);
    });
    if (!matches.length) {
      const empty = document.createElement("span"); empty.className = "program-empty"; empty.textContent = "Tidak ada pilihan yang cocok.";
      // A disabled option keeps a valid listbox while allowing a free-text search.
      empty.setAttribute("role","option"); empty.setAttribute("aria-disabled","true"); empty.setAttribute("aria-selected","false"); menu.append(empty);
    }
    input.removeAttribute("aria-activedescendant");
    menu.hidden = false; menu.scrollTop = 0; input.setAttribute("aria-expanded","true"); position();
  }
  input.addEventListener("focus", open);
  input.addEventListener("click", () => { if (menu.hidden) open(); });
  input.addEventListener("input", () => { if (document.activeElement === input) open(); });
  input.addEventListener("keydown", ev => {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault(); if (menu.hidden) open();
      if (matches.length) activate(active < 0 ? (ev.key === "ArrowDown" ? 0 : matches.length-1) : Math.max(0,Math.min(matches.length-1, active+(ev.key==="ArrowDown"?1:-1))), true);
    } else if (ev.key === "Enter" && !menu.hidden && active >= 0) { ev.preventDefault(); choose(active); }
    else if (ev.key === "Escape" && !menu.hidden) { ev.preventDefault(); ev.stopPropagation(); close(); }
    else if (ev.key === "Tab") close();
  });
  menu.addEventListener("mousedown", ev => ev.preventDefault());
  menu.addEventListener("click", ev => {
    // The containing label must not synthesize a second click on the input.
    ev.preventDefault(); ev.stopPropagation();
    const row = ev.target.closest("[data-index]");
    if (row) choose(Number(row.dataset.index));
  });
  input.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== input) close(); }, 160));
  document.addEventListener("pointerdown", ev => { if (!parent.contains(ev.target)) close(); });
  window.addEventListener("resize", position, {passive:true});
})();
