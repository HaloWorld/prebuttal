"""Exercise an installed wheel, without the source tree on the import path or a key."""

import json
import os
import pty
import select
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from author_cases import (
    PAPER,
    TRANSFER,
    answers,
    fake_transport,
    pdf_bytes,
    transfer_batch,
)
from fake_codex import calls, install
from feedback_cases import feedback_batch
from filelock import FileLock
from first_read_cases import DRAFT, change, first_batch, note, observation, readings, tex_source

import prebuttal

CLI = Path(sys.executable).with_name("prebuttal")


def run(*args, code=0):
    proc = subprocess.run([CLI, *args], text=True, capture_output=True, timeout=20)
    assert proc.returncode == code, (proc.returncode, proc.stdout, proc.stderr)
    assert "Traceback" not in proc.stderr and "\x1b" not in proc.stderr
    return proc


def write_manuscripts():
    sections = [("Introduction", PAPER["introduction"])]
    sections += [(row["section"], row["text"]) for row in PAPER["body"]]
    tex = Path("paper one.tex")
    tex.write_text("\n".join(r"\section{" + title + "}" + text for title, text in sections))
    lines = []
    for n, (title, text) in enumerate(sections, 1):
        lines.append(f"{n} {title}")
        lines.extend(text.replace("on a single", "on a\nsingle").splitlines())
    pdf = Path("paper two.pdf")
    pdf.write_bytes(pdf_bytes(lines))
    return tex, pdf


def check_nested_introduction():
    doc = Path("nested.tex")
    repeated = "We match the recording budget across environments."
    doc.write_text(
        r"\section{Introduction}See Fig. 1 for the listening test at \url{https://example.org/data}."
        + "\n" + repeated + r"\subsection{Results}" + repeated + "\n"
        + "\n".join(r"\section{" + row["section"] + "}" + row["text"] for row in PAPER["body"])
    )
    replies = answers()
    replies["v1"]["judgments"]["advance"].update(
        excerpt_ids=[4], level=2.5, half_step_zh="The budgets match. Transfer is untested."
    )
    replies["claims"]["claims"][0]["quote"] = "listening test at [URL]"
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(replies, [])):
        prebuttal.review(doc, mode="full", cache="cache", transport="batch")
    proc = run(doc, "-o", "nested")
    assert "0 new · 6 cached · Estimated new cost $0.00" in proc.stderr
    report = json.loads(Path("nested/report.json").read_bytes())
    assert report["intro"]["aggregation"]["valid_runs"] == 4
    [citation] = prebuttal.introduction(report)["items"]["advance"]["citations"]
    assert (citation["block"], citation["quote"]) == ("I0004", repeated)
    assert report["body"]["targets"][0]["citation"]["quote"] == "listening test at [URL]"
    assert "example.org" not in json.dumps(report)


def check_read_comparison():
    manuscript = {"introduction": TRANSFER}
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        seeded = prebuttal.review(manuscript, cache="cache", transport="batch")
    proc = run(json.dumps(manuscript), "--intro-only", "-o", "transfer")
    assert proc.stdout.strip() == "transfer/report.html"
    assert "0 new · 4 cached · Estimated new cost $0.00" in proc.stderr
    report = json.loads(Path("transfer/report.json").read_bytes())
    assert prebuttal.validate(report)["intro"] == seeded["intro"]
    assert report["intro"]["total"] == 9.125
    assert report["intro"]["aggregation"]["medoid_run"] == 3
    item = prebuttal.introduction(report)["items"]["support"]
    assert item["run_scores"] == [3.5, 2.5, 3, 2.5]
    assert item["read_evidence"][1]["citations"][1]["quote"] == "We did not test noisy rooms."
    for path in ("transfer/report.md", "transfer/report.html"):
        text = Path(path).read_text()
        assert "211 of 254 accepted papers scored below this mean" in text and "0 tied" not in text
        assert "Noisy rooms were excluded." in text and "Two rooms give limited coverage." in text


def check_first_read():
    doc = Path("listening.md")
    text = "# Introduction\n" + DRAFT["introduction"] + "\n\n"
    text += "\n".join(f"# {row['section']}\n{row['text']}" for row in DRAFT["body"])
    doc.write_text(text)
    with patch("prebuttal.reader.batch.run", side_effect=first_batch()):
        seeded = prebuttal.review(doc, mode="full", cache="cache", transport="batch", first_read=True)
    assert seeded["first_read"]["status"] == "ready"
    proc = run(doc, "--first-read", "--replay", "en-v1", "-o", "reading")
    assert proc.stdout == "reading/report.html\n"
    assert "First Read · P03 (3/5)" in proc.stderr and "Editorial review" not in proc.stderr
    assert "0 new · 11 cached · Estimated new cost $0.00" in proc.stderr
    report = prebuttal.validate(json.loads(Path("reading/report.json").read_bytes()))
    assert report["first_read"] == seeded["first_read"]
    assert "across microphones" in Path("reading/report.md").read_text()
    with patch("prebuttal.reader.batch.run", side_effect=feedback_batch()):
        translated = prebuttal.review(doc, mode="full", first_read=True, transport="batch",
                                      cache="cache", language="both")
    assert translated["quality"]["billing"]["new_input_tokens"] == 300
    for language in ("both", "zh"):
        proc = run(doc, "--first-read", "--replay", "en-v1", "--language", language, "-o", language)
        assert proc.stdout == f"{language}/report.html\n"
        assert "0 new · 14 cached · Estimated new cost $0.00" in proc.stderr
        saved = prebuttal.validate(json.loads(Path(language, "report.json").read_bytes()))
        assert saved["first_read"] == report["first_read"] and saved["intro"] == report["intro"]
        rendered = Path(language, "report.md").read_text()
        assert "各地点保持一致的是听众人数。" in rendered
        assert ("The unit of balance is a person." in rendered) == (language == "both")
    run("--render", "both/report.json", "-o", "both-rebuilt")
    for name in ("report.html", "report.json", "report.md"):
        assert Path("both", name).read_bytes() == Path("both-rebuilt", name).read_bytes()
    ordinary = run(doc, "--replay", "en-v1", "-o", "ordinary")
    assert "0 new · 6 cached" in ordinary.stderr
    assert "First Read" not in Path("ordinary/report.html").read_text()
    assert json.loads(Path("ordinary/report.json").read_bytes())["intro"] == report["intro"]
    run(doc, "--first-read", "--intro-only", "--replay", "en-v1", "-o", "intro-reading")
    assert json.loads(Path("intro-reading/report.json").read_bytes())["first_read"] == report["first_read"]
    key = report["first_read"]["records"][-1]["request_sha256"]
    receipt = Path("cache/answers") / key / "receipt.json"
    saved = receipt.rename(receipt.with_suffix(".saved"))
    try:
        missing = run(doc, "--first-read", "--intro-only", "--replay", "en-v1", "-q", "-o", "partial", code=1)
    finally:
        saved.rename(receipt)
    assert "First Read withheld" in missing.stderr and "offline cache" in missing.stderr
    partial = prebuttal.validate(json.loads(Path("partial/report.json").read_bytes()))
    assert partial["intro"] == report["intro"] and partial["first_read"]["seal_sha256"] is None
    assert partial["first_read"]["records"] == report["first_read"]["records"][:4]
    assert partial["first_read"]["status"] == "withheld" and doc.read_text() == text


def check_layout():
    doc = Path("illustrated.tex")
    tex_source(doc)
    notes = [note(), note(), note(), note(questions=[
        observation("P04-Q1", "Headset", r"Does this include $\vB$?")
    ])]
    with patch("prebuttal.reader.batch.run", side_effect=first_batch(notes)):
        seeded = prebuttal.review(doc, mode="intro", first_read=True, transport="batch", cache="cache")
    assert seeded["first_read"]["status"] == "ready"
    proc = run(doc, "--intro-only", "--first-read", "--replay", "en-v1", "-o", "illustrated")
    assert proc.stdout == "illustrated/report.html\n"
    assert json.loads(Path("illustrated/report.json").read_bytes())["first_read"] == seeded["first_read"]
    rebuilt = run("--render", "illustrated/report.json", "--layout-source", doc, "-o", "rebuilt")
    assert "No requests" in rebuilt.stderr and rebuilt.stdout == "rebuilt/report.html\n"
    for filename in ("report.html", "report.md", "report.json"):
        assert (Path("illustrated") / filename).read_bytes() == (Path("rebuilt") / filename).read_bytes()


def check_long_notes():
    # A tall first comment should never push the next one past its paragraph.
    equation = r" $r_i=\frac{m_i}{n_i}$"
    phrase = "a transfer rate for unseen conditions"
    intro = DRAFT["introduction"].replace(phrase, phrase + equation)
    notes = readings()
    notes[0]["questions"][0]["quote"] = "test for speech quality"
    notes[0]["questions"][0]["thought"] += " The recordings use different microphones and rooms." * 30
    notes[1]["assumptions"][0]["thought"] += r" I expect the same $\sigma^2$ across sites."
    notes[1]["questions"] = [observation("P02-Q1", "same pairs", "Do all sites share the recordings?")]
    notes[3]["questions"][0]["quote"] = phrase + equation
    notes[4]["changes"].append(change("P03", "acoustics held fixed", "Sites can share acoustics.", "revised"))
    with patch("prebuttal.reader.batch.run", side_effect=first_batch(notes=notes)):
        report = prebuttal.review({**DRAFT, "introduction": intro}, mode="full",
                                  cache="long-cache", transport="batch", first_read=True)
    assert report["first_read"]["status"] == "ready", report["first_read"]["reason"]
    # Explicit link to a cited claim overlapping the first question.
    report["body"]["items"]["robustness"][0]["targets"] = [1]
    prebuttal.save(report, "long-notes")


def check_codex(doc):
    # The same paper already has six API receipts. Only the stub can be found on PATH.
    folder = Path("fake-bin").resolve()
    install(folder, answers())
    with patch.dict(os.environ, PATH=str(folder), CODEX_API_KEY="synthetic-override"):
        fresh = run(doc, "--backend", "codex", "-o", "codex")
        assert fresh.stdout == "codex/report.html\n"
        assert "6 new · 0 cached" in fresh.stderr and "600 input / 150 output tokens" in fresh.stderr
        assert "$" not in fresh.stderr and "SENSITIVE" not in fresh.stderr
        result = prebuttal.validate(json.loads(Path("codex/report.json").read_bytes()))
        assert result["intro"]["aggregation"]["valid_runs"] == 4 and result["body"]["status"] == "ready"
        assert result["quality"]["billing"]["new_usd"] is None
        replay = run(doc, "--backend", "codex", "--replay", "en-v1", "-o", "codex-replay")
        assert "0 new · 6 cached" in replay.stderr
        assert [c["stage"] for c in calls(folder)] == ["login"] + ["v1"] * 4 + ["claims", "risks"]


def parallel_terminal(doc, receipts):
    # Hold both cache locks so the real console must keep two rows live for multiple ticks.
    locks = [Path("cache/answers", row["request_sha256"], "lock") for row in (receipts[0], receipts[4])]
    master, slave = pty.openpty()
    try:
        with FileLock(locks[0]), FileLock(locks[1]):
            proc = subprocess.Popen([CLI, doc, "-o", "terminal"], stderr=slave, stdout=subprocess.PIPE)
            data = b""
            until = time.monotonic() + 10
            while data.count(b"\x1b[1B\r") < 3 and time.monotonic() < until:
                if select.select([master], [], [], 0.25)[0]:
                    data += os.read(master, 16384)
                if proc.poll() is not None:
                    break
        stdout, _ = proc.communicate(timeout=10)
        assert proc.returncode == 0 and stdout.strip() == b"terminal/report.html", data
        assert b"Scoring the introduction" in data and b"Extracting introduction claims" in data
        frames = data.split(b"\x1b[1B\r")
        assert len(frames) >= 4, data
        for frame in frames[1:3]:
            assert b"\x1b[1A\r" in frame and b"\x1b[K" not in frame and b"\n" not in frame
            assert b"introduction" not in frame
    finally:
        os.close(master)
        os.close(slave)


def main():
    assert Path(prebuttal.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    assert not Path.cwd().is_relative_to(Path(__file__).resolve().parents[2])
    if any(Path.cwd().iterdir()):
        raise SystemExit("Run this check in an empty temporary directory.")
    os.environ.update(OPENAI_API_KEY="", PREBUTTAL_CACHE=str(Path("cache").resolve()),
                      TERM="xterm-256color", NO_COLOR="1")
    os.environ.pop("PYTHONPATH", None)
    assert run("--version").stdout.strip() == "prebuttal " + version("prebuttal")
    assert "skip the body check" in run("--help").stdout
    tex, pdf = write_manuscripts()
    assert "-o" in run(tex, "-o", tex, code=2).stderr and not Path("cache").exists()
    missing = run(tex, "-o", "no-key", code=1)
    assert "OPENAI_API_KEY" in missing.stderr and "not submitted" in missing.stderr
    for doc, out in ((tex, "tex"), (pdf, "pdf")):
        # Only seed the cache with synthetic responses. Every CLI process runs unpatched.
        with patch("prebuttal.reader.batch.run", side_effect=fake_transport(answers(), [])):
            seeded = prebuttal.review(doc, mode="full", cache="cache", transport="batch")
        assert seeded["body"]["status"] == "ready", seeded["body"]["reason"]
        result = run(doc, "-o", out)
        assert result.stdout.strip() == f"{out}/report.html"
        assert "0 new · 6 cached · Estimated new cost $0.00" in result.stderr
        assert "may incur charges" not in result.stderr
        report = json.loads(Path(out, "report.json").read_bytes())
        assert report["intro_protocol"] == "en-v1"
        assert report["intro"]["aggregation"]["valid_runs"] == 4
        assert report["body"] == seeded["body"]
        assert "What to check first" in Path(out, "report.md").read_text()
        assert "What to check first" in Path(out, "report.html").read_text()
        if doc == tex:
            parallel_terminal(doc, report["quality"]["billing"]["receipts"])
        else:
            quote = report["body"]["items"]["robustness"][0]["citations"][0]["quote"]
            assert "on a\nsingle" in quote, repr(quote)
    replay = run(pdf, "--replay", "en-v1", "-o", "replayed")
    assert replay.stdout.strip() == "replayed/report.html"
    assert "0 new · 6 cached · Estimated new cost $0.00" in replay.stderr
    miss = run(pdf, "--replay", "v1-author", "-o", "prior", code=1)
    assert "0 new · 2 cached" in miss.stderr and "may incur charges" not in miss.stderr
    prior = json.loads(Path("prior/report.json").read_bytes())
    assert prior["intro_protocol"] == "v1-author" and prior["intro"]["status"] == "withheld"
    assert prior["body"]["status"] == "ready"
    before = Path("tex/report.html").read_bytes()
    blocked = run('{"introduction":"Short."}', "-o", "tex", code=1)
    assert "too short" in blocked.stderr and "Previous report saved" in blocked.stderr
    [copy] = Path("tex/history").glob("*/report.html")
    assert copy.read_bytes() == before
    assert "too short" in Path("tex/report.html").read_text()
    check_nested_introduction()
    check_read_comparison()
    check_codex(tex)
    check_first_read()
    check_layout()
    check_long_notes()
    print("Installed CLI passed. Verified historical counts, read comparisons, nested TeX, masked claims, "
          "wrapped PDF, two live terminal rows, costs, missing key, recovery, First Read, incomplete transcripts and Codex CLI with a local stub.")


if __name__ == "__main__":
    main()
