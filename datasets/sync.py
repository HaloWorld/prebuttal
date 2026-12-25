"""Build a local index from the checkout, pinned public sources and optional private archive."""

import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs

from filelock import FileLock

from prebuttal.inputs import LIMIT, fetch, parse_document, web_url
from prebuttal.source import blocked, prepare
from prebuttal.storage import digest, write_bytes

from . import data_dir, history, legacy

MANIFEST = Path(__file__).with_name("sources.jsonl")
VERSIONS = {"submitted", "pre_review", "published", "unknown"}
DECISIONS = {None, "Accept", "Oral", "Spotlight", "Poster", "Reject", "Withdrawn", "Desk Reject"}


class Archive:
    """Verify cached bytes on every use and publish new bytes only after verification."""

    def __init__(self, root, offline):
        self.raw = root / "raw"
        self.offline = offline
        self.last_request = {}
        self.downloads = 0

    def read(self, ref, *, optional=False):
        url, expected = ref["url"], ref["sha256"]
        if not isinstance(url, str):
            raise TypeError("Expected a public HTTPS link.")
        location = web_url(url)
        if location.scheme != "https" or not re.fullmatch("[0-9a-f]{64}", expected):
            raise ValueError("Each source needs an HTTPS URL and a lowercase SHA-256.")
        path = self.raw / expected
        if path.is_file():
            raw = path.read_bytes()
            if digest(raw) == expected:
                return raw
            if self.offline:
                raise ValueError(f"Damaged local source {expected}. Rerun online to repair.")
        if self.offline:
            if optional:
                return None
            raise ValueError(f"Missing local source {expected}. Rerun online to fetch it.")
        host = location.hostname
        if host in self.last_request:
            time.sleep(max(0, 3 - (time.monotonic() - self.last_request[host])))
        print(f"Fetching {host} ({expected[:12]})", file=sys.stderr)
        self.last_request[host] = time.monotonic()
        try:
            raw, _ = fetch(url)
        except HTTPException as exc:
            raise ValueError(f"Incomplete response for {expected}.") from exc
        if len(raw) > LIMIT or digest(raw) != expected:
            raise ValueError(f"Size limit or SHA-256 mismatch for {expected}.")
        write_bytes(path, raw)
        self.downloads += 1
        return raw


def _reviews(row, archive):
    if not row.get("reviews"):
        return
    forum = row["forum"]
    location = web_url(row["url"])
    if location.hostname in {"openreview.net", "www.openreview.net"}:
        ref_id = parse_qs(location.query).get("id")
        if ref_id and ref_id != [forum]:
            raise ValueError("The OpenReview PDF and reviews refer to different submissions.")
    cutoff = row.get("rebuttal_start_ms")
    if cutoff is not None and (type(cutoff) is not int or not 10**12 <= cutoff < 10**13):
        raise ValueError("Use Unix milliseconds for rebuttal_start_ms.")
    seen = set()
    for ref in row["reviews"]:
        if set(ref) != {"url", "sha256"}:
            raise ValueError("Use only url and sha256 for each review receipt.")
        receipt = json.loads(archive.read(ref))
        if not isinstance(receipt, dict):
            raise TypeError("Expected one review note.")
        (note,) = receipt.get("notes", [receipt])
        if not isinstance(note, dict) or not isinstance(note.get("content"), dict):
            raise TypeError("Missing review content.")
        prefix = row["conference"].replace("-", ".cc/") + "/Conference/"
        invitations = note.get("invitations") or [note.get("invitation", "")]
        if (
            not forum
            or note.get("forum") != forum
            or note.get("replyto") != forum
            or not note.get("id")
            or note["id"] in seen
            or note.get("ddate")
            or not any(
                isinstance(i, str) and i.startswith(prefix) and i.endswith("/Official_Review")
                for i in invitations
            )
        ):
            raise ValueError("Expected a distinct official review for this submission.")
        seen.add(note["id"])
        content = {
            k: v.get("value") if isinstance(v, dict) else v for k, v in note["content"].items()
        }
        fields = (
            "summary",
            "main_review",
            "review",
            "strengths",
            "weaknesses",
            "strengths_and_weaknesses",
            "strength_and_weaknesses",
            "questions",
        )
        text = "\n\n".join(content[k] for k in fields if content.get(k))
        value = content.get("rating", content.get("recommendation"))
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:[:：–-].*)?", str(value), re.DOTALL)
        rating = float(match[1]) if match else None
        if not text.strip() and rating is None:
            raise ValueError("No recognized review text or overall score.")
        modified = [note[k] for k in ("tmdate", "mdate") if note.get(k) is not None]
        before = (
            cutoff is not None
            and bool(modified)
            and all(type(t) is int and 10**12 <= t < cutoff for t in modified)
        )
        yield {
            "key": digest(note["id"].encode()),
            "text": text or None,
            "rating": rating,
            "modified": note.get("tmdate") or note.get("mdate"),
            "before": before,
            "bound": None,
            "raw": ref["sha256"],
        }


def additions(archive):
    if not MANIFEST.exists():
        return
    allowed = {
        "conference",
        "manuscript_version",
        "decision",
        "url",
        "sha256",
        "license",
        "reviews",
        "forum",
        "rebuttal_start_ms",
    }
    for number, line in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
            if (
                not isinstance(row, dict)
                or set(row) - allowed
                or not re.fullmatch(r"\S(?:.*\S)?-\d{4}", row["conference"])
            ):
                raise ValueError("Unexpected fields or invalid conference edition.")
            if row["manuscript_version"] not in VERSIONS or row.get("decision") not in DECISIONS:
                raise ValueError("Unknown manuscript version or decision.")
            raw = archive.read(row)
            suffix = Path(web_url(row["url"]).path).suffix.lower()
            paper = parse_document(raw, suffix, "", "full")
            screening = "author" if row["manuscript_version"] == "published" else "strict"
            source = prepare(paper, "full", anonymity=screening)
            if blocked(source.intro_check):
                raise ValueError("The introduction failed screening.")
            body = (
                []
                if blocked(source.body_check)
                else [
                    {"section": source.sections[k], "text": text} for k, text in source.body.items()
                ]
            )
            yield {
                "conference": row["conference"],
                "manuscript_version": row["manuscript_version"],
                "introduction": source.intro_text,
                "body": body,
                "decision": row.get("decision"),
                "reviews": list(_reviews(row, archive)),
                "source": row,
            }
        except (ValueError, TypeError, KeyError, OSError) as exc:
            raise ValueError(f"{MANIFEST.name} line {number}: {exc}") from exc


def _insert(db, row):
    source = row["source"]
    key = digest(("prebuttal:" + source["sha256"]).encode())[:32]
    submission = digest(("forum:" + source["forum"]).encode())[:32] if source.get("forum") else key
    if not row["introduction"] and not source.get("withheld"):
        raise ValueError("Missing manuscript text or withholding reason")
    db.execute(
        "INSERT INTO manuscripts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            key,
            submission,
            row["conference"],
            row["manuscript_version"],
            row.get("decision"),
            row["introduction"],
            json.dumps(row.get("body", []), ensure_ascii=False),
            json.dumps(source),
        ),
    )
    for pos, receipt in enumerate(row.get("reviews", [])):
        if isinstance(receipt, dict):
            note = receipt["key"]
            text, rating, early = receipt["text"], receipt["rating"], receipt["before"]
            modified, bound, raw = receipt["modified"], receipt["bound"], receipt["raw"]
        else:
            text, rating, early = receipt
            note, modified, bound, raw = f"{key}:{pos}", None, None, None
        # Reused notes count once. A score cannot silently move to a different revision.
        result = db.execute(
            """
            INSERT INTO reviews VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET rating=coalesce(rating,excluded.rating)
            WHERE submission=excluded.submission AND text IS excluded.text
              AND modified IS excluded.modified
              AND (rating IS NULL OR excluded.rating IS NULL OR rating=excluded.rating)
            """,
            (note, submission, text, rating, modified),
        )
        if not result.rowcount:
            raise ValueError("Conflicting human review binding")
        db.execute(
            "INSERT INTO review_links VALUES (?, ?, ?, ?, ?)", (key, note, early, bound, raw)
        )
    return key


def _revision(db, row):
    keys = []
    for side in row["versions"]:
        existing = db.execute(
            "SELECT id FROM manuscripts WHERE introduction=? LIMIT 2", (side["introduction"],)
        ).fetchall()
        if len(existing) > 1:
            raise ValueError("Ambiguous revision source")
        keys.append(
            existing[0][0]
            if existing
            else _insert(db, dict(side, conference=None, manuscript_version="unknown"))
        )
    hashes = [v["source"]["sha256"] for v in row["versions"]]
    db.execute("INSERT INTO revisions VALUES (?, ?, ?, ?, ?)", (row["revision"], *keys, *hashes))


def _build(db, archive, snapshot=None, *, verify=True):
    db.executescript("""
        CREATE TABLE manuscripts (
            id TEXT PRIMARY KEY, submission TEXT NOT NULL, conference TEXT, manuscript_version TEXT,
            decision TEXT, introduction TEXT, body TEXT, source TEXT
        );
        CREATE INDEX by_submission ON manuscripts(submission);
        CREATE TABLE reviews (id TEXT PRIMARY KEY, submission TEXT, text TEXT, rating REAL, modified INTEGER);
        CREATE TABLE review_links (manuscript TEXT, review TEXT, before_rebuttal INTEGER,
            version_bound INTEGER, raw TEXT, PRIMARY KEY(manuscript, review));
        CREATE TABLE revisions (kind TEXT, original TEXT, revised TEXT, original_sha256 TEXT,
            revised_sha256 TEXT, PRIMARY KEY(original, revised));
    """)
    # Reject incomplete checkout data before requesting any optional PDFs.
    pdfs = []
    for row in legacy.ccf():
        _insert(db, row)
        pdfs.append(row["source"])
    for row in legacy.peer_editions():
        _insert(db, row)

    originals = failed = 0
    for pdf in pdfs:
        try:
            originals += archive.read(pdf, optional=True) is not None
        except (OSError, ValueError) as exc:
            failed += 1
            print(f"CCF {pdf['key']}: {exc}", file=sys.stderr)
    for row in additions(archive):
        _insert(db, row)
    if snapshot:
        for row in history.records(archive.raw, snapshot, verify=verify):
            if "revision" in row:
                _revision(db, row)
            else:
                _insert(db, row)
        db.execute("PRAGMA user_version=1")
    if db.execute("""
        SELECT 1 FROM manuscripts GROUP BY submission
        HAVING count(DISTINCT conference) > 1 OR count(DISTINCT decision) > 1
        LIMIT 1
    """).fetchone():
        raise ValueError("Conflicting conference or decision for a shared submission")
    count = db.execute(
        "SELECT COUNT(DISTINCT submission) FROM manuscripts WHERE conference IS NOT NULL"
    ).fetchone()[0]
    return count, originals, failed


def sync(*, offline=False, import_from=None):
    root = data_dir()
    if root.is_relative_to(legacy.ROOT) and not root.is_relative_to(legacy.ROOT / "local"):
        raise ValueError("Keep PREBUTTAL_DATA outside the checkout or under ignored local/.")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = root / "papers.sqlite3"
    archive = Archive(root, offline or import_from is not None)
    pin = root / "history.sha256"
    with FileLock(root / "sync.lock", timeout=0), TemporaryDirectory(dir=root) as tmp:
        snapshot = None
        if import_from is not None:
            snapshot = history.export(import_from, archive.raw, Path(tmp) / "private.jsonl.gz")
        elif pin.exists():
            snapshot = pin.read_text().strip()
            if not snapshot:
                raise ValueError("Empty private archive fingerprint")
        elif target.exists():
            with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as previous:
                if previous.execute("PRAGMA user_version").fetchone()[0]:
                    raise ValueError(
                        "Missing history.sha256. Restore it or repeat the local import."
                    )
        path = Path(tmp) / target.name
        with closing(sqlite3.connect(path)) as db, db:
            count, originals, failed = _build(db, archive, snapshot, verify=import_from is None)
        path.chmod(0o600)
        if import_from is not None:
            write_bytes(pin, (snapshot + "\n").encode())
        path.replace(target)
    print(
        f"{count} submissions, {originals} CCF originals, {archive.downloads} downloads, "
        f"{failed} failed originals.",
        file=sys.stderr,
    )
    print(target)
    return 1 if failed else 0
