"""Read existing snapshots in place, using their original checks and redactions."""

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
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError("Registered source changed: " + path.name)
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
    indexed = {row[key]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate {key} in {directory.name}/{filename}")
    return indexed


def benchmark():
    editions = ROOT / "evaluation/benchmark_v1/data/peer_editions"
    versions = {
        "deadline_markdown": "submitted",
        "pre_review_pdf_transcription": "pre_review",
        "archived_anonymous_pdf": "unknown",
    }
    for path in sorted(editions.glob("*/manifest.json")):
        manifest = json.loads(path.read_bytes())
        roster = _table(manifest, path.parent, "roster")
        inputs = _table(manifest, path.parent, "inputs", "blind_id")
        scores = _table(manifest, path.parent, "early_scores")
        decisions = _table(manifest, path.parent, "outcomes")
        for key, row in roster.items():
            if row["status"] != "ready":
                continue
            item = inputs.pop(row["blind_id"])
            intro = item["introduction"]
            if not (
                sha256(intro.encode()).hexdigest()
                == item["content_sha256"]
                == row["content_sha256"]
            ):
                raise ValueError(f"Introduction mismatch in {path.parent.name}")
            outcome = decisions.get(key, {})
            decision = None
            if outcome.get("status") == "included":
                decision = outcome["label"].removeprefix("Accept (").removesuffix(")")
            score = scores.get(key, {})
            before = score.get("timing") == "before_rebuttal"
            ratings = score["ratings"] if score.get("status") == "observed" else []
            yield {
                "conference": manifest["edition"].replace(" ", "-"),
                "manuscript_version": versions[row["source_form"]],
                "introduction": intro,
                "decision": decision,
                "reviews": [(None, rating, before) for rating in ratings],
                "source": {
                    "manifest": str(path.relative_to(ROOT)),
                    "key": key,
                    "forum": key,  # The roster's forum field is a URL. Its id is the submission ID.
                    "blind_id": row["blind_id"],
                    "sha256": row["version_sha256"],
                    "content_sha256": row["content_sha256"],
                },
            }
        if inputs:
            raise ValueError(f"Unmatched introductions in {path.parent.name}")
