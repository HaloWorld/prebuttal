"""Render the same validated three sections as Markdown and self-contained HTML."""

import html
import json
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

from . import batch, references
from .feedback_render import Pair, display_view, html_text as esc, original
from .model import AXES, INTRO, INTRO_PROTOCOL, LEVELS, canonical, sha
from .references import read_profiles, read_rubric, standing
from .rubric import STANDARD
from .storage import write_bytes

CHECK_LABEL = {
    "screened": "Screened the supplied text",
    "archive_verified": "Verified archive checks and provenance",
    "blocked": "Failed",
    "not_requested": "Not checked",
}
STAGE = {
    "v1": "Introduction", "claims": "Claim selection", "risks": "Body review",
    "first_read": "First Read", "editorial": "Editorial review",
    "translation": "Chinese feedback",
}
ORIGIN = {
    "archive": "Archived receipt",
    "batch": "New batch",
    "sync": "New request",
    "codex": "New request",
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
    if isinstance(s, Pair):
        return md_safe(s.en) + " / " + md_safe(s.zh)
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
NUMBERS = "①②③④"
SHORT_INTRO = dict(zip(INTRO, ("Advance", "Mechanism", "Evidence", "Impact"), strict=True))
BLOCK_LABELS = {"I": "Introduction block", "B": "Body block", "A": "Archived introduction block"}
BLOCK_KEY = "I = Introduction · B = Body · A = Archived introduction"


def metadata(report):
    parts = [
        "Manuscript " + report["source_id"][:8],
        "Schema v" + report["schema_version"],
        "Introduction only" if report["mode"] == "intro" else "Full manuscript",
    ]
    if "intro_protocol" in report:
        parts.append("Introduction protocol " + report["intro_protocol"])
    if feedback := report.get("feedback"):
        if feedback["status"] == "ready":
            parts.append({"en": "English feedback", "zh": "中文评语", "both": "English / 中文评语"}[feedback["language"]])
        else:
            parts.append("Chinese feedback unavailable · 中文评语不可用，保留英文")
    if report["quality"]["billing"].get("backend") == "codex":
        parts.append("Codex CLI")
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
    if isinstance(finding["question"], Pair):
        en, zh = map(split_title, finding["question"])
        if not en[0] or not zh[0]:
            return AXES[axis], finding["question"]
        return Pair(en[0], zh[0]), Pair(en[1], zh[1]) if en[1] or zh[1] else ""
    title, text = split_title(finding["question"])
    return title or AXES[axis], text


def target_numbers(finding, targets):
    if "targets" in finding:
        refs = set(finding["targets"])
    else:
        refs = set(re.findall(
            r"(?<![A-Za-z0-9_])[IAB][0-9]{3,}(?![A-Za-z0-9_])",
            original(finding["question"]) + " " + original(finding["action"]),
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
        for dim, mean in zip(INTRO, accepted["dims"], strict=True)
    }


def score_text(value):
    return format(Decimal(str(value)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP), "f").rstrip("0").rstrip(".")


def aggregation_note(intro):
    agg = intro.get("aggregation")
    if not agg or (agg["valid_runs"] == 0 and "run_issues" not in agg):
        return ""
    if agg["medoid_run"] is None:
        return f"Independent reads verified {agg['valid_runs']}/4. At least 3 valid reads are required for a score."
    lo, hi = score_text(agg["total_min"]), score_text(agg["total_max"])
    span = f"Every valid read scored {lo}." if lo == hi else f"Individual totals ranged from {lo} to {hi}."
    return (f"Mean of repeated reads ({agg['valid_runs']}/4 valid). {span} "
            f"Read {agg['medoid_run']} was closest to the four dimension means (total {score_text(agg['medoid_total'])}). "
            "This read supplies the main claim and advice. Equal scores can still lead to different edits.")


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


def check_guidance(intro):
    if intro["status"] != "ready":
        return "Resolve the missing results before deciding what to revise."
    return "Does this match what you meant to claim? Check the wording against the passages."


def comparison_links(intro, *, md=False):
    """Keep disagreement visible even when no revision meets the priority criteria."""
    if intro["status"] != "ready":
        return []
    links = []
    for i, dim in enumerate(INTRO):
        item = intro["items"][dim]
        if item.get("boundary_warning") and "read_evidence" in item:
            scores = [s for s in item["run_scores"] if s is not None]
            label = f"{NUMBERS[i]} {SHORT_INTRO[dim]} · {score_text(min(scores))}–{score_text(max(scores))} / 4"
            links.append(f"[{label}](#reads-{dim})" if md else f'<a href="#reads-{dim}">{label}</a>')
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
        return ""
    if counts["high"]:
        return f"Body review · {counts['high']} high risk · {counts['minor']} minor."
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

    if context and type(start) is int and type(end) is int and 0 <= start < end <= len(context) and context[start:end] in quote:
        # Assign a folded run of whitespace to one side of the highlight.
        for run in re.finditer(line_break, context):
            if run.start() < start < run.end():
                start = run.start()
            if run.start() < end < run.end():
                end = run.end()
        return clean(context[:start]) + "<mark>" + clean(context[start:end]) + "</mark>" + clean(context[end:])
    return clean(quote)


def citation_cards(citations):
    from .report_math import math_text

    out = []
    for c in citations:
        hover, detail = "", ""
        if c["kind"] == "text":
            hover = f' title="Characters {c["start"]}–{c["end"]}"'
        else:
            detail = f'<span>Original figure · File hash {esc(c["source_sha256"][:12])}</span>'
        quote = citation_text(c, math_text)
        out.append(
            f'<figure class="citation"><figcaption class="citation-head"{hover}>{block_badge(c["block"])}{detail}</figcaption>'
            f'<blockquote>{quote}</blockquote></figure>'
        )
    return "".join(out)


def quote_drawer(citations, *, expanded=False):
    return (
        f'<details class="drawer citations"{" open" if expanded else ""}><summary>Source passages'
        f" ({len(citations)})</summary>{citation_cards(citations)}</details>"
    )


def source_id(dim, c):
    return f'source-{dim}-{c["block"]}-{c["start"]}-{c["end"]}'


def intro_sources(dim, item, *, md=False):
    """Cite each span once per dimension and say which reads used it."""
    entries = item.get("read_evidence")
    if not entries:
        if md:
            return "<details><summary>Source passages</summary>\n\n" + md_citations(item["citations"]) + "\n\n</details>"
        return quote_drawer(item["citations"])
    sources = {}
    for number, entry in enumerate(entries, 1):
        if entry:
            for c in entry["citations"]:
                sources.setdefault(source_id(dim, c), (c, []))[1].append(str(number))
    out = [f'<details class="drawer citations"><summary>Source passages ({len(sources)})</summary>']
    if dim == "support":
        out.append("Does the result cover the whole claim? Check the conditions and any exceptions.")
    for anchor, (c, users) in sorted(sources.items(), key=lambda pair: pair[1][0]["block"]):
        who = ("Read " if len(users) == 1 else "Reads ") + ", ".join(users)
        if md:
            out.extend([f'<a id="{anchor}"></a>', f'> **{c["block"]} · {who}** {md_safe(c["quote"])}'])
        else:
            out.append(f'<figure class="citation" id="{anchor}" tabindex="-1">'
                       f'<figcaption class="citation-head">{block_badge(c["block"])} · {who}</figcaption>'
                       f'<blockquote>{esc(c["quote"])}</blockquote></figure>')
    out.append("</details>")
    return ("\n\n" if md else "").join(out)


def read_comparison(dim, item, representative, *, md=False):
    """Keep the edit with the reasoning and sources from that read, even on ties."""
    out = [f'<details id="reads-{dim}" class="drawer read-comparison"><summary>Compare reads and evidence</summary>']
    slots = zip(item["run_scores"], item["read_evidence"], strict=True)
    for number, (score, entry) in enumerate(slots, 1):
        title = f"Read {number} · " + ("Missing" if entry is None else f"{score_text(score)} / 4")
        if number == representative:
            title += " · Representative"
        out.append(f"#### {title}" if md else f"<h4>{title}</h4>")
        if entry is None:
            out.append("No valid score for this read. See the technical audit.")
            continue
        edit = entry.get("revision") or entry["reservation"]
        out.append(md_safe(edit) if md else f'<p class="edit">{esc(edit)}</p>')
        out.append('<details class="drawer"><summary>Reasoning and sources</summary>')
        fields = [("Central claim", entry["claim"])]
        if "revision" in entry:
            fields.append(("Main concern", entry["reservation"]))
        fields.extend([("Scoring reason", entry["reason"]), ("Half-point explanation", entry["half_step"])])
        if roles := entry.get("support_roles"):
            for key, label in (("scope", "Claim scope"), ("results", "Reported result")):
                refs = [entry["citations"][i - 1]["block"] for i in roles[key]]
                fields.append((label, ", ".join(refs) or "No result selected"))
        for label, text in fields:
            if text:
                out.append(f"**{label}** {md_safe(text)}" if md else f'<p><b>{label}</b> {esc(text)}</p>')
        links = []
        for c in entry["citations"]:
            target = source_id(dim, c)
            links.append(f'[{c["block"]}](#{target})' if md else f'<a href="#{target}">{c["block"]}</a>')
        out.extend([" · ".join(links), "</details>"])
    out.append("</details>")
    return ("\n\n" if md else "").join(out)


def grade_rows(levels, score):
    for point, text in enumerate(levels):
        yield point, text
        if score == point + 0.5:
            yield score, f"The passages meet level {point} and go further, with one specific requirement left for level {point + 1}."


def score_drawer(rubric, dim, item):
    score = item.get("medoid_score", item["score"])
    out = ['<details class="drawer grading"><summary>Scoring criteria (0–4)</summary><ul class="rubric">']
    for point, text in grade_rows(rubric.levels[dim], score):
        hit = ' class="current" aria-current="true"' if score == point else ""
        out.append(f"<li{hit}><b>{point:g}</b><span>{esc(text)}</span></li>")
    note = medoid_note(item) + " " if "medoid_score" in item else ""
    out.append(f'</ul><p class="rubric-note">{note}{esc(rubric.half_points)}</p></details>')
    return "".join(out)


def dot_plot(items, profiles):
    """One scale for all four dimensions. Ticks show the selected reference means."""
    def x(value):
        return 98 + 59 * value

    rows = list(zip(INTRO, (36, 72, 108, 144), strict=True))
    description = []
    for i, (dim, _) in enumerate(rows):
        refs = ", ".join(f"{p['label']} {p['dims'][i]:.2f}" for p in profiles)
        description.append(f"{SHORT_INTRO[dim]} — this paper {score_text(items[dim]['score'])}, {refs}.")
    out = [
        '<svg class="dot-plot" viewBox="0 0 390 162" role="img" aria-labelledby="dot-title dot-desc">',
        f'<title id="dot-title">Introduction scores and reference means</title><desc id="dot-desc">{esc(" ".join(description))}</desc>',
    ]
    for step in range(5):
        at = x(step)
        out.append(f'<path class="plot-grid" d="M{at} 21V153"/><text x="{at}" y="14" text-anchor="middle">{step}</text>')
    for dim, y in rows:
        out.append(f'<path class="plot-track" d="M98 {y}H334"/><text x="0" y="{y+5}">{SHORT_INTRO[dim]}</text>')
    for i, p in enumerate(profiles):
        hidden = "" if p["default_on"] else " hidden"
        out.append(f'<g id="line-{p["id"]}" class="ref-layer"{hidden}><title>{esc(p["label"])}</title>')
        for (_, y), mean in zip(rows, p["dims"], strict=True):
            out.append(f'<path d="M{x(mean):.2f} {y}v{10 if i % 2 else -10}" stroke="{p["color"]}" '
                       f'stroke-width="3" stroke-dasharray="{p["dash"] or "none"}"/>')
        out.append("</g>")
    for dim, y in rows:
        score = items[dim]["score"]
        at = x(score)
        out.append(f'<circle class="plot-point" cx="{at:g}" cy="{y}" r="4.5"/>')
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


def claim_summary(intro, body, *, md):
    """Compare what one read scored with the claims a separate reader selected."""
    out, others = [], []
    if intro["status"] == "ready":
        number = intro.get("aggregation", {}).get("medoid_run")
        title = "Claim selected for scoring" + (f" · Read {number}" if number else "")
        claim = intro["claim"]
        out.extend([f"## {title}", "> " + md_safe(claim)] if md else
                   [f'<h2>{title}</h2><blockquote class="claim">{esc(claim)}</blockquote>'])
        # Older reports may have kept other claims on just one flagged dimension.
        entries = next((v["read_evidence"] for v in intro["items"].values() if "read_evidence" in v), [])
        others = [(i, e["claim"]) for i, e in enumerate(entries, 1) if e and e["claim"] != claim]
    else:
        reason = formatted_reason(intro["reason"], md=md)
        out.append(f"## Introduction score unavailable\n\n{reason}" if md else
                   f'<h2>Introduction score unavailable</h2><p class="no-data">{reason}</p>')

    targets = body["targets"] if body["status"] == "ready" else []
    if not targets and intro["status"] != "ready":
        return out
    if not md:
        out.append('<div class="claim-tools">')
    if intro["status"] == "ready":
        out.append("[Check intro sources](#intro-support)" if md else '<a href="#intro-support">Check intro sources</a>')
    if targets or others:
        label = "Compare claims" if intro["status"] == "ready" else "Claims checked in the body"
        out.append(f'<details id="claims" class="targets"><summary>{label}</summary>')
        if targets:
            out.append("### Selected separately for the body check" if md else "<h3>Selected separately for the body check</h3>")
            for i, t in enumerate(targets, 1):
                title = f'{NUMBERS[i-1]} ' + (md_safe(t["claim"]) if md else esc(t["claim"]))
                if md:
                    out.extend([f'<a id="target-{i}"></a>', title, md_citations([t["citation"]])])
                else:
                    out.append(f'<details id="target-{i}" class="drawer"><summary>{title}</summary>'
                               f'{citation_cards([t["citation"]])}</details>')
        if others:
            out.append("### Other scoring reads" if md else "<h3>Other scoring reads</h3>")
            for i, text in others:
                out.append(f"**Read {i}** {md_safe(text)}" if md else f"<p><b>Read {i}</b> {esc(text)}</p>")
        out.append("</details>")
    if not md:
        out.append("</div>")
    return out


def overview(report, profiles, accepted, records, *, md):
    intro, body = report["intro"], report["body"]
    counts = Counter(f["level"] for _, _, f in records)
    priorities = top_three(intro, body)
    out = [] if md else ['<section id="overview" aria-label="Manuscript overview">']
    out.extend(claim_summary(intro, body, md=md))
    out.append("## What to check first" if md else '<section id="priorities"><h2>What to check first</h2>')
    if priorities:
        if md:
            out.append("\n".join(
                f"{i}. [{md_safe(row.title)}](#{row.anchor}) · {row.basis}"
                for i, row in enumerate(priorities, 1)
            ))
        else:
            out.append('<ol class="priorities">')
            for anchor, title, basis in priorities:
                out.append(f'<li><a href="#{anchor}">{esc(title)}</a><span>{esc(basis)}</span></li>')
            out.append("</ol>")
    else:
        guidance = check_guidance(intro)
        out.append(guidance if md else f"<p>{guidance}</p>")
    if links := comparison_links(intro, md=md):
        out.append("### Where scores varied\n\n" + "\n".join(f"- {link}" for link in links) if md else
                   '<div class="variation"><h3>Where scores varied</h3>' + "".join(links) + "</div>")
    status = body_summary(body, counts)
    if label := body_link(body, counts, priorities):
        link = f"[{label}](#body-heading)" if md else f'<a href="#body-heading">{label}</a>'
        status = f"{status} {link}".strip()
    out.append(status if md else f'<p class="muted">{status}</p></section>')
    if intro["status"] == "ready":
        label, count, context = score_summary(intro, accepted)
        if report.get("intro_protocol") == INTRO_PROTOCOL:
            note = "The English scoring prompt has not been validated against the historical V1 scores."
            if report["quality"]["billing"].get("backend") == "codex":
                note += " Score equivalence between Codex CLI and the API is untested."
            out.append(note if md else f'<p class="muted">{note}</p>')
        score = score_text(intro["total"])
        if md:
            out.extend([f"<details><summary>{score} / 16 · {label} · Reference groups</summary>", count, context,
                        aggregation_note(intro), table(("Reference group", "Papers", *SHORT_INTRO.values(), "Total"), [
                            ("This paper", "1", *(score_text(intro['items'][d]['score']) for d in INTRO), score),
                            *((p["label"], str(p["n"]), *(f"{x:.2f}" for x in p["dims"]), f"{p['total_mean']:.2f}") for p in profiles),
                        ], md=True), "</details>"])
        else:
            out.extend([
                f'<details id="scores"><summary><strong class="score">{score} / 16</strong> {label} · Reference groups</summary>',
                f'<p class="standing">{count} {context}</p><p>{esc(aggregation_note(intro))}</p>',
                dot_plot(intro["items"], profiles), switches(profiles), "</details>",
            ])
    if not md:
        out.append("</section>")
    return ("\n\n" if md else "").join(out)


def intro_section(intro, accepted, rubric):
    out = ['<section aria-labelledby="intro-heading"><div class="section-head"><h2 id="intro-heading">Revising the introduction</h2></div>']
    if intro["status"] != "ready":
        return "".join(out) + '<p class="no-data">No verified introduction scores are available.</p></section>'
    margins = intro_margins(intro, accepted)
    out.append('<div class="intro-grid">')
    for i, (dim, name) in enumerate(INTRO.items()):
        item = intro["items"][dim]
        score = item["score"]
        weak = below_level_two(item)
        tag = '<span class="weak-label">Below level 2</span>' if weak else ""
        out.extend([
            f'<article class="panel{" flagged" if weak else ""}" id="intro-{dim}" tabindex="-1"><div class="item-head"><h3>{NUMBERS[i]} {name}</h3>{tag}</div>',
            f'<p class="delta"><b>{score_text(score)} / 4</b> · {delta_text(margins[dim], aggregate="aggregation" in intro)}</p>',
            f'<p><span class="label">Main concern</span>{esc(item["reservation"])}</p>',
            f'<p class="action"><span class="label">Suggested revision</span>{esc(item["revision"])}</p>',
        ])
        out.append(intro_sources(dim, item))
        if note := boundary_note(item):
            out.append(f'<p class="boundary-warning">{esc(note)}</p>')
        if "read_evidence" in item:
            out.append(read_comparison(dim, item, intro["aggregation"]["medoid_run"]))
        if dim == "mechanism" and intro["mechanism_tip"]:
            out.append(f'<p class="tip">{esc(intro["mechanism_tip"])}</p>')
        out.extend([score_drawer(rubric, dim, item), "</article>"])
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
            f'<li><details id="{anchor}" data-level="clear" class="drawer clear-entry"><summary>{esc(title)}</summary>'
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
    out.append('<div class="risk-list">')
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

    codex = billing.get("backend") == "codex"
    new_read = new_written = 0
    unit = 0
    for receipt in billing["receipts"]:
        stage = STAGE[receipt["stage"]]
        if receipt["stage"] == "first_read":
            unit += 1
            stage += f" P{unit:02d}"
        usage = receipt["usage"]
        in_tokens = out_tokens = "Usage unconfirmed"
        if codex and receipt["origin"] == "not_submitted":
            in_tokens = out_tokens = "—"
        if usage is not None:
            read, written = usage["cached_input_tokens"], usage["cache_write_tokens"]
            in_tokens = inputs(usage["input_tokens"], read, written)
            out_tokens = str(usage["output_tokens"])
            if receipt["origin"] in ("sync", "batch", "codex"):
                new_read += read
                new_written += written
        row = (
            stage + (f" read {receipt['replicate']}" if "replicate" in receipt else ""),
            ORIGIN[receipt["origin"]] + " · " + receipt.get("transport", "batch").title(),
            receipt["model"] + " / medium", in_tokens, out_tokens,
        )
        yield row if codex else (*row, receipt["usd"])
    if codex and billing["status"] == "incomplete" and not (
        billing["new_input_tokens"] or billing["new_output_tokens"]
    ):
        yield ("New Codex usage unconfirmed", "—", "—", "—", "—")
        return
    totals = (
        "New Codex usage reported" if codex else "New charges this run", "—", "—",
        inputs(billing["new_input_tokens"], new_read, new_written), str(billing["new_output_tokens"]),
    )
    yield totals if codex else (*totals, billing["new_usd"])


def audit(report, *, md=False):
    quality = report["quality"]
    out = []

    def paragraph(text):
        out.append(md_safe(text) if md else f'<p class="receipt">{esc(text)}</p>')

    paragraph("Manuscript " + report["source_id"])
    paragraph(BLOCK_KEY)
    if feedback := report.get("feedback"):
        if feedback["status"] == "withheld":
            paragraph("Chinese feedback unavailable. " + feedback["reason"])
        else:
            paragraph("Chinese comments translate the recorded English feedback. "
                      "Scores and quoted evidence come from the original review.")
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
    if first := report.get("first_read"):
        paragraph(f"First Read · {first['protocol']} · {len(first['records'])}/{first['unit_count']} units saved. "
                  "The citation totals below cover scoring and the body check. "
                  "See report.json for the reading order, exact responses, source spans and request fingerprints.")
        if first["reason"]:
            paragraph(first["reason"])
    cs = quality["citations"]
    paragraph(
        f"Verified {cs['text_verified']} text citations and {cs['figure_verified']} figure citations by block and file hash. "
        f"Failed checks — {cs['failed']}. Each use counts separately. Verification checks where a passage appears. "
        "You decide whether it supports the reader’s conclusion."
    )
    for issue in cs["issues"]:
        paragraph(issue)
    agg = report["intro"].get("aggregation", {})
    if report["intro"]["status"] == "withheld" and (note := aggregation_note(report["intro"])):
        paragraph(note)
    if "citation_checks" in agg:
        paragraph("Introduction counts include all four reads, even those without a score. "
                  "Body counts include claim citations and final body quotations. "
                  "Showing a verified passage again in a comparison adds no further checks.")
        for r, checks in enumerate(agg["citation_checks"], 1):
            issue = agg.get("run_issues", [None] * 4)[r - 1]
            paragraph(f"Introduction read {r} — {checks['verified']} verified, {checks['failed']} failed." + (f" Read withheld. {issue}" if issue else ""))
    billing = quality["billing"]
    codex = billing.get("backend") == "codex"
    if codex:
        paragraph("Codex CLI uses your ChatGPT account. API pricing does not apply. "
                  "The total counts tokens reported for new turns only. Cached rows show their original usage.")
        if billing["status"] == "incomplete":
            paragraph("Usage incomplete. Check Codex usage before retrying.")
        columns = ("Stage", "Source", "Requested model", "Input tokens", "Output tokens")
    else:
        paragraph("Each row shows the original receipt. The total includes only new usage and charges for this run.")
        columns = ("Stage", "Source", "Model", "Input tokens", "Output tokens", "Cost")
    out.append(table(columns, receipt_rows(billing), md=md, fees=not codex))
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
    descending = all(left > right for left, right in pairwise(means))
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


def standards(profiles, accepted, *, rubric=None, md=False, legacy=False, protocol=INTRO_PROTOCOL):
    if rubric is None:
        rubric = read_rubric()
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
    reader = "The default reader" if protocol in (None, INTRO_PROTOCOL) else "This replay"
    scoring = "English scoring instructions" if protocol == INTRO_PROTOCOL else "the frozen V1 rubric"
    if protocol == INTRO_PROTOCOL:
        limits = ("These studies used earlier instructions. They do not validate the English scoring "
                  "prompt or establish equivalent scores.")
    elif protocol == "v1":
        limits = "These historical results describe the original review instructions with Chinese feedback."
    else:
        limits = ("These historical results describe the original review instructions. "
                  "The English response instructions have not been independently validated.")
    title = "Rubric and evidence"
    out = [
        f'<details><summary>{title}</summary>' if md else (
            f'<dialog id="standards" aria-labelledby="standards-title"><div class="modal-head"><h2 id="standards-title">{title}</h2>'
            '<button type="button" class="modal-close" data-close autofocus aria-label="Close rubric">Close</button></div><div class="modal-body">'
        ),
        heading("1. What the review measures"),
        paragraph("The review examines the scientific claim in the introduction and the evidence in the body. Writing style and formatting do not affect the score."),
        paragraph(rubric.claim, "Introduction score (0–16)"),
        points([
            (f"{NUMBERS[i]} {SHORT_INTRO[dim]}", rubric.questions[dim])
            for i, dim in enumerate(INTRO)
        ], style="method-dimensions"),
        paragraph(rubric.scale + f" Four scores of 2 give 8/16. Accepted papers averaged {accepted['total_mean']:.2f}/16."),
        paragraph("Open “Scoring criteria (0–4)” under each recommendation to compare the evidence with the score levels. " + rubric.half_points),
        paragraph("The four checks cover " + ", ".join(AXES.values()) + ". Each finding includes a next step and one of four labels "
                  + " / ".join(SHORT_LEVEL[k] for k in URGENCY) + ".", "Body review (unscored)"),

        heading("2. How the review works"),
        points([
            ("Screen and number the text",
             "By default, local processing removes front-page names and affiliations, acknowledgments and references, "
             "and masks email addresses and project links. The reader receives only screened blocks "
             "(I for introduction, B for body). If the reader recognizes the specific paper, it abstains and the read is marked missing."),
            ("Score the introduction",
             f"{reader} uses {batch.MODEL} with medium reasoning and {scoring} without seeing the body. "
             "For one central claim it records four reservations, then selects passages, explains each judgment and assigns a score. "
             "Claims of priority, SOTA labels and the number of benchmarks earn no credit on their own. "
             "From v1.2.0, at least three of four independent reads must be valid to report a mean. "
             "The read closest to the four dimension means supplies the default claim and advice. A warning marks scores that straddle 2 "
             "or span at least one point. Older reports retain their single-read scores."
             + ("" if legacy else " The comparison shows the saved readings, including their edits when available.")),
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
        paragraph(limits),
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


def md_citations(citations):
    out = []
    for c in citations:
        label = c["block"]
        if c["kind"] == "figure":
            label += " · Original figure " + c["source_sha256"][:12]
        quote = citation_text(c, md_safe)
        out.append(f'> **{label}** {quote}')
    return "\n\n".join(out)


def md_intro(intro, accepted, rubric):
    out = ["## Revising the introduction"]
    if intro["status"] != "ready":
        return [*out, "Introduction score unavailable. " + formatted_reason(intro["reason"], md=True)]
    margins = intro_margins(intro, accepted)
    for i, (dim, name) in enumerate(INTRO.items()):
        item = intro["items"][dim]
        score = item["score"]
        out.extend([
            f'<a id="intro-{dim}"></a>', f"### {NUMBERS[i]} {name} {score_text(score)} / 4",
            ("**Below level 2** · " if below_level_two(item) else "") + delta_text(margins[dim], aggregate="aggregation" in intro),
            "**Main concern** " + md_safe(item["reservation"]), "**Suggested revision** " + md_safe(item["revision"]),
            intro_sources(dim, item, md=True),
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
                for point, text in grade_rows(rubric.levels[dim], grade)
            ], md=True), (medoid_note(item) + " " if "medoid_score" in item else "") + md_safe(rubric.half_points), "</details>",
        ])
    return out


def md_body(body, records):
    if body["status"] == "not_requested":
        return []
    out = ['<a id="body-heading"></a>', "## Body review checklist"]
    if body["status"] != "ready":
        return [*out, formatted_reason(body["reason"], md=True)]
    targets = body["targets"]
    clear = []
    for axis, anchor, f in records:
        title, text = finding_text(axis, f)
        links = " · ".join(f"[Claim {NUMBERS[i-1]}](#target-{i})" for i in target_numbers(f, targets))
        level = f["level"]
        rows = clear if level == "clear" else out
        rows.append(f'<a id="{anchor}"></a>')
        summary = html.escape(title.en) + " / " + html.escape(title.zh) if isinstance(title, Pair) else esc(title)
        rows.append(f"<details><summary>{summary}</summary>" if level == "clear" else "### " + md_safe(title))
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


def layout(report, language=None):
    """Resolve scores, reference groups and ordered checks once for both formats."""
    r = display_view(report, language)
    profiles = read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    return r, profiles, accepted, risk_list(r["body"]), read_rubric()


def markdown(report, *, language=None):
    return _markdown(*layout(report, language))


def _markdown(r, profiles, accepted, records, rubric):
    intro, body = r["intro"], r["body"]
    out = ["# Manuscript review", metadata(r), overview(r, profiles, accepted, records, md=True)]
    out.extend(md_intro(intro, accepted, rubric))
    out.extend(md_body(body, records))
    if first := r.get("first_read"):
        from .first_read_report import markdown as first_markdown

        out.extend(first_markdown(first, md_safe))
    out.extend(["<details><summary>Technical audit and receipts</summary>", audit(r, md=True), "</details>",
                standards(profiles, accepted, rubric=rubric, md=True, legacy="aggregation" not in intro,
                          protocol=r.get("intro_protocol"))])
    return "\n\n".join(out) + "\n"


def html_report(report, *, source=None, pdf=None, language=None):
    return _html(*layout(report, language), source=source, pdf=pdf)


def revision_locations(report, records):
    """Only join a check to a passage via an unambiguous, cited introduction quote."""
    units = report.get("first_read", {}).get("records", [])
    if not units:
        return {}
    targets = report["body"].get("targets", [])
    locations = {}
    for _, anchor, finding in records:
        if finding["level"] == "clear":
            continue
        candidates = list(finding["citations"])
        if finding.get("targets"):
            candidates.extend(targets[i - 1]["citation"] for i in target_numbers(finding, targets))
        for citation in candidates:
            quote = citation["quote"]
            if not quote or not citation["block"].startswith("I"):
                continue
            matches = [u for u in units if quote in u["text"]]
            if len(matches) == 1 and matches[0]["text"].find(quote) == matches[0]["text"].rfind(quote):
                locations[anchor] = [matches[0]["id"], quote]
                break
    return locations


def reader_index(report, profiles, records):
    """Index the full report without embedding a second copy of the manuscript or receipts."""
    intro = report["intro"]
    first = report.get("first_read", {})
    agg = intro.get("aggregation", {})
    data = {
        "key": sha(canonical(report))[:24],
        "body": report["body"]["status"],
        "units": first.get("unit_count"),
        "partial": bool(first and not first.get("seal_sha256")),
        "locations": revision_locations(report, records),
    }
    if feedback := report.get("feedback"):
        data["feedback"] = feedback["language"] if feedback["status"] == "ready" else "unavailable"
    if intro["status"] == "ready":
        data.update(
            total=intro["total"],
            dimensions={key: intro["items"][key]["score"] for key in INTRO},
            reads=agg.get("run_totals", []),
            representative=agg.get("medoid_run"),
            profiles=[{k: p[k] for k in ("id", "label", "n", "total_mean", "dims")} for p in profiles],
        )
    # JSON is embedded in an HTML raw-text element, not an HTML attribute.
    return json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")


def _html(r, profiles, accepted, records, rubric, *, source=None, pdf=None):
    def ui(name):
        return (ASSETS / "ui" / name).read_text(encoding="utf-8")

    tabs = panel_html = css = script = ""
    if first := r.get("first_read"):
        from .first_read_report import panel

        tabs, panel_html = panel(first, source, pdf)
        css = (ASSETS / "first_read.css").read_text(encoding="utf-8")
        script = (ASSETS / "first_read.js").read_text(encoding="utf-8")
    image_policy = "img-src data:; " if '<img class="fr-illustration"' in panel_html else ""
    nav = [("overview", "Review"), ("intro-heading", "Intro")]
    if r["body"]["status"] != "not_requested":
        nav.append(("body-heading", "Body"))
    nav.append(("audit", "Audit"))
    return "".join([
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; {image_policy}style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">",
        f'<title>Manuscript review · {esc(r["source_id"][:8])}</title><style>',
        (ASSETS / "report.css").read_text(encoding="utf-8"), css, ui("report.css"), "</style>",
        "<noscript><style>#first-read[hidden]{display:block!important}"
        ".fr-bar,[data-expand],[data-standards]{display:none}</style></noscript></head><body><main>",
        f'<header class="mast"><div><h1>Prebuttal</h1><p class="caption">{esc(metadata(r))}</p></div>',
        open_standards("Rubric and evidence", "info"), "</header>", tabs,
        '<nav class="section-nav" aria-label="Report sections"><div class="nav-links">',
        "".join(f'<a href="#{anchor}">{label}</a>' for anchor, label in nav),
        '</div><button type="button" data-expand aria-expanded="false">Expand evidence</button></nav>',
        overview(r, profiles, accepted, records, md=False),
        intro_section(r["intro"], accepted, rubric), body_section(r["body"], records),
        '<details class="audit" id="audit"><summary>Technical audit and receipts</summary>', audit(r), "</details>", panel_html, "</main>",
        standards(profiles, accepted, rubric=rubric, legacy="aggregation" not in r["intro"],
                  protocol=r.get("intro_protocol")), '<script type="text/javascript">',
        (ASSETS / "report.js").read_text(encoding="utf-8"), script, "</script>",
        '<script type="application/json" id="reader-data">', reader_index(r, profiles, records), "</script>",
        '<script type="text/javascript">(() => {\n"use strict";\n',
        ui("index.js"), ui("overview.js"), ui("manuscript.js"), ui("navigation.js"),
        "})();</script></body></html>\n",
    ])


def save(report, out, *, source=None, pdf=None, language=None):
    """Write the original data and optionally typeset the HTML from matching local files."""
    out = Path(out)
    view = layout(report, language)
    files = {
        "report.json": json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        "report.md": _markdown(*view),
        "report.html": _html(*view, source=source, pdf=pdf),
    }
    for name, raw in files.items():
        write_bytes(out / name, raw.encode("utf-8"))
