"""Translation is a presentation step. It cannot change the assessment or its evidence."""

import json
from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

import pytest
from author_cases import PAPER, TRANSFER, answers, transfer_batch
from fake_codex import calls, install
from feedback_cases import CHINESE, feedback_batch
from first_read_cases import DRAFT, change, readings
from jsonschema import ValidationError

from prebuttal import feedback_view, introduction, review, save, validate
from prebuttal.__main__ import main
from prebuttal.feedback import comments
from prebuttal.render import html_report, markdown


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PREBUTTAL_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with patch("prebuttal.batch.request", side_effect=AssertionError):
        yield


def bilingual(**kwargs):
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch(**kwargs)):
        return review(DRAFT, transport="batch", mode="full", first_read=True, language="both")


def test_identical_reader_requests_and_one_translation_per_section(tmp_path):
    baseline, captured = [], []
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch(baseline)):
        plain = review(DRAFT, mode="full", first_read=True, transport="batch", cache=tmp_path / "baseline")
    report = bilingual(requests=captured)
    assert "feedback" not in plain and report["schema_version"] == "2.5.0"
    assert len(baseline) == 11 and len(captured) == 14 and baseline == captured[:11]
    assert report["intro_protocol"] == "en-v1"
    for key in ("intro", "body", "first_read"):
        assert plain[key] == report[key]
    assert report["quality"]["citations"] == plain["quality"]["citations"]
    expected = comments(plain)
    actual = {}
    for req, group in zip(captured[11:], ["intro", "body", "first_read"], strict=True):
        prompt, payload = req["body"]["input"]
        assert "Simplified Chinese" in prompt["content"]
        assert "unseen recording conditions" not in payload["content"]
        values = json.loads(payload["content"])
        assert set(values) == {"comments"}
        for key, text in values["comments"].items():
            assert key.startswith(f"/{group}/")
            assert key.endswith(("/claim", "/reason", "/revision", "/reservation", "/question",
                                 "/action", "/understanding", "/thought"))
            actual[key] = text
    assert actual == expected
    assert report["feedback"]["zh"] == {key: CHINESE[value] for key, value in expected.items()}
    usage = report["quality"]["billing"]
    assert [row["stage"] for row in usage["receipts"]][-3:] == ["translation"] * 3
    assert usage["new_input_tokens"] == 1400
    assert Decimal(usage["new_usd"]) == sum(Decimal(row["usd"]) for row in usage["receipts"])

    with patch("prebuttal.reader.Reader.submit", side_effect=AssertionError):
        zh = review(DRAFT, mode="full", first_read=True, language="zh", replay="en-v1")
        assert zh["feedback"] == dict(report["feedback"], language="zh")
        assert zh["quality"]["billing"]["new_usd"] == "0"
        assert all(row["origin"] == "cache" for row in zh["quality"]["billing"]["receipts"])
        original = deepcopy(zh)
        view = feedback_view(zh)
        assert view["intro"]["claim"] == "听众可以独立核实结果。"
        assert view["body"]["targets"][0]["claim"] == "这项比较涵盖多个录音环境。"
        assert view["first_read"]["records"][0]["answer"]["understanding"] == "听众对录音进行比较。"
        assert view["first_read"]["records"][0]["answer"]["questions"][0]["quote"] == "unseen recording conditions"
        assert feedback_view(zh, "en")["intro"] == introduction(plain)
        assert feedback_view(report, "zh") == {**view, "feedback": report["feedback"], "quality": report["quality"]}
        for render in (html_report, markdown):
            both, chinese = render(report), render(zh)
            for en, cn in CHINESE.items():
                if en in (item["understanding"] for item in readings()):
                    continue  # Whole-unit interpretations are shown only if later revised.
                assert en in both and cn in both
                assert en not in chinese and cn in chinese
            assert "tested on a single recording environment" in chinese
            assert "unseen recording conditions" in both and "unseen recording conditions" in chinese
            assert "Chinese feedback" in both
            assert render(report, language="en").count("听众可以独立核实结果。") == 0
        assert zh == original


def test_cli_can_reuse_english_receipts_rebuild_and_recover(tmp_path, capsys):
    doc = tmp_path / "listening.json"
    doc.write_text(json.dumps(DRAFT))
    args = [str(doc), "--first-read", "--language", "both", "-o", "result"]
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch()):
        plain = review(DRAFT, mode="full", first_read=True, transport="batch")
    assert main([*args, "--replay", "en-v1", "-q"]) == 1
    output = capsys.readouterr()
    assert output.out == "result/report.html\n"
    assert "Chinese feedback unavailable" in output.err and "offline cache" in output.err
    path = tmp_path / "result"
    missing = validate(json.loads((path / "report.json").read_bytes()))
    assert missing["intro"] == plain["intro"] and missing["first_read"] == plain["first_read"]
    assert missing["feedback"]["status"] == "withheld" and "English" in markdown(missing)
    assert missing["quality"]["billing"]["new_usd"] == "0"

    def sync(req):
        assert req["body"]["text"]["format"]["name"] == "publication_translation"
        row = feedback_batch()([req], None)[req["custom_id"]]
        return dict(row, route="Sync")

    with patch("prebuttal.reader.sync_request", side_effect=sync) as submit:
        assert main(args) == 0
        assert submit.call_count == 3
    output = capsys.readouterr()
    assert "3 new · 11 cached" in output.err and "Chinese feedback · 1 new request may incur charges" in output.err
    assert "Translating feedback into Chinese (3/3)" in output.err
    with patch("prebuttal.reader.Reader.submit", side_effect=AssertionError):
        assert main(["--render", "result/report.json", "-o", "rebuilt"]) == 0
        for name in ("report.json", "report.html", "report.md"):
            assert (path / name).read_bytes() == (tmp_path / "rebuilt" / name).read_bytes()
        assert main(["--render", "result/report.json", "--language", "zh", "-o", "zh"]) == 0
        assert "Listeners can verify" not in (tmp_path / "zh/report.md").read_text()
        save(plain, tmp_path / "english")
        assert main(["--render", "english/report.json", "--language", "zh", "-o", "none"]) == 2
        assert "No saved feedback" in capsys.readouterr().err


def test_failed_translation_keeps_the_review_and_retries_only_missing_chunks(tmp_path):
    captured = []
    def fail_on_body(text):
        if text == "Which conditions does the claim cover?":
            return "  "
        return CHINESE[text]
    failed = bilingual(requests=captured, translate=fail_on_body)
    assert len(captured) == 13
    assert failed["feedback"]["status"] == "withheld" and not failed["feedback"]["zh"]
    assert "Missing Chinese feedback" in failed["feedback"]["reason"]
    assert failed["quality"]["billing"]["new_input_tokens"] == 1300
    assert failed["first_read"]["seal_sha256"] and failed["intro"]["total"] == 8
    assert "Chinese feedback unavailable" in html_report(failed)
    assert "Listeners can verify" in markdown(failed)
    captured.clear()
    recovered = bilingual(requests=captured)
    assert len(captured) == 2 and recovered["feedback"]["status"] == "ready"
    assert recovered["quality"]["billing"]["new_input_tokens"] == 200
    row = recovered["quality"]["billing"]["receipts"][-1]
    path = tmp_path / "cache" / "answers" / row["request_sha256"] / "receipt.json"
    raw = json.loads(path.read_bytes())
    raw["answer"]["translations"]["/first_read/records/0/answer/understanding"] = "内容被修改。"
    path.write_text(json.dumps(raw))
    with patch("prebuttal.reader.Reader.submit", side_effect=AssertionError):
        replay = review(DRAFT, mode="full", first_read=True, language="both", offline=True)
    assert "content has changed" in replay["feedback"]["reason"]
    assert replay["first_read"] == recovered["first_read"]


def test_localized_half_points_preserve_the_read_and_its_passages():
    paper = {"introduction": TRANSFER}
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        plain = review(paper, transport="batch")
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch(translate=lambda s: "译文 " + s)):
        report = review(paper, transport="batch", language="zh")
    assert report["intro"] == plain["intro"]
    entries = feedback_view(report)["intro"]["items"]["support"]["read_evidence"]
    assert entries[1]["half_step"].startswith("译文") and entries[2]["half_step"] == ""
    assert entries[1]["citations"][1]["quote"] == "We did not test noisy rooms."
    for path in ("/intro/reads/0/items/support/score", "/intro/passages/0/text", "/intro/reads/2/items/support/half_step"):
        with patch.dict(report["feedback"]["zh"], {path: "改动"}), pytest.raises((ValueError, ValidationError)):
            validate(report)
    with patch.dict(report["intro"]["reads"][0], claim="Changed claim."), pytest.raises(ValueError):
        validate(report)
    with pytest.raises(ValidationError):
        validate(dict(report, schema_version="2.1.0"))


def test_partial_first_read_escape_and_invalid_options():
    notes = readings()
    notes[3]["changes"].append(change("P01", "listener", "A second look at P01.", "revised"))
    notes[4]["changes"][0]["target"] = "missing"
    report = bilingual(notes=notes, translate=lambda s: "译文 " + s + " </script><b>条件</b>")
    assert report["first_read"]["status"] == "withheld" and len(report["first_read"]["records"]) == 4
    assert report["feedback"]["status"] == "ready"
    for render in (markdown, html_report):
        result = render(report)
        assert "</script><b>条件" not in result and "&lt;/script&gt;" in result
        assert "译文 Listeners compare recordings." in result
    with patch("prebuttal.review.load_input", side_effect=AssertionError):
        for kwargs in (dict(language="typo"), dict(language="zh", replay="v1")):
            with pytest.raises(ValueError):
                review(PAPER, **kwargs)


def test_codex_translation_uses_the_selected_backend_and_its_own_cache(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(folder))
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch()):
        result = review(PAPER, transport="batch", language="both")
    install(folder, {**answers(), "translation": {"translations": result["feedback"]["zh"]}})
    fresh = review(PAPER, transport="codex", language="zh")
    assert [r["stage"] for r in calls(folder)] == ["login"] + ["v1"] * 4 + ["translation"]
    assert fresh["feedback"]["status"] == "ready"
    usage = fresh["quality"]["billing"]
    assert usage["new_usd"] is None and usage["new_input_tokens"] == 500
    assert all(r["origin"] == "codex" and r["usd"] is None for r in usage["receipts"])
    with patch("prebuttal.codex.subprocess.run", side_effect=AssertionError):
        replay = review(PAPER, replay="en-v1", transport="codex", language="both")
    assert replay["quality"]["billing"]["new_input_tokens"] == 0
    assert replay["feedback"] == result["feedback"]


def test_changed_references_and_missing_receipts_are_rejected():
    report = bilingual()
    with patch.dict(report["quality"]["billing"], receipts=report["quality"]["billing"]["receipts"][:-1]):
        with pytest.raises(ValueError, match="translation receipts"):
            validate(report)
    with patch.dict(report["feedback"]["zh"], {"/intro/reads/0/claim": "另一条主张见 I0002。"}):
        with pytest.raises(ValueError, match="Changed passage"):
            validate(report)
    with patch.dict(report["feedback"]["zh"], {"/intro/reads/0/claim": "Still in English."}):
        with pytest.raises(ValueError, match="Missing Chinese"):
            validate(report)


def test_no_translation_call_when_there_are_no_comments():
    with patch("prebuttal.reader.Reader.submit", side_effect=AssertionError):
        report = review({"introduction": "Short."}, language="zh")
    assert report["feedback"]["status"] == "withheld"
    assert report["intro"]["status"] == "withheld"
    assert report["quality"]["billing"]["receipts"] == []


def test_unconfirmed_translation_does_not_lose_the_score():
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch()):
        plain = review(PAPER, transport="batch")
    with patch("prebuttal.reader.sync_request", side_effect=RuntimeError("Connection lost.")):
        report = review(PAPER, language="both")
    assert report["feedback"]["status"] == "withheld"
    usage = report["quality"]["billing"]
    assert usage["receipts"][-1]["origin"] == "unconfirmed_submission"
    assert usage["status"] == "incomplete" and usage["new_usd"] is None
    assert report["intro"] == plain["intro"] and "Connection lost" in markdown(report)
