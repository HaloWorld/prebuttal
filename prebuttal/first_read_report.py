"""Render verified annotations in manuscript order. Keep the transcript in JSON."""

import re
from collections import defaultdict
from difflib import SequenceMatcher
from html import escape

from .first_read import observations

TABS = """
<div class="fr-bar">
  <div role="tablist" aria-label="Introduction review">
    <button type="button" id="score-tab" role="tab" aria-selected="true" aria-controls="score-page">Introduction score</button>
    <button type="button" id="read-tab" role="tab" aria-selected="false" aria-controls="first-read" tabindex="-1">First Read</button>
  </div>
  <div class="fr-legend" aria-label="Annotation key" hidden>
    <span>Edit range</span><span>Flagged text</span><span>New wording</span>
  </div>
</div>
<div role="tabpanel" id="score-page" aria-labelledby="score-tab">
"""
FOOTER = "Previews leave your manuscript unchanged. Check meaning and scope before using a suggestion."
_TOKEN = re.compile(r"\w+|[^\w\s]")


def _preview(old, new, label):
    """Highlight actual inserted and substituted tokens, preserving all spacing."""
    before = _TOKEN.findall(old)
    tokens = list(_TOKEN.finditer(new))
    matcher = SequenceMatcher(None, before, [t[0] for t in tokens], autojunk=False)
    out, cursor = [], 0
    badge = f' data-label="{label}"'
    for tag, _, _, left, right in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            start, end = tokens[left].start(), tokens[right - 1].end()
            out.append(escape(new[cursor:start]))
            out.append(f'<mark class="fr-changed"{badge}>{escape(new[start:end])}</mark>')
            cursor, badge = end, ""
    out.append(escape(new[cursor:]))
    return "".join(out)


def _messages(first, note, index):
    """Render exactly what was recorded. Editorial evidence never closes a question."""
    for source in note["sources"]:
        record, field, item, changes = index[source]
        kind = "Question" if field == "questions" else "Assumption"
        yield "reaction", f"{kind} on first read · {record['id']}", item["thought"]
        for unit, change in changes:
            label = change["kind"].replace("_", " ").capitalize()
            yield "change", f"{label} · {unit}", change["thought"]
        if field == "questions" and not changes:
            yield "change", "", "No resolution recorded by the reader."
    mention = note["first_mention"]["block"]
    needed = note["first_needed"]["block"]
    yield "when", "", f"First mentioned · {mention}   First needed · {needed}"
    if ref := note["explanation"]:
        section = first["body_evidence"].get(ref["block"], {}).get("section")
        place = f"{section} · " if section else ""
        yield "source", f"Explanation · {place}{ref['block']}", f'“{ref["quote"]}”'
    else:
        yield "source", "", "No sufficient explanation verified in the available text."
    yield "review", "Editorial review", note["assessment"]
    yield "action", "Suggested edit" if note["replacement"] else "Clarify", note["action"]
    if note["replacement"]:
        yield "wording", "", note["replacement"]
    else:
        yield "change", "", "No wording proposed until the author confirms the intended meaning."


def _passage(record, notes, index):
    text, cursor, out = record["text"], 0, []
    for label, note in notes:
        original = note["edit_range"]
        quote = index[note["sources"][0]][2]["quote"]
        start = text.index(original)
        left, _, right = original.partition(quote)
        out.extend([
            escape(text[cursor:start]),
            f'<span class="fr-range" id="range-{label}" aria-describedby="fr-note-{label}">',
            escape(left), f'<mark data-label="{label}">{escape(quote)}</mark>', escape(right), "</span>",
        ])
        if new := note["replacement"]:
            out.append(f'<template id="edit-{label}">{_preview(original, new, label)}</template>')
        cursor = start + len(original)
    out.append(escape(text[cursor:]))
    kind = record["kind"]
    tag = "h3" if kind == "heading" else "p"
    return f'<{tag} class="fr-unit fr-{kind}" data-unit="{record["id"]}">{"".join(out)}</{tag}>'


def _aside(first, label, note, index):
    out = [
        f'<aside class="fr-note" id="fr-note-{label}" aria-labelledby="fr-title-{label}">',
        f'<h3 id="fr-title-{label}"><span>{label}</span>{escape(note["title"])}</h3>',
    ]
    for kind, heading, message in _messages(first, note, index):
        title = f"<b>{escape(heading)}</b>" if heading else ""
        out.append(f'<p class="fr-{kind}">{title}{escape(message)}</p>')
    if note["replacement"]:
        out.append(f'<button type="button" data-preview="{label}" aria-pressed="false" '
                   f'aria-controls="range-{label}" aria-label="Preview edit {int(label)}">'
                   '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 21h5l12-12a3.5 3.5 0 0 0-5-5L3 16zM13 6l5 5m-5 10h8"/></svg>'
                   '<span>Preview edit</span></button>')
    return "".join(out) + "</aside>"


def _group(first):
    index, grouped = observations(first["records"]), defaultdict(list)
    for n, note in enumerate(first["annotations"], 1):
        record = index[note["sources"][0]][0]
        grouped[record["id"]].append((f"{n:02d}", note))
    return index, grouped


def _status(first):
    if first["status"] == "withheld":
        return "First Read withheld. " + first["reason"]
    if not first["annotations"]:
        return "No actionable reading difficulties found in the reviewed introduction."
    return ""


def panel(first):
    index, grouped = _group(first)
    out = ['</div><section role="tabpanel" id="first-read" aria-labelledby="read-tab" hidden>']
    if message := _status(first):
        out.append(f'<p class="fr-status">{escape(message)}</p>')
    for note in first["limitations"]:
        out.append(f'<p class="fr-limit">{escape(note)}</p>')
    if first["records"]:
        title = "Introduction" if first["status"] == "ready" else "Recorded introduction units"
        out.append(f'<div class="fr-paper"><h2>{title}</h2>')
        for record in first["records"]:
            notes = grouped[record["id"]]
            out.append(_passage(record, notes, index))
            out.extend(_aside(first, label, note, index) for label, note in notes)
        out.append("</div>")
    if first["annotations"]:
        out.append(f"<footer>{FOOTER}</footer>")
    return "".join(out) + "</section>"


def markdown(first, safe):
    index, grouped = _group(first)
    out = ["## First Read"]
    if message := _status(first):
        out.append(safe(message))
    out.extend(safe(note) for note in first["limitations"])
    for record in first["records"]:
        out.append(f'**{record["id"]}**  \n{safe(record["text"])}')
        for label, note in grouped[record["id"]]:
            quote = index[note["sources"][0]][2]["quote"]
            out.extend([f'### {label} · {safe(note["title"])}',
                        f'**Edit range** · {safe(note["edit_range"])}', f"**Flagged text** · {safe(quote)}"])
            for kind, heading, message in _messages(first, note, index):
                if kind == "wording":
                    heading = "New wording"
                prefix = f"**{safe(heading)}** · " if heading else ""
                out.append(prefix + safe(message))
    return out
