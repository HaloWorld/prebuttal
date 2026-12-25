"""Synthetic input and deterministic provider replies for source and wheel tests."""

import io
import json
from copy import deepcopy
from typing import TypedDict

from jsonschema import Draft202012Validator
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from prebuttal.model import AXES, INTRO


class Manuscript(TypedDict):
    introduction: str
    body: list[dict[str, str]]


INTRO_TEXT = "We present a listening test for speech quality under unseen recording conditions. Matched judgments are compared with the strongest existing speech metric."
PAPER: Manuscript = {
    "introduction": INTRO_TEXT,
    "body": [
        {
            "section": "Methods",
            "text": "A matched budget controls the total number of evaluations for each comparator.",
        },
        {
            "section": "Results",
            "text": "The broad transfer claim was tested on a single recording environment.",
        },
        {
            "section": "Discussion",
            "text": "Seed variation is described in a separate supplementary document.",
        },
    ],
}


def answers():
    one = {
        "excerpt_ids": [1],
        "reason_zh": "The introduction specifies the subject and measurement.",
        "half_step_zh": "",
        "level": 2,
    }
    v1 = {
        "main_claim_zh": "Listeners can verify the results independently.",
        "listed_order_tiebreak": False,
        "recognized": False,
        "unusable": False,
        "exclusion_reason_zh": "",
        "reservations_zh": dict.fromkeys(INTRO, "The measurement scope remains unclear."),
        "judgments": {k: deepcopy(one) for k in INTRO},
        "support_roles": {"scope": [1], "results": [1]},
        "paper_type": "resource",
        "revisions": dict.fromkeys(INTRO, "State the recording conditions and the baseline metric."),
    }
    claims = {
        "status": "ready",
        "claims": [
            {
                "claim": "The comparison spans recording environments.",
                "block": "I0001",
                "quote": "listening test for speech quality",
            }
        ],
    }
    seq = [
        ("high", "B0002", "tested on a single recording environment"),
        ("minor", "B0001", "A matched budget"),
        ("clear", "B0001", "for each comparator"),
        ("external", "B0003", "in a separate supplementary document"),
    ]
    body = {
        "status": "ready",
        "items": {
            a: [
                {
                    "level": v,
                    "question": "Which conditions does the claim cover?",
                    "action": "Check the conditions defined in the manuscript.",
                    "references": [{"block": b, "quote": q}],
                }
            ]
            for a, (v, b, q) in zip(AXES, seq, strict=True)
        },
    }
    return {"v1": v1, "claims": claims, "risks": body}


def fake_transport(replies, requests):
    def record(req):
        wire = req["body"]
        stage = wire["text"]["format"]["name"].removeprefix("publication_")
        requests.append((stage, json.loads(wire["input"][1]["content"])))
        assert (
            wire["model"] == "gpt-6.2-sol"
            and wire["reasoning"] == {"effort": "medium"}
            and req["url"] == "/v1/responses"
        )
        Draft202012Validator(wire["text"]["format"]["schema"]).validate(replies[stage])
        key = req["custom_id"]
        return {
            "fingerprint": key,
            "model": wire["model"],
            "route": "Batch",
            "response_id": "resp_" + key,
            "status": "completed",
            "usage": {
                "input_tokens": 100,
                "output_tokens": 10,
                "cached_input_tokens": 5,
                "cache_write_tokens": 0,
            },
            "answer": replies[stage],
        }

    def run(batch, cache):
        return {row["custom_id"]: record(row) for row in batch}

    return run


TRANSFER = (
    "We test whether listener preferences transfer across rooms. "
    "Listeners preferred the new system in two quiet rooms. "
    "We did not test noisy rooms."
)


def transfer_batch(rows, cache):
    """Two equally low scores cite different limitations of the same experiment."""
    readings = [
        (3.5, [1, 2], "Preferences transfer between the two rooms.",
         "Both rooms show the same preference.", "The size of the effect is unclear.",
         "The effect repeats, but its size is missing."),
        (2.5, [2, 3], "Preferences transfer to noisy rooms.",
         "Both tests used quiet rooms.", "Noisy rooms were excluded.",
         "The result repeats only under quiet conditions."),
        (3, [1, 2, 3], "Preferences transfer across quiet rooms.",
         "The result covers both quiet rooms.", "The opening claim leaves room noise unspecified.", ""),
        (2.5, [1, 2], "Preferences transfer across rooms in general.",
         "The test covers two rooms.", "Two rooms give limited coverage.",
         "The comparison is direct but narrow."),
    ]
    records = {}
    for row in rows:
        slot = int(row["custom_id"].partition("#r")[2] or 1)
        score, ids, claim, reason, concern, half = readings[slot - 1]
        replies = answers()
        reply = replies["v1"]
        reply["main_claim_zh"] = claim
        reply["judgments"]["support"].update(
            level=score, excerpt_ids=ids, reason_zh=reason, half_step_zh=half
        )
        reply["support_roles"]["results"] = [2 if 1 in ids else 1]
        reply["reservations_zh"]["support"] = concern
        reply["revisions"]["support"] = "Limit the transfer claim to the two quiet rooms tested."
        if slot in (1, 3):
            reply["judgments"]["advance"].update(
                level=2.5, half_step_zh="The change is measurable but the comparison is narrow."
            )
        records.update(fake_transport(replies, [])([row], cache))
    return records


def pdf_bytes(lines):
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    face = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): face})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        (
            "BT /F1 11 Tf 12 TL 45 745 Td "
            + " ".join(f"({line}) Tj T*" for line in lines)
            + " ET"
        ).encode()
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_metadata({"/Author": "Nina Example"})
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()
