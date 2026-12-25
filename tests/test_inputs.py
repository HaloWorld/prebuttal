import json
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError

import pytest
from author_cases import pdf_bytes
from pypdf import PdfWriter

from prebuttal import review
from prebuttal.__main__ import main
from prebuttal.inputs import document_url, load_input, sectioned_text
from prebuttal.source import prepare


@pytest.fixture
def pdf():
    return pdf_bytes(
        [
            "Anonymous comparison of recorders",
            "Nina Example",
            "nina@example.com",
            "1 Introduction",
            "The two recorders have different precision under low light and we measure their errors.",
            "2 Methods",
            "Two sensors observed the same calibrated target during independent exposures.",
            "3 Results",
            "3.1 Low light",
            "The lower noise instrument recorded fewer outliers in these trials.",
            "4 Discussion",
            "The result applies to instruments with the same readout mode.",
            "Acknowledgments",
            "We thank Private Person.",
            "References",
            "Private Bibliography.",
        ]
    )


SETUP = (
    "Consider a finite path with each internal vertex incident to exactly two edges."
)
STATEMENT = "Theorem 1. Every nontrivial finite path has exactly two endpoints."
ARGUMENT = "Following the edges in order visits every internal vertex twice and each terminal vertex once."


def test_theory_pdf_with_separate_proof_heading(tmp_path):
    path = tmp_path / "theory.pdf"
    path.write_bytes(
        pdf_bytes(
            [
                "1 Introduction",
                "We determine the number of endpoints by counting incidences along a finite path.",
                "2 Preliminaries",
                SETUP,
                "3 Ladders",
                STATEMENT,
                "4 Proof of Theorem 1",
                ARGUMENT,
                "This completes the proof.",
            ]
        )
    )
    paper = load_input(path, "full", tmp_path, True)
    full = prepare(paper, "full")
    assert full.body_check["completeness"] == full.body_check["anonymity"] == "screened"
    assert (full.ident, full.intro) == (
        prepare(paper, "intro").ident,
        {"I0001": paper["introduction"]},
    )
    assert ARGUMENT in "\n".join(full.body.values())
    assert prepare(paper, "full", "strict").intro_check["anonymity"] == "blocked"


def test_theory_with_bibliography_checks_original_identity():
    paper = {
        "introduction": SETUP,
        "body": [
            {"section": "Preliminaries", "text": SETUP},
            {"section": "Ladders", "text": STATEMENT + "\nProof. " + ARGUMENT + " ⊓⊔"},
            {
                "section": "Ladders",
                "text": "The construction also covers a path with a single edge.",
            },
            {"section": "References", "text": "Correspondence: author@example.com"},
        ],
    }
    author = prepare(paper, "full")
    strict = prepare(paper, "full", "strict")
    assert (
        author.body_check["completeness"]
        == strict.body_check["completeness"]
        == "screened"
    )
    assert (
        author.body_check["anonymity"] == strict.intro_check["anonymity"] == "screened"
    )
    assert strict.body_check["anonymity"] == "blocked"
    assert author.body == strict.body and len(author.body) == 3


@pytest.mark.parametrize(
    "material",
    [
        [("Proof Outline", "We will give the proof of Theorem 1 in the full version.")],
        [
            ("Ladders", STATEMENT),
            ("Proof Outline", "The argument continues in a separate document."),
        ],
        [
            (
                "Ladders",
                STATEMENT
                + "\nProof. See the appendix for a full proof and a discussion of all boundary cases. □",
            )
        ],
        [("Ladders", STATEMENT + "\nProof. " + ARGUMENT)],
        [("Ladders", STATEMENT + "\nProof. □")],
        [
            (
                "Ladders",
                STATEMENT
                + "\nProof. "
                + ARGUMENT
                + " □\nTheorem 2. For the general case we still need to",
            )
        ],
        [
            ("Background", STATEMENT + "\nProof. " + ARGUMENT + " ∎"),
            ("References", "Earlier work."),
        ],
        [("Ladders", STATEMENT), ("References", "Proof. " + ARGUMENT + " ∎")],
        [("Ladders", STATEMENT + "\nProof. " + ARGUMENT + " Q.E.D."), ("Data", "")],
    ],
)
def test_incomplete_theory_material_is_withheld(material):
    rows = [("Preliminaries", SETUP), *material]
    paper = {
        "introduction": SETUP,
        "paper_type": "theory",
        "body": [{"section": section, "text": text} for section, text in rows],
    }
    source = prepare(paper, "full")
    assert source.intro_check["completeness"] == "screened"
    assert source.body_check["completeness"] == "blocked"


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("arXiv:2301.01234v2", "https://arxiv.org/pdf/2301.01234v2"),
        (
            "https://arxiv.org/abs/math.GT/0309136v1",
            "https://arxiv.org/pdf/math.GT/0309136v1",
        ),
        (
            "https://arxiv.org/pdf/2301.01234v2.pdf",
            "https://arxiv.org/pdf/2301.01234v2",
        ),
        (
            "https://openreview.net/forum?id=Bkg6RiCqY7&noteId=irrelevant",
            "https://openreview.net/pdf?id=Bkg6RiCqY7",
        ),
        ("openreview:Bkg6RiCqY7", "https://openreview.net/pdf?id=Bkg6RiCqY7"),
        ("Bkg6RiCqY7", "https://openreview.net/pdf?id=Bkg6RiCqY7"),
        (
            "https://papers.example.com/file.pdf?version=2",
            "https://papers.example.com/file.pdf?version=2",
        ),
    ],
)
def test_pdf_sources_and_document_cache(tmp_path, pdf, monkeypatch, source, target):
    calls = []

    def fetch(url):
        calls.append(url)
        return pdf, "application/pdf"

    monkeypatch.setattr("prebuttal.inputs.fetch", fetch)
    local = tmp_path / "paper.pdf"
    local.write_bytes(pdf)
    parsed = load_input(source, "full", tmp_path, False)
    assert (
        parsed
        == load_input(source, "full", tmp_path, True)
        == load_input(local, "full", tmp_path, True)
    )
    assert calls == [target]
    clean = prepare(parsed, "full")
    assert (
        clean.intro_check["anonymity"] == clean.body_check["completeness"] == "screened"
    )
    assert any(value == "Results / Low light" for value in clean.sections.values())
    assert not any(
        word in str([clean.intro, clean.sections, clean.body])
        for word in ("Example", "Private", "@")
    )
    assert prepare(parsed, "full", "strict").intro_check["anonymity"] == "blocked"


def test_text_paths_raw_json_and_missing_pdf(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    text = "We measure sensor drift with a held-out reference probe in two rooms."
    inputs = [text, {"introduction": text}]
    for name, data in (
        ("intro.txt", text),
        ("paper.md", "# Introduction\n" + text),
        ("input.json", json.dumps(inputs[1])),
    ):
        Path(name).write_text(data)
        inputs.append(Path(name))
    assert (
        len(
            {
                review(value, offline=True, cache=tmp_path)["source_id"]
                for value in inputs
            }
        )
        == 1
    )
    assert main(["missing.pdf"]) == 2
    with pytest.raises(ValueError):
        document_url("https://openreview.net/forum?id=first&id=second")


def test_cli_requires_manuscript(capsys):
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
    error = capsys.readouterr().err
    assert "manuscript" in error and "[manuscript]" not in error


@pytest.mark.parametrize(
    "option",
    [
        ["--mode", "full"],
        ["--anonymity", "strict"],
        ["--transport", "batch"],
        ["--cache", "cache"],
        ["--offline"],
        ["--input"],
    ],
)
def test_cli_rejects_removed_options(option, capsys):
    with pytest.raises(SystemExit) as exc:
        main([*option, "paper.md"])
    assert exc.value.code == 2
    assert option[0] in capsys.readouterr().err


def test_provider_access_denied_and_unreadable_pdf(tmp_path, monkeypatch):
    class Denied:
        def open(self, req, timeout):
            raise HTTPError(req.full_url, 403, "Forbidden", Message(), None)

    monkeypatch.setattr(
        "prebuttal.inputs.build_opener", lambda *args: Denied()
    )
    with pytest.raises(ValueError, match="403"):
        review("openreview:Bkg6RiCqY7", cache=tmp_path)
    with pytest.raises(ValueError, match="offline cache"):
        review("openreview:Bkg6RiCqY7", cache=tmp_path, offline=True)
    pdf = PdfWriter()
    pdf.add_blank_page(100, 100)
    paper = tmp_path / "scan.pdf"
    pdf.write(paper)
    with pytest.raises(ValueError, match="OCR"):
        review(paper, offline=True)


def test_nested_private_sections_and_anonymous_front():
    text = "# Anonymous Authors\n## Introduction\nWe compare two sensors by estimating offsets on unseen days.\n## Results\nWe report the results for two separate cohorts of instruments.\n## Conclusion\nThe instruments agreed on an independent set of measurements.\n## References\n### Books\nPrivate Bibliography.\n## Appendix\nMore data."
    p = sectioned_text(text, "full")
    assert prepare(p, "full", "strict").intro_check["anonymity"] == "screened"
    assert "Private" not in str(prepare(p, "full").body)
    assert "More data." in str(prepare(p, "full").body)


def test_declared_chinese_identity_and_inline_json(tmp_path):
    manuscript = {
        "introduction": "我们与示例大学的团队使用两个记录仪独立采样来衡量在自然光下的波动。两个设备在低光照环境中的差异明显高于预期。",
        "known_identities": ["示例大学"],
    }
    assert "示例大学" not in str(prepare(manuscript, "intro").intro)
    assert prepare(manuscript, "intro", "strict").intro_check["anonymity"] == "blocked"
    assert load_input(json.dumps(manuscript), "intro", tmp_path, True) == manuscript


@pytest.mark.parametrize("text, allowed", [
    ("| a | b |\n| --- | --- |\n||1|\n|2||", True),
    ("|x| < 1\n|x| + |y| < 2\nA third bound follows.", True),
    ("| alpha | beta |\n| --- | :---: |\n| a | b | c |", False),
    (r"| a \| b | score |" + "\n|---|---|\n|test|1|", True),
    ("| a | b |\n|---|---|\n|x|1|\n\n| a | b | c |\n|---|---|---|\n|x|1|2|", True),
])
def test_math_and_separate_tables_are_not_one_table(text, allowed):
    from author_cases import PAPER

    extra = {"section": "Results", "text": text}
    paper = dict(PAPER, body=[*PAPER["body"], extra])
    checked = prepare(paper, "full")
    assert (checked.body_check["completeness"] == "screened") is allowed
    assert checked.body["B0004"] == text


def test_pdf_running_numbers_and_contact_note_across_columns():
    from prebuttal.inputs import pdf_text

    def prefix(start):
        return "\n".join(f"{n:03}" for n in range(start, start + 20)) + "\n"

    pages = [
        prefix(0) + "Anonymous paper\n1 Introduction\nThe second comparison\n"
        "1Example University, Science Lab,\nExample City. Correspondence to: A. Scientist\n"
        "<a@example.edu>.\nPreliminary work. Under review by a\nconference. Do not distribute.\n"
        "uses a new control under the same conditions.\n2 Methods\nWe use this series.\n1",
        prefix(20) + "Anonymous paper\n3 Results\nHere is a sequence from the data.\n001\n002\n003\n"
        "Every value in the control is smaller.\n4 Discussion\nA separate explanation is possible.\n2",
    ]
    text, removed = pdf_text(pages)
    assert "The second comparison\nuses a new control" in text
    numbered = pages[0].replace("The second comparison", "2Results that must stay")
    assert "2Results that must stay" in pdf_text([numbered, pages[1]])[0]
    assert "001\n002\n003" in text and "015\n016" not in text and "032\n033" not in text
    for private in ("Example University", "a@example.edu", "Under review", "Do not distribute"):
        assert private not in text and private in removed
    paper = sectioned_text(text, "full", require_intro=True)
    paper["front"] += "\n" + removed
    assert prepare(paper, "full", "strict").intro_check["anonymity"] == "blocked"
    assert "001\n002\n003" in pdf_text([pages[0]])[0]
    assert "015\n016" in pdf_text([pages[0], prefix(0) + "Data table"])[0]


@pytest.mark.parametrize("boundary", ["bookmark", "heading", "other page", "none"])
def test_pdf_bibliography_cannot_reopen_on_an_initial_or_equation(tmp_path, boundary):
    from io import BytesIO

    from pypdf import PdfReader

    lines = [
        "1 Introduction", "We compare recorder precision during independent exposures in low light.",
        "2 Methods", SETUP, "3 Results", STATEMENT, "4 Discussion", ARGUMENT,
        "References", "A. Private Author", "I. Private Editor", "Private reference one.",
        "2 More private references", "Private reference two.", "# Further titles", "Private reference three.",
    ]
    if boundary == "heading":
        lines.append("Appendix A")
    lines += ["A. Calibration", "The last proof uses the first exposure.", "B. Further tests",
              "The second proof uses the last exposure.", "Acknowledgments", "Private funding."]
    path = tmp_path / "recorder.pdf"
    writer = PdfWriter()
    writer.add_page(PdfReader(BytesIO(pdf_bytes(lines))).pages[0])
    writer.add_outline_item(title="Do not send the bookmark contents", page_number=0)
    if boundary == "other page":
        writer.add_blank_page(612, 792)
    if boundary in ("bookmark", "other page"):
        writer.add_outline_item(title="Calibration", page_number=int(boundary == "other page"))
    writer.write(path)
    source = prepare(load_input(path, "full", tmp_path, True), "full")
    body = str([source.body, source.sections])
    assert "Private" not in body and "bookmark" not in body
    for phrase in ("last proof", "second proof"):
        assert (phrase in body) == (boundary in ("bookmark", "heading"))


def test_pdf_math_near_page_edges_stays_in_the_argument():
    from prebuttal.inputs import pdf_text

    pages = [
        "Running paper title\n1 Introduction\nAn independent calibration is needed.\n2 Methods\n"
        "The angle has limit\nP\n−→ 1/λ.\n1",
        "Running paper title\n√\nA second estimate follows.\n1. If L/m → 0 and the bound holds\n"
        "use the earlier constant. We get\nP\n−→ 1/λ.\n2",
        "Running paper title\n√\n3 Results\nThe final estimate and its version for the lower tail\n"
        "2Nve−c. This proves the first assertion of Theo-\nrem 1.\n0.25\n0.5\n1\nExposure time\n4 Discussion\nOnly here.\n3",
    ]
    text, removed = pdf_text(pages)
    assert removed == "Running paper title"
    body = "\n".join(prepare(sectioned_text(text, "full", require_intro=True), "full").body.values())
    assert body.count("P\n−→ 1/λ.") == body.count("√") == 2
    assert "1. If L/m → 0" in body and "2Nve−c." in body
    assert "0.5\n1\nExposure time" in body
