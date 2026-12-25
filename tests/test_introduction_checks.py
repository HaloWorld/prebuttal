"""Only relax format checks when the author review can verify the source."""

import json
from unittest.mock import patch

import pytest
from author_cases import INTRO_TEXT, PAPER, answers, fake_transport

from prebuttal import introduction, review, rubric
from prebuttal.model import Evidence, EvidenceError, sha
from prebuttal.reader import Unavailable
from prebuttal.review import intro_result, selected_citations, targets_result
from prebuttal.source import prepare


@pytest.mark.parametrize("note", [
    "We have a control. Transfer remains untested.",
    "A control is present. Fig. 2 measures a gain of 1.5 points. Transfer remains untested.",
    "已有对照。缺少迁移证据。",
    "已有对照！增量明确。能否迁移？",
])
def test_author_accepts_short_half_point_explanations_without_changing_scores(note):
    source = prepare(PAPER, "intro")
    answer = answers()["v1"]
    answer["judgments"]["support"].update(level=2.5, half_step_zh=note)
    result = intro_result(source, source.intro, answer, Evidence())
    assert result["total"] == 8.5
    assert result["items"]["support"]["score"] == 2.5


@pytest.mark.parametrize(("level", "note"), [
    (2.5, ""), (1.5, "  "), (0.5, "！？..."), (2, "Extra note."),
    (3.5, "A. B. C. D."), (1.5, "甲。乙。丙。丁。"), (1.5, "x" * 601),
])
def test_invalid_half_point_explanations_still_fail(level, note):
    source = prepare(PAPER, "intro")
    answer = answers()["v1"]
    answer["judgments"]["support"].update(level=level, half_step_zh=note)
    with pytest.raises(Unavailable, match="half-point"):
        intro_result(source, source.intro, answer, Evidence())


def test_frozen_v1_still_checks_single_sentence_and_global_uniqueness():
    quote = prepare(PAPER, "intro").intro["I0001"]
    answer = answers()["v1"]
    del answer["paper_type"], answer["revisions"]
    for dim, item in answer["judgments"].items():
        item.pop("excerpt_ids")
        answer["judgments"][dim] = {"quotes": [quote], **item}
    support = answer["judgments"]["support"]
    support.update(level=2.5, half_step_zh="有匹配对照，缺少迁移证据。")
    assert rubric.accepts(INTRO_TEXT, answer)
    assert not rubric.accepts(INTRO_TEXT + " " + quote, answer)
    support.update(half_step_zh="有匹配对照。缺少迁移证据。")
    assert not rubric.accepts(INTRO_TEXT, answer)


def test_identical_complete_passages_are_distinguished_by_id_only_for_scoring(tmp_path):
    first = prepare(PAPER, "intro").intro["I0001"]
    paper = dict(PAPER, introduction=INTRO_TEXT + " " + first)
    replies = answers()
    replies["v1"]["judgments"]["support"]["excerpt_ids"] = [3, 1]
    replies["v1"]["support_roles"] = {"scope": [1], "results": [2]}
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(replies, [])):
        result = review(paper, mode="full", transport="batch", cache=tmp_path)
    assert result["intro"]["aggregation"]["valid_runs"] == 4
    citations = introduction(result)["items"]["support"]["citations"]
    assert [c["block"] for c in citations] == ["I0003", "I0001"]
    for c in citations:
        assert (c["quote"], c["source_sha256"], c["start"], c["end"]) == (
            first, sha(first), 0, len(first)
        )
    # The independent claim reader selected a free quotation with identical context.
    assert result["body"]["status"] == "withheld"
    assert "also found" in result["body"]["reason"].lower()
    source = prepare(paper, "intro")
    for ids in ([1, 1], [999], []):
        with pytest.raises(EvidenceError):
            selected_citations(source, source.intro, ids, Evidence())
    replies["v1"]["support_roles"]["results"] = [3]
    with pytest.raises(Unavailable, match="claim scope"):
        intro_result(source, source.intro, replies["v1"], Evidence())


@pytest.mark.parametrize(("masked", "private"), [
    ("We compare speech quality with the data at [URL]", "https://example.org/private"),
    ("We compare speech quality with [redacted]", "Example Institute"),
    ("我们使用[redacted]的录音评估音质", "示例单位"),
])
def test_masked_claim_preserves_exact_offsets_and_replays_without_new_requests(tmp_path, masked, private):
    text = "Study — " + masked + "."
    raw = text.replace("[URL]", private).replace("[redacted]", private)
    paper = dict(PAPER, introduction=raw + " " + INTRO_TEXT,
                 known_identities=[] if private.startswith("https") else [private])
    replies, calls = answers(), []
    replies["claims"]["claims"][0]["quote"] = masked
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(replies, calls)):
        result = review(paper, mode="full", transport="batch", cache=tmp_path)
    assert result["body"]["status"] == "ready"
    assert result["quality"]["citations"]["failed"] == 0
    assert len(calls) == 6 and calls[-1][1]["claims"] == replies["claims"]["claims"]
    assert private not in json.dumps([result, calls], ensure_ascii=False)
    cite = result["body"]["targets"][0]["citation"]
    assert cite["quote"] == text[cite["start"]:cite["end"]] == masked
    assert cite["source_sha256"] == sha(text)
    assert any("redaction" in s for s in result["quality"]["body"]["notes"])
    replay = review(paper, mode="full", cache=tmp_path, offline=True)
    assert replay["body"] == result["body"] and replay["quality"]["billing"]["new_usd"] == "0"


@pytest.mark.parametrize("quote", [
    "[URL]", "See [URL]", "[redacted] [URL]", "URL", "URL] for the recording data at [URL]",
    "[URL] for the wrong data", "the recording data at [URL",
])
def test_marker_only_partial_or_changed_claim_is_not_evidence(quote):
    text = "See [URL] for the recording data at [URL] and [redacted] [URL]."
    source = prepare({"introduction": text}, "intro")
    reply = answers()["claims"]
    reply["claims"][0]["quote"] = quote
    with pytest.raises(EvidenceError):
        targets_result(source, source.intro, reply, Evidence())


def test_nonunique_masked_claim_and_masked_body_quote_still_fail():
    quote = "We compare both groups at [URL]"
    reply = answers()["claims"]
    reply["claims"][0]["quote"] = quote
    for separator in (" and ", ". "):
        source = prepare({"introduction": quote + separator + quote + "."}, "intro")
        with pytest.raises(EvidenceError):
            targets_result(source, source.intro, reply, Evidence())
    with pytest.raises(EvidenceError, match="redaction marker"):
        Evidence().locate({"B0001": quote}, "B0001", quote, expand=True)


@pytest.mark.parametrize("quote", [
    "[redacted] for scoring", "URL] for the comparison in [redacted]",
    "[URL] for the comparison in [redact", "[URL] for the comparison in [URL]",
])
def test_invalid_claim_stops_before_body_request_without_losing_intro(tmp_path, quote):
    text = "We use [URL] for the comparison in [redacted] for scoring."
    paper = dict(PAPER, introduction=text)
    replies, requests = answers(), []
    replies["claims"]["claims"][0]["quote"] = quote
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(replies, requests)):
        report = review(paper, mode="full", transport="batch", cache=tmp_path)
    assert report["intro"]["status"] == "ready"
    assert report["body"]["status"] == "withheld"
    assert report["quality"]["citations"]["failed"] == 1
    assert [stage for stage, _ in requests] == ["v1"] * 4 + ["claims"]
