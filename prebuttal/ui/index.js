// The original HTML owns the text, citations, math and long-form disclosures.
// All reader scripts share a single closure in the self-contained document.
const $ = id => document.getElementById(id);
const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
const full = document.querySelector("main");
const data = JSON.parse($("reader-data").textContent);
const app = document.createElement("div");
const sheet = document.createElement("dialog");
app.id = "reader";
sheet.id = "reader-sheet";
sheet.setAttribute("aria-labelledby", "sheet-title");
const firstLabel = $("read-tab")?.textContent;
const prefs = "prebuttal.display";
const reviewKey = "prebuttal.review." + data.key;
function read(key) {
  try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
}
function save(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
}
const system = matchMedia("(prefers-color-scheme: dark)");
const saved = read(prefs);
let zh = ["zh", "en"].includes(saved?.lang) ? saved.lang === "zh" :
  data.feedback === "zh" || /^zh\b/i.test(navigator.language);
let mode = ["dark", "light"].includes(saved?.mode) ? saved.mode : "auto";
const t = (en, cn) => zh ? cn : en;
const reading = () => t(firstLabel, "初读");
const fmt = n => Number(n).toLocaleString("en", {maximumFractionDigits: 2});
const count = (n, noun, cn) => t(n + " " + noun + (n === 1 ? "" : "s"), n + " " + cn);
const stored = read(reviewKey);
const reviewed = new Set(Array.isArray(stored) ? stored : []);
const drafts = new Map();
const logo = '<svg viewBox="0 0 32 32" width="29" height="29" fill="none" aria-hidden="true"><path d="M2.5 5C8 4 12 5 15 8V28C12 25 8.5 24.3 2.5 25Z" fill="#B34E2E"/><path d="M17 8C20 5 24 4 29.5 5V25C23.5 24.3 20 25 17 28Z" fill="#CA6540"/><path d="M7 10.5q2.2 0 5 1.4M7 15q2.2 0 5 1.4m8-4.5q2.8-1.4 5-1.4M20 16.4q2.8-1.4 5-1.4" stroke="#fff8eb" stroke-width="1.7" stroke-linecap="round"/></svg>';
const icons = {
  find: "M17.5 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M15.4 15.4l6 6",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4.4 2.65Q12 12.3 12 14m0 3v.1",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  back: "M20 12H4m6-6-6 6 6 6",
  right: "m9 6 6 6-6 6",
  left: "m15 6-6 6 6 6",
  down: "m6 9 6 6 6-6",
  check: "m4.5 12.5 5 5 10-11",
  x: "m6 6 12 12M6 18 18 6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6m0-10v.15",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1",
  book: "M12 6c-3-2-6-2-10-2v15c4 0 7 0 10 2 3-2 6-2 10-2V4c-4 0-7 0-10 2zm0 0v15",
  copy: "M9 9h12v12H9zM5 15H3V3h12v2",
  source: "m7 7-5 5 5 5M17 7l5 5-5 5M14 4l-4 16",
  note: "M4 4h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H9l-6 4V5a1 1 0 0 1 1-1zm4 5h8m-8 4h5",
  edit: "m4 16 12-12a2 2 0 0 1 3 0l1 1a2 2 0 0 1 0 3L8 20l-5 1zm10-10 4 4M13 20h8",
  expand: "M15 4h5v5M9 20H4v-5M4 9V4h5m6 16h5v-5",
};
const ico = (name, size = 17) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
const button = (action, content, label = "", cls = "") =>
  `<button type="button" class="${cls}" data-do="${esc(action)}"
   ${label ? `title="${esc(label)}" aria-label="${esc(label)}"` : ""}>${content}</button>`;
const iconButton = (action, name, label) => button(action, ico(name), label, "square");
const link = (anchor, label) => `<a href="#${esc(anchor)}">${label} ${ico("right", 14)}</a>`;
const afterLabel = node => node?.lastChild?.textContent.trim() || "";
const feedbackLang = () => data.feedback === "zh" || (data.feedback === "both" && zh) ? "zh-CN" : "en";
// The full report is also the source for search, printing and the manuscript margin.
// Attach only the active variant so textContent never combines two languages.
const variants = all("[data-feedback]", full).map(node => {
  const [en, cn] = node.children;
  cn.hidden = false;
  cn.remove();
  return {node, en, cn};
});

// Read each rendered annotation once. An excerpt remains an excerpt even when
// there is no separate sequential reading in the saved report.
const units = [];
const notes = [];
const revisions = [];
function unit(label, source, kind) {
  const item = {id: units.length, label, source, kind, text: source.textContent, entries: []};
  units.push(item);
  return item;
}
function annotate(place, item) {
  const entry = {updates: [], ...item, place, id: notes.length};
  place.entries.push(entry);
  notes.push(entry);
  return entry;
}
for (const source of all(".fr-unit", full)) {
  const place = unit(source.dataset.unit, source, "intro");
  for (const node of all(".fr-note", source.parentNode)) {
    const number = node.dataset.number;
    const mark = source.querySelector(`[aria-describedby~="${node.id}"]`);
    annotate(place, {
      number, anchor: node.id, node,
      type: node.classList[1], quote: mark?.textContent || "", updates: all(".update", node),
    });
  }
}
const paragraphs = units.length;
const observations = notes.length;
function passage(figure, kind) {
  const label = figure.querySelector(".block").textContent;
  const source = figure.querySelector("blockquote");
  return units.find(u => u.kind === kind && u.label === label && u.text === source.textContent)
    || unit(label, source, kind);
}
if (!paragraphs) {
  for (const figure of all(".intro-grid .citations .citation", full)) passage(figure, "excerpt");
}
for (const node of all("article.risk", full)) {
  const evidence = all(".citation", node);
  const [label, quote] = data.locations[node.id] || [];
  const match = units.find(u => u.kind === "intro" && u.label === label && u.text.includes(quote));
  const place = match || (evidence.length && passage(evidence[0], "body"));
  if (!place) continue;
  const cited = evidence[0]?.querySelector("mark");
  let offset = 0;
  if (cited && !match) {
    // A second occurrence in a context must not jump to the first.
    const range = document.createRange();
    range.setStart(cited.parentElement, 0);
    range.setEndBefore(cited);
    offset = range.toString().length;
  }
  revisions.push(annotate(place, {
    number: revisions.length + 1, anchor: node.id, node, type: "revision", level: node.dataset.level,
    evidence, quote: match ? quote : cited?.textContent || place.text,
    offset: match ? place.text.indexOf(quote) : offset,
  }));
}
for (const u of units) {
  u.entries.sort((a, b) => u.text.indexOf(a.quote) - u.text.indexOf(b.quote));
}
const order = units.flatMap(u => u.entries);
const isEdit = n => n.type === "revision";
function displayFeedback() {
  for (const {node, en, cn} of variants) node.replaceChildren(zh ? cn : en);
  for (const n of notes) {
    if (isEdit(n)) {
      n.title = n.node.querySelector("h3").textContent;
      n.question = n.node.querySelector(".risk-explanation")?.textContent;
      n.text = afterLabel(n.node.querySelector(".risk-action"));
    } else {
      n.text = n.node.querySelector(".thought").textContent;
    }
  }
}
const labels = () => ({
  revision: t("Revision", "修订"), question: t("Question", "疑问"),
  assumption: t("Assumption", "假设"), understanding: t("Understanding", "理解"),
  high: t("High risk", "高风险"), minor: t("Minor issue", "轻微"),
  external: t("External detail", "外部细节"),
  intro: t("Introduction", "引言"), body: t("Body evidence", "正文证据"),
  excerpt: t("Introduction excerpts", "引言摘录"),
});
const noteName = n => labels()[n.type] + " " + n.number;
const locationName = u => labels()[u.kind] + " · " + u.label;
const progress = () => {
  const done = revisions.filter(n => reviewed.has(n.anchor)).length;
  return t(`${done} of ${revisions.length} reviewed`, `已读 ${done} / ${revisions.length} 条`);
};
const coverage = () => (data.partial ? t("Partial · ", "部分完成 · ") : "") +
  t(`${paragraphs} of ${data.units} units`, `${paragraphs} / ${data.units} 个单元`);
