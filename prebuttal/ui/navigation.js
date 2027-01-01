const root = document.documentElement;
let view, position = 0, homeY = 0;
const titles = () => ({
  home: t("Overview", "总览"), paper: t("Manuscript", "原文"), full: t("Full report", "完整报告"),
});
const modes = () => ({
  auto: t("System", "跟随系统"), light: t("Light", "浅色"), dark: t("Dark", "深色"),
});
function theme() {
  root.dataset.theme = mode === "auto" ? (system.matches ? "dark" : "light") : mode;
  root.dataset.mode = mode;
}
function feedbackLabels() {
  const fields = {
    "Central claim": "主要主张", "Main concern": "主要疑虑", "Scoring reason": "评分理由",
    "Half-point explanation": "半分说明", "Claim scope": "主张范围", "Reported result": "报告的结果",
    "Selected separately for the body check": "为正文核查单独选取的主张", "Other scoring reads": "其他评读的主张",
    "Question": "疑问", "Assumption": "假设", "Original understanding": "最初的理解",
    "High risk": "高风险", "Minor issue": "轻微问题", "External detail": "外部细节", "No clear gap": "未见明显缺口",
    "Robustness and ablations": "稳健性与消融实验", "Rigor of the argument or design": "论证或设计的严谨性",
    "Fair comparisons and hidden costs": "比较的公平性与隐性成本", "Evidence for the stated claims": "主张的证据",
  };
  for (const el of all(".read-comparison p > b, #claims h3, .fr-note .kind, .heading-meta .level, .heading-meta .muted", full)) {
    el.dataset.en ??= el.textContent;
    el.textContent = t(el.dataset.en, fields[el.dataset.en] || el.dataset.en);
  }
  for (const el of all(".heading-meta .muted", full)) {
    const title = el.closest("[data-level]").querySelector("h3, summary");
    if (!title.dataset.en && title.textContent === el.dataset.en && !title.children.length) {
      title.dataset.en = el.dataset.en;
    }
    if (title.dataset.en) title.textContent = el.textContent;
  }
  for (const el of all(".read-comparison > h4, #claims p > b, .fr-note .related", full)) {
    el.dataset.en ??= el.textContent;
    el.textContent = t(el.dataset.en, el.dataset.en
      .replace(/Read (\d+)/, "第 $1 次评读").replace("Representative", "代表性评读").replace("Missing", "缺失")
      .replace("Related to ", "关联批注 "));
  }
  const changes = {resolved: "已解决", partly_resolved: "部分解决", reopened: "重新提出",
    confirmed: "已确认", corrected: "已纠正", revised: "理解有变"};
  for (const update of all(".fr-note .update", full)) {
    const title = update.querySelector("h4");
    title.dataset.en ??= title.firstChild.data;
    title.firstChild.data = t(title.dataset.en, changes[update.classList[1]] + " · ");
    title.querySelector("span").textContent = t("in ", "") + update.dataset.at;
  }
}
function display() {
  root.lang = t("en", "zh-CN");
  theme();
  feedbackLabels();
  displayFeedback();
  for (const [selector, cn] of [
    ['a[href="#overview"]', "概览"], ['a[href="#intro-heading"]', "引言"],
    ['.nav-links a[href="#body-heading"]', "正文"], ['.nav-links a[href="#audit"]', "审计"],
    [".mast .info", "评分标准与证据"], ["#score-tab", "引言评分"], ["#read-tab", "初读"],
    ["#intro-heading", "引言修改建议"], ["#body-heading", "正文检查清单"],
    ["#overview > h2", data.total == null ? "引言暂无评分" :
      "评分所依据的主张" + (data.representative ? ` · 第 ${data.representative} 次评读` : "")],
    ["#priorities h2", "优先检查"], ["#audit > summary", "技术审计和记录"],
    [".read-head h2", "引言"], [".action > .label", "修改建议"],
    [".risk-action b", "检查建议"], [".panel > p:not(.action) > .label", "主要疑虑"],
    [".read-comparison > summary", "对比各次评读与证据"],
    [".read-comparison > details > summary", "评分理由与来源"],
    ["#intro-advance .item-head h3", "① 相较于已有工作的进展"],
    ["#intro-mechanism .item-head h3", "② 机制如何起作用"],
    ["#intro-support .item-head h3", "③ 主张的证据"],
    ["#intro-leverage .item-head h3", "④ 意义与影响"],
    [".claim-tools > a", "查看引言引文"], ["#claims > summary", data.total == null ? "正文核查的主张" : "对比主张"],
    [".section-head .quiet", "为什么正文检查不计分？"],
    [".variation > h3", "评分差异"],
    [".grading > summary", "评分标准（0–4）"],
  ]) {
    for (const el of all(selector, full)) {
      el.dataset.en ??= el.textContent;
      el.textContent = t(el.dataset.en, cn);
    }
  }
  for (const el of all(".citations > summary", full)) {
    el.dataset.en ??= el.textContent;
    el.textContent = t(el.dataset.en, el.dataset.en.replace("Source passages", "引文"));
  }
  full.querySelector("[data-expand]").dispatchEvent(new Event("language"));
}
function header() {
  const tabs = Object.entries(titles()).filter(([id]) => id !== "paper" || units.length);
  const themeTitle = t("Appearance", "外观") + " · " + modes()[mode];
  const finder = t("Find", "查找");
  return `<header id="reader-head"><div>
    <a href="#home" class="wordmark" aria-label="Prebuttal">${logo}<span>Prebuttal</span></a>
    <div role="navigation" aria-label="${t("Report views", "报告视图")}">
      ${tabs.map(([id, label]) => `<a href="#${id}" ${view === id ? 'aria-current="page"' : ""}>${label}</a>`).join("")}
    </div>
    <div class="tools">
      ${button("find", ico("find") + `<span>${finder} <kbd>⌘ K</kbd></span>`, finder)}
      ${button("language", t("中文", "EN"), t("切换到中文", "Switch to English"))}
      ${button("theme", `<i aria-hidden="true"></i>`, themeTitle)}
      ${button("help", ico("help") + `<span>${t("Help", "帮助")}</span><b>•••</b>`, t("Help and settings", "帮助与设置"))}
    </div></div></header>`;
}
function show(title, content) {
  sheet.innerHTML = `<div class="between"><h2 id="sheet-title">${esc(title)}</h2>
    ${iconButton("close", "x", t("Close", "关闭"))}</div><div class="sheet-body">${content}</div>`;
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop = 0;
}
function appearance() {
  return `<div class="appearance">${Object.entries(modes()).map(([value, label]) =>
    `<button type="button" data-do="mode-${value}" aria-pressed="${value === mode}">${label}</button>`).join("")}</div>`;
}
function help() {
  const language = data.feedback === "both"
    ? t("Language switches the controls and comments. Chinese comments translate the English review. Quotations stay verbatim.",
      "切换语言会同时切换界面和评语。中文评语译自同一份英文评测，引用保留原文。")
    : data.feedback === "zh"
      ? t("Comments stay in Chinese when you switch the controls. Quotations stay verbatim.",
        "本报告使用中文评语。切换语言只影响界面，引用保留原文。")
      : t("Language changes the controls. Paper text, review evidence and audit records stay in their original language.",
        "语言切换只影响界面。论文、评审原文、证据及审计记录保留原始语言。");
  show(t("Help and settings", "帮助与设置"), `<h3>${t("Appearance", "外观")}</h3>${appearance()}
    <p>${language}</p>
    <p>${esc(full.querySelector(".mast .caption").textContent)}</p>
    <div class="row">${button("find", ico("find") + t("Find", "查找") + " · ⌘ / Ctrl K")}
    ${button("print", t("Print full report", "打印完整报告"))}
    ${link("audit", t("Technical audit", "技术审计"))}</div>
    ${notes.length ? button("guide", ico("info") + t("Annotation key", "标注说明")) : ""}`);
}
function guide() {
  show(t("Annotation key", "标注说明"), `<p><b class="revision">${ico("edit")} ${labels().revision}</b>
    ${t("Body checks link to their cited passages.", "正文检查定位到所引用的段落。")}</p>
    ${firstLabel ? `<p class="question"><b>? ${labels().question} · A ${labels().assumption}</b></p>
      <p>${t("Select a number for one note, or select the shared highlight to read both.",
        "点击编号查看单条批注，点击重叠的高亮原文同时查看多条反馈。")}</p>` : ""}
    <p>${t("Start on the overview to follow revision priority. Select a passage to follow manuscript order.",
      "从总览进入，按修订优先级浏览。点选原文，按批注顺序浏览。")}</p>
    ${firstLabel ? link("first-read", reading() + " · " + coverage()) : ""}`);
}

function search() {
  const title = t("Find passages and feedback", "查找段落与反馈");
  show(title, `<input id="find-text" type="search" aria-label="${title}" placeholder="${title}">
    <div id="matches"></div>`);
  const field = $("find-text");
  const results = [
    ...units.map(u => ["jump-" + u.id, u.label, u.text]),
    ...order.map(n => ["pick-" + n.id, noteName(n),
      [n.title, n.question, n.text, ...n.updates.map(el => el.textContent)].filter(Boolean).join(" ")]),
    ...all(".intro-grid .panel, .clear-entry", full).map(n => ["", n.id, n.textContent]),
  ];
  function update() {
    const q = field.value.trim().toLowerCase();
    const matches = results.flatMap(([action, key, text]) => {
      const at = text.toLowerCase().indexOf(q);
      if (at < 0 && !key.toLowerCase().includes(q)) return [];
      const snippet = `<b>${esc(key)}</b> ${esc(text.slice(Math.max(0, at - 42), at + 115))}`;
      return action ? button(action, snippet) : link(key, snippet);
    });
    $("matches").innerHTML = matches.join("") || t("No matches", "未找到结果");
  }
  field.addEventListener("input", update);
  field.focus();
  update();
}
function evidence(n) {
  show(noteName(n) + " · " + t("Evidence", "证据"), `<div id="passages"></div>${link(n.anchor, titles().full)}`);
  for (const figure of n.evidence) $("passages").append(copySource(figure));
}
function draft(n) {
  show(t("Try edit", "试改"), `<p>${esc(n.text)}</p>
    <textarea id="draft-text" rows="9" aria-label="${t("Draft", "试改内容")}">${esc(drafts.get(n.id) ?? n.place.text)}</textarea>
    <p>${t("This draft lasts until you reload or close the page. The report stays unchanged.",
      "试改内容仅保留到刷新或关闭网页，原报告不变。")}</p>
    ${button("copy", ico("copy") + t("Copy draft", "复制草稿"))} <span id="copy-status" role="status"></span>`);
  $("draft-text").oninput = event => drafts.set(n.id, event.target.value);
}
async function copyDraft() {
  const field = $("draft-text");
  const status = $("copy-status");
  field.select();
  try {
    await navigator.clipboard.writeText(field.value);
    status.textContent = t("Copied", "已复制");
  } catch {
    status.textContent = t("Press Ctrl+C or ⌘C to copy", "请按 Ctrl+C 或 ⌘C 复制");
  }
}
// The original fragment IDs remain valid for bookmarks, links and printing.
function route(refresh = false) {
  sheet.close();
  const hash = location.hash.slice(1);
  const [, dest, number] = /^(priority|entry|passage)-(\d+)$/.exec(hash) || [null, hash];
  const picked = dest === "priority" ? revisions[number - 1] :
    dest === "entry" ? notes[number] : dest === "read" ? notes[0] : null;
  const previous = view;
  if (view === "home") homeY = window.scrollY;
  if (view === "paper") position = $("paper-scroll").scrollTop;
  const paper = units.length && (picked || hash === "paper" || dest === "passage");
  view = paper ? "paper" : !hash || hash === "home" ? "home" : "full";
  if (view === "full" && previous === "full" && !refresh && hash !== "full") return;
  const y = window.scrollY;
  const next = header() + (view === "home" ? overview() : paper ? manuscript() : "");
  full.hidden = view !== "full";
  root.dataset.view = view;
  app.innerHTML = next;
  if (view === "paper") {
    bindPaper();
    $("paper-scroll").scrollTop = position;
    if (refresh && active.length) renderFeedback(visibleNotes().visible);
    else if (picked) selectNotes([picked], dest === "priority");
    else if (dest === "passage" && units[number]) jump(units[number]);
    else followText();
  } else if (view === "home") {
    window.scrollTo(0, homeY);
  } else if (refresh) {
    window.scrollTo(0, y);
  } else if (hash === "full") {
    $("score-tab")?.click();
    window.scrollTo(0, 0);
  } else {
    const target = $(hash);
    if (target && full.contains(target)) {
      requestAnimationFrame(() => target.scrollIntoView({block: target.matches("aside, mark") ? "center" : "start"}));
    }
  }
}
function navigate(id) {
  sheet.close();
  if (location.hash === "#" + id) route();
  else location.hash = id;
}
function pick(n) {
  sheet.close();
  if (view === "paper") selectNotes([n]);
  else navigate("entry-" + n.id);
}
function handle(event) {
  const link = event.target.closest("a");
  if (link) {
    if (sheet.open) sheet.close();
    if (link.hash === location.hash) route();
    return;
  }
  const el = event.target.closest("[data-do], [data-pick]");
  if (!el) return;
  if (el.dataset.pick) return selectNotes([notes[el.dataset.pick]], false, false);
  const [name, arg] = el.dataset.do.split("-");
  const n = currentNote();
  const workspace = $("workspace");
  switch (name) {
    case "close": sheet.close(); break;
    case "help": help(); break;
    case "find": search(); break;
    case "print": sheet.close(); window.print(); break;
    case "theme": show(t("Appearance", "外观"), appearance()); break;
    case "mode": {
      mode = arg;
      theme();
      save(prefs, {lang: t("en", "zh"), mode});
      sheet.close();
      const control = app.querySelector('[data-do="theme"]');
      control.title = t("Appearance", "外观") + " · " + modes()[mode];
      control.setAttribute("aria-label", control.title);
      break;
    }
    case "language": {
      const anchor = n && view === "paper" ? marker(n).getBoundingClientRect().top : null;
      const offset = $("stream")?.scrollTop;
      const tall = workspace?.classList.contains("tall");
      const quiet = workspace?.classList.contains("quiet-reading");
      zh = !zh;
      save(prefs, {lang: t("en", "zh"), mode});
      display();
      route(true);
      if (view === "paper") {
        $("workspace").classList.toggle("tall", tall);
        $("workspace").classList.toggle("quiet-reading", quiet);
        if (anchor != null) $("paper-scroll").scrollTop += marker(n).getBoundingClientRect().top - anchor;
        if (offset != null) $("stream").scrollTop = offset;
        followText();
      }
      app.querySelector('[data-do="language"]').focus({preventScroll: true});
      break;
    }
    case "compare": comparison(); break;
    case "guide": guide(); break;
    case "evidence": evidence(notes[arg]); break;
    case "draft": draft(n); break;
    case "copy": copyDraft(); break;
    case "source": {
      const u = units[arg] || current;
      show(locationName(u), `<div class="source-view">${esc(u.text)}</div>`);
      break;
    }
    case "contents":
      show(t("Passages", "段落目录"), units.map(u => button("jump-" + u.id,
        `<b>${esc(u.label)}</b><span>${esc(u.text)}</span>`, "", "summary-row")).join(""));
      break;
    case "notes":
      show(t("All notes", "全部批注"), order.map(summaryRow).join(""));
      break;
    case "related":
      show(reading(), notes[arg].place.entries.filter(x => !isEdit(x)).map(summaryRow).join(""));
      break;
    case "pick": pick(notes[arg]); break;
    case "locate": selectNotes([notes[arg]], priority); break;
    case "jump":
      sheet.close();
      if (view === "paper") jump(units[arg]);
      else navigate("passage-" + arg);
      break;
    case "prev": step(-1); break;
    case "next": step(1); break;
    case "follow": locked = false; followText(); break;
    case "expand":
      workspace.classList.remove("quiet-reading");
      workspace.classList.toggle("tall");
      followText();
      break;
    case "restore":
    case "collapse": {
      const closed = workspace.classList.toggle("quiet-reading");
      const toggle = app.querySelector('[data-do="collapse"]');
      const label = closed ? t("Show feedback", "展开反馈") : t("Hide feedback", "收起反馈");
      toggle.title = label;
      toggle.setAttribute("aria-label", label);
      followText();
      break;
    }
  }
}
sheet.addEventListener("close", () => {
  if (!sheet.open) sheet.replaceChildren();
});
sheet.addEventListener("change", event => {
  const toggle = toggles[event.target.dataset.group];
  if (toggle) {
    toggle.click();
    plot();
    $("means").innerHTML = means();
  }
});
app.addEventListener("change", event => {
  if (event.target.id !== "reviewed") return;
  const n = currentNote();
  if (event.target.checked) reviewed.add(n.anchor);
  else reviewed.delete(n.anchor);
  const stored = save(reviewKey, [...reviewed]);
  $("foot").querySelector("small").textContent = stored ? progress() : t("This session only", "仅本次有效");
});
sheet.addEventListener("click", event => {
  if (event.target !== sheet) return handle(event);
  const r = sheet.getBoundingClientRect();
  if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) sheet.close();
});
app.addEventListener("click", handle);
document.addEventListener("keydown", event => {
  if (document.querySelector("dialog[open]") || event.defaultPrevented) return;
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    search();
  }
});
window.addEventListener("hashchange", () => route());
window.addEventListener("resize", () => { if (view === "paper") followText(); });
system.addEventListener("change", theme);
document.body.prepend(app);
document.body.append(sheet);
display();
route();
