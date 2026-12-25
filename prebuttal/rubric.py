"""Frozen V1 model instructions and acceptance rules. Reports read rubric.en.md separately."""

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from .sentences import protect_math, sentence_ends

STANDARD = Path(__file__).with_name("standards") / "v1"
RUBRIC = STANDARD / "rubric.md"  # Preserve the Chinese text in historical and current requests.
_scoring = json.loads((STANDARD / "scoring.json").read_bytes())
SAFE = _scoring["evidence_scope"]
SCORER = _scoring["scorer"]
SCORE_SCHEMA = _scoring["score_schema"]
ITEM = SCORE_SCHEMA["properties"]["judgments"]["properties"]["advance"]
_validator = Draft202012Validator(SCORE_SCHEMA)


def _half_step(note, indexed):
    if not indexed:
        # Preserve the exact historical test for the unnumbered V1 answer.
        sentences = [s for s in re.split(r"[。！？!?]+", note) if s.strip(' ”’"')]
        return len(sentences) == 1
    if len(note) > 600:
        return False
    start = count = 0
    for end in (*sentence_ends(protect_math(note)), len(note)):
        if any(c.isalnum() for c in note[start:end]):
            count += 1
        start = end
    return 1 <= count <= 3


def accepts(text, answer, *, verified_excerpts=False):
    """Default to frozen V1. Author reviews have already verified numbered spans."""
    if not _validator.is_valid(answer) or answer["recognized"] or answer["unusable"]:
        return False
    if not answer["main_claim_zh"].strip() or list(answer).index(
        "reservations_zh"
    ) > list(answer).index("judgments"):
        return False
    for dim, item in answer["judgments"].items():
        if (
            not answer["reservations_zh"][dim].strip()
            or not item["reason_zh"].strip()
            or tuple(item) != tuple(ITEM["properties"])
        ):
            return False
        for quote in item["quotes"]:
            start = text.find(quote)
            if not quote.strip() or start < 0:
                return False
            if not verified_excerpts and text.find(quote, start + 1) >= 0:
                return False
        note = item["half_step_zh"].strip()
        if int(2 * item["level"]) % 2:
            if not _half_step(note, verified_excerpts):
                return False
        elif note:
            return False
    support = answer["judgments"]["support"]
    roles = answer["support_roles"]
    return bool(roles["scope"] and (roles["results"] or support["level"] < 2)) and all(
        len(v) == len(set(v)) and all(1 <= i <= len(support["quotes"]) for i in v)
        for v in roles.values()
    )
