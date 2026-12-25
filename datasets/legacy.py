"""Read the collection's pinned public snapshots with their original redactions."""

import gzip
import json
import re
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RANKS = ("A", "B", "C", "outside")
MANIFEST = "9b8d7e4a3a8bce88c1b3001bef02d7c8dc506d2f4ddb42c9631fb029bced2539"
# Every edition is required, even a roster with no readable introductions.
# Pin the manifests here. Each one pins the row counts and bytes of its four tables.
EDITION_MANIFESTS = {
    "iclr-2026": "145ee55c9008ac9c0e61b21474388fb5f73cb261ffa1f7797b518379d6c5d024",
    "iclr-2027": "35181d04030510c2efa4c9d172977e1183a3e5e9e92b4aec18b24e494b52c07d",
    "neurips-2021": "05125d15547972aa443c2f9d7a643fc3763eb9e309a1f3c36b4004fd73f7632a",
    "neurips-2026": "293d0e00d57003bb63c4334a7f9aa6b33a7f28bac32a53698b8b4eed290200fd",
}
# Inclusive physical line numbers in the hash-locked TXT, identified before scoring.
# These are bylines, grant/contact footnotes, running venue headers or split URLs.
OMIT = {
    "A07-2023": (26, 26),
    "B05-2024": (24, 28),
    "B07-2023": (23, 24),
    "B08-2023": (21, 22),
    "C02-2025": (6, 11),
    "C03-2023": (23, 25),
    "C04-2023": (20, 24),
    "C10-2024": (19, 24),
    "O01-2024": (15, 28),
    "O03-2025": (20, 20),
    "O07-2024": (51, 52),
    "O07-2025": (28, 30),
    "O09-2023": (40, 41),
    "O10-2023": (21, 26),
}


def digest(raw):
    return sha256(raw).hexdigest()


def lock_read(path, expected):
    name = f"{path.parent.name}/{path.name}"
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise ValueError(f"Missing registered source: {name}") from exc
    if digest(raw) != expected:
        raise ValueError(f"Registered source changed: {name}")
    return raw


def records(raw):
    return [json.loads(line) for line in gzip.decompress(raw).splitlines() if line]


URL = re.compile(
    r"(?i)(?:https?://|www\.|(?<![\w.])(?:[\w-]+\.)+"
    r"(?:org|com|edu|net|io|ai|co|dev|ac\.[a-z]{2}|cn|uk|de|fr)(?=/|\b))"
    r'[^\s<>{}\[\]"\\。，、；：！？（）“”‘’「」『』《》【】…]*'
)


def normalized_urls(text):
    return re.sub(r"(?i)(https?)\s*:\s*/\s*/\s*", r"\1://", text)


def mask(text):
    def hide(m):
        clean = m[0].rstrip(".,;:!?)")
        return "[URL]" + m[0][len(clean) :]

    return URL.sub(hide, normalized_urls(text))


def anonymize(row, raw):
    lines = raw.decode().splitlines()
    if lines[0].strip() != row["heading"].strip():
        raise ValueError("Introduction heading mismatch: " + row["id"])
    start, end = OMIT.get(row["id"], (0, 0))
    body = "\n".join(
        line for i, line in enumerate(lines, 1) if i > 1 and not start <= i <= end
    )
    if row["id"] == "A03-2025":
        body = body.replace("https://gitlab.inria.fr/\nroberdam/kummer-line", "[URL]")
    body = unicodedata.normalize("NFKC", body)
    body = re.sub(r"(?<=\w)[\u00ad-]\n(?=[a-z])", "", body).replace("\u00ad", "")
    body = re.sub(r"\s+", " ", body).strip()
    body = mask(body)
    names = [re.sub(r"\s+\d{4}$", "", s) for s in row["authors"]]
    for name in [row["title"], *names]:
        if len(name) > 2:
            body = re.sub(
                re.escape(unicodedata.normalize("NFKC", name)),
                "[redacted]",
                body,
                flags=re.IGNORECASE,
            )
    if re.search(
        r"(?i)[\w.+-]+@[\w.-]+\.[a-z]{2,}|https?://|www\.|orcid\.org|under review|copyright ©|corresponding author",
        body,
    ):
        raise ValueError("Identity or venue marker persists: " + row["id"])
    return body


def ccf_rows(root):
    """Yield each verified source row alongside its screened introduction."""
    rows = [json.loads(x) for x in lock_read(root / "dev.jsonl", MANIFEST).splitlines()]
    if (
        Counter(r["rank"] for r in rows) != {k: 30 for k in RANKS}
        or len({r["id"] for r in rows}) != 120
    ):
        raise ValueError("Unexpected dev roster")
    for row in rows:
        key = row["id"]
        if (
            row["split"] != "dev"
            or row["year"] not in (2023, 2024, 2025)
            or not re.fullmatch(r"[ABCO]\d{2}-202[345]", key)
            or row["txt"] != "dev/" + key + ".txt"
        ):
            raise ValueError("Outside registered dev scope")
        text = anonymize(
            row, lock_read(root / "dev" / (key + ".txt"), row["txt_sha256"])
        )
        yield row, text


def ccf():
    manifest = ROOT / "datasets/ccf_dev/dev.jsonl"
    for row, text in ccf_rows(manifest.parent):
        pdf = row["source"]
        yield {
            "conference": f"{row['venue']}-{row['year']}",
            "manuscript_version": "published" if pdf["version"] == "published" else "unknown",
            "introduction": text,
            "source": {
                "manifest": str(manifest.relative_to(ROOT)),
                "key": row["id"],
                "url": pdf.get("version_url") or pdf["resolved_url"],
                "sha256": pdf["sha256"],
                "txt_sha256": row["txt_sha256"],
            },
        }


def _table(manifest, directory, name, key="id"):
    filename = name + ".jsonl.gz"
    rows = records(lock_read(directory / filename, manifest["sha256"][filename]))
    if len(rows) != manifest["counts"][filename]:
        raise ValueError(f"Wrong row count in {directory.name}/{filename}")
    indexed = {row[key]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate {key} in {directory.name}/{filename}")
    return indexed


def peer_editions():
    editions = ROOT / "datasets/peer_editions"
    versions = {
        "deadline_markdown": "submitted",
        "pre_review_pdf_transcription": "pre_review",
        "archived_anonymous_pdf": "unknown",
    }
    for edition, expected in EDITION_MANIFESTS.items():
        path = editions / edition / "manifest.json"
        manifest = json.loads(lock_read(path, expected))
        conference = manifest["edition"].replace(" ", "-")
        if conference.lower() != edition:
            raise ValueError(f"Wrong edition in {edition}/manifest.json")
        roster = _table(manifest, path.parent, "roster")
        inputs = _table(manifest, path.parent, "inputs", "blind_id")
        scores = _table(manifest, path.parent, "early_scores")
        decisions = _table(manifest, path.parent, "outcomes")
        if scores.keys() - roster.keys() or decisions.keys() - roster.keys():
            raise ValueError(f"Score or decision outside the roster in {edition}")
        for key, row in roster.items():
            if row["status"] != "ready":
                continue
            item = inputs.pop(row["blind_id"], None)
            if item is None:
                raise ValueError(f"Missing or reused introduction in {edition}")
            intro = item["introduction"]
            if not (
                sha256(intro.encode()).hexdigest()
                == item["content_sha256"]
                == row["content_sha256"]
            ):
                raise ValueError(f"Introduction mismatch in {edition}")
            outcome = decisions.get(key, {})
            decision = None
            if outcome.get("status") == "included":
                decision = outcome["label"].removeprefix("Accept (").removesuffix(")")
            score = scores.get(key, {})
            before = score.get("timing") == "before_rebuttal"
            ratings = score["ratings"] if score.get("status") == "observed" else []
            yield {
                "conference": conference,
                "manuscript_version": versions[row["source_form"]],
                "introduction": intro,
                "decision": decision,
                "reviews": [(None, rating, before) for rating in ratings],
                "source": {
                    "manifest": path.relative_to(ROOT).as_posix(),
                    "key": key,
                    "forum": key,  # The roster's forum field is a URL. Its id is the submission ID.
                    "blind_id": row["blind_id"],
                    "sha256": row["version_sha256"],
                    "content_sha256": row["content_sha256"],
                },
            }
        if inputs:
            raise ValueError(f"Unmatched introductions in {edition}")
