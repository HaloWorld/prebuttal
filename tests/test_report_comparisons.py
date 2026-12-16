"""Author reports distinguish historical single scores and evidence across reads."""

import json
from unittest.mock import patch

import pytest
from jsonschema import Draft202012Validator, ValidationError

from author_cases import PAPER, TRANSFER, answers, transfer_batch
from prebuttal import SCHEMA_PATH, review, validate
from prebuttal.model import sha
from prebuttal.reader import IntroRead
from prebuttal.render import html_report, markdown
from prebuttal.rubric import STANDARD
from prebuttal.source import prepare


@pytest.mark.parametrize(("scores", "total", "shown", "lower", "ties"), [
    ([3, 3, 3, 3], 9, "9", 186, 25),
    ([3, 3, 3, 3.5], 9.125, "9.13", 211, 0),
    ([3, 3, 3.5, 3.5], 9.25, "9.25", 211, 0),
    ([3, 3.5, 3.5, 3.5], 9.375, "9.38", 211, 0),
    ([3.5, 3.5, 3.5, 3.5], 9.5, "9.5", 211, 19),
    ([3, None, 3, 3.5], 9.1667, "9.17", 211, 0),
])
def test_historical_counts_for_means(tmp_path, scores, total, shown, lower, ties):
    reads = []
    for slot, score in enumerate(scores, 1):
        if score is None:
            reads.append(IntroRead(None, None, "No response."))
            continue
        reply = answers()["v1"]
        reply["judgments"]["support"].update(
            level=score, half_step_zh="Transfer is untested." if score % 1 else ""
        )
        reads.append(IntroRead(reply, f"resp_{slot}", ""))
    with patch("prebuttal.reader.Reader.read_intro", return_value=reads):
        report = review(PAPER, cache=tmp_path, offline=True)
    assert report["intro"]["total"] == total
    assert all("read_evidence" not in item for item in report["intro"]["items"].values())
    for output in (html_report(report), markdown(report)):
        overview = output.split("Central claim")[0]
        assert shown in overview and f"Introduction mean ({4 - scores.count(None)} valid reads)" in overview
        assert f"{lower} of 254 accepted papers scored below this mean." in overview
        assert "one read, scored in half-point steps" in overview
        assert "cannot establish a percentile for a multi-read mean" in overview
        assert "higher than" not in output.lower() and "0 tied" not in output
        assert "Compare reads and evidence" not in output and "Where reads differed" not in output
        if ties:
            assert f"{ties} scored the same." in overview
        else:
            assert "scored the same" not in overview


@pytest.fixture
def transfer_report(tmp_path):
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        return review({"introduction": TRANSFER}, transport="batch", cache=tmp_path)


def test_disagreement_keeps_both_low_reads_and_their_own_sources(transfer_report, tmp_path):
    report = transfer_report
    intro = report["intro"]
    assert intro["total"] == 9.125 and intro["aggregation"]["medoid_run"] == 3
    assert intro["aggregation"]["boundary_dimensions"] == ["support"]
    assert [d for d, item in intro["items"].items() if "read_evidence" in item] == ["support"]
    item = intro["items"]["support"]
    assert item["run_scores"] == [3.5, 2.5, 3, 2.5]
    assert (item["score"], item["medoid_score"]) == (2.875, 3)
    high, low, main, other_low = item["read_evidence"]
    assert low["claim"] == "Preferences transfer to noisy rooms."
    assert low["reason"] == "Both tests used quiet rooms."
    assert other_low["reservation"] == "Two rooms give limited coverage."
    assert main["claim"] == intro["claim"] and main["reservation"] == item["reservation"]
    assert main["citations"] == item["citations"] and not main["half_step"]
    assert high["half_step"] == "The effect repeats, but its size is missing."
    assert [c["block"] for c in low["citations"]] == ["I0002", "I0003"]
    assert [c["block"] for c in other_low["citations"]] == ["I0001", "I0002"]
    source = prepare({"introduction": TRANSFER}, "intro")
    for entry in item["read_evidence"]:
        for citation in entry["citations"]:
            block = source.intro[citation["block"]]
            assert citation["source_sha256"] == sha(block)
            assert citation["quote"] == block[citation["start"]:citation["end"]]
    assert report["quality"]["citations"]["text_verified"] == 21
    assert len(report["quality"]["billing"]["receipts"]) == 4
    with patch("prebuttal.reader.Reader.submit", side_effect=AssertionError):
        replay = review({"introduction": TRANSFER}, offline=True, cache=tmp_path)
    assert replay["intro"] == intro and replay["quality"]["billing"]["new_usd"] == "0"
    assert '<a href="#reads-support">③ Evidence · 2.5–3.5 / 4</a>' in html_report(replay)
    assert "[③ Evidence · 2.5–3.5 / 4](#intro-support)" in markdown(replay)
    for output in (html_report(replay), markdown(replay)):
        assert "No revision met the priority criteria" in output and "Where reads differed" in output
        assert output.count("Compare reads and evidence") == 1
        panel = output.split("Compare reads and evidence</summary>")[1].split("</details>")[0]
        assert "Read 3 · 3 / 4 · Representative" in panel and panel.count("Representative") == 1
        assert panel.count("Half-point explanation") == 3
        assert panel.count("Scoring reason") == 4
        for slot, (entry, score) in enumerate(zip(item["read_evidence"], item["run_scores"]), 1):
            section = panel.split(f"Read {slot} · {score:g} / 4")[1].split(f"Read {slot+1} ·")[0]
            for key in ("claim", "reservation", "reason", "half_step"):
                assert entry[key] in section
            for c in entry["citations"]:
                assert c["block"] in section and c["quote"] in section
        assert output.count(item["revision"]) == 1


@pytest.mark.parametrize("failure", ["duplicate", "citation", "missing"])
def test_invalid_middle_read_leaves_a_gap_and_no_feedback(tmp_path, failure):
    def submit(rows, cache):
        records = transfer_batch(rows, cache)
        second = records[rows[1]["custom_id"]]
        if failure == "duplicate":
            second["response_id"] = records[rows[0]["custom_id"]]["response_id"]
        elif failure == "citation":
            second["answer"]["judgments"]["leverage"]["excerpt_ids"] = [999]
        else:
            second.update(status="missing", response_id=None, answer=None, usage=None)
        return records

    with patch("prebuttal.reader.batch.run", side_effect=submit):
        report = review({"introduction": TRANSFER}, transport="batch", cache=tmp_path)
    item = report["intro"]["items"]["support"]
    assert item["run_scores"] == [3.5, None, 3, 2.5] and item["read_evidence"][1] is None
    for output in (json.dumps(report), html_report(report), markdown(report)):
        assert "Noisy rooms were excluded." not in output and "Both tests used quiet rooms." not in output
    for output in (html_report(report), markdown(report)):
        assert "Read 2 · Missing" in output and "Read 4 · 2.5 / 4" in output
        assert "Read 3 · 3 / 4 · Representative" in output
        assert "3.5 / missing / 3 / 2.5" in output


def test_old_aggregate_still_validates_and_never_invents_a_comparison(transfer_report):
    report = transfer_report
    report["schema_version"] = "1.2.0"
    with pytest.raises(ValidationError):
        validate(report)
    item = report["intro"]["items"]["support"]
    del item["read_evidence"]
    Draft202012Validator(json.loads((STANDARD / "report.schema.json").read_bytes())).validate(report)
    for output in (html_report(report), markdown(report)):
        assert "3.5 / 2.5 / 3 / 2.5" in output and "211 of 254 accepted papers" in output
        assert "saved only the representative read" in output and "Compare reads and evidence" not in output
        assert "Where reads differed" not in output
        assert "Noisy rooms were excluded." not in output and item["reservation"] in output
    item["run_scores"][0] = 3
    with pytest.raises(ValueError, match="aggregate score"):
        validate(report)


def test_comparison_escapes_feedback(transfer_report):
    entry = transfer_report["intro"]["items"]["support"]["read_evidence"][1]
    entry["reason"] = "</details><script>unsafe</script> [link](test)"
    for output in (html_report(transfer_report), markdown(transfer_report)):
        assert "</details><script>" not in output and "&lt;script&gt;unsafe&lt;/script&gt;" in output
    assert r"\[link\]\(test\)" in markdown(transfer_report)


def test_comparison_shows_the_whole_screened_block_beyond_the_context_preview(tmp_path):
    long_block = "We tested " + "reverberation " * 32 + "at https://example.org/data in <quiet> rooms."
    manuscript = {"introduction": TRANSFER.replace("We did not test noisy rooms.", long_block)}
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        report = review(manuscript, transport="batch", cache=tmp_path)
    entry = report["intro"]["items"]["support"]["read_evidence"][1]
    citation = entry["citations"][1]
    assert len(citation["quote"]) > 400 and "[URL]" in citation["quote"]
    for output in (html_report(report), markdown(report)):
        panel = output.split("Compare reads and evidence</summary>")[1].split("</details>")[0]
        assert "in &lt;quiet&gt; rooms." in panel and "example.org" not in output


@pytest.mark.parametrize("defect", [
    "absent", "stable", "short", "blank", "body", "raw", "missing", "half", "representative",
])
def test_read_evidence_contract(transfer_report, defect):
    report = transfer_report
    items = report["intro"]["items"]
    slots = items["support"]["read_evidence"]
    if defect == "absent":
        del items["support"]["read_evidence"]
    elif defect == "stable":
        items["advance"]["read_evidence"] = slots
    elif defect == "short":
        slots.pop()
    elif defect == "blank":
        slots[0]["reason"] = "  "
    elif defect == "body":
        slots[0]["citations"][0]["block"] = "B0001"
    elif defect == "raw":
        slots[0]["raw_response"] = {}
    elif defect == "missing":
        slots[0] = None
    elif defect == "half":
        slots[0]["half_step"] = ""
    elif defect == "representative":
        slots[2]["reservation"] = slots[0]["reservation"]
    if defect in {"missing", "half", "representative"}:
        with pytest.raises(ValueError):
            validate(report)
    else:
        with pytest.raises(ValidationError):
            Draft202012Validator(json.loads(SCHEMA_PATH.read_bytes())).validate(report)
