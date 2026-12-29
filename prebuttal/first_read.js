(() => {
  const main = document.querySelector("main");
  const panel = document.getElementById("first-read");
  const paper = panel.querySelector(".fr-paper");
  const notes = [...panel.querySelectorAll(".fr-note")];
  const narrow = matchMedia("(max-width: 830px)");
  const tabs = [...main.querySelectorAll('.fr-bar [role="tab"]')];

  // Center a stack of colliding notes around the lines that triggered them.
  function align() {
    if (panel.hidden || narrow.matches || !notes.length) return;
    const top = paper.getBoundingClientRect().top;
    const stacks = [];
    let offset = 0;
    for (const note of notes) {
      const range = document.getElementById(note.id.replace("fr-note-", "range-"));
      const line = range.getClientRects()[0];
      const target = line.top - top + (line.height - note.querySelector("h3").offsetHeight) / 2;
      stacks.push({sum: target - offset, rows: [{note, offset}]});
      offset += note.offsetHeight + 36;
      while (stacks.length > 1) {
        const a = stacks.at(-2), b = stacks.at(-1);
        if (a.sum / a.rows.length <= b.sum / b.rows.length) break;
        a.sum += b.sum;
        a.rows.push(...b.rows);
        stacks.pop();
      }
    }
    for (const {sum, rows} of stacks) {
      const start = Math.max(32, sum / rows.length);
      for (const row of rows) row.note.style.top = Math.round(start + row.offset) + "px";
    }
    const last = notes.at(-1);
    paper.style.minHeight = last.offsetTop + last.offsetHeight + 32 + "px";
  }

  function select(tab) {
    for (const t of tabs) {
      t.setAttribute("aria-selected", String(t === tab));
      t.tabIndex = t === tab ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = t !== tab;
    }
    main.classList.toggle("fr-active", !panel.hidden);
    main.querySelector(".fr-legend").hidden = panel.hidden || !notes.length;
    align();
  }
  for (const tab of tabs) {
    tab.addEventListener("click", () => select(tab));
    tab.addEventListener("keydown", e => {
      if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      const next = e.key === "Home" ? tabs[0] : e.key === "End" ? tabs[1] : tabs.find(t => t !== tab);
      select(next);
      next.focus();
    });
  }
  window.addEventListener("hashchange", () => {
    const target = document.getElementById(location.hash.slice(1));
    if (!panel.hidden && target?.closest("#score-page")) {
      select(tabs[0]);
      target.scrollIntoView();
    }
  });

  for (const button of panel.querySelectorAll("[data-preview]")) {
    const label = button.dataset.preview;
    const range = document.getElementById("range-" + label);
    const alternate = document.getElementById("edit-" + label).content;
    const icon = button.querySelector("path");
    const pencil = icon.getAttribute("d");
    button.addEventListener("click", () => {
      const preview = button.getAttribute("aria-pressed") !== "true";
      const previous = [...range.childNodes];
      range.replaceChildren(alternate);
      alternate.append(...previous);
      range.classList.toggle("fr-trying", preview);
      button.closest("aside").classList.toggle("fr-trying", preview);
      const word = preview ? "Restore original" : "Preview edit";
      button.setAttribute("aria-pressed", String(preview));
      button.setAttribute("aria-label", word + " " + Number(label));
      button.querySelector("span").textContent = word;
      icon.setAttribute("d", preview ? "M4 4v7h7M4 11a8.5 8.5 0 1 1 2 7" : pencil);
      align();
    });
  }
  if (paper && notes.length) {
    const observer = new ResizeObserver(() => requestAnimationFrame(align));
    [paper, ...notes].forEach(element => observer.observe(element));
    narrow.addEventListener("change", align);
    document.fonts.ready.then(align);
  }
})();
