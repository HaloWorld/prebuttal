(() => {
  const main = document.querySelector("main");
  const panel = document.getElementById("first-read");
  const paper = panel.querySelector(".fr-paper");
  const notes = [...panel.querySelectorAll(".fr-note")];
  const narrow = matchMedia("(max-width: 830px)");
  const tabs = [...main.querySelectorAll('.fr-bar [role="tab"]')];

  // Keep the marked line in view while the longer side of a pair scrolls.
  // Sticky positioning is bounded by this paragraph's own notes, so a tall
  // preceding comment can never displace the next comment from its source.
  const pairs = [...panel.querySelectorAll(".fr-pair")];
  function align() {
    if (panel.hidden || narrow.matches) return;
    for (const pair of pairs) {
      const unit = pair.querySelector(".fr-unit");
      const box = unit.getBoundingClientRect();
      const ranges = unit.querySelectorAll(".fr-range");
      const first = ranges[0].getBoundingClientRect();
      const last = ranges[ranges.length - 1].getBoundingClientRect();
      const anchor = (first.top + last.bottom) / 2 - box.top;
      const leading = pair.querySelector("aside");
      const trailing = pair.lastElementChild;
      pair.style.setProperty("--anchor", Math.round(anchor) + "px");
      pair.style.setProperty("--before", Math.max(0, anchor - leading.offsetHeight / 2) + "px");
      pair.style.setProperty("--after", Math.max(0, box.height - anchor - trailing.offsetHeight / 2) + "px");
    }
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
    paper.querySelectorAll(".fr-pair > *").forEach(element => observer.observe(element));
    narrow.addEventListener("change", align);
    document.fonts.ready.then(align);
  }
})();
