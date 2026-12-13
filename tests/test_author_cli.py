"""Failures at the CLI boundary must preserve a usable report and account for requests."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from author_cases import PAPER, answers, fake_transport
from prebuttal.__main__ import main
from prebuttal.output import FILES


@pytest.fixture
def manuscript(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PREBUTTAL_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    doc = Path("draft.json")
    doc.write_text(json.dumps(PAPER))
    return str(doc)


def sync(req):
    reply = fake_transport(answers(), [])([req], None)[req["custom_id"]]
    return dict(reply, route="Sync")


def contents(folder):
    return {name: (folder / name).read_bytes() for name in FILES}


def test_rerun_same_directory_then_partial_keeps_all_three_files(manuscript, capsys):
    out = Path("current review")
    args = [manuscript, "-o", str(out)]
    with patch("prebuttal.reader.sync_request", side_effect=sync):
        assert main(args) == 0
    fresh = capsys.readouterr()
    assert "4 new requests may incur charges" in fresh.err
    assert "6 new · 0 cached" in fresh.err
    original = contents(out)
    with patch("prebuttal.reader.sync_request", side_effect=AssertionError):
        assert main(args) == 0
        cached = capsys.readouterr()
        assert "may incur charges" not in cached.err
        assert "0 new · 6 cached · Estimated new cost $0.00" in cached.err
        [previous] = (out / "history").iterdir()
        assert str(previous.resolve()) in cached.err or str(previous) in cached.err
        assert contents(previous) == original
        replay = contents(out)
        assert main(args) == 0
        assert list((out / "history").iterdir()) == [previous]
        capsys.readouterr()
        Path(manuscript).write_text(json.dumps({"introduction": PAPER["introduction"]}))
        assert main(args) == 1
    result = capsys.readouterr()
    assert result.out.strip() == str(out / "report.html")
    assert "The body needs identifiable results" in result.err
    assert "The body needs identifiable results" in (out / "report.md").read_text()
    [second] = set((out / "history").iterdir()) - {previous}
    assert contents(second) == replay and contents(previous) == original
    assert json.loads((out / "report.json").read_bytes())["body"]["status"] == "withheld"


@pytest.mark.parametrize("collision", ["report.md", "history", "report.html", ".prebuttal.lock", "input"])
def test_no_requests_for_unusable_output(manuscript, collision, capsys):
    out = Path("out")
    out.mkdir()
    if collision == "input":
        manuscript = str(Path(manuscript).rename(out / "report.json"))
    elif collision == "history":
        (out / "report.json").write_text("earlier")
        (out / "history").write_text("unrelated")
    elif collision == "report.html":
        (out / collision).symlink_to("missing")
    else:
        (out / collision).mkdir()
    with patch("prebuttal.reader.sync_request", side_effect=AssertionError):
        assert main([manuscript, "-o", str(out)]) == 2
    output = capsys.readouterr()
    assert not output.out and "-o" in output.err and not Path("cache").exists()
    assert json.loads(Path(manuscript).read_text()) == PAPER


def test_failure_mid_write_restores_the_previous_set(manuscript, capsys):
    out = Path("out")
    args = [manuscript, "-o", str(out)]
    with patch("prebuttal.reader.sync_request", side_effect=sync):
        assert main(args) == 0
    capsys.readouterr()
    old = contents(out)
    replace = Path.replace

    def interrupted(self, target):
        if self.name == "report.html" and target == out / "report.html":
            raise OSError("Simulated write error")
        return replace(self, target)

    with patch.object(Path, "replace", interrupted):
        assert main(args) == 2
    result = capsys.readouterr()
    assert not result.out and "Simulated write error" in result.err
    assert "Matching cached responses will be reused" in result.err
    assert contents(out) == old
    assert not list((out / "history").iterdir())


def test_inline_input_and_interrupted_rerun_leave_report_usable(manuscript, capsys):
    out = Path("out")
    with patch("prebuttal.reader.sync_request", side_effect=sync):
        assert main([manuscript, "-o", str(out)]) == 0
        assert main([json.dumps(PAPER), "-o", str(out)]) == 0
    before = contents(out)
    capsys.readouterr()
    with patch("prebuttal.__main__.review", side_effect=KeyboardInterrupt):
        assert main([manuscript, "-o", str(out)]) == 130
    message = capsys.readouterr()
    assert "interrupted" in message.err and "Traceback" not in message.err
    assert not message.out and contents(out) == before


def test_only_missing_request_is_announced_before_submission(manuscript, capsys):
    with patch("prebuttal.reader.sync_request", side_effect=sync):
        assert main([manuscript]) == 0
    capsys.readouterr()
    [missing] = Path("cache").glob("answers/*/replicates/r3.json")
    missing.unlink()

    def submit(req):
        assert "1 new request may incur charges" in capsys.readouterr().err
        assert req["custom_id"].endswith("#r3")
        return sync(req)

    with patch("prebuttal.reader.sync_request", side_effect=submit) as submitted:
        assert main([manuscript]) == 0
        submitted.assert_called_once()
    assert "1 new · 5 cached" in capsys.readouterr().err


def test_network_failure_reports_unconfirmed_spend_and_recovery(manuscript, capsys):
    with patch("prebuttal.reader.sync_request", side_effect=RuntimeError("OpenAI connection interrupted")):
        assert main([manuscript, "-q"]) == 1
    output = capsys.readouterr()
    assert "Cost unconfirmed" in output.err and "before retrying" in output.err
    assert "$0.00" not in output.err
    assert Path(output.out.strip()).is_file()


def test_damaged_body_receipt_preserves_intro_without_resubmitting(manuscript, capsys):
    with patch("prebuttal.reader.sync_request", side_effect=sync):
        assert main([manuscript]) == 0
    capsys.readouterr()
    path = Path("prebuttal-report/report.json")
    report = json.loads(path.read_bytes())
    key = report["quality"]["billing"]["receipts"][-1]["request_sha256"]
    receipt = Path("cache/answers", key, "receipt.json")
    receipt.write_text(json.dumps(dict(json.loads(receipt.read_bytes()), usage={})))
    with patch("prebuttal.reader.sync_request", side_effect=AssertionError):
        assert main([manuscript]) == 1
    result = json.loads(path.read_bytes())
    assert result["intro"] == report["intro"]
    assert result["body"]["status"] == "withheld"
    assert key in capsys.readouterr().err and json.loads(receipt.read_bytes())["usage"] == {}
