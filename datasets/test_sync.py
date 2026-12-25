"""Exercise sync with synthetic inputs only. Never contact an upstream host."""

import json
import sys
from hashlib import sha256

import pytest

import datasets
from datasets import legacy, sync
from datasets.__main__ import main
from prebuttal.tests.author_cases import PAPER, pdf_bytes


def pin(url, raw):
    return {"url": url, "sha256": sha256(raw).hexdigest()}


def test_checkout_includes_registered_editions():
    # Only verify the packaged bytes. Never decode manuscript or review rows here.
    root = legacy.ROOT / "datasets/peer_editions"
    assert {p.name for p in root.iterdir() if p.is_dir()} == legacy.EDITION_MANIFESTS.keys()
    for name, expected in legacy.EDITION_MANIFESTS.items():
        folder = root / name
        manifest = json.loads(legacy.lock_read(folder / "manifest.json", expected))
        assert set(manifest["tables"]) == {"roster", "inputs", "early_scores", "outcomes"}
        paths = set()
        for parts in manifest["tables"].values():
            assert parts
            for part in parts:
                path = folder / part["file"]
                assert path.suffix == ".jsonl" and path not in paths
                paths.add(path)
                raw = legacy.lock_read(path, part["sha256"])
                assert raw.count(b"\n") == part["rows"]
        assert paths == set(folder.glob("*.jsonl"))


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    root = tmp_path / "checkout"
    root.mkdir()
    monkeypatch.setenv("PREBUTTAL_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(legacy, "ROOT", root)
    monkeypatch.setattr(legacy, "ccf", list)
    monkeypatch.setattr(legacy, "EDITION_MANIFESTS", {})
    monkeypatch.setattr(sync, "MANIFEST", root / "sources.jsonl")
    monkeypatch.setattr(sync, "fetch", lambda url: pytest.fail(f"Unexpected request for {url}"))
    return root


def register(*rows):
    sync.MANIFEST.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_download_reuse_repair_and_atomic_failure(checkout, monkeypatch):
    lines = ["1 Introduction", PAPER["introduction"]]
    for n, section in enumerate(PAPER["body"], 2):
        lines.extend([f"{n} {section['section']}", section["text"]])
    raw = pdf_bytes(lines)  # Contains an author in PDF metadata.
    ref = pin("https://example.org/v1.pdf", raw)
    row = dict(ref, conference="Example-2024", manuscript_version="published")
    register(row)
    calls = []

    def download(url):
        calls.append(url)
        return raw, "application/pdf"

    monkeypatch.setattr(sync, "fetch", download)
    assert sync.sync() == 0
    (first,) = datasets.query()
    key = first["id"]
    assert first["decision"] is None and key != ref["sha256"]
    assert datasets.manuscript(key) == PAPER
    assert datasets.sources(key)["url"] == ref["url"]
    cached = datasets.data_dir() / "raw" / ref["sha256"]
    assert cached.read_bytes() == raw
    register(dict(row, decision="Oral"))
    assert sync.sync() == sync.sync(offline=True) == 0
    assert datasets.query(decision=["Poster", "Oral"])[0]["id"] == key
    assert calls == [ref["url"]]
    cached.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Damaged"):
        sync.sync(offline=True)
    assert sync.sync() == 0
    assert cached.read_bytes() == raw and calls == [ref["url"]] * 2
    register(dict(row, sha256="0" * 64))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        sync.sync()
    assert not (cached.parent / ("0" * 64)).exists()
    assert datasets.query(decision="Oral")[0]["id"] == key


def test_reviews_require_matched_forum_and_early_evidence(checkout):
    raw = datasets.data_dir() / "raw"
    raw.mkdir(parents=True)

    def cache(name, data):
        payload = json.dumps(data).encode()
        ref = pin("https://example.org/" + name, payload)
        (raw / ref["sha256"]).write_bytes(payload)
        return ref

    row = dict(
        cache("paper.json", PAPER),
        conference="ICLR-2025",
        manuscript_version="submitted",
        forum="A",
        rebuttal_start_ms=1700000000000,
    )
    note = {
        "id": "R",
        "forum": "A",
        "replyto": "A",
        "mdate": 1699999999999,
        "invitations": ["ICLR.cc/2025/Conference/Submission1/-/Official_Review"],
        "content": {"weaknesses": {"value": "Missing control."}, "rating": {"value": "6: OK"}},
    }
    early = cache("early", {"notes": [note]})
    late = cache("late", dict(note, id="S", tmdate=1700000000000))
    register(dict(row, reviews=[early, late]))
    assert sync.sync(offline=True) == 0
    (item,) = datasets.query(conference="ICLR-2025", manuscript_version="submitted")
    assert datasets.manuscript(item["id"]) == PAPER
    expected = {"text": "Missing control.", "rating": 6}
    assert datasets.reviews(item["id"]) == [expected, expected]
    assert datasets.reviews(item["id"], before_rebuttal=True) == [expected]
    register(dict(row, forum="B", reviews=[early]))
    with pytest.raises(ValueError, match="official review"):
        sync.sync(offline=True)


def edition_tables():
    intro = PAPER["introduction"]
    fingerprint = sha256(intro.encode()).hexdigest()
    roster = {
        "id": "entry",
        "forum": "https://openreview.net/forum?id=entry",
        "blind_id": "blind",
        "status": "ready",
        "source_form": "archived_anonymous_pdf",
        "content_sha256": fingerprint,
        "version_sha256": "1" * 64,
    }
    return {
        "roster": [roster],
        "inputs": [{"blind_id": "blind", "introduction": intro, "content_sha256": fingerprint}],
        "early_scores": [
            {"id": "entry", "status": "observed", "ratings": [4], "timing": "predecision_snapshot"}
        ],
        "outcomes": [{"id": "entry", "status": "included", "label": "Accept (Poster)"}],
    }


def write_edition(checkout, tables, edition="ICLR 2026", *, split=False):
    slug = edition.lower().replace(" ", "-")
    path = checkout / "datasets/peer_editions" / slug
    path.mkdir(parents=True)
    manifest = {"edition": edition, "tables": {}}
    for name, rows in tables.items():
        parts = manifest["tables"][name] = []
        chunks = [[row] for row in rows] if split and rows else [rows]
        for i, chunk in enumerate(chunks, 1):
            file = path / (f"{name}-{i:03}.jsonl" if split else f"{name}.jsonl")
            blob = b"".join(json.dumps(row).encode() + b"\n" for row in chunk)
            file.write_bytes(blob)
            parts.append(
                {"file": file.name, "rows": len(chunk), "sha256": sha256(blob).hexdigest()}
            )
    raw = json.dumps(manifest).encode()
    (path / "manifest.json").write_bytes(raw)
    legacy.EDITION_MANIFESTS[slug] = sha256(raw).hexdigest()
    return path


@pytest.fixture
def edition_path(checkout):
    return write_edition(checkout, edition_tables())


def test_edition_join_preserves_unknowns_and_checks_bytes(edition_path):
    assert sync.sync(offline=True) == 0
    (result,) = datasets.query(conference="ICLR-2026", decision="Poster")
    assert result["manuscript_version"] == "unknown"
    assert (
        datasets.sources(result["id"])["manifest"]
        == "datasets/peer_editions/iclr-2026/manifest.json"
    )
    assert datasets.reviews(result["id"]) == [{"text": None, "rating": 4}]
    assert datasets.reviews(result["id"], before_rebuttal=True) == []
    (edition_path / "inputs.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed: iclr-2026/inputs"):
        sync.sync(offline=True)
    assert datasets.manuscript(result["id"]) == {"introduction": PAPER["introduction"], "body": []}


def test_all_parts_are_required_and_joined_by_id(checkout):
    rows = edition_tables()
    other = "Second anonymous introduction."
    content = sha256(other.encode()).hexdigest()
    rows["roster"].append(
        dict(
            rows["roster"][0],
            id="second",
            blind_id="two",
            version_sha256="2" * 64,
            content_sha256=content,
        )
    )
    rows["inputs"].insert(0, {"blind_id": "two", "introduction": other, "content_sha256": content})
    rows["early_scores"].append(dict(rows["early_scores"][0], id="second", ratings=[7]))
    path = write_edition(checkout, rows, split=True)
    assert sync.sync(offline=True) == 0
    papers = datasets.query()
    assert len(papers) == 2
    (second,) = [p for p in papers if p["decision"] is None]
    assert datasets.manuscript(second["id"])["introduction"] == other
    assert datasets.reviews(second["id"]) == [{"text": None, "rating": 7}]
    (path / "inputs-002.jsonl").unlink()
    with pytest.raises(ValueError, match="Missing registered source: iclr-2026/inputs-002"):
        sync.sync(offline=True)
    assert datasets.query() == papers


@pytest.mark.parametrize(
    "missing", ["collection", "edition", "manifest.json", "early_scores.jsonl"]
)
def test_missing_snapshot_stops_cli_and_preserves_index(edition_path, missing, monkeypatch, capsys):
    assert sync.sync(offline=True) == 0
    capsys.readouterr()
    index = datasets.data_dir() / "papers.sqlite3"
    previous = index.read_bytes()
    target = {"collection": edition_path.parent, "edition": edition_path}.get(
        missing, edition_path / missing
    )
    target.rename(edition_path.parent.parent / "removed")
    monkeypatch.setattr(sys, "argv", ["datasets", "sync", "--offline"])
    assert main() == 2
    output = capsys.readouterr()
    assert not output.out and "Missing registered source: iclr-2026/" in output.err
    assert index.read_bytes() == previous


def test_manifest_cannot_authorize_its_own_replacement_tables(edition_path):
    path = edition_path / "manifest.json"
    manifest = json.loads(path.read_bytes())
    file = edition_path / "early_scores.jsonl"
    file.write_bytes(b"")
    manifest["tables"]["early_scores"][0].update(sha256=sha256(b"").hexdigest(), rows=0)
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="changed: iclr-2026/manifest.json"):
        sync.sync(offline=True)
    assert not (datasets.data_dir() / "papers.sqlite3").exists()


@pytest.mark.parametrize("missing", ["manifest.json", "inputs.jsonl"])
def test_empty_edition_is_required_even_when_another_edition_has_data(
    checkout, edition_path, missing
):
    tables = {
        "roster": [{"id": "missing", "status": "unavailable"}],
        "inputs": [],
        "early_scores": [],
        "outcomes": [],
    }
    empty = write_edition(checkout, tables, "Example 2027")
    assert sync.sync(offline=True) == 0
    assert len(datasets.query()) == 1
    (empty / missing).unlink()
    with pytest.raises(ValueError, match="Missing registered source: example-2027/"):
        sync.sync(offline=True)


@pytest.mark.parametrize(
    "table, error",
    [
        ("roster", "Duplicate id"),
        ("inputs", "Missing or reused introduction"),
        ("early_scores", "outside the roster"),
        ("outcomes", "outside the roster"),
    ],
)
def test_snapshot_requires_consistent_keys(checkout, table, error):
    rows = edition_tables()
    if table == "roster":
        rows[table] *= 2
    elif table == "inputs":
        rows[table][0]["blind_id"] = "unmatched"
    else:
        rows[table][0]["id"] = "unmatched"
    write_edition(checkout, rows, split=True)
    with pytest.raises(ValueError, match=error):
        sync.sync(offline=True)


def test_wrong_registered_count_stops_before_optional_downloads(edition_path, monkeypatch):
    path = edition_path / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["tables"]["inputs"][0]["rows"] = 2
    path.write_text(json.dumps(manifest))
    legacy.EDITION_MANIFESTS[edition_path.name] = sha256(path.read_bytes()).hexdigest()
    paper = dict(
        PAPER,
        source=pin("https://example.org/paper.pdf", b"old bytes"),
        conference="Example-2025",
        manuscript_version="unknown",
    )
    monkeypatch.setattr(legacy, "ccf", lambda: [paper])
    with pytest.raises(ValueError, match="Wrong row count in iclr-2026/inputs"):
        sync.sync()


def test_edition_and_added_version_share_one_submission(edition_path):
    payload = json.dumps(PAPER).encode()
    ref = pin("https://example.org/revised.json", payload)
    raw = datasets.data_dir() / "raw"
    raw.mkdir(parents=True)
    (raw / ref["sha256"]).write_bytes(payload)
    register(dict(ref, conference="ICLR-2026", manuscript_version="published", forum="entry"))

    assert sync.sync(offline=True) == 0
    assert len(datasets.query()) == 1
    (original,) = datasets.query(manuscript_version="unknown")
    (revised,) = datasets.query(manuscript_version="published")
    assert len(datasets.query(all_versions=True)) == 2
    assert datasets.sources(original["id"])["forum"] == "entry"
    assert datasets.sources(original["id"])["other_versions"] == [revised["id"]]
    assert datasets.sources(revised["id"])["other_versions"] == [original["id"]]


def test_no_network_or_inline_text(checkout):
    row = dict(
        pin("https://example.org/paper.pdf", b""),
        conference="ICLR-2025",
        manuscript_version="submitted",
    )
    register(row)
    with pytest.raises(ValueError, match="Missing local"):
        sync.sync(offline=True)
    register(dict(row, introduction="Do not commit this."))
    with pytest.raises(ValueError, match="Unexpected fields"):
        sync.sync()
    with pytest.raises(FileNotFoundError, match="datasets sync"):
        datasets.query()


def test_optional_original_does_not_replace_historical_text(checkout, monkeypatch):
    ref = pin("https://example.org/paper.pdf", b"old bytes")
    historical = {
        "source": dict(ref, key="historic"),
        "introduction": PAPER["introduction"],
        "conference": "Example-2025",
        "manuscript_version": "unknown",
    }
    monkeypatch.setattr(legacy, "ccf", lambda: [historical])
    assert sync.sync(offline=True) == 0
    (item,) = datasets.query()
    monkeypatch.setattr(sync, "fetch", lambda url: (b"revised bytes", "application/pdf"))
    assert sync.sync() == 1
    assert datasets.manuscript(item["id"])["introduction"] == PAPER["introduction"]
    assert not (datasets.data_dir() / "raw" / ref["sha256"]).exists()


def test_exposed_identity_in_submission_stops_sync(checkout, monkeypatch):
    raw = json.dumps(dict(PAPER, front="Authors: Nina Example")).encode()
    ref = pin("https://example.org/submission.json", raw)
    register(dict(ref, conference="ICLR-2025", manuscript_version="submitted"))
    monkeypatch.setattr(sync, "fetch", lambda url: (raw, "application/json"))
    with pytest.raises(ValueError, match="failed screening"):
        sync.sync()
    assert not (datasets.data_dir() / "papers.sqlite3").exists()


@pytest.fixture
def study(checkout, monkeypatch):
    """Two versions sharing one human note, one withheld paper and one revision."""
    from datasets import history

    (checkout / "old.pdf").write_bytes(b"old source")
    receipt = {"id": "R", "modified_ms": 10, "text": "Check the comparison."}

    def papers(store):
        note = history.review(receipt, 7, True, raw=store.keep(b"human note"))
        yield {
            "source": {"forum": "F", "sha256": store.save("old.pdf")},
            "conference": "Example-2025",
            "manuscript_version": "submitted",
            "introduction": "First version",
            "reviews": [note],
        }
        yield {
            "source": {"forum": "F", "sha256": store.keep(b"new source")},
            "conference": "Example-2025",
            "manuscript_version": "pre_review",
            "reviews": [dict(note, bound=False)],
            **PAPER,
        }
        yield {
            "source": {"sha256": store.keep(b"withheld"), "withheld": "Byline"},
            "conference": "Example-2024",
            "manuscript_version": "unknown",
            "introduction": "",
        }

    def pairs(store):
        yield {
            "revision": "real_revision",
            "versions": [
                {"source": {"sha256": store.keep(t.encode())}, "introduction": t}
                for t in ("First version", "Private edit")
            ],
        }

    monkeypatch.setattr(history, "iclr", papers)
    monkeypatch.setattr(history, "historical", lambda store: [])
    monkeypatch.setattr(history, "published", lambda store: [])
    monkeypatch.setattr(history, "revisions", pairs)
    assert sync.sync(import_from=checkout) == 0
    return checkout


def test_online_or_offline_sync_independent_of_retired_study(study, monkeypatch):
    from datasets import history

    (first,) = datasets.query()
    assert datasets.query(has_body=True) == [first]
    key = first["id"]
    assert datasets.manuscript(key) == PAPER
    (old,) = datasets.query(manuscript_version="submitted")
    assert len(datasets.query(all_versions=True)) == 2
    source = datasets.sources(key)
    assert source["other_versions"] == [old["id"]]
    assert datasets.raw(source["sha256"]).read_bytes() == b"new source"
    assert datasets.raw(source["review_sources"][0]["sha256"]).read_bytes() == b"human note"
    assert datasets.reviews(key, version_bound=True) == []
    assert datasets.reviews(key, before_rebuttal=True) == datasets.reviews(
        old["id"], version_bound=True
    )
    assert (
        datasets.sources(old["id"])["review_sources"][0]["id"] == source["review_sources"][0]["id"]
    )
    (pair,) = datasets.revisions()
    assert pair["original"] == old["id"] and pair["consensus"] is None
    assert datasets.manuscript(pair["revised"])["introduction"] == "Private edit"
    (blocked,) = datasets.query(conference="Example-2024", include_unavailable=True)
    assert datasets.sources(blocked["id"])["withheld"] == "Byline"
    with pytest.raises(ValueError, match="screened"):
        datasets.manuscript(blocked["id"])
    (study / "old.pdf").unlink()
    (datasets.data_dir() / "papers.sqlite3").unlink()
    monkeypatch.setattr(history, "export", lambda *args: pytest.fail("Reopened retired study"))
    assert sync.sync(offline=True) == sync.sync() == 0
    assert datasets.query() == [first] and datasets.revisions() == [pair]


def test_damaged_archive_does_not_discard_private_data(study):
    saved = datasets.query()
    root = datasets.data_dir()
    pin = root / "history.sha256"
    data = pin.read_bytes()
    pin.unlink()
    with pytest.raises(ValueError, match="history.sha256"):
        sync.sync(offline=True)
    pin.write_bytes(data)
    old = datasets.query(manuscript_version="submitted")[0]["id"]
    path = datasets.raw(datasets.sources(old)["sha256"])
    path.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="damaged"):
        sync.sync(offline=True)
    assert datasets.query() == saved
    assert sync.sync(import_from=study) == 0 and pin.read_bytes() == data
    assert path.read_bytes() == b"old source"


def test_conflicting_review_does_not_replace_index_or_pin(study, monkeypatch):
    from datasets import history

    saved = datasets.query()
    pin = datasets.data_dir() / "history.sha256"
    check = pin.read_bytes()
    initial = history.iclr

    def changed(store):
        for row in initial(store):
            if row["manuscript_version"] == "pre_review":
                row["reviews"][0]["modified"] += 1
            yield row

    monkeypatch.setattr(history, "iclr", changed)
    with pytest.raises(ValueError, match="Conflicting human review"):
        sync.sync(import_from=study)
    assert datasets.query() == saved and pin.read_bytes() == check


def test_exact_historical_grade_needs_the_registered_revision():
    from datasets import _notes, history

    ref = {
        "id": "R",
        "forum": "F",
        "text_sha256": sha256(b"One\nTwo").hexdigest(),
        "text": "One\nTwo",
        "modified_ms": 1600000000000,
        "first_author_reply_ms": 1600000000001,
    }
    note = {
        "id": "R",
        "replyto": "F",
        "forum": "F",
        "mdate": ref["modified_ms"],
        "signatures": ["Reviewer_1"],
        "invitations": ["ICLR.cc/2025/Conference/Submission1/-/Official_Review"],
        "content": {
            "strengths": {"value": "One"},
            "weaknesses": {"value": "Two"},
            "rating": {"value": "6: OK"},
        },
    }
    assert _notes.exact_note(note, ref, "ICLR-2025") == 6
    for other in [
        dict(note, replyto="other"),
        dict(note, mdate=ref["modified_ms"] - 1),
        dict(note, content=dict(note["content"], weaknesses="Changed")),
        dict(note, content=dict(note["content"], recommendation="7")),
    ]:
        assert _notes.exact_note(other, ref, "ICLR-2025") is None
    late = dict(ref, first_author_reply_ms=ref["modified_ms"])
    assert _notes.exact_note(note, late, "ICLR-2025") is None
    with pytest.raises(ValueError, match="pre-response"):
        history.review(late, 6, True)
