const dimensionNames = () => ({
  advance: t("Advance", "创新性"), mechanism: t("Mechanism", "机制"),
  support: t("Evidence", "证据"), leverage: t("Impact", "影响力"),
});
const groupName = p => esc(t(p.label, {
  accepted: "已录用", rejected: "未录用", outside: "非 CCF",
}[p.id] || p.label));
const toggles = all("input[data-profile]", full);
const selected = () => data.profiles.filter((p, i) => toggles[i].checked);
const comparisonKey = "prebuttal.groups." + data.key;
const previousGroups = read(comparisonKey);
for (const toggle of toggles) {
  if (Array.isArray(previousGroups)) toggle.checked = previousGroups.includes(toggle.dataset.profile);
  toggle.addEventListener("change", () => save(comparisonKey, selected().map(p => p.id)));
}
if (Array.isArray(previousGroups)) toggles[0]?.dispatchEvent(new Event("change"));
const scoreLabel = () => t("Introduction score", "引言评分");

function claim() {
  const text = full.querySelector("#overview .claim")?.textContent;
  if (!text) return "";
  const reads = data.reads.length;
  const cut = text.search(/(?<=[。！？])|(?<=[.!?])\s+(?=[A-Z“"])/);
  const lead = cut < 0 ? text : text.slice(0, cut);
  return `<section class="result">
    <div class="between"><h2>${t("Main result", "主要主张")}</h2>
      ${reads ? `<small>${t(`Read ${data.representative} of ${reads}`, `第 ${data.representative} / ${reads} 次评读`)}</small>` : ""}
    </div>
    <blockquote lang="${feedbackLang()}"><p>${esc(lead)}</p>${cut < 0 ? "" : `<p>${esc(text.slice(cut))}</p>`}</blockquote>
    <div class="row">
      ${$("claims") ? link("claims", t("Compare claims", "对比主张")) : ""}
      ${link("intro-support", t("View sources", "查看引文"))}
    </div>
  </section>`;
}

function checklist() {
  const ready = data.body === "ready";
  const body = data.body !== "not_requested";
  const first = revisions.find(n => !reviewed.has(n.anchor));
  const empty = !body ? t("Body review was not requested.", "未请求正文检查。")
    : ready ? t("No body findings to review.", "正文检查未发现待处理问题。")
    : t("Body review incomplete.", "正文检查未完成。");
  const rows = revisions.map(n => {
    const done = reviewed.has(n.anchor);
    const title = n.title === n.node.querySelector(".heading-meta .muted").textContent && n.question
      ? n.question : n.title;
    return `<a class="task ${done ? "done" : ""}" href="#priority-${n.number}">
      <b>${done ? ico("check") : n.number + "."}</b>
      <span>${esc(title)}<small>${esc(locationName(n.place))} · ${labels()[n.level]}</small></span>
      ${n === first ? `<strong>${t("Start", "开始")} ${ico("arrow")}</strong>` : ico("right")}</a>`;
  }).join("");
  return `<section class="tasks">
    <div class="between"><h1>${t("Where to revise", "从哪里改起")}</h1>
      ${rows ? `<small>${progress()}</small>` : ""}</div>
    ${rows || `<p>${empty}</p>`}
    <div class="between">
      ${body ? link("body-heading", ready ? t("All body checks", "全部正文检查") : t("See why", "查看原因")) : ""}
      ${link("priorities", t("Review priorities", "检查优先级"))}
    </div>
  </section>`;
}

function scorebar(label, n, max, id, href) {
  const row = `<span>${label}</span><i><i style="width:${100 * n / max}%"></i></i><span>${fmt(n)}</span>`;
  return href ? `<a href="#${href}" class="meter ${id}">${row}</a>` :
    `<div class="meter ${id}">${row}</div>`;
}
function scores() {
  if (data.total == null) return `<section class="total">
    <h2>${t("Introduction score unavailable", "引言暂无评分")}</h2>
    <p>${esc(full.querySelector("#overview .no-data")?.textContent)}</p>
    ${link("audit", t("Check the audit", "查看检查记录"))}</section>`;
  const valid = data.reads.filter(n => n != null);
  const dims = Object.entries(data.dimensions);
  const floor = Math.min(...Object.values(data.dimensions));
  const tied = dims.filter(([, score]) => score === floor);
  const low = tied.length === 1 ? tied[0][0] : null;
  const names = dimensionNames();
  const hint = low && afterLabel($("intro-" + low).querySelector(".action"));
  const caveat = full.querySelector("#overview > .muted");
  const warning = caveat ? t(caveat.textContent, "英文评分提示词与历史 V1 评分的可比性尚未验证。" +
    (caveat.textContent.includes("Codex") ? "Codex CLI 和 API 的评分等价性也尚未验证。" : ""))
    : t("Historical scores give context only. They cannot predict acceptance.", "历史分数仅供参考，无法预测是否录用。");
  return `<section class="total">
    <div class="between"><h2>${scoreLabel()}</h2>
      <a href="#scores"><strong>${fmt(data.total)}</strong> / 16</a></div>
    ${valid.length ? `<div class="between"><small>${t(`Mean of ${valid.length} reads`, `${valid.length} 次有效评读的均分`)}</small>
      <small>${t("Range", "范围")} ${fmt(Math.min(...valid))}–${fmt(Math.max(...valid))}</small></div>` : ""}
  </section>
  <section class="reference">
    <div class="between"><small>${t("Mean scores", "平均分")} / 16</small>
      ${button("compare", t("Compare scores", "分数组间对比") + ico("right", 14))}</div>
    <div id="means">${means()}</div>
    <small>${esc(warning)}</small>
  </section>
  <section class="criteria">
    <div class="between"><small>${t("Criteria", "评分维度")}</small><small>${t("Out of 4", "满分 4 分")}</small></div>
    ${dims.map(([key, n]) => scorebar(names[key], n, 4, key === low ? "lowest" : "", "intro-" + key)).join("")}
    <h3>${t("Introduction feedback", "引言修改建议")}</h3>
    ${low ? link("intro-" + low, `<span><b>${names[low]} · </b>${esc(hint)}</span>`)
      : link("intro-heading", t("See feedback for all four criteria", "查看四个维度的建议"))}
  </section>`;
}
function means() {
  return scorebar(t("This paper", "本文"), data.total, 16, "current-score") +
    selected().map(p => scorebar(groupName(p), p.total_mean, 16, "group-" + p.id)).join("");
}
function comparison() {
  const choices = data.profiles.map((p, i) =>
    `<label class="group-${p.id}"><input type="checkbox" data-group="${i}" ${toggles[i].checked ? "checked" : ""}>
      ${groupName(p)} <small>(${p.n})</small></label>`).join("");
  show(t("Compare scores", "分数组间对比"), `<div class="groups">${choices}</div>
    <div id="plot"></div>${link("scores", t("Group sources and limitations", "各组来源与局限"))}`);
  plot();
}
function plot() {
  const groups = selected();
  const label = t("This paper", "本文");
  const rows = Object.entries(data.dimensions).map(([key, value], i) =>
    `<div class="meter current-score"><span>${dimensionNames()[key]}</span><i>
      ${groups.map(p => `<em class="group-${p.id}" style="left:${25 * p.dims[i]}%"></em>`).join("")}
      <b style="left:${25 * value}%"></b></i><span>${fmt(value)}</span></div>`).join("");
  const values = (title, nums) => `<div><b>${title}</b>${nums.map(n => `<span>${esc(n)}</span>`).join("")}</div>`;
  $("plot").innerHTML = `<h3>${label} · ${t("Scores out of 4", "各项满分 4 分")}</h3>${rows}
    <div class="matrix">
    ${values("", [...Object.values(dimensionNames()), t("Total", "合计")])}
    ${values(label, [...Object.values(data.dimensions), data.total].map(fmt))}
    ${groups.map(p => values(groupName(p), [...p.dims, p.total_mean].map(fmt))).join("")}</div>`;
}
function overview() {
  const status = firstLabel ? `<section class="between">
    ${link(observations ? "read" : "first-read", `<b>${reading()}</b> ${count(observations, "note", "条批注")}`)}
    <a href="#first-read"><small>${coverage()} ${ico("info", 14)}</small></a></section>` : "";
  const warning = data.feedback === "unavailable" ? `<p role="status">${t(
    "Chinese feedback unavailable. Showing the original English comments.",
    "中文评语不可用，当前显示英文评语。")} ${link("audit", t("See why", "查看原因"))}</p>` : "";
  return `<div id="desk" role="main">
    <div>${warning}${checklist()}${claim()}</div><div>${scores()}${status}</div>
  </div>`;
}
