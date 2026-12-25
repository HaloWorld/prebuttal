"""Offline regressions for the introduction seen by the score and claim readers."""

from unittest.mock import patch

import pytest
from author_cases import INTRO_TEXT, PAPER, answers, fake_transport, pdf_bytes

from prebuttal import review
from prebuttal.inputs import load_input
from prebuttal.model import Evidence
from prebuttal.source import excerpts, numbered_intro, prepare


@pytest.mark.parametrize("suffix", ["md", "tex", "txt", "pdf"])
@pytest.mark.parametrize("mode", ["intro", "full"])
def test_nested_results_stay_in_the_introduction(tmp_path, suffix, mode):
    sections = [
        ("1", "Introduction", INTRO_TEXT),
        ("1.1", "Methods", "We hold the budget fixed."),
        ("1.2", "Results", "We establish a bound for unseen rooms."),
        ("1.2.1", "Proof Overview", "The bound follows from symmetry."),
        ("1.3", "Discussion", "The comparison assumes equal budgets."),
        ("1.4", "Proofs", "The proofs handle each domain separately."),
        ("2", "Results", PAPER["body"][1]["text"]),
        ("3", "Discussion", PAPER["body"][2]["text"]),
    ]
    lines = []
    for number, title, text in sections:
        depth = number.count(".")
        if suffix == "tex":
            heading = "\\" + "sub" * depth + "section{" + title + "}"
        elif suffix == "md":
            heading = "#" * (depth + 2) + " " + number + " " + title
        else:
            heading = number + " " + title
        lines.extend([heading, text])
    path = tmp_path / ("paper." + suffix)
    path.write_bytes(pdf_bytes(lines) if suffix == "pdf" else "\n".join(lines).encode())
    paper = load_input(path, mode, tmp_path, True)
    source = prepare(paper, mode)
    assert source.intro_check["completeness"] == "screened"
    for _, _, text in sections[:-2]:
        assert text in source.intro_text
    for _, _, text in sections[-2:]:
        assert text not in source.intro_text
    if mode == "full":
        assert source.body_check["completeness"] == "screened"
        assert list(source.body.values()) == [text for _, _, text in sections[-2:]]
    else:
        assert "body" not in paper


@pytest.mark.parametrize("private", ["Acknowledgments", "References", "References ##", "致谢"])
def test_private_subheading_ends_intro_and_excludes_descendants(private, tmp_path):
    text = (
        "# Introduction\n" + INTRO_TEXT + "\n## Results\nThe first comparison is conclusive."
        f"\n## {private}\nPrivate note.\n### Methods\nPrivate detail."
        "\n# Experiments\nThe actual experiment uses an independent control."
    )
    paper = load_input(text, "full", tmp_path, True)
    source = prepare(paper, "full")
    assert "conclusive" in source.intro_text
    assert "Private" not in source.intro_text
    assert list(source.body.values()) == ["The actual experiment uses an independent control."]


def test_latex_nested_result_resumes_after_private_environment(tmp_path):
    path = tmp_path / "split.tex"
    path.write_text(r"\section{Introduction}" + INTRO_TEXT + r"\input{claims}\section{Results}Body only.")
    (tmp_path / "claims.tex").write_text(
        r"\subsection{Results}We establish a sharp bound."
        r"\begin{acks}Private detail.\end{acks}The bound also holds for pairs."
    )
    source = prepare(load_input(path, "full", tmp_path, True), "full")
    assert "sharp bound" in source.intro_text and "also holds" in source.intro_text
    assert "Private" not in source.intro_text
    assert list(source.body.values()) == ["Body only."]


def test_unstructured_input_still_checks_for_stray_headings(tmp_path):
    for title in ("2 Methods", "Results", "## Proofs"):
        raw = {"introduction": INTRO_TEXT + "\n" + title + "\nUnrelated body content."}
        assert prepare(raw, "intro").intro_check["completeness"] == "blocked"
    for title in ("Results", "2.1 Results"):
        text = "1 Introduction\n" + INTRO_TEXT + "\n" + title + "\nBody only.\n3 Conclusion\nEnd."
        source = prepare(load_input(text, "full", tmp_path, True), "full")
        assert source.intro_text == INTRO_TEXT
        assert "Body only." in source.body.values()


def test_numbered_siblings_keep_their_depth_after_a_nested_introduction(tmp_path):
    text = (
        "1.1 Introduction\n" + INTRO_TEXT + "\n1.1.1 Results\nA nested result."
        "\n1.2 Methods\nMain method.\n1.3 Results\nMain result."
    )
    paper = load_input(text, "full", tmp_path, True)
    assert "A nested result." in paper["introduction"]
    assert [block["section"] for block in paper["body"]] == ["Methods", "Results"]


@pytest.mark.parametrize("reference", [
    "Fig. 1", "Eq. (1)", "Tab. 2", "Sec. 3", "Prop. 2.1", "Thm. 3",
    "Lem. 4", "Cor. 5", "Def. 6", "App. A", "Lee et al. [5]", "Lee et al.\n(R1)",
    "e.g. Model A", "i.e. Model A", "cf. Model B", "A vs. B",
])
def test_academic_references_stay_with_sentence_and_context(reference):
    sentence = f"We compare {reference} under a fixed budget of 2.25 units."
    text = "First trial. " + sentence + " Next trial."
    assert [text[a:b] for a, b in excerpts(text)] == ["First trial.", sentence, "Next trial."]
    assert prepare({"introduction": text}, "intro").intro["I0002"] == sentence
    citation = Evidence().locate({"B0001": text}, "B0001", "fixed budget")
    assert citation["context"] == sentence
    assert text[citation["start"]:citation["end"]] == "fixed budget"


def test_real_sentence_end_and_headings_without_blank_lines():
    parts = ["Lee et al. show a gap.", "We follow Lee et al.", "This experiment uses two inputs.",
             "## Main results", "We find a gap", "###### Robustness", "Across both trials."]
    text = "\n".join(parts)
    assert list(prepare({"introduction": text}, "intro").intro.values()) == parts
    assert Evidence().locate({"B0001": text}, "B0001", "find a gap")["context"] == "We find a gap"


@pytest.mark.parametrize(("prefix", "link"), [
    (41, "Fig. 2"), (41, "Eq. (3)"), (40, "et al. [5]"), (41, "et al. [5]"),
])
def test_reference_at_the_length_limit_stays_together(prefix, link):
    text = "term " * prefix + link + " " + "rest " * 24 + "last."
    blocks = list(prepare({"introduction": text}, "intro").intro.values())
    assert len(blocks) == 2 and " ".join(blocks) == text
    assert any(link in block for block in blocks)


def test_length_limit_never_strands_chinese_punctuation():
    text = "甲" * 84 + "，" + "乙" * 84 + "。”"
    blocks = list(prepare({"introduction": text}, "intro").intro.values())
    assert blocks == ["甲" * 84 + "，", "乙" * 84 + "。”"]


def test_dollar_amounts_do_not_hide_a_real_heading():
    text = "We spent $1.\n## Trials\nThe new trial cost $2."
    assert list(prepare({"introduction": text}, "intro").intro.values()) == text.splitlines()


def test_chinese_no_spacing_and_bounded_mixed_language_blocks():
    parts = ["证据充分吗？", "我们比较两种模型。", "“结果一致！”", "具体数据见附表。"]
    text = "".join(parts)
    assert list(prepare({"introduction": text}, "intro").intro.values()) == parts
    cite = Evidence().locate({"B0001": text}, "B0001", "结果")
    assert cite["context"] == parts[2]
    long = "甲乙" * 40 + "，" + "丙丁" * 28 + "[redacted]" + "数据" * 55 + "。"
    blocks = list(prepare({"introduction": long}, "intro").intro.values())
    assert "".join(blocks) == long and 2 <= len(blocks) <= 4
    assert blocks[0].endswith("，") and max(map(len, blocks)) <= 130
    assert any("[redacted]" in block for block in blocks)


@pytest.mark.parametrize("size", [43, 50, 60])
def test_complete_ordinary_sentence_and_historical_projection(size):
    text = " ".join(f"term{i}" for i in range(size)) + "."
    assert prepare({"introduction": text}, "intro").intro == {"I0001": text}
    assert excerpts(text) == [(0, len(text))]
    # Archived research reconstructs the original request separately.
    archived = numbered_intro(text)[0]
    assert [len(block.split()) for block in archived.values()] == [42, size - 42]


@pytest.mark.parametrize("formula", [
    "$x + y = z$", r"\(x + y = z\)", r"\[x + y = z\]",
    "$$x + y = z$$", "\\begin{align*}x + y &= z.\\quad\nA &= b\\end{align*}",
])
def test_long_sentence_never_splits_a_delimited_formula(formula):
    text = "start " * 40 + formula + " " + " ".join(f"term{i}" for i in range(27)) + "."
    pieces = list(prepare({"introduction": text}, "intro").intro.values())
    assert len(pieces) == 2 and " ".join(pieces) == text
    assert any(formula in piece for piece in pieces)


def test_readers_see_the_same_complete_numbered_introduction(tmp_path):
    first = "See Fig. 1 for our listening test for speech quality."
    result = "We confirm the estimated gap under fixed budgets."
    doc = tmp_path / "paper.md"
    doc.write_text(
        f"# Introduction\n{first}\n## Results\n{result}\n"
        + "\n".join("# " + row["section"] + "\n" + row["text"] for row in PAPER["body"])
    )
    requests = []
    with patch("prebuttal.reader.batch.run", side_effect=fake_transport(answers(), requests)):
        report = review(doc, mode="full", transport="batch", cache=tmp_path)
    assert report["intro"]["status"] == report["body"]["status"] == "ready"
    expected = {"I0001": first, "I0002": "## Results", "I0003": result}
    assert [payload["introduction"] for _, payload in requests] == [expected] * 6
    assert report["body"]["targets"][0]["citation"]["context"] == first
    replay = review(doc, mode="full", cache=tmp_path, offline=True)
    assert replay["quality"]["billing"]["new_usd"] == "0"
    assert replay["intro"] == report["intro"] and replay["body"] == report["body"]
