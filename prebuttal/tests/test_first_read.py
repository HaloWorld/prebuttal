"""The order of exposure and attribution is part of the author-facing contract."""

import json
from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

import pytest
from author_cases import PAPER, answers, pdf_bytes
from fake_codex import calls, install
from first_read_cases import (
    DRAFT, PARAGRAPHS, change, editorial, findings, first_batch, note, observation, readings, ref,
)
from jsonschema import ValidationError

from prebuttal import review, save, validate
from prebuttal import batch
from prebuttal.first_read import observations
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
            elif stage == "editorial":
                [seal] = list((cache / "first-read").glob("*.json"))
                records = json.loads(seal.read_bytes())
                assert len(records) == 4 and seal.stem == sha(canonical(records))
                assert json.loads(request["input"][1]["content"])["records"] == records
                answer = editorial()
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
    assert captured[0][:3] == captured[1][:3]
    assert captured[0][3] != captured[1][3]


def test_linked_questions_and_distinct_editor_and_reader_positions(tmp_path):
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
    annotation = dict(
        sources=["P08-Q1", "P07-Q1"], title="Scope of the guarantee", first_mention=ref("P07", "one policy"),
        first_needed=ref("P08", "matrix-blind"), explanation=ref("P09", "must work on every matrix"),
        assessment="The benchmark would be different without a uniform requirement.",
        action="Specify the scope of the policy.", edit_range="The policy is matrix-blind.",
        replacement="The policy is matrix-blind and must work on every matrix.",
    )
    report = run({"introduction": "\n\n".join(paragraphs)}, mode="intro", notes=notes, review=editorial(annotation))
    first = report["first_read"]
    assert first["status"] == "ready" and first["scope"] == "introduction"
    assert [r["answer"] for r in first["records"]] == notes
    index = observations(first["records"])
    assert index["P07-Q1"][3] == [("P08", notes[7]["changes"][0])]
    assert index["P08-Q1"][2]["related_to"] == ["P07-Q1"]
    assert index["P08-Q1"][3] == [("P10", notes[9]["changes"][0])]
    assert first["annotations"][0]["explanation"]["block"] == "P09"
    save(report, tmp_path)
    for render in (markdown, html_report):
        text = render(report)
        assert "P09" in text and "P10" in text and "No full-paper verification" in text
        assert "Yes, the guarantee is global." in text


def test_stopped_stream_and_recovery_with_changed_tenth_unit(tmp_path):
    paragraphs = [f"Sentence number {i} describes one distinct experiment." for i in range(12)]
    paper = {"introduction": "\n\n".join(paragraphs)}
    requests = []
    respond = first_batch([note()] * 12, editorial(), requests)

    def interrupt(rows, cache):
        if len(requests) == 4 + 9:
            raise RuntimeError("test interruption")
        return respond(rows, cache)

    with patch("prebuttal.batch.run", side_effect=interrupt):
        failed = review(paper, first_read=True, transport="batch")
    assert failed["intro"]["status"] == "ready"
    first = failed["first_read"]
    assert len(requests) == 13 and first["status"] == "withheld" and len(first["records"]) == 9
    assert first["seal_sha256"] is None and first["editor_request_sha256"] is None
    with patch("prebuttal.batch.run", side_effect=AssertionError):
        partial = review(paper, first_read=True, offline=True)
    assert partial["first_read"]["records"] == first["records"]
    assert "offline cache" in partial["first_read"]["reason"]
    requests.clear()
    complete = run(paper, mode="intro", notes=[note()] * 12, review=editorial(), requests=requests)
    assert len(requests) == 4 and len(complete["first_read"]["records"]) == 12
    assert complete["quality"]["billing"]["new_input_tokens"] == 400
    paragraphs[9] += " The intervention changes."
    requests.clear()
    changed = run({"introduction": "\n\n".join(paragraphs)}, mode="intro", notes=[note()] * 12,
                  review=editorial(), requests=requests)
    before, after = (r["first_read"]["records"] for r in (complete, changed))
    assert after[:9] == before[:9] and all(a != b for a, b in zip(after[9:], before[9:]))
    assert len(requests) == 4 + 3 + 1
    assert complete["first_read"]["seal_sha256"] != changed["first_read"]["seal_sha256"]


@pytest.mark.parametrize("fault", ["unknown", "quote", "wrong_unit", "trigger", "overlap", "invented",
                                    "answer", "resolution", "math", "unsupported"])
def test_editor_cannot_invent_or_rewrite_reader_evidence(fault):
    result = findings()
    a, b = result["annotations"]
    if fault == "unknown":
        a["sources"] = ["P01-Q77"]
    if fault == "quote":
        a["explanation"]["quote"] = "a broader study"
    if fault == "wrong_unit":
        a["first_needed"]["block"] = "P40"
    if fault == "trigger":
        a["edit_range"] = "We present"
    if fault == "overlap":
        result["annotations"].append({**b, "sources": ["P04-Q1"]})
    if fault == "invented":
        a["first_mention"]["quote"] = "imagined introduction"
    if fault == "math":
        a["replacement"] += " in 125 trials"
    if fault == "unsupported":
        b["explanation"] = None
    if fault in ("answer", "resolution"):
        a[fault] = "The reader is satisfied."
        # Bypass the stub's own schema check to exercise validation on cache replay.
        original = run()
        key = original["first_read"]["editor_request_sha256"]
        from prebuttal.storage import cache_dir, dump
        path = cache_dir() / "answers" / key / "receipt.json"
        record = json.loads(path.read_bytes())
        dump(path, {**record, "answer": result})
        report = review(DRAFT, mode="full", offline=True, first_read=True)
    else:
        report = run(review=result)
    first = report["first_read"]
    assert first["status"] == "withheld" and not first["annotations"]
    assert [r["answer"] for r in first["records"]] == readings()
    assert report["intro"]["status"] == report["body"]["status"] == "ready"
    assert "First Read withheld" in markdown(report)


def test_malformed_history_blocks_every_later_call(tmp_path):
    for fault in (
        dict(questions=[observation("P02-Q1", "unknown", "Missing.")]),
        dict(changes=[change("P01-Q2", "balance the panel", "Missing target.")]),
    ):
        notes = readings()
        notes[1].update(fault)
        requests = []
        first = run(notes=notes, requests=requests, cache=tmp_path / next(iter(fault)))["first_read"]
        assert len(first["records"]) == 1 and first["status"] == "withheld"
        assert len(requests) == 6 + 2


def test_no_actionable_findings_and_withheld_are_different():
    notes = [note(questions=[observation("P01-Q1", "proof", "How does the proof work?")])]
    paper = {"introduction": "Our bound holds for finite graphs. Section 3 gives the proof."}
    first = run(paper, notes=notes, mode="intro", review=editorial())
    assert first["first_read"]["status"] == "ready" and first["first_read"]["annotations"] == []
    assert observations(first["first_read"]["records"])["P01-Q1"][3] == []
    for render in (markdown, html_report):
        assert "No actionable reading difficulties" in render(first)
        assert "How does the proof work?" not in render(first)
    blocked = review("Too short.", offline=True, first_read=True)
    assert blocked["first_read"]["status"] == "withheld"
    assert "First Read withheld" in html_report(blocked)


def test_audit_cache_report_and_old_compatibility(tmp_path):
    default_requests, new_requests = [], []
    with patch("prebuttal.batch.run", side_effect=first_batch(requests=default_requests)):
        old = review(DRAFT, mode="full", transport="batch", cache=tmp_path / "control")
    fresh = run(requests=new_requests)
    assert default_requests == new_requests[:6] and len(default_requests) == 6
    assert old["intro"] == fresh["intro"] and old["body"] == fresh["body"]
    assert "first_read" not in old and "First Read" not in html_report(old)
    assert validate(json.loads(json.dumps(old))) == old
    assert fresh["schema_version"] == "2.3.0" and old["schema_version"] == "2.1.0"
    bills = fresh["quality"]["billing"]
    assert len(bills["receipts"]) == 12 and bills["new_input_tokens"] == 1200
    assert Decimal(bills["new_usd"]) == 2 * Decimal(old["quality"]["billing"]["new_usd"])
    replay = review(DRAFT, first_read=True, mode="full", replay="en-v1")
    assert replay["first_read"] == fresh["first_read"] and replay["quality"]["billing"]["new_usd"] == "0"
    assert all(row["origin"] == "cache" for row in replay["quality"]["billing"]["receipts"])
    for attack in ("transcript", "quote", "body", "seal", "order", "missing", "schema"):
        broken = deepcopy(fresh)
        first = broken["first_read"]
        if attack == "transcript":
            first["records"][0]["answer"]["understanding"] = "Rewritten by editor."
        elif attack == "body":
            first["body_evidence"]["B0002"]["text"] = "New body."
        elif attack == "seal":
            first["seal_sha256"] = None
        elif attack == "quote":
            first["annotations"][1]["explanation"]["quote"] = "It did not say this."
        elif attack == "order":
            first["records"].reverse()
        elif attack == "missing":
            first["records"].pop()
        else:
            broken["schema_version"] = "2.1.0"
        with pytest.raises((ValidationError, ValueError)):
            validate(broken)


def test_screened_full_editor_and_intro_only_share_reader_cache():
    paper = {**DRAFT, "front": "Abstract: confidential",
             "body": [*PAPER["body"], {"section": "References", "text": "private bibliography"}]}
    first = run(paper)
    calls = []
    only = run(paper, mode="intro", requests=calls, review=editorial())
    assert len(calls) == 1
    assert json.loads(calls[0]["body"]["input"][1]["content"])["body"] == {}
    assert first["first_read"]["records"] == only["first_read"]["records"]
    assert only["first_read"]["scope"] == "introduction"
    revised = deepcopy(paper)
    revised["body"][0]["text"] += " New evidence."
    calls.clear()
    rerun = run(revised, requests=calls)
    assert len(calls) == 2 and rerun["first_read"]["records"] == first["first_read"]["records"]
    assert "private bibliography" not in str(calls) and "confidential" not in str(calls)


def test_codex_sessions_and_offline_replay(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(folder))
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "AGENTS.md").write_text("Private global context")
    install(folder, {**answers(), "first_read": note(), "editorial": editorial()})
    paper = {"introduction": "\n\n".join(PARAGRAPHS[:2])}
    report = review(paper, first_read=True, transport="codex")
    assert report["first_read"]["status"] == "ready", report["first_read"]["reason"]
    entries = [e for e in calls(folder) if e["stage"] != "login"]
    assert [e["stage"] for e in entries] == ["v1"] * 4 + ["first_read", "first_read", "editorial"]
    assert len({e["cwd"] for e in entries}) == 7
    assert json.loads(entries[-2]["payload"])["turns"][1] == {"answer": note()}
    assert report["quality"]["billing"]["new_input_tokens"] == 700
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


def test_rejected_editor_retries_without_reopening_reader():
    bad = findings()
    bad["annotations"][0]["explanation"]["quote"] = "Two rooms were used."
    failed = run(review=bad)
    assert failed["first_read"]["status"] == "withheld"
    assert failed["quality"]["billing"]["new_input_tokens"] == 1200
    requests = []
    corrected = run(requests=requests)
    assert len(requests) == 1
    assert requests[0]["body"]["text"]["format"]["name"] == "publication_editorial"
    assert corrected["first_read"]["status"] == "ready"
    assert failed["first_read"]["records"] == corrected["first_read"]["records"]
    assert corrected["quality"]["billing"]["new_input_tokens"] == 100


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
    assert run()["quality"]["billing"]["new_input_tokens"] == 100


def test_origin_assumption_and_uncertain_wording_are_explicit():
    assumption = dict(
        sources=["P02-A1"], title="How are the sites balanced?",
        first_mention=ref("P02", "balance the panel"), first_needed=ref("P02", "balance the panel"),
        explanation=None, assessment="The number of ratings per person remains unclear.",
        action="Specify the unit of balance.", edit_range="We balance the panel across sites.", replacement=None,
    )
    report = run(mode="intro", review=editorial(assumption))
    assert report["first_read"]["status"] == "ready"
    for render in (html_report, markdown):
        text = render(report)
        assert "Assumption on first read" in text and "Question on first read" not in text
        assert "The unit of balance is a person." in text and "No sufficient explanation verified" in text
    assert '<button type="button" data-preview=' not in html_report(report)


def test_math_in_evidence_and_continuous_reading_does_not_change_the_transcript():
    expression = r"$Y_i=X_i+\xi$ with $\xi\sim N(0,\sigma^2)$"
    source = {**DRAFT, "body": [dict(row) for row in DRAFT["body"]]}
    source["body"][1]["text"] += " " + expression
    result = findings()
    result["annotations"][0]["explanation"] = ref("B0002", expression)
    report = run(source, review=result)
    saved = deepcopy(report)
    html = html_report(report)
    assert "5 of 5 introduction units read in sequence" in html
    assert "<msub>" in html and "<msup>" in html and "<mo>∼</mo>" in html
    assert '<div class="fr-pair"' in html
    assert report == saved and report["first_read"]["annotations"][0]["explanation"]["quote"] == expression
    assert "<math " not in markdown(report)


def test_formula_boundaries_and_inert_fallback():
    text = math_text(r"\(\sqrt{x}\) and \[\frac{x}{y}\] and $$x^2$$")
    assert "<msqrt>" in text and "<mfrac>" in text and text.count('display="block"') == 2
    for raw in (r"\$5 and \$8", "$5 to $12", r"$\frac{x}$", r"$\unknown{x}$", r"$\newcommand{\x}{a}\x$"):
        assert math_text(raw) == raw
    for raw in (r"$\href{file:///example}{x}$", r"$\style{color:red}{x}$", r"$\class{bad}{x}$"):
        assert "<math " not in math_text(raw)
    text = math_text(r"$\text{</template><script>bad()</script>}$")
    assert "<script>" not in text and "&lt;script&gt;" in text


def test_unsafe_source_and_editor_markup_cannot_execute():
    injection = '</script><script>window.attack=true</script>'
    paper = {**DRAFT, "introduction": DRAFT["introduction"] + " " + injection}
    result = findings()
    result["annotations"][0]["assessment"] = injection
    result["annotations"][0]["title"] += injection
    report = run(paper, review=result)
    assert report["first_read"]["status"] == "ready"
    for render in (html_report, markdown):
        assert injection not in render(report)


def test_same_visible_history_in_isolated_codex_inputs(tmp_path, monkeypatch):
    capture = []
    for index, term in enumerate(["positive", "negative"]):
        folder = tmp_path / f"bin{index}"
        monkeypatch.setenv("PATH", str(folder))
        install(folder, {**answers(), "first_read": note(), "editorial": editorial()})
        paper = {"front": "Private identity", "introduction": "\n\n".join(
            [*PARAGRAPHS[:3], f"Our definition requires a {term} value."])}
        report = review(paper, first_read=True, transport="codex", cache=tmp_path / f"cache{index}")
        assert report["first_read"]["status"] == "ready"
        requests = [c for c in calls(folder) if c["stage"] == "first_read"]
        capture.append([canonical([r["instructions"], r["schema"], r["payload"]]).encode() for r in requests])
        assert len(requests) == 4 and all(b"Private identity" not in row for row in capture[-1])
    assert capture[0][:3] == capture[1][:3] and capture[0][3] != capture[1][3]


def test_two_edits_in_one_paragraph_are_ordered_and_must_be_disjoint(tmp_path):
    notes = readings()
    notes[0]["questions"].append(observation("P01-Q2", "Matched judgments", "What budget is matched?"))
    first, _ = findings()["annotations"]
    second = dict(
        sources=["P01-Q2"], title="What is matched?",
        first_mention=ref("P01", "Matched judgments"), first_needed=ref("P01", "Matched judgments"),
        explanation=ref("B0001", "A matched budget controls the total number of evaluations"),
        assessment="Matching budgets controls the number of evaluations.",
        action="Identify the matching criterion.", edit_range="Matched judgments",
        replacement="Judgments under matched evaluation budgets",
    )
    report = run(notes=notes, review=editorial(second, first), cache=tmp_path / "clean")
    assert report["first_read"]["annotations"] == [first, second]
    html = html_report(report)
    assert html.index('id="range-01"') < html.index('id="range-02"') < html.index('id="fr-note-01"')
    first.update(edit_range="under unseen recording conditions. Matched judgments", replacement=None)
    overlap = run(notes=notes, review=editorial(first, second), cache=tmp_path / "overlap")
    assert "Overlapping" in overlap["first_read"]["reason"]


def test_blocked_body_cannot_reach_editor():
    paper = {**DRAFT, "body": [{"section": "Methods", "text": "Unverified body."}]}
    calls = []
    report = run(paper, requests=calls, review=editorial())
    assert report["body"]["status"] == "withheld" and report["first_read"]["scope"] == "introduction"
    assert "Unverified body" not in canonical(calls) and "No full-paper verification" in markdown(report)


def test_prose_cannot_override_a_readers_state_or_add_a_quote(tmp_path):
    for n, text in enumerate(["The reader resolved this at P02.", 'We measured “invented evidence”.']):
        result = findings()
        result["annotations"][0]["assessment"] = text
        report = run(review=result, cache=tmp_path / str(n))
        assert report["first_read"]["status"] == "withheld"
        assert not report["first_read"]["annotations"] and text not in html_report(report)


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
