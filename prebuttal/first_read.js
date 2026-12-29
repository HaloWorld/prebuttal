(() => {
  const main = document.querySelector("main");
  const panel = document.getElementById("first-read");
  const legend = main.querySelector(".fr-legend");
  const narrow = matchMedia("(max-width: 830px)");
  const tabs = [...main.querySelectorAll('.fr-bar [role="tab"]')];

  const pairs = [...panel.querySelectorAll(".margin-notes")].map(margin => {
    const unit = margin.previousElementSibling;
    const group = [...margin.children].map(note => {
      const mark = unit.querySelector('[aria-describedby~="' + note.id + '"]');
      if (mark) {
        for (const element of [note, mark]) {
          element.addEventListener("pointerenter", event => {
            if (event.pointerType === "touch") return;
            mark.classList.add("focus");
            note.classList.add("focus");
          });
          element.addEventListener("pointerleave", () => {
            mark.classList.remove("focus");
            note.classList.remove("focus");
          });
        }
      }
      return { note, anchor: mark || unit };
    });
    return { unit, margin, group };
  });

  // Align note centers with their quotes using only spare space in this paragraph.
  // When two desired positions overlap, move those notes together as a block.
  function measure({ unit, margin, group }) {
    const box = unit.getBoundingClientRect();
    const gap = parseFloat(getComputedStyle(margin).rowGap);
    let used = 0;
    const blocks = [];
    const centers = [];
    for (const { note, anchor } of group) {
      const rect = anchor.getBoundingClientRect();
      const y = (rect.top + rect.bottom) / 2 - box.top;
      const height = note.getBoundingClientRect().height;
      centers.push(y);
      blocks.push({ sum: y - used - height / 2, size: 1 });
      while (blocks.length > 1) {
        const a = blocks.at(-2), b = blocks.at(-1);
        if (a.sum / a.size <= b.sum / b.size) break;
        a.sum += b.sum;
        a.size += b.size;
        blocks.pop();
      }
      used += height + gap;
    }
    // Allow notes on the caption to start below the figure, even in a crowded margin.
    const illustration = unit.querySelector(".fr-illustration");
    const spare = Math.max(0, box.height - used + gap);
    const room = Math.max(spare, illustration ? illustration.offsetHeight * .7 : 0);
    const offsets = [];
    let previous = 0;
    for (const { sum, size } of blocks) {
      const top = Math.max(0, Math.min(sum / size, room));
      for (let i = 0; i < size; i++) {
        offsets.push(top - previous);
        previous = top;
      }
    }
    return { unit, group, offsets, center: (Math.min(...centers) + Math.max(...centers)) / 2 };
  }

  function align() {
    if (panel.hidden || narrow.matches) return;
    // Bound sticky positioning by the current passage, even for very long notes.
    for (const { unit, group, offsets, center } of pairs.map(measure)) {
      unit.style.setProperty("--anchor", center + "px");
      group.forEach(({ note }, i) => note.style.setProperty("--wait", offsets[i] + "px"));
    }
  }

  function select(tab) {
    for (const t of tabs) {
      t.setAttribute("aria-selected", String(t === tab));
      t.tabIndex = t === tab ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = t !== tab;
    }
    main.classList.toggle("fr-active", !panel.hidden);
    if (legend) legend.hidden = panel.hidden;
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

  function follow() {
    const target = document.getElementById(location.hash.slice(1));
    if (target?.closest("#first-read")) {
      select(tabs[1]);
      if (target === panel) window.scrollTo(0, 0);
      else target.scrollIntoView({ block: target.matches("aside, mark") ? "center" : "start" });
    } else if (!panel.hidden && target?.closest("#score-page")) {
      select(tabs[0]);
      target.scrollIntoView();
    }
  }

  let scheduled;
  function refresh() {
    cancelAnimationFrame(scheduled);
    scheduled = requestAnimationFrame(align);
  }
  const observer = new ResizeObserver(refresh);
  for (const { unit, group } of pairs) {
    observer.observe(unit);
    group.forEach(({ note }) => observer.observe(note));
  }
  narrow.addEventListener("change", refresh);
  window.addEventListener("hashchange", follow);
  document.fonts.ready.then(follow);
})();
