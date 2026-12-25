"""Local research data. Only manuscript() returns input for a reader."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path


def data_dir():
    default = Path.home() / ".local" / "share" / "prebuttal"
    return Path(os.environ.get("PREBUTTAL_DATA") or default).expanduser().resolve()


def _read(sql, args):
    path = data_dir() / "papers.sqlite3"
    if not path.is_file():
        raise FileNotFoundError("Run python -m datasets sync from the checkout first.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, args)]


def query(
    *,
    conference=None,
    manuscript_version=None,
    decision=None,
    has_body=None,
    all_versions=False,
    include_unavailable=False,
):
    """Choose one readable version per submission after filtering, unless requested otherwise."""
    where = "conference IS NOT NULL"
    args = []
    if not include_unavailable:
        where += " AND introduction != ''"
    if has_body is not None:
        where += " AND (body != '[]') = ?"
        args.append(has_body)
    for key, value in (
        ("conference", conference),
        ("manuscript_version", manuscript_version),
        ("decision", decision),
    ):
        if value is not None:
            items = [value] if isinstance(value, str) else list(value)
            where += f" AND {key} IN ({','.join('?' for _ in items)})"
            args.extend(items)
    return _read(
        f"""
        SELECT id, conference, manuscript_version, decision FROM (
            SELECT id, conference, manuscript_version, decision,
                row_number() OVER (PARTITION BY submission ORDER BY
                    (body != '[]') DESC, (introduction != '') DESC,
                    (manuscript_version = 'submitted') DESC, id) AS preference
            FROM manuscripts WHERE {where}
        ) WHERE preference = 1 OR ? ORDER BY id
        """,
        [*args, all_versions],
    )


def _one(columns, paper_id):
    rows = _read(f"SELECT {columns} FROM manuscripts WHERE id = ?", (paper_id,))
    if not rows:
        raise KeyError(paper_id)
    return rows[0]


def manuscript(paper_id):
    """Return only the introduction and available body sections in reading order."""
    row = _one("introduction, body", paper_id)
    if not row["introduction"]:
        raise ValueError("No screened manuscript available. Check sources() for the reason.")
    row["body"] = json.loads(row["body"])
    return row


def reviews(paper_id, *, before_rebuttal=False, version_bound=False):
    """Return human observations. A missing comment or rating is None."""
    return _read(
        "SELECT text, rating FROM review_links l JOIN reviews r ON l.review = r.id "
        "WHERE l.manuscript = ? AND (NOT ? OR l.before_rebuttal) "
        "AND (NOT ? OR l.version_bound) ORDER BY l.rowid",
        (paper_id, before_rebuttal, version_bound),
    )


def sources(paper_id):
    """Return provenance for auditing. Identifying information can appear here."""
    row = _one("source, submission", paper_id)
    source = json.loads(row["source"])
    source["other_versions"] = [
        v["id"]
        for v in _read(
            "SELECT id FROM manuscripts WHERE submission = ? AND id != ? ORDER BY id",
            (row["submission"], paper_id),
        )
    ]
    source["review_sources"] = _read(
        "SELECT r.id, r.modified AS modified_ms, l.before_rebuttal, l.version_bound, l.raw AS sha256 "
        "FROM review_links l JOIN reviews r ON l.review = r.id "
        "WHERE l.manuscript = ? ORDER BY l.rowid",
        (paper_id,),
    )
    return source


def raw(sha256):
    """Verify a local original and return its path. Never make a network request."""
    from .history import checked_path

    return checked_path(data_dir() / "raw", sha256)


def revisions():
    """Return paired texts by reference. The historical pilot has no adjudicated labels."""
    return _read("SELECT *, NULL AS consensus FROM revisions ORDER BY original, revised", ())
