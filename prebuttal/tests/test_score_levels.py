"""The English standard feeds both reports. The model keeps the frozen V1 protocol."""

import hashlib
from base64 import urlsafe_b64encode
from importlib import metadata
from unittest.mock import patch

import pytest
from author_cases import TRANSFER, transfer_batch

from prebuttal import references, review, rubric
from prebuttal.__main__ import main
from prebuttal.model import INTRO
from prebuttal.reader import author_request, request_for
from prebuttal.render import html_report, markdown


@pytest.fixture
def standard(tmp_path, monkeypatch):
    """Give each named section distinct wording and reverse both section and row order."""
    path = tmp_path / "rubric.en.md"
    parts = [
        "# Rubric",
        "## Central claim\n\nClaim rule.",
        "## Score scale\n\nScale rule.",
        "## Half points\n\nHalf point rule.",
    ]
    for dim, title in reversed(INTRO.items()):
        rows = "\n".join(
            f"| {i} | Example for {dim} at level {i}. |" for i in range(4, -1, -1)
        )
        parts.append(
            f"## {title}\n\nQuestion for {dim}?\n\n| Score | Criterion |\n| --- | --- |\n{rows}"
        )
    path.write_text("\n\n".join(parts), encoding="utf-8")
    monkeypatch.setattr(references, "RUBRIC_PATH", path)
    return path


def test_report_uses_english_sections_and_scores_by_name(
    standard, tmp_path, monkeypatch
):
    with patch("prebuttal.reader.batch.run", side_effect=transfer_batch):
        report = review({"introduction": TRANSFER}, transport="batch", cache=tmp_path)
    # Rendering a saved read needs no access to the Chinese protocol text.
    monkeypatch.setattr(rubric, "RUBRIC", tmp_path / "missing-v1.md")
    for render in (html_report, markdown):
        rendered = render(report)
        for rule in ("Claim rule.", "Scale rule.", "Half point rule."):
            assert rule in rendered
        for dim in INTRO:
            assert f"Question for {dim}?" in rendered
            section = rendered.split(f'id="intro-{dim}"', 1)[1].split("</details>")
            guide = next(part for part in section if "Scoring criteria (0–4)" in part)
            positions = [
                guide.index(f"Example for {dim} at level {i}.") for i in range(5)
            ]
            assert positions == sorted(positions)
            assert "Half point rule." in guide


def test_model_uses_only_the_frozen_protocol(standard):
    payload = {"test": "frozen-contract"}
    original = author_request("v1", payload)
    assert (
        original["custom_id"]
        == "4229118d866baa034fc51d9aa137579766af72bff0f1d06a70b0884e0fcc7195"
    )
    protocol = rubric.RUBRIC.read_text(encoding="utf-8")
    for request in (original, request_for("v1", payload)):
        prompt = request["body"]["input"][0]["content"]
        assert protocol in prompt and "Claim rule." not in prompt
    standard.unlink()
    assert author_request("v1", payload) == original


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("## Half points", "## Missing"),
        ("## Evidence for the claim", "## Another dimension"),
        ("## Score scale", "## Central claim"),
        ("| 3 | Example for support at level 3. |", ""),
        ("| 3 | Example for support at level 3. |", "| 3 |  |"),
        ("| 3 |", "| 2 |"),
        ("| 4 |", "| 5 |"),
        ("| 0 |", "| 0 | Extra |"),
    ],
)
def test_invalid_english_standard_is_rejected(standard, before, after):
    text = standard.read_text(encoding="utf-8")
    standard.write_text(text.replace(before, after, 1), encoding="utf-8")
    with pytest.raises(ValueError, match="rubric"):
        references.read_rubric()


def test_installed_text_swap_fails_before_review_and_preserves_output(
    standard, tmp_path, capsys, monkeypatch
):
    info = tmp_path / "prebuttal.dist-info"
    info.mkdir()
    raw = standard.read_bytes()
    digest = urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
    (info / "RECORD").write_text(f"{standard.name},sha256={digest},{len(raw)}\n")
    monkeypatch.setattr(
        metadata, "files", lambda _: metadata.Distribution.at(info).files
    )
    levels = references.read_rubric().levels
    first, second = levels["advance"][3], levels["support"][3]
    text = (
        raw.decode()
        .replace(first, "SWAP")
        .replace(second, first)
        .replace("SWAP", second)
    )
    standard.write_text(text, encoding="utf-8")

    out = tmp_path / "report"
    out.mkdir()
    previous = out / "report.html"
    previous.write_text("saved report")
    with patch("prebuttal.__main__.review") as reader:
        assert main([TRANSFER, "--intro-only", "-o", str(out)]) == 2
        reader.assert_not_called()
    output = capsys.readouterr()
    assert not output.out and "Installed English rubric changed" in output.err
    assert previous.read_text() == "saved report"
    standard.write_bytes(raw)
    assert references.read_rubric().levels == levels
