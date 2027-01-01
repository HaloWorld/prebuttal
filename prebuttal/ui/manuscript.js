const small = matchMedia("(max-width: 830px) and (min-height: 481px), (max-width: 559px)");
let active = [], priority = false, locked = false, current, frame;
const sequence = () => priority ? revisions : order;
const pin = n => isEdit(n) ? ico("edit", 12) + n.number : (n.type === "question" ? "? " :
  n.type === "assumption" ? "A " : "") + n.number;
const currentNote = () => active[0];
const marker = n => $("pin-" + n.id);
const placeNode = u => $("unit-" + u.id);
const target = n => marker(n)?.previousElementSibling?.closest(".ink") || marker(n) || placeNode(n.place);

// Preserve the existing formula layout, including its plain text copy layer.
// cloneNode does not copy the declarative shadow roots used for MathML.
function copySource(source) {
  const copy = source.cloneNode(true);
  const formulas = all(".fr-math", source);
  all(".fr-math", copy).forEach((span, i) => {
    const root = formulas[i].shadowRoot;
    if (root && !span.shadowRoot) {
      const shadow = span.attachShadow({mode: "open"});
      for (const node of root.childNodes) shadow.append(node.cloneNode(true));
    }
  });
  return copy;
}

function addPin(n, where) {
  const el = document.createElement("button");
  el.id = "pin-" + n.id;
  el.dataset.pick = n.id;
  el.dataset.badge = isEdit(n) ? "✎ " + n.number :
    (n.type === "question" ? "? " : n.type === "assumption" ? "A " : "") + n.number;
  el.className = "marker " + n.type;
  el.title = noteName(n);
  el.setAttribute("aria-label", el.title);
  where.after(el);
}

// Split text nodes only at the edges of a citation. Keep equations atomic.
// A shared span opens every associated note. Its individual pins stay separate.
function markRevision(copy, n) {
  const start = n.offset;
  if (start < 0 || !n.quote) return;
  const end = start + n.quote.length;
  const walker = document.createTreeWalker(copy, NodeFilter.SHOW_TEXT);
  let at = 0, last;
  const parts = [];
  for (let text = walker.nextNode(); text && at < end; text = walker.nextNode()) {
    const offset = at;
    at += text.length;
    if (at > start && !text.parentElement.closest(".sr")) parts.push({text, offset});
  }
  for (const {text, offset} of parts) {
    const math = text.parentElement.closest(".fr-math, .fr-scan");
    let piece = math || text;
    if (!math) {
      if (end < offset + text.length) text.splitText(end - offset);
      if (start > offset) piece = text.splitText(start - offset);
    }
    const mark = document.createElement("span");
    mark.dataset.ink = n.id;
    mark.className = "ink revision";
    piece.replaceWith(mark);
    mark.append(piece);
    last = mark;
  }
  if (last) addPin(n, last);
}

function paintUnit(u) {
  const copy = copySource(u.source);
  copy.removeAttribute("data-unit");
  copy.classList.remove("fr-unit");
  copy.classList.add("passage");
  for (const el of all("[id]", copy)) el.removeAttribute("id");
  for (const p of all(".pin", copy)) p.replaceWith(...p.childNodes);
  for (const mark of all("mark", copy)) {
    const refs = mark.getAttribute("aria-describedby")?.split(" ") || [];
    const hits = u.entries.filter(n => refs.includes(n.anchor));
    if (!hits.length) {
      mark.replaceWith(...mark.childNodes);
      continue;
    }
    mark.removeAttribute("aria-describedby");
    mark.className = "ink";
    mark.dataset.ink = hits.map(n => n.id).join(" ");
    for (const n of hits.reverse()) addPin(n, mark);
  }
  copy.normalize();
  for (const n of u.entries.filter(isEdit)) markRevision(copy, n);
  for (const n of u.entries) {
    if (!copy.querySelector("#pin-" + n.id)) {
      const end = document.createElement("span");
      copy.append(end);
      addPin(n, end);
    }
  }
  placeNode(u).append(copy);
}

function manuscript() {
  const rows = units.map((u, i) => {
    const heading = u.kind === units[i - 1]?.kind ? "" :
      `<div class="between paper-title"><h1>${labels()[u.kind]}</h1>
        ${u.kind === "intro" ? link("first-read", reading() + " · " + coverage()) : ""}</div>`;
    return `${heading}<div class="paragraph" id="unit-${i}">
      ${button("source-" + i, esc(u.label) + ico(u.entries.length ? "note" : "book", 12),
        locationName(u), "margin-id")}</div>`;
  }).join("");
  return `<div id="workspace" role="main" class="${notes.length ? "" : "quiet-reading"}">
    <div class="toolrow">
      ${button("contents", ico("list") + `<b id="place"></b>` + ico("down", 13), t("Passages", "段落目录"))}
      ${button("follow", ico("back") + t("Follow text", "跟随原文"))}
      ${button("guide", ico("info") + t("Key", "标注说明"), "", "wide")}
      ${notes.length ? button("notes", ico("note") + t("All notes", "全部批注"), "", "wide") +
        button("restore", ico("note") + t("Show notes", "显示批注")) : ""}
      ${button("source", ico("source") + `<span class="wide">${t("Source", "源文本")}</span>`, t("Source text", "源文本"))}
    </div>
    <div id="paper-scroll" tabindex="0" role="region" aria-label="${t("Manuscript", "原文")}">
      <div class="pages">${rows}</div></div>
    ${notes.length ? `<div id="feedback" role="complementary" aria-label="${t("Feedback", "反馈")}">
      <div id="rail"></div><div id="stream"></div><div id="foot"></div></div>` : ""}
  </div>`;
}
function visibleNotes() {
  const scroller = $("paper-scroll");
  const pane = scroller.getBoundingClientRect();
  // At the end of a short paper the last note may never reach the normal
  // reading line. Move it down as the remaining scroll distance runs out.
  const travel = scroller.scrollHeight - scroller.clientHeight;
  const edge = Math.min(pane.height / 3, travel / 2);
  const progress = edge ? .32 * Math.min(1, scroller.scrollTop / edge) +
    .68 * Math.max(0, 1 - (travel - scroller.scrollTop) / edge) : 0;
  const line = pane.top + pane.height * progress;
  let closest = Infinity;
  for (const u of units) {
    const r = placeNode(u).getBoundingClientRect();
    const distance = Math.max(r.top - line, line - r.bottom, 0);
    if (distance < closest) { current = u; closest = distance; }
  }
  const visible = order.filter(n => {
    const r = target(n).getBoundingClientRect();
    return r.bottom > pane.top && r.top < pane.bottom;
  });
  const nearest = visible.reduce((a, n) => {
    const distance = item => Math.abs(marker(item).getBoundingClientRect().top - line);
    return !a || distance(n) < distance(a) ? n : a;
  }, null);
  if (locked && visible.includes(currentNote())) current = currentNote().place;
  $("place").textContent = current.label;
  return {visible, nearest};
}
function followText() {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    if (!$("paper-scroll")) return;
    const {visible, nearest} = visibleNotes();
    if (!notes.length) return;
    if (!visible.includes(currentNote())) locked = false;
    if (!locked) {
      active = nearest ? [nearest] : [];
      priority = false;
    }
    renderFeedback(visible);
  });
}

function selectNotes(items, byPriority = false, scroll = true) {
  if (!items.length) return;
  active = items;
  locked = true;
  priority = byPriority;
  const n = currentNote();
  $("workspace").classList.remove("quiet-reading");
  const pane = $("paper-scroll");
  if (scroll) {
    const paragraph = placeNode(n.place).getBoundingClientRect();
    const fits = paragraph.height + 32 <= pane.clientHeight;
    const start = fits ? paragraph.top - 16 : target(n).getBoundingClientRect().top - pane.clientHeight * .25;
    pane.scrollTop += start - pane.getBoundingClientRect().top;
  }
  const {visible} = visibleNotes();
  renderFeedback(visible);
}
function jump(u) {
  const pane = $("paper-scroll");
  pane.scrollTop += placeNode(u).getBoundingClientRect().top - pane.getBoundingClientRect().top - 20;
  locked = false;
  followText();
}
function step(delta) {
  const list = sequence();
  const n = list[list.indexOf(currentNote()) + delta];
  if (!n) return;
  const fromRail = $("rail").contains(document.activeElement);
  selectNotes([n], priority);
  if (fromRail) {
    const action = delta > 0 ? "next" : "prev";
    const button = $("rail").querySelector(`[data-do="${action}"]`) || $("rail").querySelector("button");
    button.focus({preventScroll: true});
  }
}
function bindPaper() {
  for (const u of units) paintUnit(u);
  $("paper-scroll").addEventListener("scroll", followText, {passive: true});
  $("paper-scroll").addEventListener("click", event => {
    if (event.target.closest("button") || !getSelection().isCollapsed) return;
    const hits = new Set();
    for (let el = event.target; el; el = el.parentElement) {
      if (el.dataset?.ink) el.dataset.ink.split(" ").forEach(id => hits.add(notes[id]));
    }
    if (hits.size) selectNotes([...hits], false, false);
  });
}
function summaryRow(n) {
  return button("pick-" + n.id, `<b class="${n.type}">${pin(n)}</b>
    <span>${esc(n.text)}</span><small>${esc(n.place.label)}</small>`, noteName(n) + " · " + n.text, "summary-row");
}
function detail(n, compact) {
  const edit = isEdit(n);
  const same = n.place.entries.filter(other => !isEdit(other));
  const related = n.node.querySelector(".related")?.textContent;
  const actions = edit ? button("evidence-" + n.id, ico("book", 14) +
    t("Evidence", "证据") + " (" + n.evidence.length + ")") +
    (same.length ? button("related-" + n.id, ico("note", 14) + reading() + " (" + same.length + ")", "", "question") : "") : "";
  const title = edit ? esc(n.title) : "";
  return `<section class="detail ${n.type}" data-detail="${n.id}">
    <div class="row"><b class="badge">${pin(n)}</b><b>${labels()[n.type]}</b>
      ${edit ? `<small>${labels()[n.level]}</small>` : ""}
      ${compact ? button("pick-" + n.id, (edit ? t("View revision", "查看修订") : t("View note", "查看批注")) + ico("right", 14))
        : button("locate-" + n.id, esc(n.place.label) + ico("right", 14))}</div>
    ${actions && !compact ? `<div class="row actions">${actions}</div>` : ""}
    ${title && !compact ? `<h3>${title}</h3>` : ""}
    <p class="thought">${esc(n.text)}</p>
    ${!compact && n.question ? `<p class="context">${esc(n.question)}</p>` : ""}
    ${compact ? "" : (related ? `<small>${esc(related)}</small>` : "") + n.updates.map(update =>
      `<div class="update-row">${button("jump-" + units.findIndex(u => u.label === update.dataset.at),
        esc(update.querySelector("h4").textContent) + ico("arrow", 14))}
        <p>${esc(update.querySelector("p").textContent)}</p></div>`).join("") +
      `<div class="more">${link(n.anchor, t("Full report", "完整报告"))}</div>`}
  </section>`;
}
function rail(n) {
  const index = sequence().indexOf(n);
  const text = priority ? t("Revisions", "修订") : t("Notes", "批注");
  const title = active.length > 1 ? n.place.label + " · " + count(active.length, "note", "条批注") :
    text + (n ? ` · ${index + 1} / ${sequence().length}` : "");
  return button("notes", title + ico("down", 14)) +
    (index > 0 ? iconButton("prev", "left", t("Previous", "上一条")) : "") +
    (index + 1 < sequence().length ? iconButton("next", "right", t("Next", "下一条")) : "") +
    iconButton("expand", "expand", t("Resize feedback", "调整反馈高度")) +
    iconButton("collapse", "down", t("Hide feedback", "收起反馈"));
}
function reviewFooter(n) {
  if (!n || !isEdit(n) || active.length > 1) return "";
  return `<label><input type="checkbox" id="reviewed" ${reviewed.has(n.anchor) ? "checked" : ""}>
    <span>${t("Mark reviewed", "标为已读")}<small>${progress()}</small></span></label>
    ${button("draft", ico("edit") + t("Try edit", "试改"), "", "primary")}`;
}
function renderFeedback(visible) {
  const note = currentNote();
  const list = active.length > 1 || small.matches || priority ? active :
    order.filter(n => visible.includes(n) || active.includes(n));
  const stream = $("stream");
  const signature = [priority, locked, ...active.map(n => n.id), "/", ...list.map(n => n.id)].join(",");
  if (stream.dataset.key !== signature) {
    stream.dataset.key = signature;
    for (const el of all("[data-ink], [data-pick]", $("paper-scroll"))) {
      const ids = (el.dataset.ink ?? el.dataset.pick).split(" ");
      const on = active.some(n => ids.includes(String(n.id)));
      el.classList.toggle("chosen", on);
      if (el.matches("button")) el.setAttribute("aria-pressed", String(on));
    }
    $("rail").innerHTML = rail(note);
    $("foot").innerHTML = reviewFooter(note);
    stream.style.removeProperty("padding-top");
    stream.innerHTML = list.map(n => active.includes(n) ? detail(n, !locked || active.length > 1) :
      summaryRow(n)).join("") || button("notes", t("No notes here · All notes", "此处没有批注 · 查看全部"));
    for (const section of all(".detail", stream)) {
      const n = notes[section.dataset.detail];
      if (!isEdit(n)) section.querySelector(".thought").replaceWith(copySource(n.node.querySelector(".thought")));
    }
    const chosen = stream.querySelector(".detail");
    stream.scrollTop = chosen ? chosen.offsetTop - Math.max(0, (stream.clientHeight - chosen.offsetHeight) / 2) : 0;
  }
  app.querySelector('[data-do="follow"]').hidden = !locked;
  syncLine();
}
function syncLine() {
  const line = $("feedback");
  const n = currentNote();
  if (!line || !n || active.length > 1 || small.matches || !line.offsetWidth) {
    line?.style.removeProperty("--line");
    $("stream")?.style.removeProperty("padding-top");
    return;
  }
  const rect = marker(n).getBoundingClientRect();
  const y = rect.top + rect.height / 2 - line.getBoundingClientRect().top;
  line.style.setProperty("--line", y + "px");
  line.style.setProperty("--tint", isEdit(n) ? "var(--teal)" : "var(--rust)");
  const stream = $("stream");
  const card = stream.querySelector(".detail");
  if (card) {
    // Align the active response only in spare space. Never push another
    // summary offscreen or scroll a long response while it is being read.
    const top = parseFloat(getComputedStyle(stream).paddingTop);
    const last = stream.lastElementChild;
    const available = stream.clientHeight - (last.offsetTop + last.offsetHeight - top) - 16;
    const shift = rect.top - stream.getBoundingClientRect().top - card.offsetHeight / 2 - (card.offsetTop - top);
    stream.style.paddingTop = Math.max(16, Math.min(available, shift)) + "px";
  }
}
