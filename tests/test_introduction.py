"""Offline regressions for the introduction seen by the score and claim readers."""

import pytest

from author_cases import INTRO_TEXT, PAPER, pdf_bytes
from prebuttal.inputs import load_input
from prebuttal.source import prepare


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
