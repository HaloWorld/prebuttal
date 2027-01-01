"""Show one reader's complete history beside the passages that prompted it."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from html import escape

from .feedback_render import html_text
from .report_layout import Layout, pipe_table, table_rows
from .report_math import render_range

TABS = """
<div class="fr-bar">
  <div role="tablist" aria-label="Introduction review">
    <button type="button" id="score-tab" role="tab" aria-selected="true" aria-controls="score-page">Introduction score</button>
    <button type="button" id="read-tab" role="tab" aria-selected="false" aria-controls="first-read" tabindex="-1">First Read</button>
  </div>
  {legend}
</div>
<div role="tabpanel" id="score-page" aria-labelledby="score-tab">
"""
LEGEND = """<div class="fr-legend" aria-label="Reading notes" hidden>
    <span class="key question">{questions}</span>
    <span class="key assumption">{assumptions}</span>
    <span class="count">{changes}</span>
  </div>"""


@dataclass
class Note:
    key: str
    label: str
    kind: str
    thought: str
    quote: str = ""
    related: str = ""
    updates: list[tuple[str, dict]] = field(default_factory=list)

    @property
    def title(self):
        return "Original understanding" if not self.quote else self.kind.capitalize()


def _notes(records):
    """Number reactions in passage order. Keep every change with its original target."""
    grouped, labels, updates = defaultdict(list), {}, defaultdict(list)
    for record in records:
        for change in record["answer"]["changes"]:
            updates[change["target"]].append((record["id"], change))
    for record in records:
        unit, answer = record["id"], record["answer"]
        reactions = [(item, kind) for kind in ("question", "assumption") for item in answer[kind + "s"]]
        for item, kind in sorted(reactions, key=lambda pair: record["text"].index(pair[0]["quote"])):
            key = item["id"]
            labels[key] = f"{len(labels) + 1:02d}"
            related = ", ".join(labels[ref] for ref in item["related_to"])
            grouped[unit].append(Note(key, labels[key], kind, item["thought"], item["quote"],
                                      related, updates[key]))
        # A revision can target a whole reading, even one with no questions.
        if unit in updates:
            grouped[unit].append(Note(unit, unit, "understanding", answer["understanding"], updates=updates[unit]))
    return grouped


def _counts(records):
    def count(field, noun):
        n = sum(len(r["answer"][field]) for r in records)
        return f"{n} {noun}" + ("" if n == 1 else "s")

    return dict(questions=count("questions", "question"), assumptions=count("assumptions", "assumption"),
                changes=count("changes", "update"))


def _spans(text, notes, formulas):
    """Share ink, never merge observations. Keep delimited math intact."""
    spans = []
    for note in notes:
        if not note.quote:
            continue
        start = text.index(note.quote)
        end = start + len(note.quote)
        for a, b, _ in formulas:
            if a < start < b:
                start = a
            if a < end < b:
                end = b
        if spans and start < spans[-1][1]:
            left, right, group = spans[-1]
            group.append(note)
            spans[-1] = left, max(end, right), group
        else:
            spans.append((start, end, [note]))
    return spans


def _mark(text, group, formulas, left, right, parts=None):
    first = group[0]
    refs = " ".join(f"note-{n.label}" for n in group)
    opening = (f'<mark class="read-mark {first.kind}" id="source-{first.label}" data-id="{first.key}" '
               f'data-number="{first.label}" aria-describedby="{refs}">')
    if parts:
        before, middle, after, display = parts
        block = " fr-display" if display else ""
        return (f'<span class="fr-equation {first.kind}{block}">{before}{opening}{middle}</mark>{after}'
                f'<span class="pin" data-badge="{first.label}"></span></span>')
    # Keep a short final word with its number without breaking a math expression.
    word = re.search(r"\b\w{1,24}$", text[left:right])
    split = left + word.start() if word else right
    if any(a < split < b for a, b, _ in formulas):
        split = right
    pins = "".join(
        f'<span class="pin {n.kind}" data-badge="{n.label}">{escape(text[split:right]) if i == 0 else ""}</span>'
        for i, n in enumerate(group)
    )
    return f"{opening}{render_range(text, formulas, left, split)}{pins}</mark>"


def _aside(unit, note, show_quote, math_text):
    label = note.label
    number = f'<span class="number">{label}</span>' if note.quote else ""
    related = f'<span class="related">Related to {note.related}</span>' if note.related else ""
    out = [
        f'<aside class="fr-note {note.kind}" id="note-{label}" data-id="{note.key}" '
        f'data-number="{label}" aria-labelledby="title-{label}">',
        f'<h3 id="title-{label}">{number}<span class="kind">{note.title}</span>'
        f'<span class="ref">{unit}</span>{related}</h3>',
    ]
    if show_quote:
        out.append(f'<p class="trigger">“{math_text(note.quote)}”</p>')
    out.append(f'<p class="thought">{html_text(note.thought, math_text)}</p>')
    for at, change in note.updates:
        kind = change["kind"]
        title = kind.replace("_", " ").capitalize()
        out.append(f'<div class="update {kind}" data-target="{note.key}" data-at="{at}">'
                   f'<h4>{title} <span>in {at}</span></h4><p>{html_text(change["thought"], math_text)}</p></div>')
    return "".join(out) + "</aside>"


def _table(text, rows, paint):
    """Keep every original separator in the text layer for copy and evidence offsets."""
    caption, cursor = "", 0
    start = text.rfind("\n", 0, rows[0][0][0]) + 1
    if start:
        for line in re.finditer(r"[^\n]*\n", text[:start]):
            raw = line[0].strip()
            control = re.fullmatch(r"(?:\\(?:toprule|centering|small|footnotesize)\s*)*"
                                   r"(?:\\setlength\{\\\w+\}\{[^{}]*\})?", raw)
            rendered = paint(*line.span())
            caption += f'<span class="sr">{rendered}</span>' if control and "<" not in rendered else rendered
        cursor = start
    parts = [caption, '<div class="fr-grid"><table><thead>']
    for i, row in enumerate(rows):
        parts.append("<tr>")
        for j, (a, b) in enumerate(row):
            tag = "th" if i == 0 else "td"
            h, k = rows[0][j]
            attr = 'scope="col"' if not i else f'data-heading="{escape(text[h:k].strip())}"'
            parts.append(f'<{tag} {attr}><span class="sr">{escape(text[cursor:a])}</span>'
                         f'<span>{paint(a, b)}</span></{tag}>')
            cursor = b
        parts.append("</tr>")
        if i == 0:
            parts.append("</thead><tbody>")
    parts.append(f'</tbody></table></div><span class="sr">{escape(text[cursor:])}</span>')
    return "".join(parts)


def _body(record, notes, layout):
    unit, text, kind = record["id"], record["text"], record["kind"]
    formulas = list(layout.math.spans(text))
    if crop := layout.equations.get(unit):
        a, b = crop.span
        if not any(x < b and a < y for x, y, _ in formulas):
            image = (f'<span class="fr-scan"><img class="fr-illustration" src="data:image/png;base64,{crop.data}" '
                     f'alt=""><span class="sr">{escape(text[a:b])}</span></span>')
            formulas.append((a, b, image))
            formulas.sort()
    marks = _spans(text, notes, formulas)
    pieces = {a: layout.math.quote_parts(text[a:b], group[0].quote)
              for a, b, group in marks if len(group) == 1 and text[a:b] != group[0].quote}
    clarify = {n.key for a, b, group in marks for n in group
               if len(group) > 1 or (n.quote != text[a:b] and not pieces.get(a))}

    def paint(start, end):
        out, cursor = [], start
        for left, right, group in marks:
            if start <= left and right <= end:
                out.append(render_range(text, formulas, cursor, left))
                out.append(_mark(text, group, formulas, left, right, pieces.get(left)))
                cursor = right
        return "".join(out) + render_range(text, formulas, cursor, end)

    def clear(boundary):
        return not any(a < boundary < b for a, b, _ in marks + formulas)

    images = layout.images.get(unit, [])
    content = None
    if kind == "table" or pipe_table(text):
        rows = table_rows(text, layout.separators.get(unit), formulas)
        if rows:
            start = text.rfind("\n", 0, rows[0][0][0]) + 1
            # A quote spanning cells needs a single continuous highlight.
            if all((b <= start and "\n" not in text[a:b]) or any(x <= a and b <= y for row in rows for x, y in row)
                   for a, b, _ in marks + formulas):
                content = _table(text, rows, paint)
                images = []
        if content is None and not images:
            layout.warn("A table could not be separated into cells reliably. Its transcript is shown.")
    if content is None:
        cuts = []
        if kind == "theorem":
            title = re.match(r"^[^\s.]+(?:\s+[A-Z0-9]+(?:\.\d+)*)?\.?(?:\s+\([^()\n]{1,180}\))?", text)
            if title:
                cuts.append((*title.span(), "fr-result"))
            cuts.extend((*m.span(), "fr-case") for m in re.finditer(r"(?<!\S)\([a-z]\)\s+\([^()\n]{1,90}\)", text))
        elif kind == "figure" and images:
            control = re.match(r"^(?:\\(?:centering|small|footnotesize)\s*)+", text)
            if control:
                cuts.append((0, control.end(), "sr"))
            elif "\n" in text and re.match(r"\([a-z]\)", text.split("\n", 1)[1]):
                cuts.append((text.index("\n"), len(text), "fr-labels"))
        elif kind == "paragraph":
            heading = re.match(r"\d+(?:\.\d+)+\.?\s+[^\n]{1,100}\n", text)
            if heading:
                cuts.append((*heading.span(), "fr-subhead"))
        parts, cursor = [], 0
        for a, b, style in cuts:
            if style == "sr" and any(x < b for x, _, _ in marks):
                continue
            if a >= cursor and clear(a) and clear(b):
                parts.extend([paint(cursor, a), f'<span class="{style}">{paint(a, b)}</span>'])
                cursor = b
        content = "".join(parts) + paint(cursor, len(text))
    visuals = "".join(f'<img class="fr-illustration" alt="Source illustration for {unit}" '
                      f'src="data:image/png;base64,{data}">' for data in images)
    return visuals + content, clarify


def _pair(record, notes, layout):
    unit, kind = record["id"], record["kind"]
    tag = "h3" if kind == "heading" else "div"
    body, clarify = _body(record, notes, layout)
    out = [f'<div class="fr-pair" id="{unit}"><{tag} class="fr-unit fr-{kind}" data-unit="{unit}">{body}</{tag}>']
    if notes:
        out.append('<div class="margin-notes">')
        out.extend(_aside(unit, note, note.key in clarify, layout.math) for note in notes)
        out.append("</div>")
    return "".join(out) + "</div>"


def _status(first, grouped):
    # Older reports could withhold a separate assessment after sealing the full reading.
    if not first["seal_sha256"]:
        return "First Read incomplete. " + first["reason"]
    if not grouped:
        return "The reader recorded no questions, assumptions or changes in understanding."
    return ""


def _coverage(first):
    done, total = len(first["records"]), first["unit_count"]
    return f'{done} of {total} unit{"s" if total != 1 else ""} read in sequence'


def panel(first, source=None, pdf=None):
    records = first["records"]
    layout = Layout(records, source, pdf)
    grouped = _notes(records)
    out = ['</div><section role="tabpanel" id="first-read" aria-labelledby="read-tab" hidden>']
    if message := _status(first, grouped):
        out.append(f'<p class="fr-status">{escape(message)}</p>')
    if records:
        mode = " · Text only" if layout.images or layout.equations else ""
        out.append('<div class="fr-paper"><div class="read-head"><h2>Introduction</h2>'
                   f'<div class="reader-meta"><strong>One reader</strong>{mode} · {_coverage(first)}</div></div>')
        out.extend(_pair(record, grouped.get(record["id"], []), layout) for record in records)
        out.append("</div>")
    if layout.images or layout.equations:
        out.append('<p class="fr-context">Source images are for reference. The reader received only the screened text.</p>')
    if layout.math.skipped:
        layout.warn("Some formulas are shown in source notation.")
    out.extend(f'<p class="fr-limit">Reader input · {escape(note)}</p>' for note in first["limitations"])
    out.extend(f'<p class="fr-limit">{escape(note)}</p>' for note in layout.notes)
    legend = LEGEND.format(**_counts(records)) if records else ""
    return TABS.format(legend=legend), "".join(out) + "</section>"


def markdown(first, safe):
    records = first["records"]
    grouped = _notes(records)
    out = ["## First Read"]
    if message := _status(first, grouped):
        out.append(safe(message))
    if records:
        out.append(" · ".join(["One reader", _coverage(first), *_counts(records).values()]))
    for record in records:
        unit = record["id"]
        out.append(f'**{unit}**  \n{safe(record["text"])}')
        for note in grouped.get(unit, []):
            out.append(f"### {note.label} · {note.title}")
            if note.related:
                out.append(f"Related to {note.related}")
            if note.quote:
                out.append(f"“{safe(note.quote)}”")
            out.append(safe(note.thought))
            for at, change in note.updates:
                title = change["kind"].replace("_", " ").capitalize()
                out.append(f'**{title} in {at}** · {safe(change["thought"])}')
    out.extend(safe(note) for note in first["limitations"])
    return out
