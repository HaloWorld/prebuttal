"""Synthetic, offline cases shared by source and installed-package checks."""

import json

from author_cases import INTRO_TEXT, PAPER, answers, fake_transport

PARAGRAPHS = [
    INTRO_TEXT,
    "We balance the panel across sites. Each listener rates the same pairs.",
    "Each site contributes the same number of listeners. The ratings are blinded.",
    "The listener hears one recording at a time. We report a transfer rate for unseen conditions.",
    "The transfer rate measures agreement across microphones, with room acoustics held fixed.",
]
DRAFT = {**PAPER, "introduction": "\n\n".join(PARAGRAPHS)}


def observation(key, quote, thought, *related):
    return {"id": key, "quote": quote, "thought": thought, "related_to": list(related)}


def change(key, quote, thought, kind="resolved"):
    return {"target": key, "quote": quote, "thought": thought, "kind": kind}


def note(understanding="I follow the comparison.", *, questions=(), assumptions=(), changes=()):
    return dict(status="ready", understanding=understanding, questions=list(questions),
                assumptions=list(assumptions), changes=list(changes))


def ref(block, quote):
    return {"block": block, "quote": quote}


def readings():
    return [
        note("Listeners compare recordings.", questions=[
            observation("P01-Q1", "unseen recording conditions", "Does the test cover unfamiliar rooms?")
        ]),
        note("The test uses several sites.", assumptions=[
            observation("P02-A1", "balance the panel", "I assumed equal numbers of judgments per site.")
        ]),
        note("The panel sizes match.", changes=[
            change("P02-A1", "the same number of listeners", "The unit of balance is a person.", "corrected")
        ]),
        note("The study reports transfer.", questions=[
            observation("P04-Q1", "transfer rate", "Which part of the recording setup changes?", "P01-Q1")
        ]),
        note("They vary the microphones.", changes=[
            change("P04-Q1", "agreement across microphones", "The variation is between microphones.")
        ]),
    ]


def editorial(*annotations):
    return {"status": "ready", "annotations": list(annotations)}


def findings():
    return editorial(
        dict(
            sources=["P01-Q1"], title="What counts as an unseen condition?",
            first_mention=ref("P01", "unseen recording conditions"),
            first_needed=ref("P01", "unseen recording conditions"),
            explanation=ref("B0002", "tested on a single recording environment"),
            assessment="The experiment covers one environment. The opening leaves the range of rooms unclear.",
            action="State how many environments the test covers.",
            edit_range="under unseen recording conditions",
            replacement="under unseen recording conditions in a single recording environment",
        ),
        dict(
            sources=["P04-Q1"], title="What transfers between recordings?",
            first_mention=ref("P04", "transfer rate"),
            first_needed=ref("P04", "transfer rate"),
            explanation=ref("P05", "agreement across microphones"),
            assessment="Changing microphones and changing rooms would test different kinds of transfer.",
            action="Name the varying device at first use.",
            edit_range="a transfer rate for unseen conditions",
            replacement="a transfer rate across microphones for unseen conditions",
        ),
    )


def first_batch(notes=None, review=None, requests=None):
    """Run the real request builder, schema checks, cache and accounting."""
    replies = answers()
    notes = readings() if notes is None else notes
    replies["editorial"] = findings() if review is None else review

    def run(rows, cache):
        results = {}
        for row in rows:
            if requests is not None:
                requests.append(row)
            wire = row["body"]
            if wire["text"]["format"]["name"] == "publication_first_read":
                turns = json.loads(wire["input"][1]["content"])["turns"]
                replies["first_read"] = notes[len(turns) // 2]
            results.update(fake_transport(replies, [])([row], cache))
        return results

    return run
