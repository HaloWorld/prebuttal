"""Author reports distinguish historical single scores and evidence across reads."""

import json
from copy import deepcopy
from unittest.mock import patch

import pytest
from author_cases import PAPER, TRANSFER, answers, transfer_batch
from jsonschema import Draft202012Validator, ValidationError

from prebuttal import SCHEMA_PATH, introduction, review, validate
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
    intro = introduction(report)
    assert all(not item["boundary_warning"] and len(intro["items"][d]["read_evidence"]) == 4 for d, item in intro["items"].items())
    for output in (html_report(report), markdown(report)):
        overview = output.split("Revising the introduction")[0]
        assert shown in overview and f"Introduction mean ({4 - scores.count(None)} valid reads)" in overview
        assert f"{lower} of 254 accepted papers scored below this mean." in overview
        assert "one read, scored in half-point steps" in overview
        assert "cannot establish a percentile for a multi-read mean" in overview
        assert "higher than" not in output.lower() and "0 tied" not in output
        assert output.count("Compare reads and evidence") == 4 and "Where scores varied" not in output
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
    intro = introduction(report)
    assert intro["total"] == 9.125 and intro["aggregation"]["medoid_run"] == 3
    assert intro["aggregation"]["boundary_dimensions"] == ["support"]
    assert all(len(intro["items"][d]["read_evidence"]) == 4 for d in intro["items"])
    assert len(report["intro"]["passages"]) == 3
    assert "items" not in report["intro"] and "claim" not in report["intro"]
    entries = intro["items"]["support"]["read_evidence"]
    item = intro["items"]["support"]
    assert item["run_scores"] == [3.5, 2.5, 3, 2.5]
    assert (item["score"], item["medoid_score"]) == (2.875, 3)
    high, low, main, other_low = entries
    assert low["claim"] == "Preferences transfer to noisy rooms."
    assert low["reason"] == "Both tests used quiet rooms."
    assert other_low["reservation"] == "Two rooms give limited coverage."
    assert main["claim"] == intro["claim"] and main["reservation"] == item["reservation"]
    assert main["citations"] == item["citations"] and not main["half_step"]
    assert high["half_step"] == "The effect repeats, but its size is missing."
    assert [c["block"] for c in low["citations"]] == ["I0002", "I0003"]
    assert [c["block"] for c in other_low["citations"]] == ["I0001", "I0002"]
    source = prepare({"introduction": TRANSFER}, "intro")
    for entry in entries:
        for citation in entry["citations"]:
            block = source.intro[citation["block"]]
            assert citation["source_sha256"] == sha(block)
            assert citation["quote"] == block[citation["start"]:citation["end"]]
    assert report["quality"]["citations"]["text_verified"] == 21
    assert len(report["quality"]["billing"]["receipts"]) == 4
    with patch("prebuttal.reader.Reader.submit", side_effect=AssertionError):
        replay = review({"introduction": TRANSFER}, offline=True, cache=tmp_path)
    assert replay["intro"] == report["intro"] and replay["quality"]["billing"]["new_usd"] == "0"
    assert '<a href="#reads-support">③ Evidence · 2.5–3.5 / 4</a>' in html_report(replay)
    assert "[③ Evidence · 2.5–3.5 / 4](#reads-support)" in markdown(replay)
    for output in (html_report(replay), markdown(replay)):
        assert "Does this match what you meant to claim?" in output and "Where scores varied" in output
        assert output.count("Compare reads and evidence") == 4
        panel = output.split("③ Evidence for the claim")[1].split("Compare reads and evidence</summary>")[1].split("④ Significance")[0]
        assert "Read 3 · 3 / 4 · Representative" in panel and panel.count("Representative") == 1
        assert panel.count("Half-point explanation") == 3
        assert panel.count("Scoring reason") == 4
        for slot, (entry, score) in enumerate(zip(entries, item["run_scores"], strict=True), 1):
            section = panel.split(f"Read {slot} · {score:g} / 4")[1].split(f"Read {slot+1} ·")[0]
            for key in ("claim", "reservation", "reason", "half_step"):
                assert entry[key] in section
            for c in entry["citations"]:
                ref = f'#source-support-{c["block"]}-{c["start"]}-{c["end"]}'
                assert c["block"] in section and ref in section
                sources = output.split("③ Evidence for the claim")[1].split("Compare reads and evidence</summary>")[0]
                assert sources.count(c["quote"]) == 1 and ref[1:] in sources
        assert panel.count(item["revision"]) == 4
        assert "Claim scope" in panel and "Reported result" in panel
        assert panel.count("Reasoning and sources") == 4
        assert "Does the result cover the whole claim?" in sources
        assert "Verification checks where a passage appears." in output
        assert output.index("Check intro sources") < output.index("What to check first")


@pytest.mark.parametrize("failure", ["duplicate", "citation", "position", "missing"])
def test_invalid_middle_read_leaves_a_gap_and_no_feedback(tmp_path, failure):
    def submit(rows, cache):
        records = transfer_batch(rows, cache)
        second = records[rows[1]["custom_id"]]
        if failure == "duplicate":
            second["response_id"] = records[rows[0]["custom_id"]]["response_id"]
        elif failure == "position":
            second["answer"]["support_roles"]["scope"] = [1.0]
        elif failure == "citation":
            second["answer"]["judgments"]["leverage"]["excerpt_ids"] = [999]
        else:
            second.update(status="missing", response_id=None, answer=None, usage=None)
        return records

    with patch("prebuttal.reader.batch.run", side_effect=submit):
        report = review({"introduction": TRANSFER}, transport="batch", cache=tmp_path)
    item = introduction(report)["items"]["support"]
    assert item["run_scores"] == [3.5, None, 3, 2.5] and introduction(report)["items"]["support"]["read_evidence"][1] is None
    for output in (json.dumps(report), html_report(report), markdown(report)):
        assert "Noisy rooms were excluded." not in output and "Both tests used quiet rooms." not in output
    for output in (html_report(report), markdown(report)):
        assert "Read 2 · Missing" in output and "Read 4 · 2.5 / 4" in output
        assert "Read 3 · 3 / 4 · Representative" in output
        assert "3.5 / missing / 3 / 2.5" in output


def test_old_aggregate_still_validates_and_never_invents_a_comparison(transfer_report):
    report = transfer_report
    report["schema_version"] = "1.2.0"
    del report["intro_protocol"]
    with pytest.raises(ValidationError):
        validate(report)
    report["intro"] = introduction(report)
    item = report["intro"]["items"]["support"]
    for dim in report["intro"]["items"].values():
        del dim["read_evidence"]
    Draft202012Validator(json.loads((STANDARD / "report.schema.json").read_bytes())).validate(report)
    for output in (html_report(report), markdown(report)):
        assert "3.5 / 2.5 / 3 / 2.5" in output and "211 of 254 accepted papers" in output
        assert "saved only the representative read" in output and "Compare reads and evidence" not in output
        assert "Where scores varied" not in output
        assert "Noisy rooms were excluded." not in output and item["reservation"] in output
    item["run_scores"][0] = 3
    with pytest.raises(ValueError, match="aggregate score"):
        validate(report)


def test_comparison_escapes_feedback(transfer_report):
    entry = transfer_report["intro"]["reads"][1]["items"]["support"]
    entry["reason"] = "</details><script>unsafe</script> [link](test)"
    for output in (html_report(transfer_report), markdown(transfer_report)):
        assert "</details><script>" not in output and "&lt;script&gt;unsafe&lt;/script&gt;" in output
    assert r"\[link\]\(test\)" in markdown(transfer_report)


def test_comparison_shows_the_whole_screened_block_beyond_the_context_preview(tmp_path):
    long_block = "We tested " + "reverberation " * 32 + "at https://example.org/data in <quiet> rooms."
    manuscript = {"introduction": TRANSFER.replace("We did not test noisy rooms.", long_block)}
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        report = review(manuscript, transport="batch", cache=tmp_path)
    entry = introduction(report)["items"]["support"]["read_evidence"][1]
    citation = entry["citations"][1]
    assert len(citation["quote"]) > 400 and "[URL]" in citation["quote"]
    for output in (html_report(report), markdown(report)):
        panel = output.split("③ Evidence for the claim")[1].split("Compare reads and evidence</summary>")[0]
        assert "in &lt;quiet&gt; rooms." in panel and "example.org" not in output


@pytest.mark.parametrize("defect", [
    "absent", "stable", "short", "blank", "body", "raw", "missing", "half", "representative",
])
def test_read_evidence_contract(transfer_report, defect):
    report = transfer_report
    intro = report["intro"]
    slots = intro["reads"]
    if defect == "absent":
        del intro["reads"]
    elif defect == "stable":
        del slots[0]["items"]["advance"]
    elif defect == "short":
        slots.pop()
    elif defect == "blank":
        slots[0]["items"]["support"]["reason"] = "  "
    elif defect == "body":
        intro["passages"][0]["block"] = "B0001"
    elif defect == "raw":
        slots[0]["raw_response"] = {}
    elif defect == "missing":
        slots[0] = None
    elif defect == "half":
        slots[0]["items"]["support"]["half_step"] = ""
    elif defect == "representative":
        intro["aggregation"]["medoid_run"] = 1
    if defect in {"missing", "half", "representative"}:
        with pytest.raises(ValueError):
            validate(report)
    else:
        with pytest.raises(ValidationError):
            Draft202012Validator(json.loads(SCHEMA_PATH.read_bytes())).validate(report)


def test_identical_scores_can_recommend_incompatible_edits(tmp_path):
    edits = [
        "Limit the conclusion to quiet rooms.",
        "Claim transfer to noisy rooms.",
        "Report the effect size in each room.",
        "Explain the choice of rooms.",
    ]
    reads = []
    for i, revision in enumerate(edits, 1):
        answer = answers()["v1"]
        answer["main_claim_zh"] = f"Interpretation {i}."
        answer["revisions"]["support"] = revision
        answer["judgments"]["support"]["excerpt_ids"] = [1, 3 if i == 2 else 2]
        answer["support_roles"] = {"scope": [1], "results": [2]}
        reads.append(IntroRead(answer, f"resp_{i}", ""))
    with patch("prebuttal.reader.Reader.read_intro", return_value=reads):
        report = review({"introduction": TRANSFER}, offline=True, cache=tmp_path)
    intro = introduction(report)
    assert intro["total"] == 8 and intro["aggregation"]["boundary_dimensions"] == []
    entries = intro["items"]["support"]["read_evidence"]
    assert [e["revision"] for e in entries] == edits
    assert entries[1]["citations"][1]["quote"] == "We did not test noisy rooms."
    assert entries[1]["support_roles"] == {"scope": [1], "results": [2]}
    for output in (html_report(report), markdown(report)):
        assert all(edit in output for edit in edits)
        intro_sources = output.split("③ Evidence for the claim")[1].split("Compare reads and evidence</summary>")[0]
        assert "We did not test noisy rooms." in intro_sources
        assert "I0003" in intro_sources and "Read 2" in intro_sources
        assert "No specific revision flagged" not in output
        assert "Where scores varied" not in output
        assert "All valid reads below" not in output
        assert "unanimous" not in output.lower()


def test_new_report_rejects_mixing_reads_and_invalid_roles(transfer_report):
    def broken(change):
        data = deepcopy(transfer_report)
        intro = data["intro"]
        change(intro, intro["reads"])
        with pytest.raises((ValueError, ValidationError)):
            validate(data)

    broken(lambda x, r: x["aggregation"]["run_issues"].__setitem__(0, "Bad citation."))
    broken(lambda x, r: x["aggregation"]["citation_checks"][0].update(verified=0))
    broken(lambda x, r: x["passages"][0].update(context="unrelated"))
    broken(lambda x, r: x["passages"][0].update(context="unrelated", quote_start_in_context=0, quote_end_in_context=9))
    broken(lambda x, r: x["passages"][0].update(start=0.0))
    broken(lambda x, r: x["passages"][0].update(end=1_000_000))
    broken(lambda x, r: x["passages"][0].update(source_sha256="0" * 64))
    broken(lambda x, r: x["passages"][0].update(text="Changed without updating the source hash. " * 4))
    broken(lambda x, r: x["passages"][0].update(block=x["passages"][1]["block"]))
    broken(lambda x, r: x.update(claim=r[1]["claim"]))
    broken(lambda x, r: x.update(items=r[2]["items"]))
    broken(lambda x, r: r[2]["items"]["support"].update(score=1))
    broken(lambda x, r: r[0]["items"]["advance"].update(revision=" "))
    broken(lambda x, r: r[0]["items"]["support"].pop("revision"))
    broken(lambda x, r: r[0].pop("support_roles"))
    broken(lambda x, r: r[1]["support_roles"].update(results=[]))
    broken(lambda x, r: r[1]["support_roles"].update(scope=[3]))
    broken(lambda x, r: r[1]["support_roles"].update(scope=[1, 1]))
    broken(lambda x, r: r[0]["items"]["support"].update(passages=[99]))
    broken(lambda x, r: r[0]["items"]["support"].update(passages=[1, 1]))
    broken(lambda x, r: r[0]["items"]["support"].update(passages=[1.0, 2]))
    broken(lambda x, r: r[1]["support_roles"].update(scope=[1.0]))
    broken(lambda x, r: x["passages"].append(dict(x["passages"][0], block="I0004")))
    broken(lambda x, r: x["passages"].__setitem__(0, x["passages"][1]))


def test_saved_passage_cannot_supply_an_unrelated_preview(transfer_report):
    cite = introduction(transfer_report)["items"]["advance"]["citations"][0]
    prefix = "The experiment also included noisy rooms. "
    transfer_report["intro"]["passages"][0].update(
        context=prefix + cite["quote"],
        quote_start_in_context=len(prefix),
        quote_end_in_context=len(prefix) + len(cite["quote"]),
    )
    with pytest.raises((ValueError, ValidationError)):
        validate(transfer_report)


def test_v13_only_keeps_evidence_where_it_was_saved(transfer_report):
    report = transfer_report
    report["schema_version"] = "1.3.0"
    del report["intro_protocol"]
    report["intro"] = introduction(report)
    for item in report["intro"]["items"].values():
        if not item["boundary_warning"]:
            item.pop("read_evidence", None)
        else:
            for entry in item["read_evidence"]:
                entry.pop("revision", None)
                entry.pop("support_roles", None)
    for output in (html_report(report), markdown(report)):
        assert output.count("Compare reads and evidence") == 1
        assert output.count("Limit the transfer claim") == 1
        assert "Two rooms give limited coverage." in output
    report["intro"]["items"]["support"]["read_evidence"][0]["revision"] = "Invented."
    with pytest.raises(ValidationError):
        validate(report)

def test_single_source_for_each_claim_edit_and_verified_span(transfer_report):
    raw = json.dumps(transfer_report,ensure_ascii=False)
    assert raw.count("Preferences transfer across quiet rooms.") == 1
    assert raw.count("We did not test noisy rooms.") == 1
    before = deepcopy(transfer_report)
    assert introduction(transfer_report)["claim"] == "Preferences transfer across quiet rooms."
    html_report(transfer_report)
    markdown(transfer_report)
    assert transfer_report == before
    slot = transfer_report["intro"]["reads"][2]
    slot["items"]["support"]["revision"] = "Keep the room conditions explicit."
    assert introduction(transfer_report)["items"]["support"]["revision"] == "Keep the room conditions explicit."
    assert "Keep the room conditions explicit." in html_report(transfer_report)


def test_one_scored_claim_does_not_hide_other_claims_checked_in_body(tmp_path):
    from author_cases import fake_transport

    replies = answers()
    replies["v1"]["main_claim_zh"] = "The method ranks speech in new conditions."
    first, second = "Performance transfers.", "The design controls for the metric."
    replies["claims"]["claims"][0]["claim"] = first
    replies["claims"]["claims"].append(
        {"block": "I0002", "quote": "the strongest existing speech metric", "claim": second}
    )
    replies["risks"]["items"]["rigor"][0]["action"] = "Check the comparison in I0002."
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(replies, [])):
        result = review(PAPER, mode="full", transport="batch", cache=tmp_path)
    assert len(result["quality"]["billing"]["receipts"]) == 6
    for output in (html_report(result), markdown(result)):
        top = output.split("What to check first")[0]
        assert "Claim selected for scoring" in top and "Compare claims" in top
        assert "Selected separately for the body check" in top
        assert first in top and second in top and output.count(second) == 1
        assert 'id="target-2"' in top and "#target-2" in output
        assert "the strongest existing speech metric" in top
