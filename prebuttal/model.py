"""Versioned author-report contract and source evidence checks."""

import hashlib
import json
import math
import re
from pathlib import Path
from typing import NoReturn, TypedDict

from jsonschema import Draft202012Validator

from .aggregation import MIN_VALID_INTRO_RUNS, summarize
from .sentences import protect_math, sentence_ends

SCHEMA_PATH = Path(__file__).with_name("report.schema.json")
SCHEMA_VERSION = "2.1.0"
CODEX_SCHEMA_VERSION = "2.2.0"
FIRST_READ_SCHEMA_VERSION = "2.4.0"
INTRO_PROTOCOL = "en-v1"
REPLAY_PROTOCOLS = (INTRO_PROTOCOL, "v1-author", "v1")
_SCHEMA = Draft202012Validator(
    json.loads(SCHEMA_PATH.read_bytes()),
    format_checker=Draft202012Validator.FORMAT_CHECKER,
)
INTRO = {
    "advance": "Advance over prior work",
    "mechanism": "How the mechanism works",
    "support": "Evidence for the claim",
    "leverage": "Significance and impact",
}
AXES = {
    "robustness": "Robustness and ablations",
    "rigor": "Rigor of the argument or design",
    "comparators_cost": "Fair comparisons and hidden costs",
    "promise_match": "Evidence for the stated claims",
}
LEVELS = {
    "high": "High risk (could undermine the central claim)",
    "minor": "Minor issue (clarify the text or correct a typo)",
    "clear": "No clear gap",
    "external": "Details outside the main text",
}
TYPES = ("method", "theory", "resource", "empirical", "unknown")
TIP = "For ②, explain how the evaluation distinguishes competing explanations, which assumptions the theorem needs, or how the observations rule out confounders. Avoid inventing a mechanism to raise the score."


class ReadItem(TypedDict):
    score: float
    passages: list[int]
    reservation: str
    revision: str
    reason: str
    half_step: str


class Reading(TypedDict):
    claim: str
    items: dict[str, ReadItem]
    support_roles: dict[str, list[int]]


class Passage(TypedDict):
    """One verified span in a screened introduction block."""

    block: str
    text: str
    start: int
    end: int
    source_sha256: str


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def validate(report):
    report_view(report)
    return report


def report_view(report):
    """Check the stored contract, then expose one shared view to both renderers."""
    _SCHEMA.validate(report)
    if (report["mode"] == "intro") != (report["body"]["status"] == "not_requested"):
        raise ValueError("The body status does not match the review mode.")
    if "feedback" in report:
        from .feedback import verify_feedback

        verify_feedback(report)
    if "first_read" in report:
        from .first_read import verify_first_read

        verify_first_read(report)
    return {**report, "intro": introduction(report)}


def introduction(report):
    """Resolve the representative claim and dimension evidence for any report version."""
    intro = report["intro"]
    if "aggregation" not in intro:
        if intro["status"] == "ready":
            summed = sum(item["score"] for item in intro["items"].values())
            if not math.isclose(intro["total"], summed, rel_tol=0, abs_tol=0.001):
                raise ValueError("The introduction score does not equal the sum of the four dimensions.")
        return intro
    agg = intro["aggregation"]
    mask = [v is not None for v in agg["run_totals"]]
    if sum(mask) != agg["valid_runs"] or (sum(mask) >= MIN_VALID_INTRO_RUNS) != (intro["status"] == "ready"):
        raise ValueError("The valid read count is inconsistent with the score status.")
    if intro["status"] == "withheld":
        return {**intro, "items": None, "claim": ""}
    if "reads" in intro:
        rows = [[read["items"][d]["score"] for d in INTRO] if read else None for read in intro["reads"]]
    else:
        by_run = zip(*(intro["items"][d]["run_scores"] for d in INTRO), strict=True)
        rows = []
        for row, valid in zip(by_run, mask, strict=True):
            if any((v is not None) != valid for v in row):
                raise ValueError("Valid reads differ across introduction dimensions.")
            rows.append(row if valid else None)
    summary, total, stats = summarize(rows, INTRO)
    if any(agg[k] != value for k, value in summary.items()) or total != intro["total"]:
        raise ValueError("The aggregate score does not match the individual reads.")
    representative = summary["medoid_run"] - 1
    if "reads" in intro:
        return resolve_reads(intro, stats, representative)
    for dim, item in intro["items"].items():
        if any(item[k] != value for k, value in stats[dim].items()):
            raise ValueError("The dimension scores do not match the individual reads.")
        if "read_evidence" in item:
            for score, entry in zip(item["run_scores"], item["read_evidence"], strict=True):
                if (score is None) != (entry is None):
                    raise ValueError("Read evidence must match the valid score slots.")
                if entry and bool(score % 1) != bool(entry["half_step"].strip()):
                    raise ValueError("The half-point explanation does not match the read score.")
            main = item["read_evidence"][representative]
            if main["claim"] != intro["claim"] or any(main[k] != item[k] for k in ("reservation", "citations")):
                raise ValueError("Read evidence does not match the representative read.")
    return intro


def resolve_reads(intro, items, representative: int):
    """V2 stores each read once. Only the rendered view repeats the selected advice."""
    meta = {k: v for k, v in intro.items() if k not in ("reads", "passages")}
    agg = intro["aggregation"]
    for read, issue, check in zip(intro["reads"], agg["run_issues"], agg["citation_checks"], strict=True):
        if (read is None) != (issue is not None):
            raise ValueError("Missing reads must match the reported failures.")
        if read and (check["failed"] or check["verified"] != sum(len(v["passages"]) for v in read["items"].values())):
            raise ValueError("Citation counts do not match the saved read.")
    passages = [text_citation(**p) for p in intro["passages"]]
    sources = {(c["block"], c["source_sha256"]) for c in passages}
    if len(sources) != len({block for block, _ in sources}):
        raise ValueError("An introduction block has conflicting text.")
    spans = {(c["block"], c["start"], c["end"]) for c in passages}
    if len(spans) != len(passages):
        raise ValueError("A saved passage occurs twice.")
    used = set()
    for dim, stats in items.items():
        evidence = []
        for index, read in enumerate(intro["reads"]):
            if read is None:
                evidence.append(None)
                continue
            item = read["items"][dim]
            indices = item["passages"]
            if any(type(i) is not int or not 1 <= i <= len(passages) for i in indices):
                raise ValueError("A read refers to an unknown passage.")
            used.update(indices)
            if bool(item["score"] % 1) != bool(item["half_step"].strip()):
                raise ValueError("The half-point explanation does not match the read score.")
            entry = {
                "claim": read["claim"],
                "citations": [passages[i - 1] for i in indices],
                **{k: item[k] for k in ("reason", "half_step", "reservation", "revision")},
            }
            if dim == "support":
                roles = read["support_roles"]
                invalid = any(type(i) is not int or not 1 <= i <= len(indices) for group in roles.values() for i in group)
                if invalid or (item["score"] >= 2 and not roles["results"]):
                    raise ValueError("The claim or result does not have a matching citation.")
                entry["support_roles"] = roles
            if index == representative:
                stats.update({k: entry[k] for k in ("revision", "reservation", "citations")})
            evidence.append(entry)
        stats["read_evidence"] = evidence
    if len(used) != len(passages):
        raise ValueError("A saved passage has no corresponding read.")
    return {**meta, "claim": intro["reads"][representative]["claim"], "items": items}


class EvidenceError(ValueError):
    """An answer did not identify unique evidence in the actual manuscript."""


CONTEXT_LIMIT = 400
REDACTION = re.compile(r"\[redacted\]|\[URL\]")
MARKER_WIDTH = len("[redacted]")


def substantive_claim(quote: str) -> bool:
    """Require visible words in a masked claim, without reconstructing missing text."""
    visible = REDACTION.sub(" ", quote)
    words = re.findall(r"[^\W\d_]+", visible)
    return (
        len(re.findall(r"[\u3400-\u9fff]", visible)) >= 6
        or (len(words) >= 3 and sum(map(len, words)) >= 12)
    )


def sentence_span(text: str, start: int, end: int) -> tuple[int, int]:
    left, right = 0, len(text)
    for boundary in sentence_ends(protect_math(text)):
        if boundary <= start:
            left = boundary
        if boundary >= end:
            right = boundary
            break
    while left < start and text[left].isspace():
        left += 1
    while right > end and text[right - 1].isspace():
        right -= 1
    return left, right


def text_citation(block: str, text: str, start: int, end: int, source_sha256: str | None = None):
    """Derive the quote and preview from the same block on first use and on replay."""
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
        raise ValueError("A passage falls outside its source.")
    digest = sha(text)
    if source_sha256 is not None and digest != source_sha256:
        raise ValueError("The saved passage does not match its source hash.")
    return {
        "block": block, "kind": "text", "quote": text[start:end],
        "source_sha256": digest, "start": start, "end": end,
        **citation_context(text, start, end),
    }


def citation_context(text: str, start: int, end: int):
    """Find the surrounding sentence(s) without changing the verified source span."""
    left, right = sentence_span(text, start, end)

    prefix = suffix = ""
    if right - left > CONTEXT_LIMIT:
        # Center on the hit, shifting to use spare room at either sentence edge.
        window = max(left, min((start + end - CONTEXT_LIMIT) // 2, right - CONTEXT_LIMIT))
        stop = window + CONTEXT_LIMIT
        prefix = "…" if window > left else ""
        suffix = "…" if stop < right else ""
        left, right = window + len(prefix), stop - len(suffix)
    return {
        "context": prefix + text[left:right] + suffix,
        "quote_start_in_context": len(prefix) + max(start, left) - left,
        "quote_end_in_context": len(prefix) + min(end, right) - left,
    }


def quote_preview(text: object, limit: int = 120) -> str:
    line = "".join(c for c in " ".join(str(text).split()) if c.isprintable())
    return line if len(line) <= limit else line[:limit - 1] + "…"


def block_list(blocks):
    shown = ", ".join(blocks[:5])
    return shown if len(blocks) <= 5 else f"{shown} ({len(blocks)} blocks in total)"


def restore_line_breaks(blocks, block_id, quote):
    """Recover a single exact source span when a reader joined wrapped lines."""
    text = blocks[block_id]
    if "\n" not in text or " " not in quote or quote != quote.strip():
        return None
    # A one-for-one replacement preserves offsets and word boundaries. Do not
    # choose between multiple matches, even if they overlap or wrap differently.
    flat = text.replace("\n", " ")
    needle = quote.replace("\n", " ")
    start = flat.find(needle)
    if start < 0 or flat.find(needle, start + 1) >= 0:
        return None
    if any(needle in other.replace("\n", " ") for k, other in blocks.items() if k != block_id):
        return None
    return text[start:start + len(quote)]


def distinct_span(text, start, end, alternatives):
    """Extend an already identified occurrence using verbatim, unmasked source only."""
    left = max(0, start - CONTEXT_LIMIT)
    right = min(len(text), end + CONTEXT_LIMIT)
    for marker in REDACTION.finditer(text):
        if marker.end() <= start:
            left = max(left, marker.end())
        elif marker.start() >= end:
            right = min(right, marker.start())
            break
        else:
            return None

    sentence = sentence_span(text, start, end)
    spans = [sentence]
    # An identical sentence may need its preceding or following words to distinguish it.
    for margin in (24, 80, CONTEXT_LIMIT):
        a, b = max(left, start - margin), min(right, end + margin)
        spans.extend(((a, end), (start, b), (a, b)))
    for a, b in spans:
        if left <= a and b <= right:
            while a < start and text[a].isspace():
                a += 1
            while b > end and text[b - 1].isspace():
                b -= 1
            candidate = text[a:b]
            if all(candidate not in other for other in alternatives):
                return a, b
    return None


class Evidence:
    def __init__(self) -> None:
        self.text_count = 0
        self.errors: list[str] = []
        self.context_notes: list[str] = []

    def extend(self, other: "Evidence") -> None:
        self.text_count += other.text_count
        self.errors.extend(other.errors)
        self.context_notes.extend(other.context_notes)

    def fail(self, message: str) -> NoReturn:
        self.errors.append(message)
        raise EvidenceError(message)

    def raise_issues(self, since: int, scope: str) -> None:
        issues = self.errors[since:]
        if issues:
            count = len(issues)
            noun = "citation" if count == 1 else "citations"
            raise EvidenceError(f"{scope} verification failed for {count} {noun}.\n" + "\n".join(issues))

    def locate(
        self, blocks: dict[str, str], block_id: str, quote: str, *,
        expand: bool = False, allow_redacted_block: bool = False, claim: bool = False,
    ):
        if not isinstance(quote, str) or not quote.strip():
            self.fail(f"{quote_preview(block_id)} has an empty quotation.")
        masked_claim = False
        if REDACTION.search(quote):
            intro = re.fullmatch(r"I[0-9]{4,}", block_id)
            whole_intro = (
                intro and allow_redacted_block and not expand and blocks.get(block_id) == quote
                and any(c.isalnum() for c in REDACTION.sub("", quote))
            )
            masked_claim = intro and claim and substantive_claim(quote)
            if not (whole_intro or masked_claim):
                self.fail(f"The quotation in {quote_preview(block_id)} contains a redaction marker.")
        label = f'{quote_preview(block_id)} “{quote_preview(quote)}”'
        if block_id not in blocks:
            self.fail(f"{label} refers to a missing block.")
        text = blocks[block_id]
        restored = None
        if expand and block_id.startswith("B") and quote not in text:
            restored = restore_line_breaks(blocks, block_id, quote)
            if restored:
                quote = restored
        start = text.find(quote)
        others = [k for k, v in blocks.items() if k != block_id and quote in v]
        if start < 0:
            where = f"Found in {block_list(others)}." if others else "No other block contains it either."
            self.fail(f"{label} has no exact match in the cited block. {where}")
        elsewhere = f" Also found in {block_list(others)}." if others else ""
        second = text.find(quote, start + 1)
        if second >= 0:
            self.fail(f"{label} occurs at least twice in this block at character offsets {start} and {second}." + elsewhere)
        end = start + len(quote)
        for marker in REDACTION.finditer(text, max(0, start - MARKER_WIDTH), end + MARKER_WIDTH):
            if marker.start() < start < marker.end() or marker.start() < end < marker.end():
                self.fail(f"The quotation in {quote_preview(block_id)} overlaps a redaction marker.")
        if restored:
            self.context_notes.append(f"{label} matched uniquely after restoring the original line breaks.")
        if others:
            span = None
            if expand:
                span = distinct_span(text, start, end, [blocks[k] for k in others])
            if span is None:
                why = (
                    f" No unique passage without redaction markers within {CONTEXT_LIMIT} characters on either side."
                    if expand else ""
                )
                self.fail(f"{label} occurs once in this block.{elsewhere}{why}")
            start, end = span
            self.context_notes.append(
                f"{label} occurs once in this block and also in {block_list(others)}. "
                "Verified a longer passage from the same block."
            )
        if masked_claim:
            self.context_notes.append(
                f"Claim in {block_id} matches the screened text exactly. "
                "Only the words visible around redaction markers can support the claim."
            )
        self.text_count += 1
        return text_citation(block_id, text, start, end)

    def result(self):
        return {
            "text_verified": self.text_count,
            "figure_verified": 0,
            "failed": len(self.errors),
            "issues": self.errors,
        }
