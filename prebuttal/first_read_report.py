"""Show one reader's complete history beside the passages that prompted it."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from html import escape

from .report_math import math_text
from .sentences import MATH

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


def _spans(text, notes):
    """Share ink, never merge observations. Keep delimited math intact."""
    math = list(MATH.finditer(text))
    spans = []
    for note in notes:
        if not note.quote:
            continue
        start = text.index(note.quote)
        end = start + len(note.quote)
        for match in math:
            if match.start() < start < match.end():
                start = match.start()
            if match.start() < end < match.end():
                end = match.end()
        if spans and start < spans[-1][1]:
            left, right, group = spans[-1]
            group.append(note)
            spans[-1] = left, max(end, right), group
        else:
            spans.append((start, end, [note]))
    return spans


def _mark(text, group):
    first = group[0]
    refs = " ".join(f"note-{n.label}" for n in group)
    # Keep a short final word with its number without breaking a math expression.
    word = re.search(r"\b\w{1,24}$", text)
    split = word.start() if word else len(text)
    pins = "".join(
        f'<span class="pin {n.kind}" data-badge="{n.label}">{escape(text[split:]) if i == 0 else ""}</span>'
        for i, n in enumerate(group)
    )
    return (f'<mark class="read-mark {first.kind}" id="source-{first.label}" data-id="{first.key}" '
            f'data-number="{first.label}" aria-describedby="{refs}">{math_text(text[:split])}{pins}</mark>')


def _aside(unit, note, show_quote):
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
    out.append(f'<p class="thought">{math_text(note.thought)}</p>')
    for at, change in note.updates:
        kind = change["kind"]
        title = kind.replace("_", " ").capitalize()
        out.append(f'<div class="update {kind}" data-target="{note.key}" data-at="{at}">'
                   f'<h4>{title} <span>in {at}</span></h4><p>{math_text(change["thought"])}</p></div>')
    return "".join(out) + "</aside>"


def _pair(record, notes):
    unit, text, kind = record["id"], record["text"], record["kind"]
    tag = "h3" if kind == "heading" else "p"
    out = [f'<div class="fr-pair" id="{unit}"><{tag} class="fr-unit fr-{kind}" data-unit="{unit}">']
    cursor, clarify = 0, set()
    for left, right, group in _spans(text, notes):
        fragment = text[left:right]
        out.extend([math_text(text[cursor:left]), _mark(fragment, group)])
        clarify.update(n.key for n in group if len(group) > 1 or n.quote != fragment)
        cursor = right
    out.extend([math_text(text[cursor:]), f"</{tag}>"])
    if notes:
        out.append('<div class="margin-notes">')
        out.extend(_aside(unit, note, note.key in clarify) for note in notes)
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


def panel(first):
    records = first["records"]
    grouped = _notes(records)
    out = ['</div><section role="tabpanel" id="first-read" aria-labelledby="read-tab" hidden>']
    if message := _status(first, grouped):
        out.append(f'<p class="fr-status">{escape(message)}</p>')
    if records:
        out.append('<div class="fr-paper"><div class="read-head"><h2>Introduction</h2>'
                   f'<div class="reader-meta"><strong>One reader</strong> · {_coverage(first)}</div></div>')
        out.extend(_pair(record, grouped.get(record["id"], [])) for record in records)
        out.append("</div>")
    out.extend(f'<p class="fr-limit">{escape(note)}</p>' for note in first["limitations"])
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
