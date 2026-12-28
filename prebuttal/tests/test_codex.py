"""No credentials, installed Codex or network needed for these author reviews."""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from author_cases import PAPER, answers, fake_transport
from fake_codex import calls, install
from jsonschema import ValidationError

from prebuttal import review, validate
from prebuttal.__main__ import main
from prebuttal.reader import author_request
from prebuttal.render import html_report, markdown


@pytest.fixture
def cli(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(folder))  # Never resolve a real CLI.
    monkeypatch.setenv("PREBUTTAL_CACHE", str(tmp_path / "cache"))
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL"):
        monkeypatch.setenv(name, "sensitive-value")
    Path(".env").write_text("OPENAI_API_KEY=another-private-key")
    Path("draft.json").write_text(json.dumps(PAPER))
    with patch("prebuttal.batch.request", side_effect=AssertionError):
        yield folder


ARGS = ["draft.json", "--backend", "codex", "-o", "result"]


def report():
    return validate(json.loads(Path("result/report.json").read_bytes()))


def test_full_review_uses_existing_requests_and_separate_receipts(cli, capsys):
    install(cli, answers())
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(answers(), [])):
        api = review(PAPER, mode="full", transport="batch")
    with patch("prebuttal.batch.charge", side_effect=AssertionError):
        assert main(ARGS) == 0
    output = capsys.readouterr()
    assert output.out == "result/report.html\n"
    assert "4 new requests may use Codex quota" in output.err
    assert "6 new · 0 cached" in output.err and "600 input / 150 output tokens" in output.err
    assert "$" not in output.err and "SENSITIVE" not in output.err
    result = report()
    assert result["intro"] == api["intro"] and result["body"] == api["body"]
    assert result["schema_version"] == "2.2.0" and api["schema_version"] == "2.1.0"
    billing = result["quality"]["billing"]
    assert billing["backend"] == "codex" and billing["new_usd"] is None
    rows = billing["receipts"]
    assert len({r["response_id"] for r in rows}) == 6
    assert all(r["transport"] == r["origin"] == "codex" and r["usd"] is None for r in rows)
    assert rows[0]["usage"]["cache_write_tokens"] == 3
    assert {r["request_sha256"] for r in rows}.isdisjoint(
        r["request_sha256"] for r in api["quality"]["billing"]["receipts"]
    )
    log = calls(cli)
    assert [c["stage"] for c in log] == ["login"] + ["v1"] * 4 + ["claims", "risks"]
    for call in log[1:]:
        expected = author_request(call["stage"], json.loads(call["payload"]))["body"]
        assert call["instructions"] == expected["input"][0]["content"]
        assert call["payload"] == expected["input"][1]["content"]
        assert call["schema"] == expected["text"]["format"]["schema"]
        assert not Path(call["cwd"]).exists()
    for render in (html_report, markdown):
        text = render(result)
        assert "New Codex usage reported" in text and "API pricing does not apply" in text
        assert "New charges" not in text and "Cost unconfirmed" not in text
    for data in (*Path("result").glob("report.*"), *Path("cache").rglob("*.json")):
        assert "SENSITIVE" not in data.read_text() and "sensitive-value" not in data.read_text()
    for target, key, value in ((rows[0], "usd", "0"), (rows[0], "transport", "sync"),
                               (billing, "new_usd", "0"), (result, "schema_version", "2.1.0")):
        with patch.dict(target, {key: value}), pytest.raises(ValidationError):
            validate(result)

    with patch("prebuttal.codex.subprocess.run", side_effect=AssertionError):
        assert main(ARGS) == 0
        assert "0 new · 6 cached" in capsys.readouterr().err
        assert report()["quality"]["billing"]["new_input_tokens"] == 0
        assert main(ARGS + ["--replay", "en-v1", "-q"]) == 0
        assert not capsys.readouterr().err
        assert main(["draft.json", "--replay", "en-v1", "-o", "result"]) == 0
        assert report()["quality"]["billing"]["new_usd"] == "0"
        assert all(r["transport"] == "batch" for r in report()["quality"]["billing"]["receipts"])


@pytest.mark.parametrize("login", [None, "an API key: SENSITIVE", "an unknown method"])
def test_login_failure_stops_before_exec(cli, capsys, login):
    if login:
        install(cli, answers(), login=login)
    assert main(ARGS) == 1
    error = capsys.readouterr().err
    assert "codex login status" in error and "SENSITIVE" not in error
    assert "5 not submitted" in error and "$" not in error
    if login:
        assert calls(cli) == [{"stage": "login"}]
    assert not list(Path("cache").rglob("*.json"))


def test_failed_turn_preserves_successes_and_only_retries_the_miss(cli, capsys):
    install(cli, answers(), fail="risks")
    assert main(ARGS + ["-q"]) == 1
    error = capsys.readouterr().err
    assert "Codex exec exited" in error and "Usage incomplete" in error and "SENSITIVE" not in error
    first = report()
    assert first["intro"]["status"] == "ready" and first["body"]["status"] == "withheld"
    assert first["quality"]["billing"]["receipts"][-1]["origin"] == "unconfirmed_submission"
    assert main(ARGS + ["--replay", "en-v1"]) == 1
    assert len(calls(cli)) == 7
    install(cli, answers())
    assert main(ARGS) == 0
    assert [row["stage"] for row in calls(cli)[7:]] == ["login", "risks"]
    assert report()["quality"]["billing"]["new_input_tokens"] == 100
    assert report()["intro"] == first["intro"]


def test_schema_and_citation_checks_still_apply(cli):
    replies = answers()
    replies["claims"]["unexpected"] = True
    replies["v1"]["judgments"]["support"]["excerpt_ids"] = [9999]
    install(cli, replies)
    assert main(ARGS) == 1
    result = report()
    assert "I9999" in result["intro"]["reason"] and "format validation" in result["body"]["reason"]
    assert result["quality"]["billing"]["new_output_tokens"] == 125
    assert calls(cli)[-1]["stage"] == "claims"
    assert len(list(Path("cache").rglob("*.json"))) == 4


def test_citation_reselection_uses_codex_and_replays_offline(cli):
    replies = answers()
    replies["risks"]["items"]["robustness"][0]["references"][0]["quote"] = "tested on one recording environment"
    replies["risk_citations"] = {"R1": 1}
    install(cli, replies)
    assert main(ARGS) == 1
    assert "Rerun" in report()["body"]["reason"]
    assert main(ARGS) == 0
    result = report()
    last = calls(cli)[-1]
    assert last["stage"] == "risk_citations"
    payload = json.loads(last["payload"])
    expected = author_request(last["stage"], payload)["body"]
    assert last["schema"] == expected["text"]["format"]["schema"]
    assert last["instructions"] == expected["input"][0]["content"]
    assert result["quality"]["billing"]["new_input_tokens"] == 100
    assert result["body"]["items"]["robustness"][0]["citations"][0]["quote"] == PAPER["body"][1]["text"]
    with patch("prebuttal.codex.subprocess.run", side_effect=AssertionError):
        assert main(ARGS + ["--replay", "en-v1"]) == 0
        assert report()["body"] == result["body"]


def test_partial_replay_and_duplicate_receipt(cli):
    install(cli, answers())
    assert main(ARGS + ["--intro-only"]) == 0
    [path] = Path("cache").rglob("r3.json")
    path.unlink()
    assert main(ARGS + ["--intro-only", "--replay", "en-v1"]) == 0
    assert report()["intro"]["aggregation"]["valid_runs"] == 3
    assert len(calls(cli)) == 5
    assert main(ARGS + ["--intro-only"]) == 0
    assert len(calls(cli)) == 7
    rows = report()["quality"]["billing"]["receipts"]
    assert [r["origin"] for r in rows] == ["cache", "cache", "codex", "cache"]
    record = json.loads(path.read_bytes())
    path.write_text(json.dumps(dict(record, response_id=rows[0]["response_id"])))
    assert main(ARGS + ["--intro-only"]) == 0
    assert "Duplicate response_id" in report()["intro"]["aggregation"]["run_issues"][2]
    path.write_text(json.dumps(dict(record, route="Batch")))
    assert main(ARGS + ["--intro-only"]) == 0
    assert report()["intro"]["aggregation"]["valid_runs"] == 3
    assert len(calls(cli)) == 7


def test_missing_usage_keeps_verified_answer_without_claiming_zero_usage(cli, capsys):
    install(cli, answers())
    run = subprocess.run

    def omit_usage(args, **kwargs):
        proc = run(args, **kwargs)
        if args[1] == "exec":
            proc.stdout = proc.stdout.rsplit(b"\n", 2)[0] + b'\n{"type":"turn.completed"}\n'
        return proc

    with patch("prebuttal.codex.subprocess.run", side_effect=omit_usage):
        assert main(ARGS + ["--intro-only", "-q"]) == 0
    error = capsys.readouterr().err
    assert "Usage incomplete" in error and "0 input" not in error and "$" not in error
    result = report()
    assert result["intro"]["aggregation"]["valid_runs"] == 4
    assert all(r["usage"] is None for r in result["quality"]["billing"]["receipts"])
    assert "New Codex usage unconfirmed" in html_report(result)


def test_offline_miss_never_starts_codex_or_falls_back_to_api(cli):
    with patch("prebuttal.codex.subprocess.run", side_effect=AssertionError):
        assert main(ARGS + ["--replay", "en-v1"]) == 1
        assert main(['{"introduction":"Short."}', "--backend", "codex"]) == 1
    assert report()["intro"]["status"] == "withheld"
    assert not Path("cache").exists()


@pytest.mark.parametrize("problem", ["timeout", "tool", "failed", "bad_counts", "missing_thread", "broken"])
def test_unconfirmed_turn_stops_further_calls_and_does_not_cache(cli, problem):
    install(cli, answers())
    run = subprocess.run

    def simulate(args, **kwargs):
        if args[1] == "login":
            return run(args, **kwargs)
        if problem == "timeout":
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        proc = run(args, **kwargs)
        if problem == "missing_thread":
            proc.stdout = proc.stdout.split(b"\n", 1)[1]
        elif problem == "tool":
            proc.stdout = proc.stdout.replace(b"agent_message", b"command_execution")
        elif problem == "bad_counts":
            proc.stdout = proc.stdout.replace(b'"cached_input_tokens": 7', b'"cached_input_tokens": 101')
        elif problem == "failed":
            proc.stdout += b'{"type":"turn.failed"}'
        else:
            proc.stdout += b"broken"
        return proc

    with patch("prebuttal.codex.subprocess.run", side_effect=simulate) as proc:
        assert main(ARGS) == 1
        assert proc.call_count == 2
    billing = report()["quality"]["billing"]
    assert billing["status"] == "incomplete" and billing["new_usd"] is None
    assert [r["origin"] for r in billing["receipts"]] == ["unconfirmed_submission"] + ["not_submitted"] * 4
    assert not list(Path("cache").rglob("*.json"))
