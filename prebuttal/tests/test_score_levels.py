"""The score guide follows the reader's rubric without changing its requests."""

import json
from unittest.mock import patch

import pytest
from author_cases import TRANSFER, transfer_batch

from prebuttal import references, review, rubric
from prebuttal.__main__ import main
from prebuttal.model import INTRO, canonical, sha
from prebuttal.reader import author_request
from prebuttal.render import html_report, markdown


@pytest.fixture
def translations(tmp_path, monkeypatch):
    entries = json.loads(references.TRANSLATIONS.read_bytes())
    monkeypatch.setattr(references, "TRANSLATIONS", tmp_path / "translations.json")
    return entries


def test_named_criteria_survive_reordering_and_do_not_enter_requests(translations, tmp_path):
    source = rubric.integer_criteria()
    assert set(source) == {(dim, level) for dim in INTRO for level in range(5)}
    payload = {"test": "frozen-contract"}
    original = author_request("v1", payload)
    assert (
        original["custom_id"] == "4229118d866baa034fc51d9aa137579766af72bff0f1d06a70b0884e0fcc7195"
    )
    assert rubric.RUBRIC.read_text(encoding="utf-8") in original["body"]["input"][0]["content"]

    translations.reverse()
    for entry in translations:
        dim, level = entry["dimension"], entry["level"]
        text = f"Example for {dim} at level {level}."
        entry.update(text=text, pair_sha256=sha(canonical([dim, level, source[dim, level], text])))
    references.TRANSLATIONS.write_text(json.dumps(translations))
    assert author_request("v1", payload) == original
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        report = review({"introduction": TRANSFER}, transport="batch", cache=tmp_path)
    for render in (html_report, markdown):
        rendered = render(report)
        for dim in INTRO:
            section = rendered.split(f'id="intro-{dim}"', 1)[1].split("</details>")
            guide = next(part for part in section if "Scoring criteria (0–4)" in part)
            for level in range(5):
                assert f"Example for {dim} at level {level}." in guide


def test_transposed_english_fails_before_review_and_preserves_output(
    translations, tmp_path, capsys
):
    advance, support = [
        item
        for item in translations
        if item["level"] == 3 and item["dimension"] in ("advance", "support")
    ]
    advance["text"], support["text"] = support["text"], advance["text"]
    references.TRANSLATIONS.write_text(json.dumps(translations))
    out = tmp_path / "report"
    out.mkdir()
    previous = out / "report.html"
    previous.write_text("saved report")
    with patch("prebuttal.__main__.review") as reader:
        assert main([TRANSFER, "--intro-only", "-o", str(out)]) == 2
        reader.assert_not_called()
    output = capsys.readouterr()
    assert not output.out and "does not match the rubric" in output.err
    assert previous.read_text() == "saved report"


@pytest.mark.parametrize("error", ["missing", "duplicate", "extra", "blank", "invalid level"])
def test_each_criterion_has_exactly_one_translation(translations, error):
    if error == "missing":
        translations.pop()
    elif error == "duplicate":
        translations.append(translations[0])
    elif error == "extra":
        translations[0]["dimension"] = "unregistered"
    elif error == "blank":
        translations[0]["text"] = " "
    else:
        translations[0]["level"] = True
    references.TRANSLATIONS.write_text(json.dumps(translations))
    with pytest.raises(ValueError, match="translation"):
        references.score_levels()


def test_stale_translation_names_the_changed_source_cell(tmp_path, monkeypatch):
    source = rubric.integer_criteria()
    path = tmp_path / "rubric.md"
    text = rubric.RUBRIC.read_text(encoding="utf-8")
    path.write_text(
        text.replace(source["support", 3], "A different requirement."), encoding="utf-8"
    )
    monkeypatch.setattr(rubric, "RUBRIC", path)
    with pytest.raises(ValueError, match="support 3"):
        references.score_levels()
