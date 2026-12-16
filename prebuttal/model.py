"""Versioned author-report contract and source evidence checks."""

import hashlib
import json
import math
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from .aggregation import MIN_VALID_INTRO_RUNS, summarize
from .sentences import protect_math, sentence_ends

SCHEMA_PATH = Path(__file__).with_name("report.schema.json")
SCHEMA_VERSION = "1.3.0"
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


def sha(text):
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
    _SCHEMA.validate(report)
    a = report["intro"]
    if a["status"] == "ready":
        summed = sum(item["score"] for item in a["items"].values())
        if not math.isclose(a["total"], summed, rel_tol=0, abs_tol=0.001):
            raise ValueError("The introduction score does not equal the sum of the four dimensions.")
    if report["schema_version"] in ("1.2.0", SCHEMA_VERSION):
        check_aggregation(a)
    if (report["mode"] == "intro") != (report["body"]["status"] == "not_requested"):
        raise ValueError("The body status does not match the review mode.")
    return report


def check_aggregation(intro):
    agg = intro["aggregation"]
    mask = [v is not None for v in agg["run_totals"]]
    if sum(mask) != agg["valid_runs"] or (sum(mask) >= MIN_VALID_INTRO_RUNS) != (intro["status"] == "ready"):
        raise ValueError("The valid read count is inconsistent with the score status.")
    if intro["status"] == "withheld":
        return
    items = intro["items"]
    by_run = list(zip(*(items[d]["run_scores"] for d in INTRO)))
    if any(any((v is not None) != valid for v in row) for row, valid in zip(by_run, mask)):
        raise ValueError("Valid reads differ across introduction dimensions.")
    summary, total, stats = summarize([r if ok else None for r, ok in zip(by_run, mask)], INTRO)
    if any(agg[k] != value for k, value in summary.items()) or total != intro["total"]:
        raise ValueError("The aggregate score does not match the individual reads.")
    if any(items[d][k] != value for d in INTRO for k, value in stats[d].items()):
        raise ValueError("The dimension scores do not match the individual reads.")
    for item in items.values():
        if "read_evidence" not in item:
            continue
        for score, entry in zip(item["run_scores"], item["read_evidence"], strict=True):
            if (score is None) != (entry is None):
                raise ValueError("Read evidence must match the valid score slots.")
            if entry and bool(score % 1) != bool(entry["half_step"].strip()):
                raise ValueError("The half-point explanation does not match the read score.")
        representative = item["read_evidence"][agg["medoid_run"] - 1]
        if representative["claim"] != intro["claim"] or any(
            representative[k] != item[k] for k in ("reservation", "citations")
        ):
            raise ValueError("Read evidence does not match the representative read.")


class EvidenceError(ValueError):
    """An answer did not identify unique evidence in the actual manuscript."""


CONTEXT_LIMIT = 400
REDACTION = re.compile(r"\[redacted\]|\[URL\]")
MARKER_WIDTH = len("[redacted]")


def substantive_claim(quote):
    """Require visible words in a masked claim, without reconstructing missing text."""
    visible = REDACTION.sub(" ", quote)
    words = re.findall(r"[^\W\d_]+", visible)
    return (
        len(re.findall(r"[\u3400-\u9fff]", visible)) >= 6
        or (len(words) >= 3 and sum(map(len, words)) >= 12)
    )


def sentence_span(text, start, end):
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


def citation_context(text, start, end):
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


def quote_preview(text, limit=120):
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
    def __init__(self):
        self.text_count = 0
        self.errors = []
        self.context_notes = []

    def extend(self, other):
        self.text_count += other.text_count
        self.errors.extend(other.errors)
        self.context_notes.extend(other.context_notes)

    def fail(self, message):
        self.errors.append(message)
        raise EvidenceError(message)

    def raise_issues(self, since, scope):
        issues = self.errors[since:]
        if issues:
            count = len(issues)
            noun = "citation" if count == 1 else "citations"
            raise EvidenceError(f"{scope} verification failed for {count} {noun}.\n" + "\n".join(issues))

    def locate(
        self, blocks, block_id, quote, *, expand=False, allow_redacted_block=False, claim=False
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
            quote = text[start:end]
        if masked_claim:
            self.context_notes.append(
                f"Claim in {block_id} matches the screened text exactly. "
                "Only the words visible around redaction markers can support the claim."
            )
        self.text_count += 1
        return {
            "block": block_id,
            "kind": "text",
            "quote": quote,
            "source_sha256": sha(text),
            "start": start,
            "end": end,
            **citation_context(text, start, end),
        }

    def result(self):
        return {
            "text_verified": self.text_count,
            "figure_verified": 0,
            "failed": len(self.errors),
            "issues": self.errors,
        }
