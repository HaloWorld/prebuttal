"""Render the same validated three sections as Markdown and self-contained HTML."""

import html
import json
import re
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import NamedTuple

from . import batch, references
from .model import AXES, INTRO, LEVELS, validate
from .references import read_profiles, rubric_cells, standing
from .rubric import STANDARD
from .storage import write_bytes

CHECK_LABEL = {
    "screened": "Screened the supplied text",
    "archive_verified": "Verified archive checks and provenance",
    "blocked": "Failed",
    "not_requested": "Not checked",
}
STAGE = {"v1": "Introduction", "claims": "Claim selection", "risks": "Body review"}
ORIGIN = {
    "archive": "Archived receipt",
    "batch": "New batch",
    "sync": "New request",
    "cache": "Local cache",
    "resumed": "Resumed request",
    "not_submitted": "No request submitted",
    "unconfirmed_submission": "Submission unconfirmed",
}


def public_reason(reason):
    if reason.startswith(("OpenAI ", "Batch ")):
        return "The review service could not complete the request. See the technical audit."
    return reason


def md_safe(s):
    s = html.escape(s, quote=False)
    return re.sub(r"([\\\[\]()*_~\x60#!|])", r"\\\1", s).replace("\n", " ")


def formatted_reason(reason, *, md=False):
    lines = public_reason(reason).splitlines()
    if md:
        return "  \n".join(md_safe(line) for line in lines)
    return "<br>".join(esc(line) for line in lines)


ASSETS = Path(__file__).parent
URGENCY = ("high", "minor", "external", "clear")
SHORT_LEVEL = {
    "high": "High risk",
    "minor": "Minor issue",
    "external": "External detail",
    "clear": "No clear gap",
}
esc = html.escape
NUMBERS = "①②③④"
SHORT_INTRO = dict(zip(INTRO, ("Advance", "Mechanism", "Evidence", "Impact")))
BLOCK_LABELS = {"I": "Introduction block", "B": "Body block", "A": "Archived introduction block"}
BLOCK_KEY = "I = Introduction · B = Body · A = Archived introduction"


def metadata(report):
    parts = [
        "Manuscript " + report["source_id"][:8],
        "Schema v" + report["schema_version"],
        "Introduction only" if report["mode"] == "intro" else "Full manuscript",
    ]
    if report.get("generated_at"):
        parts.append("Generated " + report["generated_at"])
    return " · ".join(parts)


def split_title(question):
    """Return the short heading and remaining text, or keep the whole question."""
    cut = re.search("[？：。]", question[:40])
    if not cut:
        cut = re.search(r"[?:](?=\s|$)", question)
        if cut and cut.end() > 192:
            return None, question
    if cut:
        title_end = cut.end() if cut[0] in "？?" else cut.start()
        title = question[:title_end].strip()
        if title:
            return title, question[cut.end():].strip()
    return None, question


def finding_text(axis, finding):
    if finding.get("title"):
        return finding["title"], finding["question"]
    title, text = split_title(finding["question"])
    return title or AXES[axis], text


def target_numbers(finding, targets):
    if "targets" in finding:
        refs = set(finding["targets"])
    else:
        refs = set(re.findall(
            r"(?<![A-Za-z0-9_])[IAB][0-9]{3,}(?![A-Za-z0-9_])",
            finding["question"] + " " + finding["action"],
        ))
    return [
        i for i, t in enumerate(targets, 1)
        if i in refs or t["citation"]["block"] in refs
    ]


def intro_margins(intro, accepted):
    if intro["status"] != "ready":
        return {}
    return {
        dim: Decimal(str(intro["items"][dim]["score"])) - Decimal(str(mean))
        for dim, mean in zip(INTRO, accepted["dims"])
    }


def score_text(value):
    return format(Decimal(str(value)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP), "f").rstrip("0").rstrip(".")


def aggregation_note(intro):
    agg = intro.get("aggregation")
    if not agg or (agg["valid_runs"] == 0 and "run_issues" not in agg):
        return ""
    if agg["medoid_run"] is None:
        return f"Independent reads verified {agg['valid_runs']}/4. At least 3 valid reads are required for a score."
    return (f"Mean of independent reads ({agg['valid_runs']}/4 valid). "
            f"Individual totals ranged from {score_text(agg['total_min'])} to {score_text(agg['total_max'])}. "
            f"Read {agg['medoid_run']} was closest to the four dimension means (total {score_text(agg['medoid_total'])}). "
            "This representative read supplies the central claim, main concerns and suggested revisions.")


def boundary_note(item):
    if not item.get("boundary_warning"):
        return ""
    scores = " / ".join(score_text(n) if n is not None else "missing" for n in item["run_scores"])
    note = f"Scores varied across reads ({scores})."
    if "read_evidence" in item:
        return note + " Compare the claims and passages behind the scores."
    return note + " This older report saved only the representative read’s comments and passages."


def medoid_note(item):
    return f"The representative read scored {score_text(item['medoid_score'])}. The mean was {score_text(item['score'])}."


def delta_text(margin, *, aggregate=False):
    reference = "the historical single-read mean for accepted papers" if aggregate else "the accepted mean"
    if abs(margin) < Decimal(".005"):
        return f"At {reference}"
    direction = "above" if margin > 0 else "below"
    value = abs(margin).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    return f"{value} {direction} {reference}"


def risk_list(body):
    if body["status"] != "ready":
        return []
    records = [
        (axis, f"risk-{axis}-{i + 1}", f)
        for axis in AXES
        for i, f in enumerate(body["items"][axis])
    ]
    return sorted(records, key=lambda rec: URGENCY.index(rec[2]["level"]))


class Priority(NamedTuple):
    anchor: str
    title: str
    basis: str


def below_level_two(item):
    scores = item.get("run_scores", [item["score"]])
    return max(n for n in scores if n is not None) < 2


def top_three(intro, body):
    """Order checks by risk and consistent rubric gaps, never by reference group."""
    intro_rows = []
    if intro["status"] == "ready":
        for dim in INTRO:
            item = intro["items"][dim]
            if below_level_two(item):
                basis = "All valid reads below level 2" if "run_scores" in item else "Single read below level 2"
                intro_rows.append(Priority(
                    f"intro-{dim}", item["reservation"], f"{SHORT_INTRO[dim]} · {basis}",
                ))
    high, minor = [], []
    for axis, anchor, finding in risk_list(body):
        level = finding["level"]
        if level in ("high", "minor"):
            title = finding_text(axis, finding)[0]
            if title == AXES[axis]:
                title = finding["question"]
            row = Priority(anchor, title, f"{SHORT_LEVEL[level]} · {AXES[axis]}")
            (high if level == "high" else minor).append(row)
    return (high + intro_rows + minor)[:3]


def check_guidance(intro, priorities):
    if intro["status"] != "ready" and not priorities:
        return "Resolve the missing results before deciding what to revise."
    if not priorities:
        if any("read_evidence" in item for item in intro["items"].values()):
            return "No revision met the priority criteria. Check where the reads differed before revising."
        return "No specific revision flagged. Check the source passages before acting on the suggestions."
    return "Check each suggestion against the cited passage. A verbatim quote can still leave the interpretation open."


def comparison_links(intro, *, md=False):
    """Keep disagreement visible even when no revision meets the priority criteria."""
    if intro["status"] != "ready":
        return []
    links = []
    for i, dim in enumerate(INTRO):
        item = intro["items"][dim]
        if "read_evidence" in item:
            scores = [s for s in item["run_scores"] if s is not None]
            label = f"{NUMBERS[i]} {SHORT_INTRO[dim]} · {score_text(min(scores))}–{score_text(max(scores))} / 4"
            links.append(f"[{label}](#intro-{dim})" if md else f'<a href="#reads-{dim}">{label}</a>')
    return links


def body_link(body, counts, priorities):
    if body["status"] == "withheld":
        return "See why the body review is incomplete"
    total = counts["high"] + counts["minor"]
    if total > sum(row.anchor.startswith("risk-") for row in priorities):
        return f"See all body issues ({total})"
    return ""


def body_summary(body, counts):
    if body["status"] == "not_requested":
        return "Introduction only. The body was not checked."
    if body["status"] == "withheld":
        return "The body review is incomplete."
    if counts["high"]:
        return f"Check the high-risk findings first ({counts['high']})."
    minor = counts["minor"]
    if minor:
        noun = "issue" if minor == 1 else "issues"
        return f"No high-risk findings. Review {minor} minor {noun}."
    return "No high-risk findings."


def score_summary(intro, accepted):
    """Always count against the original histogram, before rounding for display."""
    lower, ties, n = standing(intro["total"], accepted)
    if "aggregation" not in intro:
        return (
            "Introduction score",
            f"Higher than {100 * lower / n:.1f}% of accepted papers ({lower}/{n}, with {ties} tied).",
            "This comparison shows where the introduction ranks among accepted papers. It cannot predict acceptance.",
        )
    count = f"In the historical sample, {lower} of {n} accepted papers scored below this mean."
    if ties:
        count += f" {ties} scored the same."
    return (
        f"Introduction mean ({intro['aggregation']['valid_runs']} valid reads)",
        count,
        "Each historical paper had one read, scored in half-point steps. "
        "This comparison cannot establish a percentile for a multi-read mean or predict acceptance.",
    )


def block_badge(block):
    return f'<span class="block" title="{BLOCK_LABELS[block[0]]}">{esc(block)}</span>'


def citation_text(citation, escape):
    quote = citation["quote"]
    context = citation.get("context", "")
    start = citation.get("quote_start_in_context")
    end = citation.get("quote_end_in_context")
    if context and (start is None or end is None):
        start = context.find(quote)
        end = start + len(quote)
    line_break = r"\s*\n\s*"

    def clean(text):
        return escape(re.sub(line_break, " ", text))

    if context and 0 <= start < end <= len(context) and context[start:end] in quote:
        # Assign a folded run of whitespace to one side of the highlight.
        for run in re.finditer(line_break, context):
            if run.start() < start < run.end():
                start = run.start()
            if run.start() < end < run.end():
                end = run.end()
        return clean(context[:start]) + "<mark>" + clean(context[start:end]) + "</mark>" + clean(context[end:])
    return clean(quote)


def citation_cards(citations, *, comparison=False):
    out = []
    for c in citations:
        hover, detail = "", ""
        if c["kind"] == "text":
            hover = f' title="Characters {c["start"]}–{c["end"]}"'
        else:
            detail = f'<span>Original figure · File hash {esc(c["source_sha256"][:12])}</span>'
        quote = esc(c["quote"]) if comparison else citation_text(c, esc)
        out.append(
            f'<figure class="citation"><figcaption class="citation-head"{hover}>{block_badge(c["block"])}{detail}</figcaption>'
            f'<blockquote>{quote}</blockquote></figure>'
        )
    return "".join(out) + ("" if comparison else f'<p class="block-key">{BLOCK_KEY}</p>')


def quote_drawer(citations, *, expanded=False):
    return (
        f'<details class="drawer citations"{" open" if expanded else ""}><summary>Source passages'
        f" ({len(citations)})</summary>{citation_cards(citations)}</details>"
    )


def read_comparison(dim, item, representative, *, md=False):
    """Keep original slot order, including tied scores and missing reads."""
    attrs = "" if md else f' id="reads-{dim}" class="drawer read-comparison"'
    out = [f"<details{attrs}><summary>Compare reads and evidence</summary>"]
    passages = md_citations if md else citation_cards
    slots = zip(item["run_scores"], item["read_evidence"], strict=True)
    for number, (score, entry) in enumerate(slots, 1):
        title = f"Read {number} · " + ("Missing" if entry is None else f"{score_text(score)} / 4")
        if number == representative:
            title += " · Representative"
        out.append(f"#### {title}" if md else f"<h4>{title}</h4>")
        if entry is None:
            message = "No valid score for this read. See the technical audit."
            out.append(message if md else f'<p class="muted">{message}</p>')
            continue
        for field, label in (("claim", "Central claim"), ("reason", "Scoring reason"),
                             ("half_step", "Half-point explanation"), ("reservation", "Main concern")):
            if entry[field]:
                out.append(
                    f"**{label}** {md_safe(entry[field])}" if md
                    else f'<p><span class="label">{label}</span>{esc(entry[field])}</p>'
                )
        out.append(passages(entry["citations"], comparison=True))
    out.append(BLOCK_KEY if md else f'<p class="block-key">{BLOCK_KEY}</p>')
    out.append("</details>")
    return ("\n\n" if md else "").join(out)


RUBRIC_NOTE = "Half points require evidence beyond the lower level and one specific gap to the next level."


def grade_rows(cells, index, score):
    for point, row in enumerate(cells):
        yield point, row[index]
        if score == point + 0.5:
            yield score, f"The passages meet level {point} and go further, with one specific requirement left for level {point + 1}."


def score_drawer(cells, index, item):
    score = item.get("medoid_score", item["score"])
    out = ['<details class="drawer grading"><summary>Scoring criteria (0–4)</summary><ul class="rubric">']
    for point, text in grade_rows(cells, index, score):
        hit = ' class="current" aria-current="true"' if score == point else ""
        out.append(f"<li{hit}><b>{point:g}</b><span>{esc(text)}</span></li>")
    note = medoid_note(item) + " " if "medoid_score" in item else ""
    out.append(f'</ul><p class="rubric-note">{note}{RUBRIC_NOTE}</p></details>')
    return "".join(out)


def dot_plot(items, profiles, *, dimension=None):
    mini = dimension is not None
    dims = [dimension] if mini else list(INTRO)
    if mini:
        profiles = [p for p in profiles if p["id"] in ("accepted", "rejected")]
    indices = [list(INTRO).index(d) for d in dims]
    left, right = (6, 118) if mini else (100, 338)
    width, height = (124, 26) if mini else (388, 162)
    ys = [13] if mini else [36, 72, 108, 144]

    def x(value):
        return left + (right - left) * value / 4

    ident = f"dot-{dimension}" if mini else "dot"
    desc = []
    for dim, i in zip(dims, indices):
        refs = ", ".join(f"{p['label']} {p['dims'][i]:.2f}" for p in profiles)
        desc.append(f"{SHORT_INTRO[dim]} — this paper {score_text(items[dim]['score'])}, {refs}.")
    out = [
        f'<svg class="{"mini-plot" if mini else "dot-plot"}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="{ident}-title {ident}-desc">',
        f'<title id="{ident}-title">{SHORT_INTRO[dimension] if mini else "Introduction"} scores and reference means</title>',
        f'<desc id="{ident}-desc">{esc(" ".join(desc))}</desc>',
    ]
    if not mini:
        for step in range(9):
            at = x(step / 2)
            out.append(f'<path class="plot-grid" d="M{at:g} 21V153"/>')
            if step % 2 == 0:
                out.append(f'<text class="tick-label" x="{at:g}" y="14" text-anchor="middle">{step // 2}</text>')
    for dim, y in zip(dims, ys):
        out.append(f'<path class="plot-track" d="M{left} {y}H{right}"/>')
        if not mini:
            out.append(f'<text class="axis-label" x="0" y="{y+5}">{SHORT_INTRO[dim]}</text>')
    for i, p in enumerate(profiles):
        # Opposite sides of the baseline keep close reference means distinguishable.
        attrs = "" if mini else f' id="line-{p["id"]}" class="ref-layer"'
        hidden = " hidden" if not mini and not p["default_on"] else ""
        out.append(f'<g{attrs}{hidden}><title>{esc(p["label"])}</title>')
        for index, y in zip(indices, ys):
            at = x(p["dims"][index])
            start, end = (y - 10, y) if i % 2 == 0 else (y, y + 10)
            out.append(
                f'<path d="M{at:.2f} {start}V{end}" stroke="{p["color"]}" stroke-width="3" '
                f'stroke-dasharray="{p["dash"] or "none"}"/>'
            )
        out.append("</g>")
    for dim, y in zip(dims, ys):
        score = items[dim]["score"]
        at = x(score)
        out.append(f'<circle class="plot-point" cx="{at:g}" cy="{y}" r="{3.6 if mini else 4.5}"/>')
        if not mini:
            out.append(f'<text class="point-label" x="{at+8:g}" y="{y+5}">{score_text(score)}</text>')
    return "".join(out) + "</svg>"


def swatch(color=None, dash=""):
    shape = (
        f'<path d="M6 1V13" stroke="{color}" stroke-width="3" stroke-dasharray="{dash or "none"}"/>'
        if color else '<circle class="plot-point" cx="6" cy="7" r="4"/>'
    )
    return f'<svg class="swatch" viewBox="0 0 12 14" aria-hidden="true">{shape}</svg>'


def profile_numbers(profile):
    return " / ".join(f"{x:.2f}" for x in profile["dims"])


def switches(profiles):
    out = [
        '<div class="profile-controls"><fieldset><legend class="sr">Reference groups (select any)</legend><div class="switches">',
        '<span class="self-key">' + swatch() + "This paper</span>",
    ]
    for p in profiles:
        checked = " checked" if p["default_on"] else ""
        out.append(
            f'<label class="switch"><input type="checkbox" data-profile="{p["id"]}" aria-controls="line-{p["id"]} note-{p["id"]}"{checked}>'
            f"{swatch(p['color'], p['dash'])}{esc(p['label'])}</label>"
        )
    out.append(
        '</div></fieldset><ul class="source-notes" aria-live="polite" aria-label="Selected groups, sample sizes and means">'
    )
    for p in profiles:
        hidden = "" if p["default_on"] else " hidden"
        out.append(
            f'<li id="note-{p["id"]}"{hidden}><b>{esc(p["label"])}</b> · {p["n"]} papers · Means from top to bottom {profile_numbers(p)} · Mean total {p["total_mean"]:.2f}. {esc(profile_source(p))}</li>'
        )
    return (
        "".join(out)
        + '</ul><p id="no-comparison" class="muted" hidden>Only this paper is shown.</p></div>'
    )


def open_standards(label, style, *, target=None):
    jump = f' data-standards-target="{esc(target)}"' if target else ""
    return f'<button type="button" class="{style}" data-standards{jump} aria-haspopup="dialog" aria-controls="standards">{label}</button>'


def overview(report, profiles, accepted, records, priorities):
    intro, body = report["intro"], report["body"]
    counts = Counter(f["level"] for _, _, f in records)
    out = ['<section class="hero" id="overview" aria-label="Manuscript overview"><div class="hero-grid"><div class="hero-score">']
    if intro["status"] == "ready":
        label, count, context = score_summary(intro, accepted)
        out.extend([
            f'<div class="score-head"><span class="score">{score_text(intro["total"])} <small>/ 16</small></span><span class="muted">{label}</span></div>',
            f'<p class="standing">{count}</p><p class="standing-note">{context}</p>',
            dot_plot(intro["items"], profiles),
        ])
    else:
        out.append(f'<h2>Introduction score unavailable</h2><p class="no-data">{formatted_reason(intro["reason"])}</p>')
    if note := aggregation_note(intro):
        out.append(f'<p class="aggregation-note">{esc(note)}</p>')
    out.append('</div><div class="hero-summary">')
    if intro["status"] == "ready":
        out.append(f'<h2>Central claim</h2><blockquote class="claim">{esc(intro["claim"])}</blockquote>')
    out.append(f'<section id="priorities"><h2>What to check first</h2><p class="conclusion">{body_summary(body, counts)}</p>')
    if counts:
        out.append('<div class="counts" aria-label="Body findings by severity">' + "".join(
            f'<span class="count {k}">{SHORT_LEVEL[k]} ({counts[k]})</span>'
            for k in URGENCY if counts[k]
        ) + "</div>")
    if priorities:
        out.append('<ol class="priorities">')
        for anchor, title, basis in priorities:
            out.append(f'<li><a href="#{anchor}" title="{esc(title)}">{esc(title)}</a><span>{esc(basis)}</span></li>')
        out.append("</ol>")
    if label := body_link(body, counts, priorities):
        out.append(f'<a href="#body-heading">{label}</a>')
    out.append(f'<p class="standing-note">{check_guidance(intro, priorities)}</p>')
    out.append("</section>")
    if links := comparison_links(intro):
        out.append('<section class="boundary-warning"><h2>Where reads differed</h2>'
                   + "<br>".join(links) + "</section>")
    out.append("</div></div>")
    if intro["status"] == "ready":
        out.append(switches(profiles))
    return "".join(out) + "</section>"


def score_units(score):
    cells = []
    for n in range(4):
        state = "full" if score >= n + 1 else "half" if score > n else "empty"
        fill = f' style="--fill:{100 * (score - n):.2f}%"' if state == "half" else ""
        cells.append(f'<i class="{state}"{fill}></i>')
    return '<span class="score-units" aria-hidden="true">' + "".join(cells) + "</span>"


def intro_section(intro, profiles, accepted):
    out = ['<section aria-labelledby="intro-heading"><div class="section-head"><h2 id="intro-heading">Revising the introduction</h2></div>']
    if intro["status"] != "ready":
        return "".join(out) + '<p class="no-data">No verified introduction scores are available.</p></section>'
    cells = rubric_cells()
    margins = intro_margins(intro, accepted)
    out.append('<div class="intro-grid">')
    for i, (dim, name) in enumerate(INTRO.items()):
        item = intro["items"][dim]
        score = item["score"]
        weak = below_level_two(item)
        tag = '<span class="weak-label">Below level 2</span>' if weak else ""
        out.extend([
            f'<article class="panel{" flagged" if weak else ""}" id="intro-{dim}" tabindex="-1"><div class="item-head"><h3>{NUMBERS[i]} {name}</h3>{tag}</div>',
            f'<div class="score-row"><div><span class="grade">{score_text(score)} <small>/ 4</small></span>{score_units(score)}</div>',
            dot_plot(intro["items"], profiles, dimension=dim),
            f'</div><p class="delta">{delta_text(margins[dim], aggregate="aggregation" in intro)}</p>',
            f'<p><span class="label">Main concern</span>{esc(item["reservation"])}</p>',
            f'<p class="action"><span class="label">Suggested revision</span>{esc(item["revision"])}</p>',
        ])
        if note := boundary_note(item):
            out.append(f'<p class="boundary-warning">{esc(note)}</p>')
        if "read_evidence" in item:
            out.append(read_comparison(dim, item, intro["aggregation"]["medoid_run"]))
        if dim == "mechanism" and intro["mechanism_tip"]:
            out.append(f'<p class="tip">{esc(intro["mechanism_tip"])}</p>')
        out.extend([score_drawer(cells, i, item), quote_drawer(item["citations"]), "</article>"])
    return "".join(out) + "</div></section>"


def finding_card(axis, anchor, finding, targets):
    level = finding["level"]
    title, text = finding_text(axis, finding)
    badges = "".join(block_badge(b) for b in dict.fromkeys(c["block"] for c in finding["citations"]))
    links = "".join(
        f'<a class="target-link" href="#target-{i}">Claim {NUMBERS[i-1]}</a>'
        for i in target_numbers(finding, targets)
    )
    meta = (
        f'<div class="heading-meta"><span class="level" title="{esc(LEVELS[level])}">{SHORT_LEVEL[level]}</span>'
        f'<span class="muted">{esc(AXES[axis])}</span><span class="refs-badges">{badges}</span>{links}</div>'
    )
    detail = f'<p class="risk-explanation">{esc(text)}</p>' if text else ""
    action = f'<p class="risk-action"><b>What to check</b> {esc(finding["action"])}</p>'
    if level == "clear":
        return (
            f'<li id="{anchor}" data-level="clear"><details class="drawer clear-entry"><summary>{esc(title)}</summary>'
            f'{meta}{detail}{action}{citation_cards(finding["citations"])}</details></li>'
        )
    return (
        f'<article class="risk {level}" id="{anchor}" data-level="{level}" tabindex="-1">{meta}<h3>{esc(title)}</h3>'
        f'{detail}{action}{quote_drawer(finding["citations"], expanded=level == "high")}</article>'
    )


def body_section(body, records):
    if body["status"] == "not_requested":
        return ""
    out = [
        '<section aria-labelledby="body-heading"><div class="section-head"><h2 id="body-heading">Body review checklist</h2>',
        open_standards("Why are body findings unscored?", "quiet", target="why-body-unscored"), "</div>",
    ]
    if body["status"] != "ready":
        return "".join(out) + f'<p class="no-data">{formatted_reason(body["reason"])}</p></section>'
    targets = body["targets"]
    out.append(f'<details class="targets"><summary>Introduction claims checked against the body ({len(targets)})</summary><ol>')
    for i, t in enumerate(targets, 1):
        out.append(f'<li id="target-{i}" tabindex="-1">{esc(t["claim"])}{citation_cards([t["citation"]])}</li>')
    out.append('</ol></details><div class="risk-list">')
    clear = []
    for axis, anchor, finding in records:
        card = finding_card(axis, anchor, finding, targets)
        (clear if finding["level"] == "clear" else out).append(card)
    if clear:
        out.extend([f'<details class="clear-group"><summary>Checked with no clear gap ({len(clear)})</summary><ul>', *clear, "</ul></details>"])
    return "".join(out) + "</div></section>"


def fee_text(amount):
    if amount is None:
        return "Cost unconfirmed"
    value = Decimal(amount)
    if value == 0:
        return "$0.00"
    return "<$0.01" if value < Decimal(".01") else f"${value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)}"


def table(headers, rows, *, md, fees=False):
    if md:
        out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    else:
        out = ['<div class="table-scroll"><table><thead><tr>' + "".join(
            f'<th scope="col">{esc(label)}</th>' for label in headers
        ) + "</tr></thead><tbody>"]
    for row in rows:
        cells = []
        for i, value in enumerate(row):
            hover = ""
            if fees and i == len(row) - 1:
                hover = f' title="${esc(value)}"' if value is not None else ""
                text = esc(fee_text(value))
            else:
                text = md_safe(value) if md else esc(value)
            if md:
                cells.append(f"<span{hover}>{text}</span>" if hover else text)
            else:
                cells.append(f"<td{hover}>{text}</td>")
        out.append("| " + " | ".join(cells) + " |" if md else "<tr>" + "".join(cells) + "</tr>")
    return "\n".join(out) if md else "".join(out) + "</tbody></table></div>"


def check_notes(quality):
    def sentences(part):
        return dict.fromkeys(
            s.strip() for note in quality[part]["notes"]
            for s in re.split(r"(?<=[。！？])|(?<=[.!?])\s+", note) if s.strip()
        )

    intro, body = sentences("introduction"), sentences("body")
    return [
        *(("Introduction and body", s) for s in intro if s in body),
        *(("Introduction", s) for s in intro if s not in body),
        *(("Body", s) for s in body if s not in intro),
    ]


def receipt_rows(billing):
    def inputs(n, read, written):
        return f"{n} (cache reads {read}, writes {written})"

    new_read = new_written = 0
    for receipt in billing["receipts"]:
        usage = receipt["usage"]
        in_tokens = out_tokens = "Usage unconfirmed"
        if usage is not None:
            read, written = usage["cached_input_tokens"], usage["cache_write_tokens"]
            in_tokens = inputs(usage["input_tokens"], read, written)
            out_tokens = str(usage["output_tokens"])
            if receipt["origin"] in ("sync", "batch"):
                new_read += read
                new_written += written
        yield (
            STAGE[receipt["stage"]] + (f" read {receipt['replicate']}" if "replicate" in receipt else ""),
            ORIGIN[receipt["origin"]] + " · " + receipt.get("transport", "batch").title(),
            receipt["model"] + " / medium", in_tokens, out_tokens, receipt["usd"],
        )
    yield (
        "New charges this run", "—", "—", inputs(billing["new_input_tokens"], new_read, new_written),
        str(billing["new_output_tokens"]), billing["new_usd"],
    )


def audit(report, *, md=False):
    quality = report["quality"]
    out = []

    def paragraph(text):
        out.append(md_safe(text) if md else f'<p class="receipt">{esc(text)}</p>')

    paragraph("Manuscript " + report["source_id"])
    checks = [
        (name, CHECK_LABEL[quality[key]["anonymity"]], CHECK_LABEL[quality[key]["completeness"]])
        for key, name in (("introduction", "Introduction"), ("body", "Body"))
    ]
    out.append(table(("Scope", "Anonymity", "Completeness"), checks, md=md))
    for scope, note in check_notes(quality):
        paragraph(f"{scope} — {note}")
    for module in (report["intro"], report["body"]):
        if module["status"] == "withheld":
            paragraph("Reason for withholding — " + module["reason"])
    cs = quality["citations"]
    paragraph(
        f"Verified {cs['text_verified']} text citations and {cs['figure_verified']} figure citations by block and file hash. "
        f"Failed checks — {cs['failed']}. Each use of a passage counts separately."
    )
    for issue in cs["issues"]:
        paragraph(issue)
    agg = report["intro"].get("aggregation", {})
    if "citation_checks" in agg:
        paragraph("Introduction counts include all four reads, even those without a score. "
                  "Body counts include claim citations and final body quotations. "
                  "Showing a verified passage again in a comparison adds no further checks.")
        for r, checks in enumerate(agg["citation_checks"], 1):
            issue = agg.get("run_issues", [None] * 4)[r - 1]
            paragraph(f"Introduction read {r} — {checks['verified']} verified, {checks['failed']} failed." + (f" Read withheld. {issue}" if issue else ""))
    paragraph("Each row shows the original receipt. The total includes only new usage and charges for this run.")
    out.append(table(
        ("Stage", "Source", "Model", "Input tokens", "Output tokens", "Cost"),
        receipt_rows(quality["billing"]), md=md, fees=True,
    ))
    return "\n\n".join(out) if md else "".join(out)


CHART_TITLES = {
    "匿名顶会录拒排对率": "How often each method ranked the accepted paper higher",
    "引文证据独立复核支持率": "Share of judgments supported by the cited passages",
}
CHART_LABELS = {
    "outcomes": {
        "引言四项": "Introduction rubric",
        "全文直读": "Direct full-paper score",
        "引言直读": "Direct introduction score",
        "旧正文扣分（已弃用）": "Body risk sum (retired)",
    },
    "quote_support": {
        "引言分项原句": "Introduction scores",
        "正文核查引用": "Body findings",
        "直接读引言（黑盒）": "Direct introduction score",
    },
}


def bar_chart(title, rows, random=False, *, note="", active_rows=(0,)):
    out = [f'<figure class="evidence-chart"><figcaption>{esc(title)}</figcaption><div class="bars">']
    marker = '<line x1="50%" x2="50%" y1="0" y2="100%" class="chance-line"/>' if random else ""
    for index, (label, value) in enumerate(rows):
        row_class = "bar-row active" if index in active_rows else "bar-row"
        out.append(
            f'<div class="{row_class}"><span class="bar-label">{esc(label)}</span>'
            '<svg class="bar-track" aria-hidden="true" focusable="false">'
            '<rect class="bar-bg" y="32%" width="100%" height="36%" rx="3"/>'
            f'<rect class="bar-fill" y="32%" width="{value:g}%" height="36%" rx="3"/>{marker}</svg>'
            f'<span class="bar-value">{value:.1f}%</span></div>'
        )
    if random:
        out.append('<div class="bar-row"><span class="chance-label">50% chance</span></div>')
    out.append("</div>")
    if note:
        out.append(f'<p class="figure-note">{esc(note)}</p>')
    return "".join(out) + "</figure>"


def outcome_notes(note, rates):
    # V1 stores the common cohort and the alternative body score in the caption.
    match = re.fullmatch(
        r"(\d+) 篇共同有效历史稿；(\d+) 对同届录用和拒稿稿件，同分计半。"
        r"([\d.]+)% 对应四项正文核查加总。另一种正文综合打分为 ([\d.]+)%。", note
    )
    if not match:
        return note, ""
    papers, pairs, old, other = match.groups()
    old_rate = rates.get("旧正文扣分（已弃用）", float(old))
    lower = ", both below the introduction rubric" if rates.get("引言四项", 0) > max(old_rate, float(other)) else ""
    return (
        f"All four methods scored {papers} anonymous manuscripts, yielding {pairs} accepted–rejected pairs from the same conference editions.",
        f"The retired body risk sum ranked {old_rate:.1f}% of pairs correctly. A holistic body score reached {other}%{lower}. ",
    )


def quote_note(note):
    match = re.fullmatch(
        r"独立模型请求复核。引言分项 (\d+/\d+)，正文核查 (\d+/\d+)，直接读引言 (\d+/\d+)。"
        r"抽查对象和分母不同，支持率衡量引用能否支撑该次判断。", note
    )
    if not match:
        return note
    intro, body, direct = match.groups()
    return (f"Supported judgments among those checked were {intro} for individual introduction scores, {body} for body findings "
            f"and {direct} for direct introduction scores. The samples and denominators differ.")


CCF_GROUPS = ("A", "B", "C", "outside")


def ccf_years(profile):
    if profile["id"] in CCF_GROUPS:
        match = re.fullmatch(r"(\d{4}–\d{4}) 年开发集已发表论文引言；本档送评 \d+ 篇，有效 (\d+) 篇。", profile["source_note"])
        if match and int(match[2]) == profile["n"]:
            return match[1]
    return None


def profile_source(profile):
    note = profile["source_note"]
    group = {"accepted": "录用稿", "rejected": "拒稿"}.get(profile["id"])
    if group and note == f"ICLR、NeurIPS 历史匿名初稿；筛查与独立复核中具有有效引言四项分的{group}。":
        return "Anonymous ICLR and NeurIPS submissions pooled from two blind evaluations."
    years = ccf_years(profile)
    return f"Introductions from papers published in {years}." if years else note


def reference_trends(profiles):
    groups = {p["id"]: p for p in profiles}
    result = ""
    if "accepted" in groups and "rejected" in groups:
        accepted, rejected = groups["accepted"], groups["rejected"]
        a, r = round(accepted["total_mean"], 2), round(rejected["total_mean"], 2)
        if accepted["model"] == rejected["model"] and a > r:
            result = f"With the same model, accepted papers averaged {a:.2f}, above the {r:.2f} mean for rejected papers. "
        else:
            result = f"Accepted and rejected papers averaged {a:.2f} and {r:.2f}, respectively. "
    if not all(key in groups for key in CCF_GROUPS):
        return result
    cohorts = [groups[key] for key in CCF_GROUPS]
    if len({p["model"] for p in cohorts}) != 1:
        return result + "The venue groups used different models. See the model column before comparing means. "
    years = {ccf_years(p) for p in cohorts}
    period = f"{next(iter(years))} " if len(years) == 1 and None not in years else ""
    means = [round(p["total_mean"], 2) for p in cohorts]
    descending = all(left > right for left, right in zip(means, means[1:]))
    trend = "the means decreased across tiers" if descending else "the means varied by tier"
    values = " → ".join(f"{p['label']} {p['total_mean']:.2f}" for p in cohorts)
    return result + f"For {period}published papers, {trend} ({values}). "


def ccf_sampling():
    data = json.loads(references.PROFILE_PATH.read_bytes())
    groups = data.get("dev_measurement", {}).get("by_group", {})
    sizes = {sum(groups[key].values()) for key in CCF_GROUPS if key in groups}
    invited = f"Each tier started with {next(iter(sizes))} papers. " if len(sizes) == 1 and all(k in groups for k in CCF_GROUPS) else ""
    return (
        f"{invited}Means exclude recognized manuscripts and those with invalid text or unverifiable citations. "
        "These small, cross-disciplinary samples give only a rough comparison."
    )


def reference_table(profiles, *, md):
    shared_model = len({p["model"] for p in profiles}) == 1
    headers = ["Reference group", "Scored papers", "Mean total"]
    if not shared_model:
        headers.append("Model")
    headers.append("Source")
    rows = []
    for p in profiles:
        row = [p["label"], str(p["n"]), f'{p["total_mean"]:.2f}']
        if not shared_model:
            row.append(p["model"])
        rows.append([*row, profile_source(p)])
    if not shared_model:
        model_note = "All groups used the same rubric. The table lists the models. "
    elif profiles[0]["model"] == batch.MODEL:
        model_note = "All groups used the same introduction model and rubric. "
    else:
        model_note = f"All groups used {profiles[0]['model']} with the same rubric. "
    return model_note, table(headers, rows, md=md)


def standards(profiles, accepted, *, md=False, legacy=False):
    evidence = json.loads((STANDARD / "validation.json").read_bytes())
    outcomes = evidence["outcomes"]
    rates = dict(outcomes["series"])
    intro_rate = rates.get("引言四项")
    cohort_note, body_rates = outcome_notes(outcomes["note"], rates)
    cutoff = next(
        i / 2
        for i in range(len(accepted["total_histogram"]))
        if sum(accepted["total_histogram"][: i + 1]) >= 0.9 * accepted["n"]
    )
    below, tied, n = standing(cutoff, accepted)

    def heading(text, level=3, *, anchor=None):
        if md:
            return "#" * level + " " + md_safe(text)
        target = f' id="{esc(anchor)}" tabindex="-1"' if anchor else ""
        return f"<h{level}{target}>{esc(text)}</h{level}>"

    def paragraph(text, label=None):
        content = md_safe(text) if md else esc(text)
        if label:
            bold = f"**{md_safe(label)}**" if md else f"<strong>{esc(label)}</strong>"
            content = bold + " " + content
        return content if md else f"<p>{content}</p>"

    def points(entries, *, ordered=False, style=None):
        items = [paragraph(text, label) for label, text in entries]
        if md:
            return "\n".join((f"{i}. " if ordered else "- ") + item for i, item in enumerate(items, 1))
        tag = "ol" if ordered else "ul"
        attr = f' class="{style}"' if style else ""
        return f"<{tag}{attr}>" + "".join(f"<li>{item}</li>" for item in items) + f"</{tag}>"

    def chart(key, current_methods, note):
        data = evidence[key]
        title = CHART_TITLES.get(data["title"], data["title"])
        labels = CHART_LABELS[key]
        series = data["series"]
        rows = [(labels.get(label, label), value) for label, value in series]
        random = key == "outcomes"
        if md:
            numbers = [(label, f"{v:.1f}%") for label, v in rows]
            if random:
                numbers.append(("Chance", "50%"))
            headers = ("Method", "Pairs ranked correctly") if random else ("Judgment", "Supported by citations")
            return f"**{md_safe(title)}**\n\n{table(headers, numbers, md=True)}\n\n{md_safe(note)}"
        methods = [label for label, _ in series]
        active_rows = (0,)
        if sorted(methods) == sorted(labels):
            active_rows = [i for i, method in enumerate(methods) if method in current_methods]
        return bar_chart(title, rows, random, note=note, active_rows=active_rows)

    model_note, profile_table = reference_table(profiles, md=md)

    comparison = f"The introduction rubric ranked {intro_rate:.1f}% of accepted–rejected pairs correctly. " if intro_rate is not None else ""
    rank_lead = f"Introduction rubric accuracy of {intro_rate:.1f}%" if intro_rate is not None else None
    ranking = (
        "Each pair included an accepted and a rejected anonymous submission from the same edition of ICLR or NeurIPS. "
        if rank_lead else "Each pair included one accepted and one rejected paper from the same conference edition. "
    )
    if "全文直读" in rates and "引言直读" in rates:
        full, intro = rates["全文直读"], rates["引言直读"]
        lower = ", both below the introduction rubric" if intro_rate is not None and max(full, intro) < intro_rate else ""
        ranking += f"The same model scored {full:.1f}% reading the full paper directly and {intro:.1f}% reading the introduction directly{lower}. "

    support = dict(evidence["quote_support"]["series"])
    structured = ("引言分项原句", "正文核查引用")
    support_result = ""
    if all(label in support for label in (*structured, "直接读引言（黑盒）")):
        support_result = (
            f"The passages supported {support[structured[0]]:.1f}% of introduction scores and "
            f"{support[structured[1]]:.1f}% of body findings. The direct introduction score had "
            f"{support['直接读引言（黑盒）']:.1f}% support. "
        )
    if all(label in support and round((100 - support[label]) / 10) == 1 for label in structured):
        support_result += "Roughly one in ten rubric scores and body findings lacked sufficient support. "

    if legacy:
        reference_note = (
            "Percentiles and ties",
            "The overview counts accepted papers strictly below your score and reports ties separately. "
            f"Historical single-read scores use half-point steps. At the 90th percentile ({cutoff:g}/16), "
            f"{below} of {n} papers scored lower and {tied} tied. A score of {cutoff:g} therefore ranks "
            f"higher than {100 * below / n:.1f}% of accepted papers.",
        )
    else:
        reference_note = (
            "Historical single reads",
            "The overview counts single-read totals strictly below the mean of this paper’s valid reads. "
            "The count stays flat between half-point steps. Only exact matches count as ties. "
            f"For example, at {cutoff:g}/16, {below} of {n} papers scored lower and {tied} tied. "
            "A percentile for the mean would require a reference group scored with the same multi-read procedure.",
        )
    reference_notes = [reference_note]
    if any(p["id"] in CCF_GROUPS for p in profiles):
        reference_notes.append(("CCF sample sizes", ccf_sampling()))

    if legacy:
        checks = (
            "Only whole introduction excerpts with substantive text may include redaction markers. "
            "Claim and body quotations must avoid them. A joined line break can be restored only from a unique source match. "
            "Half points require a one-sentence explanation. "
        )
    else:
        checks = (
            "A block ID distinguishes repeated whole introduction passages. Introduction passages and unique claim "
            "quotations can include complete redaction markers if enough visible text remains. Body quotations cannot. "
            "A joined line break can be restored only from a unique source match. "
            "The reader is asked to explain a half point in one sentence. The current verifier accepts 1–3 sentences "
            "up to 600 characters in total. "
        )
    title = "Rubric and evidence"
    out = [
        f'<details><summary>{title}</summary>' if md else (
            f'<dialog id="standards" aria-labelledby="standards-title"><div class="modal-head"><h2 id="standards-title">{title}</h2>'
            '<button type="button" class="modal-close" data-close autofocus aria-label="Close rubric">Close</button></div><div class="modal-body">'
        ),
        heading("1. What the review measures"),
        paragraph("The review examines the scientific claim in the introduction and the evidence in the body. Writing style and formatting do not affect the score."),
        paragraph("All four dimensions assess the same central claim using only passages from the introduction.", "Introduction score (0–16)"),
        points([
            ("① Advance", "What can the authors do beyond the closest prior work?"),
            ("② Mechanism", "Why does this change address the earlier limitation?"),
            ("③ Evidence", "Do the reported results support the full scope of the claim?"),
            ("④ Impact", "Who faces this constraint, and what becomes possible when it is lifted?"),
        ], style="method-dimensions"),
        paragraph("Each read scores four equally weighted dimensions from 0 to 4 in half-point steps. "
                  "A 2 marks a sound incremental advance. A 3 requires a substantial contribution backed by the cited passages. "
                  f"A 4 is reserved for rare breakthroughs. Four scores of 2 give 8/16. Accepted papers averaged {accepted['total_mean']:.2f}/16."),
        paragraph("Open “Scoring criteria (0–4)” under each recommendation to compare the evidence with the score levels. " + RUBRIC_NOTE),
        paragraph("The four checks cover " + ", ".join(AXES.values()) + ". Each finding includes a next step and one of four labels "
                  + " / ".join(SHORT_LEVEL[k] for k in URGENCY) + ".", "Body review (unscored)"),

        heading("2. How the review works"),
        points([
            ("Screen and number the text",
             "By default, local processing removes front-page names and affiliations, acknowledgments and references, "
             "and masks email addresses and project links. The reader receives only screened blocks "
             "(I for introduction, B for body). If the reader recognizes the specific paper, it abstains and the read is marked missing."),
            ("Score the introduction",
             f"{batch.MODEL} uses medium reasoning and the frozen V1 rubric without seeing the body. "
             "For one central claim it records four reservations, then selects passages, explains each judgment and assigns a score. "
             "Claims of priority, SOTA labels and the number of benchmarks earn no credit on their own. "
             "From v1.2.0, at least three of four independent reads must be valid to report a mean. "
             "The read closest to the four dimension means supplies the quotations and advice. A warning marks scores that straddle 2 "
             "or span at least one point. Older reports retain their single-read scores."
             + ("" if legacy else " From schema v1.3.0, open the comparison under a warning to see each valid read’s reasoning and passages.")),
            ("Check the body independently",
             "A separate step extracts 1–3 claims from the introduction, each linked to a passage. "
             "The body reader checks the claims without seeing the introduction score."),
            ("Verify the evidence",
             "Each quotation must match a unique, verbatim span in a numbered block of the screened text. "
             f"The report stores its character offsets. {checks}Dimension ③ needs a citation for the claim scope and, "
             "for a score of 2 or above, a result citation. The program checks the format and excerpt IDs. "
             "Each withheld module includes a reason. If the introduction fails input checks, the body cannot be checked."),
        ], ordered=True, style="method-steps"),

        heading("3. What the studies found"),
        paragraph("These historical results describe the original review instructions. The English response instructions have not been independently validated."),
        heading("Ranking accepted and rejected submissions", 4, anchor="why-body-unscored"),
        paragraph(ranking + "Ranking the accepted paper higher earns one point, a tie earns half and chance averages 50%.", rank_lead),
        paragraph(body_rates + "Body findings can include correctable typos. They guide revision and do not reduce the introduction score."),
        chart("outcomes", ("引言四项",), cohort_note),

        heading("Comparing reference groups", 4),
        paragraph(reference_trends(profiles) + model_note + "Counts and means include only complete four-dimension scores out of 16."),
        profile_table,
        points(reference_notes),

        heading("Checking whether citations support judgments", 4),
        paragraph("The program locates quotations in the source. An independent model separately checked whether the cited passages alone supported each sampled judgment."),
        chart("quote_support", structured, quote_note(evidence["quote_support"]["note"])),
        paragraph(support_result + "Expand the cited passages to check the reasoning yourself."),

        heading("4. Limits and interpretation"),
        points([
            ("Read the evidence even after averaging",
             "On 200 held-out manuscripts, the estimated 95% error half-width fell from 1.09 points for one read to 0.47 for four. "
             "Differences of at least one point fell from 26.2% to 1.7%. About half of the papers triggered a warning. "
             "The three-way revision recommendation changed in 14.2% of paired four-read assessments."),
            ("Use the score to revise the introduction",
             "On the held-out set, within-edition ranking accuracy was 64.4% for accepted versus rejected papers and 43.0% for Oral versus Poster. "
             "Correlation with early human ratings was −0.011. The introduction alone cannot establish experimental strength, proof validity or novelty against outside work."),
            ("Acceptance probabilities remain unknown", comparison
             + "In a separate test of 252 anonymous ICLR 2026 submissions, gpt-6.2-astra used the same rubric and ranked Oral above Poster in 60.8% of pairs. "
             "The models and comparison groups differed. Neither study predicts the outcome for an individual paper."),
            ("Mechanism scores need context",
             "Evaluations, resources and theory papers may score lower on ② because their contribution takes a different form. Review the specific concern before revising."),
            ("Verify high-risk findings",
             "Notation errors and unclear wording can trigger a high-risk label. Use the cited passage and suggested check to decide whether the issue affects the central claim."),
        ]),
        "</details>" if md else "</div></dialog>",
    ]
    return ("\n\n" if md else "").join(out)


def md_citations(citations, *, comparison=False):
    out = []
    for c in citations:
        label = c["block"]
        if c["kind"] == "figure":
            label += " · Original figure " + c["source_sha256"][:12]
        quote = md_safe(c["quote"]) if comparison else citation_text(c, md_safe)
        out.append(f'> **{label}** {quote}')
    if not comparison:
        out.append(BLOCK_KEY)
    return "\n\n".join(out)


def md_intro(intro, accepted):
    out = ["## Revising the introduction"]
    if intro["status"] != "ready":
        return [*out, "Introduction score unavailable. " + formatted_reason(intro["reason"], md=True)]
    margins = intro_margins(intro, accepted)
    cells = rubric_cells()
    for i, (dim, name) in enumerate(INTRO.items()):
        item = intro["items"][dim]
        score = item["score"]
        out.extend([
            f'<a id="intro-{dim}"></a>', f"### {NUMBERS[i]} {name} {score_text(score)} / 4",
            ("**Below level 2** · " if below_level_two(item) else "") + delta_text(margins[dim], aggregate="aggregation" in intro),
            "**Main concern** " + md_safe(item["reservation"]), "**Suggested revision** " + md_safe(item["revision"]),
        ])
        if note := boundary_note(item):
            out.append("**" + note + "**")
        if "read_evidence" in item:
            out.append(read_comparison(dim, item, intro["aggregation"]["medoid_run"], md=True))
        if dim == "mechanism" and intro["mechanism_tip"]:
            out.append(md_safe(intro["mechanism_tip"]))
        grade = item.get("medoid_score", score)
        marker = " (representative read)" if "medoid_score" in item else " (this paper)"
        out.extend([
            "<details><summary>Scoring criteria (0–4)</summary>",
            table(("Level", "Criteria"), [
                (f"{point:g}" + (marker if point == grade else ""), text)
                for point, text in grade_rows(cells, i, grade)
            ], md=True), (medoid_note(item) + " " if "medoid_score" in item else "") + RUBRIC_NOTE, "</details>",
            "<details><summary>Source passages</summary>", md_citations(item["citations"]), "</details>",
        ])
    return out


def md_body(body, records):
    if body["status"] == "not_requested":
        return []
    out = ['<a id="body-heading"></a>', "## Body review checklist"]
    if body["status"] != "ready":
        return [*out, formatted_reason(body["reason"], md=True)]
    targets = body["targets"]
    out.append(f"<details><summary>Introduction claims checked against the body ({len(targets)})</summary>")
    for i, target in enumerate(targets, 1):
        out.extend([f'<a id="target-{i}"></a>', f'{NUMBERS[i-1]} {md_safe(target["claim"])}', md_citations([target["citation"]])])
    out.append("</details>")
    clear = []
    for axis, anchor, f in records:
        title, text = finding_text(axis, f)
        links = " · ".join(f"[Claim {NUMBERS[i-1]}](#target-{i})" for i in target_numbers(f, targets))
        level = f["level"]
        rows = clear if level == "clear" else out
        rows.append(f'<a id="{anchor}"></a>')
        rows.append(f"<details><summary>{esc(title)}</summary>" if level == "clear" else "### " + md_safe(title))
        rows.append(" · ".join(filter(None, [LEVELS[level], AXES[axis], links])))
        if text:
            rows.append(md_safe(text))
        rows.extend(["**What to check** " + md_safe(f["action"]), md_citations(f["citations"])])
        if level == "clear":
            rows.append("</details>")
    if clear:
        n = sum(f["level"] == "clear" for _, _, f in records)
        out.extend([f"<details><summary>Checked with no clear gap ({n})</summary>", *clear, "</details>"])
    return out


def markdown(r):
    validate(r)
    intro, body = r["intro"], r["body"]
    profiles = read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    records = risk_list(body)
    counts = Counter(f["level"] for _, _, f in records)
    out = ["# Manuscript review", metadata(r)]
    if note := aggregation_note(intro):
        out.append(note)
    if intro["status"] == "ready":
        label, count, context = score_summary(intro, accepted)
        out.extend([
            f'**{label} {score_text(intro["total"])} / 16**', count, context,
            "## Central claim", "> " + md_safe(intro["claim"]),
        ])
    out.extend(["## What to check first", body_summary(body, counts)])
    if counts:
        out.append(" · ".join(f"{SHORT_LEVEL[k]} ({counts[k]})" for k in URGENCY if counts[k]))
    priorities = top_three(intro, body)
    if priorities:
        out.append("\n".join(
            f"{i}. [{md_safe(row.title)}](#{row.anchor}) {row.basis}"
            for i, row in enumerate(priorities, 1)
        ))
    if label := body_link(body, counts, priorities):
        out.append(f"[{label}](#body-heading)")
    out.append(check_guidance(intro, priorities))
    if links := comparison_links(intro, md=True):
        out.extend(["## Where reads differed", "\n".join(f"- {link}" for link in links)])
    if intro["status"] == "ready":
        out.extend([
            "<details><summary>Introduction scores and reference means</summary>",
            table(("Reference group", "Papers", *SHORT_INTRO.values(), "Total"), [
                ("This paper", "1", *(score_text(intro['items'][d]['score']) for d in INTRO), score_text(intro['total'])),
                *((p["label"], str(p["n"]), *(f"{x:.2f}" for x in p["dims"]), f"{p['total_mean']:.2f}") for p in profiles),
            ], md=True), "</details>",
        ])
    out.extend(md_intro(intro, accepted))
    out.extend(md_body(body, records))
    out.extend(["<details><summary>Technical audit and receipts</summary>", audit(r, md=True), "</details>",
                standards(profiles, accepted, md=True, legacy="aggregation" not in intro)])
    return "\n\n".join(out) + "\n"


def html_report(r):
    validate(r)
    profiles = read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    records = risk_list(r["body"])
    nav = [("overview", "Overview"), ("priorities", "Priorities"), ("intro-heading", "Introduction")]
    if r["body"]["status"] != "not_requested":
        nav.append(("body-heading", "Body"))
    nav.append(("audit", "Audit"))
    return "".join([
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">",
        f'<title>Manuscript review · {esc(r["source_id"][:8])}</title><style>',
        (ASSETS / "report.css").read_text(encoding="utf-8"), "</style></head><body><main>",
        f'<header class="mast"><div><h1>Manuscript review</h1><p class="caption">{esc(metadata(r))}</p></div>',
        open_standards("Rubric and evidence", "info"), "</header>",
        '<nav class="section-nav" aria-label="Report sections"><div class="nav-links">',
        "".join(f'<a href="#{anchor}">{label}</a>' for anchor, label in nav),
        '</div><button type="button" data-expand aria-expanded="false">Expand evidence</button></nav>',
        overview(r, profiles, accepted, records, top_three(r["intro"], r["body"])),
        intro_section(r["intro"], profiles, accepted), body_section(r["body"], records),
        '<details class="audit" id="audit"><summary>Technical audit and receipts</summary>', audit(r), "</details></main>",
        standards(profiles, accepted, legacy="aggregation" not in r["intro"]), '<script type="text/javascript">',
        (ASSETS / "report.js").read_text(encoding="utf-8"), "</script></body></html>\n",
    ])


def save(report, out):
    out = Path(out)
    files = {
        "report.json": json.dumps(
            validate(report), ensure_ascii=False, allow_nan=False, indent=2
        )
        + "\n",
        "report.md": markdown(report),
        "report.html": html_report(report),
    }
    for name, raw in files.items():
        write_bytes(out / name, raw.encode("utf-8"))
