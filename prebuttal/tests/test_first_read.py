"""The order of exposure and attribution is part of the author-facing contract."""

import json
from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

import pytest
from author_cases import PAPER, answers, pdf_bytes
from fake_codex import calls, install
from first_read_cases import DRAFT, PARAGRAPHS, change, first_batch, note, observation, readings
from jsonschema import ValidationError

from prebuttal import review, save, validate
from prebuttal import batch
from prebuttal.inputs import load_input
from prebuttal.model import canonical, sha
from prebuttal.reading_units import reading_units
from prebuttal.render import html_report, markdown
from prebuttal.report_math import math_text
from prebuttal.source import prepare


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("PREBUTTAL_CACHE", str(tmp_path / "cache"))
    with patch("prebuttal.batch.request", side_effect=AssertionError):
        yield


def run(paper=DRAFT, *, mode="full", cache=None, **kwargs):
    with patch("prebuttal.batch.run", side_effect=first_batch(**kwargs)):
        return review(paper, first_read=True, transport="batch", mode=mode, cache=cache)


def test_identical_prefix_on_wire_and_prior_answers_saved_before_next_request(tmp_path):
    captured = []
    base = ["A decoder selects a path through the graph.", "The path minimizes the loss.",
            r"We call it admissible. See \ref{MASKEDKEY} for details."]
    for i, opposite in enumerate(("is finite", "is infinite")):
        intro = "\n\n".join([*base, "A route is admissible if the cost " + opposite + "."])
        path = tmp_path / f"private-{i}.md"
        path.write_text(f"# Abstract\nLater: {opposite}\n# Introduction\n{intro}\n# Results\nSecret {i}.")
        cache, requests = tmp_path / f"trial-{i}", []
        captured.append(requests)
        previous = []
        replies = answers()

        def wire(method, endpoint, data, **kwargs):
            request = json.loads(data)
            stage = request["text"]["format"]["name"].removeprefix("publication_")
            key = kwargs["idempotency"].removeprefix("publication-sync-")
            if stage == "first_read":
                requests.append(data)
                assert len(request["input"]) == 2 and "tools" not in request
                assert all(s.encode() not in data for s in ("MASKEDKEY", str(path), "Secret", "judgments"))
                if len(requests) <= 3:
                    assert opposite.encode() not in data
                turns = json.loads(request["input"][1]["content"])["turns"]
                assert turns[:-1] == previous
                if previous:
                    receipt = cache / "answers" / last_key[0] / "receipt.json"
                    assert json.loads(receipt.read_bytes())["answer"] == previous[-1]["answer"]
                last_key[:] = [key]
                answer = note(f"My reading of {turns[-1]['id']}.")
                previous.extend([turns[-1], {"answer": answer}])
            else:
                answer = replies[stage]
            return dict(model=batch.MODEL, id=key, status="completed",
                        output=[dict(type="message", role="assistant", content=[dict(type="output_text", text=json.dumps(answer))])],
                        usage=dict(input_tokens=8, output_tokens=4, input_tokens_details={"cached_tokens": 0}))

        last_key = []
        with patch("prebuttal.batch.request", side_effect=wire):
            report = review(path, first_read=True, cache=cache)
        assert report["first_read"]["status"] == "ready", report["first_read"]["reason"]
        assert len(requests) == 4
        [seal] = list((cache / "first-read").glob("*.json"))
        records = json.loads(seal.read_bytes())
        assert records == report["first_read"]["records"]
        assert seal.stem == sha(canonical(records)) == report["first_read"]["seal_sha256"]
    assert captured[0][:3] == captured[1][:3]
    assert captured[0][3] != captured[1][3]


def test_linked_questions_keep_their_own_timing(tmp_path):
    paragraphs = [f"The algorithm considers candidate number {n} for the next update." for n in range(1, 7)]
    paragraphs.extend([
        "We select one policy in advance.", "The policy is matrix-blind.",
        "Each candidate algorithm must work on every matrix.",
        "We call this requirement globally δ-correct.",
    ])
    notes = [note() for _ in range(6)] + [
        note(questions=[observation("P07-Q1", "one policy", "A strategy pair or a learning algorithm?")]),
        note(changes=[change("P07-Q1", "matrix-blind", "This is a learning algorithm.")],
             questions=[observation("P08-Q1", "matrix-blind", "Must the selected algorithm work everywhere?",
                                    "P07-Q1")]),
        note(),
        note(changes=[change("P08-Q1", "globally δ-correct", "Yes, the guarantee is global.")]),
    ]
    report = run({"introduction": "\n\n".join(paragraphs)}, mode="intro", notes=notes)
    first = report["first_read"]
    assert first["status"] == "ready" and first["scope"] == "introduction"
    assert [r["answer"] for r in first["records"]] == notes
    html = html_report(report)
    assert 'data-target="P07-Q1" data-at="P08"' in html
    assert 'data-target="P08-Q1" data-at="P10"' in html
    save(report, tmp_path)
    for render in (markdown, html_report):
        text = render(report)
        assert "P09" in text and "P10" in text and "Related to 01" in text
        assert "Yes, the guarantee is global." in text


def test_stopped_stream_and_recovery_with_changed_tenth_unit(tmp_path):
    paragraphs = [f"Sentence number {i} describes one distinct experiment." for i in range(12)]
    paper = {"introduction": "\n\n".join(paragraphs)}
    requests = []
    respond = first_batch([note()] * 12, requests)

    def interrupt(rows, cache):
        if len(requests) == 4 + 9:
            raise RuntimeError("test interruption")
        return respond(rows, cache)

    with patch("prebuttal.batch.run", side_effect=interrupt):
        failed = review(paper, first_read=True, transport="batch")
    assert failed["intro"]["status"] == "ready"
    first = failed["first_read"]
    assert len(requests) == 13 and first["status"] == "withheld" and len(first["records"]) == 9
    assert first["seal_sha256"] is None
    with patch("prebuttal.batch.run", side_effect=AssertionError):
        partial = review(paper, first_read=True, offline=True)
    assert partial["first_read"]["records"] == first["records"]
    assert "offline cache" in partial["first_read"]["reason"]
    requests.clear()
    complete = run(paper, mode="intro", notes=[note()] * 12, requests=requests)
    assert len(requests) == 3 and len(complete["first_read"]["records"]) == 12
    assert complete["quality"]["billing"]["new_input_tokens"] == 300
    paragraphs[9] += " The intervention changes."
    requests.clear()
    changed = run({"introduction": "\n\n".join(paragraphs)}, mode="intro", notes=[note()] * 12,
                  requests=requests)
    before, after = (r["first_read"]["records"] for r in (complete, changed))
    assert after[:9] == before[:9] and all(a != b for a, b in zip(after[9:], before[9:]))
    assert len(requests) == 4 + 3
    assert complete["first_read"]["seal_sha256"] != changed["first_read"]["seal_sha256"]


def test_malformed_history_blocks_every_later_call(tmp_path):
    for i, fault in enumerate((
        dict(questions=[observation("P02-Q1", "unknown", "Missing.")]),
        dict(questions=[observation("P02-Q3", "balance", "Wrong ID.")]),
        dict(assumptions=[observation("P02-A1", "balance", "A guess.", "P04-Q1")]),
        dict(changes=[change("P01-Q1", "balance", "Wrong kind.", "confirmed")]),
        dict(changes=[change("P01-Q2", "balance the panel", "Missing target.")]),
    )):
        notes = readings()
        notes[1].update(fault)
        requests = []
        report = run(notes=notes, requests=requests, cache=tmp_path / str(i))
        first = report["first_read"]
        for render in (markdown, html_report):
            assert "Does the test cover unfamiliar rooms?" in render(report)
            assert "First Read incomplete" in render(report)
        assert len(first["records"]) == 1 and first["status"] == "withheld"
        assert len(requests) == 6 + 2


def test_curiosity_empty_and_incomplete_are_distinct(tmp_path):
    notes = [note(questions=[observation("P01-Q1", "proof", "How does the proof work?")])]
    paper = {"introduction": "Our bound holds for finite graphs. Section 3 gives the proof."}
    first = run(paper, notes=notes, mode="intro")
    empty = run(paper, notes=[note()], mode="intro", cache=tmp_path / "empty")
    for render in (markdown, html_report):
        assert "How does the proof work?" in render(first)
        assert "recorded no questions" in render(empty)
        assert "First Read incomplete" not in render(empty)
    blocked = review("Too short.", offline=True, first_read=True)
    assert blocked["first_read"]["status"] == "withheld"
    assert "First Read incomplete" in html_report(blocked)
    assert "recorded no questions" not in html_report(blocked)
    assert "0 questions" not in html_report(blocked)


def test_audit_cache_report_and_old_compatibility(tmp_path):
    default_requests, new_requests = [], []
    with patch("prebuttal.batch.run", side_effect=first_batch(requests=default_requests)):
        old = review(DRAFT, mode="full", transport="batch", cache=tmp_path / "control")
    fresh = run(requests=new_requests)
    assert default_requests == new_requests[:6] and len(default_requests) == 6
    assert old["intro"] == fresh["intro"] and old["body"] == fresh["body"]
    assert "first_read" not in old and "First Read" not in html_report(old)
    assert validate(json.loads(json.dumps(old))) == old
    assert fresh["schema_version"] == "2.4.0" and old["schema_version"] == "2.1.0"
    bills = fresh["quality"]["billing"]
    assert len(bills["receipts"]) == 11 and bills["new_input_tokens"] == 1100
    assert 6 * Decimal(bills["new_usd"]) == 11 * Decimal(old["quality"]["billing"]["new_usd"])
    replay = review(DRAFT, first_read=True, mode="full", replay="en-v1")
    assert replay["first_read"] == fresh["first_read"] and replay["quality"]["billing"]["new_usd"] == "0"
    assert all(row["origin"] == "cache" for row in replay["quality"]["billing"]["receipts"])
    assert len(new_requests) == 11
    assert [r["stage"] for r in bills["receipts"][6:]] == ["first_read"] * 5
    assert not {"editor_request_sha256", "annotations", "body_evidence"} & fresh["first_read"].keys()
    for attack in ("transcript", "quote", "body", "seal", "order", "missing", "schema", "extra", "receipt", "scope"):
        broken = deepcopy(fresh)
        first = broken["first_read"]
        if attack == "transcript":
            first["records"][0]["answer"]["understanding"] = "Rewritten by editor."
        elif attack == "body":
            first["body_evidence"] = {}
        elif attack == "receipt":
            broken["quality"]["billing"]["receipts"][-1]["stage"] = "editorial"
        elif attack == "extra":
            broken["quality"]["billing"]["receipts"].append(deepcopy(bills["receipts"][-1]))
        elif attack == "scope":
            first["scope"] = "full"
        elif attack == "seal":
            first["seal_sha256"] = None
        elif attack == "quote":
            first["records"][0]["answer"]["questions"][0]["quote"] = "It did not say this."
            first["seal_sha256"] = sha(canonical(first["records"]))
        elif attack == "order":
            first["records"].reverse()
        elif attack == "missing":
            first["records"].pop()
        else:
            broken["schema_version"] = "2.1.0"
        with pytest.raises((ValidationError, ValueError)):
            validate(broken)


def test_full_and_intro_only_share_the_entire_sequential_read():
    paper = {**DRAFT, "front": "Abstract: confidential",
             "body": [*PAPER["body"], {"section": "References", "text": "private bibliography"}]}
    first = run(paper)
    calls = []
    only = run(paper, mode="intro", requests=calls)
    assert not calls and first["first_read"] == only["first_read"]
    assert only["first_read"]["scope"] == "introduction"
    revised = deepcopy(paper)
    revised["body"][0]["text"] += " New evidence."
    calls.clear()
    rerun = run(revised, requests=calls)
    assert len(calls) == 1 and rerun["first_read"] == first["first_read"]
    assert "private bibliography" not in str(calls) and "confidential" not in str(calls)


def test_codex_sessions_and_offline_replay(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(folder))
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "AGENTS.md").write_text("Private global context")
    install(folder, {**answers(), "first_read": note()})
    paper = {"introduction": "\n\n".join(PARAGRAPHS[:2])}
    report = review(paper, first_read=True, transport="codex")
    assert report["first_read"]["status"] == "ready", report["first_read"]["reason"]
    entries = [e for e in calls(folder) if e["stage"] != "login"]
    assert [e["stage"] for e in entries] == ["v1"] * 4 + ["first_read", "first_read"]
    assert len({e["cwd"] for e in entries}) == 6
    assert json.loads(entries[-1]["payload"])["turns"][1] == {"answer": note()}
    assert report["quality"]["billing"]["new_input_tokens"] == 600
    assert report["quality"]["billing"]["new_usd"] is None
    with patch("prebuttal.codex.subprocess.run", side_effect=AssertionError):
        replay = review(paper, transport="codex", first_read=True, offline=True)
    assert replay["first_read"] == report["first_read"]
    assert replay["quality"]["billing"]["new_input_tokens"] == 0


def test_actual_reading_units_and_limitations(tmp_path):
    def units(path):
        paper = load_input(path, "intro", tmp_path, True)
        notes = []
        rows = reading_units(paper, prepare(paper, "intro").intro_text, notes)
        return [r["kind"] for r in rows], [r["text"] for r in rows], " ".join(notes)

    path = tmp_path / "units.md"
    path.write_text("# Introduction\n" + PARAGRAPHS[0] +
                    "\n\n## Setting\nOne paragraph\nwrapped around a line.\n\n$$\nx=y\n$$\n\n"
                    "Theorem 1. The bound holds.\n\n![plot](private.png)\nFigure 1. A caption.\n\n"
                    "| table | x |\n|---|---|\n|a|b|\n\n# Methods\nNot seen.")
    kinds, text, limitations = units(path)
    assert kinds == ["paragraph", "heading", "paragraph", "formula", "theorem", "figure", "table"]
    assert text[0] == PARAGRAPHS[0] and text[2] == "One paragraph\nwrapped around a line."
    assert "private.png" not in str(text) and "Not seen" not in str(text) and "Images" in limitations
    pdf = tmp_path / "units.pdf"
    pdf.write_bytes(pdf_bytes(["1 Introduction", "We test listeners", "with the same pairs.",
                               "Each site supplies a different panel.", "2 Results", "Later evidence."]))
    kinds, text, limitations = units(pdf)
    assert text == ["We test listeners\nwith the same pairs.", "Each site supplies a different panel."]
    assert "PDF" in limitations
    tex = tmp_path / "units.tex"
    tex.write_text(r"""\section{Introduction}We test on unseen conditions using \ref{later-answer}.
\begin{figure}\includegraphics{private.pdf}\caption{Our sample.}\end{figure}
\begin{theorem}The identity $x=x$ holds.\end{theorem}
\begin{table}\caption{Total.}\begin{tabular}{cc} x & y\\ z & a\end{tabular}\end{table}
\section{Method}Future.""")
    kinds, text, limitations = units(tex)
    assert kinds == ["paragraph", "figure", "theorem", "table"]
    assert "later-answer" not in str(text) and "private.pdf" not in str(text)
    assert "LaTeX" in limitations


@pytest.mark.parametrize("withheld", [True, False])
def test_legacy_report_shows_sealed_readings_and_keeps_historical_billing(withheld):
    report = run()
    report["schema_version"] = "2.3.0"
    first = report["first_read"]
    first.update(scope="full", editor_request_sha256=sha("old request"), body_evidence={}, annotations=[])
    if withheld:
        first.update(status="withheld", reason="A later assessment failed.")
    else:
        ref = {"block": "P01", "quote": "unseen recording conditions"}
        first["annotations"].append(dict(
            sources=["P01-Q1"], title="Archived selection", first_mention=ref, first_needed=ref,
            explanation=None, assessment="Archived assessment.", action="Name the rooms.",
            edit_range=ref["quote"], replacement=None,
        ))
    receipts = report["quality"]["billing"]["receipts"]
    receipts.append(dict(receipts[-1], stage="editorial", request_sha256=first["editor_request_sha256"]))
    saved = deepcopy(report)
    for render in (html_report, markdown):
        text = render(report)
        assert "Does the test cover unfamiliar rooms?" in text
        assert "The unit of balance is a person." in text
        assert "First Read incomplete" not in text and "Archived assessment." not in text
    assert report == saved
    receipts[-1]["request_sha256"] = sha("other request")
    with pytest.raises(ValueError):
        validate(report)


def test_evidence_and_history_fail_closed_on_cache_damage(tmp_path):
    before = run(cache=tmp_path)
    step = before["first_read"]["records"][1]
    path = tmp_path / "answers" / step["request_sha256"] / "receipt.json"
    record = json.loads(path.read_bytes())
    record["answer"]["understanding"] = "A changed interpretation."
    path.write_text(json.dumps(record))
    requests = []
    after = run(cache=tmp_path, requests=requests)
    assert after["intro"] == before["intro"] and after["body"] == before["body"]
    assert not requests and "content has changed" in after["first_read"]["reason"]
    assert after["first_read"]["records"] == before["first_read"]["records"][:1]
    assert not after["first_read"]["seal_sha256"]


def test_receipt_and_seal_writes_gate_the_next_request():
    from prebuttal.storage import dump

    def fail_second(path, data):
        if "answer_sha256" in data and data["answer"] == readings()[1]:
            raise OSError("synthetic storage failure")
        dump(path, data)

    with patch("prebuttal.reader.dump", side_effect=fail_second):
        failed = run()
    assert failed["intro"]["status"] == "ready"
    assert failed["first_read"]["status"] == "withheld"
    assert len(failed["first_read"]["records"]) == 1
    assert failed["quality"]["billing"]["new_input_tokens"] == 800
    with patch("prebuttal.first_read.dump", side_effect=OSError):
        partial = run()
    assert partial["first_read"]["status"] == "withheld"
    assert len(partial["first_read"]["records"]) == 5
    assert partial["first_read"]["seal_sha256"] is None
    assert partial["quality"]["billing"]["new_input_tokens"] == 400
    assert run()["quality"]["billing"]["new_input_tokens"] == 0


def test_every_reaction_and_change_survives_in_both_reports():
    notes = readings()
    notes[1]["changes"] = [change("P01-Q1", "across sites", "Maybe several rooms.", "partly_resolved")]
    notes[2]["changes"].append(change("P01-Q1", "Each site", "I think this covers rooms."))
    notes[3]["changes"] = [change("P01-Q1", "transfer rate", "But a site may use one room.", "reopened"),
                           change("P02-A1", "one recording", "I now expect matching counts.", "confirmed")]
    notes[4]["changes"].append(change("P03", "acoustics held fixed", "Sites need not imply rooms.", "revised"))
    report = run(notes=notes)
    assert [r["answer"] for r in report["first_read"]["records"]] == notes
    for render in (html_report, markdown):
        text = render(report)
        for field in ("questions", "assumptions", "changes"):
            for answer in notes:
                for reaction in answer[field]:
                    assert text.count(reaction["thought"]) == 1
        for phrase in ("2 questions", "1 assumption", "7 updates", "Related to 01",
                       "Original understanding", "The panel sizes match."):
            assert phrase in text
        assert text.index("Maybe several rooms.") < text.index("I think this covers rooms.") < text.index("But a site")
        for removed in ("Editorial review", "Preview edit", "Restore original", "New wording"):
            assert removed not in text
    assert 'data-target="P03" data-at="P05"' in html_report(report)


def test_partial_math_quote_keeps_the_whole_formula_and_the_exact_trigger():
    expression = r"$Y_i=X_i+\xi$"
    source = {**DRAFT, "introduction": DRAFT["introduction"] + " The observation is " + expression + "."}
    notes = readings()
    notes[-1]["questions"] = [observation("P05-Q1", "X_i", r"Does $\xi\sim N(0,\sigma^2)$ hold?")]
    report = run(source, notes=notes)
    saved = deepcopy(report)
    html = html_report(report)
    assert "5 of 5 units read in sequence" in html
    assert "<msub>" in html and "<msup>" in html and "<mo>∼</mo>" in html
    assert '<p class="trigger">“X_i”</p>' in html and expression in html
    assert report == saved and "<math " not in markdown(report)


def test_formula_boundaries_and_inert_fallback():
    text = math_text(r"\(\sqrt{x}\) and \[\frac{x}{y}\] and $$x^2$$")
    assert "<msqrt>" in text and "<mfrac>" in text and text.count('display="block"') == 2
    for raw in (r"\$5 and \$8", "$5 to $12", r"$\frac{x}$", r"$\unknown{x}$", r"$\newcommand{\x}{a}\x$"):
        assert math_text(raw) == raw
    for raw in (r"$\href{file:///example}{x}$", r"$\style{color:red}{x}$", r"$\class{bad}{x}$"):
        assert "<math " not in math_text(raw)
    text = math_text(r"$\text{</template><script>bad()</script>}$")
    assert "<script>" not in text and "&lt;script&gt;" in text


def test_unsafe_source_and_reader_markup_cannot_execute():
    injection = '</script><script>window.attack=true</script>'
    paper = {**DRAFT, "introduction": DRAFT["introduction"] + " " + injection}
    notes = readings()
    notes[0]["questions"][0]["thought"] = injection
    notes[-1]["changes"][0]["thought"] = injection
    report = run(paper, notes=notes)
    assert report["first_read"]["status"] == "ready"
    for render in (html_report, markdown):
        assert injection not in render(report)


def test_same_visible_history_in_isolated_codex_inputs(tmp_path, monkeypatch):
    capture = []
    for index, term in enumerate(["positive", "negative"]):
        folder = tmp_path / f"bin{index}"
        monkeypatch.setenv("PATH", str(folder))
        install(folder, {**answers(), "first_read": note()})
        paper = {"front": "Private identity", "introduction": "\n\n".join(
            [*PARAGRAPHS[:3], f"Our definition requires a {term} value."])}
        report = review(paper, first_read=True, transport="codex", cache=tmp_path / f"cache{index}")
        assert report["first_read"]["status"] == "ready"
        requests = [c for c in calls(folder) if c["stage"] == "first_read"]
        capture.append([canonical([r["instructions"], r["schema"], r["payload"]]).encode() for r in requests])
        assert len(requests) == 4 and all(b"Private identity" not in row for row in capture[-1])
    assert capture[0][:3] == capture[1][:3] and capture[0][3] != capture[1][3]


def test_overlapping_quotes_remain_separate_in_source_order():
    notes = readings()
    notes[0]["questions"].append(observation("P01-Q2", "recording conditions", "What changed?"))
    notes[0]["assumptions"] = [
        observation("P01-A1", "under unseen", "I assumed a different site."),
        observation("P01-A2", "unseen recording conditions", "I assumed unfamiliar devices."),
    ]
    report = run(notes=notes)
    assert report["first_read"]["status"] == "ready"
    html = html_report(report)
    assert 'aria-describedby="note-01 note-02 note-03 note-04"' in html
    assert html.count('class="trigger"') == 4
    for render in (html_report, markdown):
        text = render(report)
        assert "Related to 02" in text
        assert text.index("I assumed a different site.") < text.index("Does the test cover unfamiliar rooms?")
        assert text.index("I assumed unfamiliar devices.") < text.index("What changed?")


def test_blocked_body_does_not_block_first_read():
    paper = {**DRAFT, "body": [{"section": "Methods", "text": "Unverified body."}]}
    calls = []
    report = run(paper, requests=calls)
    assert report["body"]["status"] == "withheld" and report["first_read"]["scope"] == "introduction"
    assert "Unverified body" not in canonical(calls) and report["first_read"]["status"] == "ready"


def test_plain_text_boundaries_and_hidden_targets():
    introduction = (
        "The first unit opens the experiment.\nThe next one describes a result.\n"
        "A third unit refers to [the graph](private-file.pdf) and [@private-key].\n"
        "The last unit gives the definition."
    )
    paper = {"introduction": introduction}
    notes = []
    rows = reading_units(paper, prepare(paper, "intro").intro_text, notes)
    assert len(rows) == 4 and notes
    assert "private" not in canonical(rows) and "the graph" in rows[2]["text"]
