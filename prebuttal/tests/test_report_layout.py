"""Presentation must never modify reader inputs, evidence, receipts or stored data."""

import base64
import io
import json
from copy import deepcopy
from unittest.mock import patch

from first_read_cases import PARAGRAPHS, first_batch, note, observation, picture, tex_source
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from prebuttal import review, save
from prebuttal.__main__ import main
from prebuttal.first_read_report import panel
from prebuttal.inputs import load_input
from prebuttal.reading_units import reading_units
from prebuttal.render import html_report, reader_index
from prebuttal.report_layout import Layout, table_rows
from prebuttal.report_math import Typesetter
from prebuttal.report_media import pdf_images
from prebuttal.source import prepare


def read(path):
    paper = load_input(path, "intro", path.parent, True)
    return reading_units(paper, prepare(paper, "intro").intro_text, [])


def test_render_command_is_offline_and_does_not_change_evidence(tmp_path, capsys):
    path = tmp_path / "article.tex"
    tex_source(path)
    records = read(path)
    assert [u["kind"] for u in records] == ["paragraph", "figure", "theorem", "table"]
    notes = [note(), note(), note(), note(questions=[
        observation("P04-Q1", "Headset", r"Does this include $\vB$?")
    ])]
    calls = []
    with patch("prebuttal.batch.run", side_effect=first_batch(notes, calls)):
        report = review(path, transport="batch", first_read=True, cache=tmp_path / "cache")
    original = deepcopy(report)
    assert report["first_read"]["status"] == "ready"
    assert all(word not in json.dumps(calls) for word in ("private-plot", "Unscreened author", "image/png"))
    saved, rendered = tmp_path / "saved", tmp_path / "rendered"
    save(report, saved)
    with patch("prebuttal.__main__.review", side_effect=AssertionError), \
         patch("socket.socket.connect", side_effect=AssertionError), \
         patch("subprocess.Popen", side_effect=AssertionError):
        assert main([str(saved / "report.json"), "--render", "--layout-source", str(path), "-o", str(rendered)]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == str(rendered / "report.html") and "No requests" in captured.err
    for filename in ("report.md", "report.json"):
        assert (saved / filename).read_bytes() == (rendered / filename).read_bytes()
    html = (rendered / "report.html").read_text()
    assert report == original and html == html_report(report, source=path)
    assert "private-plot" not in html and str(tmp_path) not in html and "Never show" not in html
    html = html.split('id="first-read" aria-labelledby=', 1)[1].split('</section></main>')[0]
    assert html.count("<math ") >= 4 and html.count("<tr>") == 3 and html.count('scope="col"') == 2
    assert 'class="fr-result"' in html and 'class="fr-illustration"' in html
    assert "Device &amp; setting" in html and '<mark class="read-mark question"' in html
    image = Image.open(io.BytesIO(base64.b64decode(html.split("data:image/png;base64,")[1].split('"')[0])))
    assert image.size == (36, 16) and "Author" not in image.info


def test_transcription_math_comes_from_the_matching_source(tmp_path):
    path = tmp_path / "paper.tex"
    tex_source(path)
    text = PARAGRAPHS[0] + " The error on the unseen panel obeys B ≤ xᵢ²."
    records = [{"id": "P01", "kind": "paragraph", "text": text, "answer": note(questions=[
        observation("P01-Q1", "xᵢ²", "What was squared?")
    ])}]
    first = dict(records=records, unit_count=1, seal_sha256="saved", limitations=[])
    html = panel(first, path)[1]
    assert "fr-equation" in html and "<msubsup>" in html
    assert html.index("<mark") < html.index("<msubsup>") < html.index("</mark>")
    assert "image/png" not in html
    assert "<math " not in panel(first)[1]
    path.write_text(r"\section{Introduction}A description of a completely unrelated result. $x_i^2$.")
    unmatched = panel(first, path)[1]
    assert "<math " not in unmatched and "did not match" in unmatched


def test_reader_uses_only_unique_explicit_intro_citations():
    quote = "under </script> two conditions"
    target = {"citation": {"quote": quote, "block": "I0001"}}
    record = {"id": "P01", "text": "We measured " + quote}
    report = {
        "first_read": {"records": [record]},
        "intro": {"status": "withheld"},
        "body": {"targets": [target], "status": "ready"},
    }
    finding = {"citations": [{"block": "B0001", "quote": quote}], "level": "minor",
               "question": "Does I0001 cover this?", "action": "Check the conditions."}

    def links():
        raw = reader_index(report, [], [("rigor", "risk-rigor-1", finding)])
        assert "<" not in raw and "We measured" not in raw
        return json.loads(raw)["locations"]

    assert not links()
    finding["targets"] = [1]
    assert links() == {"risk-rigor-1": ["P01", quote]}
    finding["targets"] = ["I0001"]
    assert links() == {"risk-rigor-1": ["P01", quote]}
    report["first_read"]["records"].append({"id": "P02", "text": quote})
    assert not links()
    report["first_read"]["records"].pop()
    record["text"] += " and again " + quote
    assert not links()


def test_sized_braces_keep_formula_and_original_copy_text():
    raw = r"\[ \min\bigl\{x, y\bigr\} \]"
    result = Typesetter()(raw)
    assert "shadowrootmode" in result and ">{</mo>" in result and ">}</mo>" in result
    assert result.endswith(raw + "</span>")


def test_aliases_do_not_invent_or_split_unrecognized_expressions():
    math = Typesetter(original=r"Here $E_i = \frac{1}{2}$, with a bound $r_i + t$.")
    assert "<math " in math("A bound rᵢ + t.")
    assert math.quote_parts("Eᵢ = 1/2", "1") is None
    assert math("A bound yᵢ + t. <b>") == "A bound yᵢ + t. &lt;b&gt;"
    assert math("The cost was $5 to $12.") == "The cost was $5 to $12."
    assert "<math " not in Typesetter(original=r"Ambiguous $x_i$ or $\mathbf{x}_i$.")("xᵢ")


def test_local_markdown_images_are_confined_and_require_a_source(tmp_path):
    folder = tmp_path / "document"
    folder.mkdir()
    path = folder / "test.md"
    picture(tmp_path / "outside.png")
    picture(folder / "visible.png")
    (folder / "escape.png").symlink_to(tmp_path / "outside.png")
    for image in ("visible.png", "escape.png", "../outside.png", "https://example.org/a.png", "missing.png"):
        path.write_text("# Introduction\n" + PARAGRAPHS[0] + f"\n\n![plot]({image})\nFigure 1. Results by room.")
        records = read(path)
        with patch("socket.socket.connect", side_effect=AssertionError):
            layout = Layout(records, source=path)
        assert bool(layout.images) == (image == "visible.png"), (image, layout.notes)
        assert not Layout(records).images
        assert all(image not in r["text"] for r in records)


def test_tables_preserve_math_and_cross_cell_quotes_fall_back():
    text = "| Model | Difference |\n| :--- | ---: |\n| Test | $|x|$ |\n| Other | 10 |"
    record = dict(id="P01", text=text, kind="table", answer=note())
    first = dict(records=[record], seal_sha256="saved", limitations=[], unit_count=1)
    html = panel(first)[1]
    assert html.count("<tr>") == 3 and "<math " in html
    record["answer"] = note(questions=[observation("P01-Q1", "Test | $|x|$", "A comparison?")])
    html = panel(first)[1]
    assert "<table" not in html and "A comparison?" in html and 'id="source-01"' in html
    assert not table_rows("|a|b|\n|c|d|e|", None, [])


def test_pipe_tables_without_outer_pipes_and_mixed_prose():
    text = "Headset | Error\n:--- | ---:\nBlue | 10\nOrange | 20"
    record = dict(id="P01", text=text, kind="paragraph", answer=note())
    first = dict(records=[record], seal_sha256="saved", limitations=[], unit_count=1)
    assert panel(first)[1].count("<tr>") == 3
    record["text"] += "\nThe headset is a prototype."
    assert "<table" not in panel(first)[1] and "prototype" in panel(first)[1]


def make_pdf(path, repeated=False):
    writer = PdfWriter()
    page = writer.add_blank_page(600, 800)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    image = DecodedStreamObject()
    image[NameObject("/Type")] = NameObject("/XObject")
    image[NameObject("/Subtype")] = NameObject("/Form")
    image[NameObject("/BBox")] = ArrayObject([NumberObject(n) for n in (0, 0, 180, 50)])
    image[NameObject("/Resources")] = DictionaryObject()
    image.set_data(b"0 1 0 rg 0 0 180 50 re f")
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        NameObject("/XObject"): DictionaryObject({NameObject("/I"): writer._add_object(image)}),
    })
    stream = DecodedStreamObject()
    label = b"BT /F1 11 Tf 60 540 Td (Figure 8: Errors for listening panels.) Tj ET\n"
    stream.set_data(b"q 1 0 0 1 60 565 cm /I Do Q\n" + label
                    + (label.replace(b"60 540", b"60 510") if repeated else b"")
                    + b"BT /F1 11 Tf 60 430 Td (Table 1: Results for each recording room.) Tj ET\n"
                    + b"60 410 m 420 410 l S 60 370 m 420 370 l S 60 325 m 420 325 l S\n"
                    + b"BT /F1 11 Tf 60 290 Td (x + 1234 = 5678) Tj ET\n")
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


def test_pdf_uses_distinct_boxes_and_rejects_ambiguous_captions(tmp_path):
    path = tmp_path / "visual.pdf"
    make_pdf(path)
    records = [dict(id="P03", kind="table", text="Table 1: Results for each recording room."),
               dict(id="P07", kind="figure", text="Figure 8: Errors for listening panels."),
               dict(id="P08", kind="formula", text="x + 1234 = 5678")]
    images = pdf_images(path, records, equations=True)
    assert set(images) == {"P03", "P07", "P08"}
    assert images["P08"].span == (0, len(records[-1]["text"]))
    fig = Image.open(io.BytesIO(base64.b64decode(images["P07"].data)))
    assert fig.getpixel((fig.width // 2, fig.height // 2))[:3] == (0, 255, 0)
    assert 3 < fig.width / fig.height < 4
    wrong_label = dict(records[1], text="Figure 7: Errors for listening panels.")
    assert not pdf_images(path, [wrong_label])
    duplicate = dict(records[2], id="P09", text=records[2]["text"] * 2)
    assert not pdf_images(path, [records[2], duplicate], equations=True)
    make_pdf(path, repeated=True)
    assert "P07" not in pdf_images(path, records)
    assert not pdf_images(path, [dict(id="P01", kind="figure", text="Figure 8: A different experiment.")])
