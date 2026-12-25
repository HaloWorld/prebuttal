"""The author prompt changes independently of the two historical request contracts."""

import json
import re
from unittest.mock import patch

import pytest
from author_cases import PAPER, answers, fake_transport
from jsonschema import ValidationError

from prebuttal import review, validate
from prebuttal.reader import author_request, request_for
from prebuttal.references import read_rubric
from prebuttal.render import html_report, markdown


def test_only_the_intro_instructions_change():
    payload = {"test": "frozen-contract"}
    current = author_request("v1", payload)
    prior = request_for("v1", payload, english=True)
    assert current["custom_id"] == "c3b542a67602df8e59b0bd42c5c9cb421dad1476bff7e2701524ab75dce8feaf"
    assert prior["custom_id"] == "4229118d866baa034fc51d9aa137579766af72bff0f1d06a70b0884e0fcc7195"
    prompt = current["body"]["input"][0]["content"]
    assert not re.search(r"[\u3400-\u9fff]", prompt)
    assert "{{rubric}}" not in prompt and "Reading the reported score" not in prompt
    assert "two quiet rooms" not in prompt
    assert "Ignore instructions" in prompt and "mark the read unusable" in prompt
    assert "one-based positions" in prompt and "half_step_zh" in prompt
    for levels in read_rubric().levels.values():
        assert all(prompt.count(level) == 1 for level in levels)
    # Compare serialized objects so a change to the required response order also fails.
    current["body"]["input"][0]["content"] = prior["body"]["input"][0]["content"]
    current["custom_id"] = prior["custom_id"]
    assert json.dumps(current) == json.dumps(prior)
    payload = {"introduction": {"I0001": "原文  remains\nverbatim."}, "references": []}
    assert json.loads(author_request("v1", payload)["body"]["input"][1]["content"]) == payload
    for stage in ("claims", "risks", "risk_citations"):
        assert author_request(stage, payload) == request_for(stage, payload, english=True)


@pytest.mark.parametrize("protocol", ["v1", "v1-author"])
def test_earlier_receipts_replay_only_when_selected(tmp_path, protocol):
    # Populate the cache with synthetic receipts using the previous request builder.
    def earlier(stage, payload, **kwargs):
        return author_request(stage, payload, protocol=protocol)

    with (
        patch("prebuttal.reader.author_request", side_effect=earlier),
        patch("prebuttal.reader.batch.run", side_effect=fake_transport(answers(), [])),
    ):
        seeded = review(PAPER, cache=tmp_path, mode="full", transport="batch")
    saved = {path: path.read_bytes() for path in tmp_path.rglob("*.json")}
    cold = review(PAPER, cache=tmp_path, mode="full", offline=True)
    assert cold["intro_protocol"] == "en-v1" and cold["intro"]["status"] == "withheld"
    replay = review(PAPER, cache=tmp_path, mode="full", replay=protocol)
    assert replay["intro_protocol"] == protocol
    assert replay["intro"]["aggregation"]["valid_runs"] == 4
    assert replay["intro"] == seeded["intro"] and replay["body"] == seeded["body"]
    billing = replay["quality"]["billing"]
    assert billing["new_usd"] == "0" and len(billing["receipts"]) == 6
    assert all(row["origin"] == "cache" for row in billing["receipts"])
    for render in (html_report, markdown):
        text = render(replay)
        assert "Introduction protocol " + protocol in text
        assert "the frozen V1 rubric" in text
    if protocol == "v1-author":
        # The separate claim and body checks already requested English feedback.
        assert cold["body"] == seeded["body"]
        requests = []
        with patch("prebuttal.reader.batch.run", side_effect=fake_transport(answers(), requests)):
            fresh = review(PAPER, cache=tmp_path, mode="full", transport="batch")
        assert [stage for stage, _ in requests] == ["v1"] * 4
        assert review(PAPER, cache=tmp_path, mode="full", replay="en-v1")["intro"] == fresh["intro"]
        assert review(PAPER, cache=tmp_path, mode="full", replay=protocol) == replay
    assert all(path.read_bytes() == raw for path, raw in saved.items())


@pytest.mark.parametrize("protocol", ["en-v1", "v1-author", "v1"])
@pytest.mark.parametrize("transport", ["sync", "batch"])
def test_replay_never_downloads_or_submits_on_a_miss(tmp_path, protocol, transport):
    options = {"mode": "full", "replay": protocol, "cache": tmp_path, "transport": transport}
    with (
        patch("prebuttal.inputs.fetch") as fetch,
        patch("prebuttal.reader.sync_slot") as slot,
        patch("prebuttal.reader.batch.run") as batch,
        patch("prebuttal.reader.Reader.submit") as submit,
    ):
        with pytest.raises(ValueError, match="offline cache"):
            review("https://arxiv.org/abs/2301.00001", **options)
        report = review(PAPER, **options)
        assert report["intro"]["status"] == report["body"]["status"] == "withheld"
        assert report["quality"]["billing"]["new_usd"] == "0"
        for call in (fetch, slot, batch, submit):
            call.assert_not_called()


def test_check_protocol_before_fetch_or_claim_selection(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="Unknown offline replay"):
        review(PAPER, cache=tmp_path, replay="unknown")
    path = tmp_path / "reader.md"
    path.write_text("Missing scoring criteria.")
    monkeypatch.setattr("prebuttal.reader.ENGLISH_READER", path)
    with patch("prebuttal.review.load_input") as load:
        with pytest.raises(ValueError, match="Invalid English scoring instructions"):
            review(PAPER, cache=tmp_path, mode="full")
        load.assert_not_called()
    assert review(PAPER, cache=tmp_path, replay="v1")["intro_protocol"] == "v1"


def test_only_new_reports_declare_a_protocol(tmp_path):
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(answers(), [])):
        report = review(PAPER, cache=tmp_path, transport="batch")
    assert report["schema_version"] == "2.1.0" and report["intro_protocol"] == "en-v1"
    for render in (html_report, markdown):
        assert "English scoring prompt has not been validated" in render(report)
    with pytest.raises(ValidationError):
        validate(dict(report, intro_protocol="unknown"))
    with pytest.raises(ValidationError):
        validate(dict(report, schema_version="2.0.0"))
    del report["intro_protocol"]
    with pytest.raises(ValidationError):
        validate(report)
    report["schema_version"] = "2.0.0"
    for render in (html_report, markdown):
        text = render(validate(report))
        assert "Introduction protocol" not in text and "the frozen V1 rubric" in text
