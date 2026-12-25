"""One-time offline import of the local study archives. No study code or model calls."""

import gzip
import hashlib
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from prebuttal.source import mask, reasons, redact
from prebuttal.storage import digest, write_bytes

from . import _notes, legacy


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def wire(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def checked_path(raw, key):
    require(re.fullmatch("[0-9a-f]{64}", key), "Invalid local source fingerprint")
    path = raw / key
    require(path.is_file() and fingerprint(path) == key, f"Missing or damaged source {key}")
    return path


class Originals:
    """Copy verified source bytes, never symlinks into a retired study."""

    def __init__(self, base, raw):
        self.base = Path(base).resolve(strict=True)
        self.raw = raw
        raw.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.keys = set()

    def path(self, name):
        path = (self.base / name).resolve(strict=True)
        require(path.is_relative_to(self.base), "Source outside the local archive")
        return path

    def save(self, name, expected=None):
        src = self.path(name)
        key = fingerprint(src)
        require(expected is None or key == expected, f"Source mismatch in {Path(name).parent.name}")
        target = self.raw / key
        if key not in self.keys and (not target.exists() or fingerprint(target) != key):
            with NamedTemporaryFile(dir=self.raw, delete=False) as tmp:
                path = Path(tmp.name)
                try:
                    with src.open("rb") as inp:
                        shutil.copyfileobj(inp, tmp, 1024 * 1024)
                    tmp.close()
                    require(fingerprint(path) == key, "Source changed during import")
                    path.replace(target)
                finally:
                    path.unlink(missing_ok=True)
        self.keys.add(key)
        return key

    def keep(self, data):
        key = digest(data)
        path = self.raw / key
        if not path.exists() or fingerprint(path) != key:
            write_bytes(path, data)
        self.keys.add(key)
        return key

    def load(self, name, expected=None):
        data = self.path(name).read_bytes()
        require(expected is None or digest(data) == expected, f"Changed {Path(name).name}")
        if str(name).endswith(".gz"):
            data = gzip.decompress(data)
        if ".jsonl" in str(name):
            return [json.loads(line) for line in data.splitlines() if line]
        return json.loads(data)


def body(packet):
    """Keep supplied headings and order. Some PDF transcriptions supply only pages."""
    section = ""
    result = []
    for block in packet["blocks"]:
        text = mask(block["text"]).strip()
        if not text:
            continue
        if block["kind"] == "heading":
            section = text
            continue
        if block["kind"] == "page":
            section = ""
            continue
        page = block.get("page")
        result.append(
            {"section": section or (f"Page {page}" if page is not None else ""), "text": text}
        )
    return result


def review(ref, rating, bound, *, raw=None):
    modified = ref["modified_ms"]
    reply = ref.get("first_author_reply_ms")
    require(modified > 0 and (not reply or modified < reply), "Review is not pre-response")
    return {
        "key": digest(ref["id"].encode()),
        "modified": modified,
        "text": ref["text"],
        "rating": rating,
        "bound": bound,
        "raw": raw,
        "before": True,
    }


def _verified_notes(store, edition, refs):
    """One official revision per registered review. Preserve all original note fields."""
    found = {}
    forums = {r["forum"] for r in refs.values()}
    for note in _notes.selected_notes(store, edition, forums):
        key = note.get("id")
        if key not in refs:
            continue
        rating = _notes.exact_note(note, refs[key], edition)
        if rating is None:
            continue
        match = rating, store.keep(wire(note))
        require(found.setdefault(key, match) == match, "Ambiguous review revision")
    require(len(found) == len(refs), "Missing official review revisions")
    return found


def iclr(store):
    folder = Path("fulltext-ruler-stage3a-v2")
    eligible = store.load(folder / "private/eligible.json.gz")
    selected = {r["blind_id"]: r for r in store.load(folder / "private/ratings.json")}
    refs = store.load("golden-v2-sources/2025-early-reviews.json")
    wanted = {x["forum"]: {v["note_sha256"]: v for v in x["votes"]} for x in eligible}
    require(
        len(eligible) == len(wanted) == 1912 and len(selected) == 300, "Incomplete ICLR archive"
    )
    selected_refs = {
        r["id"]: dict(r, forum=forum, text_sha256=digest(r["text"].encode()))
        for forum, votes in wanted.items()
        for r in refs[forum]
        if digest(r["id"].encode()) in votes
    }
    notes = _verified_notes(store, "ICLR-2025", selected_refs)
    require(len(notes) == 6113, "Incomplete ICLR votes")
    # The candidate text is a transcription, not evidence of a particular PDF revision.
    ukp = store.save("golden-v2-sources/ukp-iclr2025-train.parquet")
    for row in sorted(eligible, key=lambda x: x["blind_id"] not in selected):
        forum, key = row["forum"], row["blind_id"]
        source = {
            "forum": forum,
            "arxiv": row["arxiv_id"],
            "archive": ukp,
            "record": store.keep(wire(row)),
        }
        reference = {digest(t["id"].encode()): t for t in refs[forum]}
        reviews = []
        chosen = selected.get(key)
        for vote in row["votes"]:
            note = vote["note_sha256"]
            ref = reference[note]
            require(
                digest(ref["text"].encode()) == vote["prose_sha256"]
                and ref["modified_ms"] == vote["modified_ms"],
                "ICLR review binding changed",
            )
            score, raw = notes[ref["id"]]
            require(
                (score, raw) == (vote["score"], vote["raw_sha256"]), "Changed official ICLR note"
            )
            reviews.append(review(ref, score, bool(chosen), raw=raw))
        if chosen:
            require(
                row["tier"] == chosen["tier"] and row["votes"] == chosen["votes"],
                "ICLR roster mismatch",
            )
            decision_file = folder / f"decisions/{key}.json"
            source["admission"] = store.save(decision_file, chosen["decision_sha256"])
            decision = store.load(decision_file, source["admission"])
            download_file = folder / f"downloads/{key}.json"
            source["download"] = store.save(download_file, decision["download_sha256"])
            download = store.load(download_file, source["download"])
            sha = chosen["source_sha256"]
            require(
                decision["admitted"]
                and decision["raw_pdf_sha256"] == download["sha256"] == sha
                and download["url"].endswith("/" + row["arxiv_id"])
                and row["arxiv_id"].endswith("v1")
                and decision["packet_sha256"] == chosen["packet_sha256"]
                and chosen["submitted_ms"] < min(v["created_ms"] for v in row["votes"]),
                "Unverified ICLR manuscript",
            )
            source.update(sha256=store.save(folder / f"pdf/{key}.pdf", sha), url=download["url"])
            packet_file = folder / f"packets/{key}.json.gz"
            source["packet"] = store.save(packet_file, chosen["packet_sha256"])
            packet = store.load(packet_file, source["packet"])
            introduction = mask(packet["introduction"])
            sections = body(packet)
            require(introduction and sections, "Incomplete ICLR manuscript")
        else:
            source["sha256"] = source["record"]
            identities = [s.strip() for s in row["authors"] if len(s.strip()) >= 3]
            identities.extend(t.strip() for t in row["aliases"] if len(t.strip()) > 7)
            introduction = redact(row["intro"], identities).strip()
            if len(introduction) < 40 or reasons(introduction, identities, []):
                introduction = ""
                source["withheld"] = "Missing or unscreened candidate introduction"
            sections = []
        yield {
            "source": source,
            "conference": "ICLR-2025",
            "decision": row["tier"],
            "manuscript_version": "pre_review" if chosen else "unknown",
            "introduction": introduction,
            "body": sections,
            "reviews": reviews,
        }


def _paper_files(store, row):
    info = row["source"]
    kind = row.get("carrier", "native_pdf")
    if kind == "native_pdf":
        return {"sha256": store.save(Path("history-expand") / row["pdf_path"], row["pdf_sha256"])}
    if kind == "initial_md_tex":
        return {
            "sha256": store.save(info["md"]["cache_path"], info["md"]["sha256"]),
            "tex": store.save(info["tex"]["cache_path"], info["tex"]["sha256"]),
        }
    require(kind == "transcript", "Unrecognized historical manuscript format")
    return {"sha256": store.save(info["cache_path"], info["cache_sha256"])}


def _release(store, root):
    pins = store.load(root / "manifest.json")["files"]

    def table(name):
        filename = name + ".jsonl.gz"
        return store.load(root / filename, pins[filename])

    return table("inventory"), table("intros"), table("early-reviews")


def historical(store):
    grades = store.load("fulltext-ruler-stage0/summary.json")["paper_inventory"]
    scores = {p["blind_id"]: {v["note_key"]: v for v in p["rating_records"]} for p in grades}
    group = Path("fulltext-ruler-stage1b")
    packets = {
        p["blind_id"]: p["packet_sha256"] for p in store.load(group / "cohorts.lock.json")["papers"]
    }
    seen = {}
    releases = [
        _release(store, Path(root)) for root in ("history-text-v2/release", "history-expand/final")
    ]
    refs = defaultdict(dict)
    for _, _, early_reviews in releases:
        for ref in early_reviews:
            edition = ref.get("edition") or f"ICLR-{ref['year']}"
            refs[edition].setdefault(ref["id"], ref)
    notes = {ed: _verified_notes(store, ed, entries) for ed, entries in refs.items()}
    for inventory, intros, early_reviews in releases:
        texts = {x["blind_id"]: x["introduction"] for x in intros}
        early = defaultdict(list)
        for ref in early_reviews:
            early[ref["blind_id"]].append(ref)
        for row in inventory:
            key, forum = row["blind_id"], row["id"]
            edition = row.get("edition") or f"ICLR-{row['year']}"
            intro = texts[key]
            require(
                digest(intro.encode()) == row["introduction_sha256"],
                "Changed historical introduction",
            )
            reviews = []
            for ref in early[key]:
                require(
                    ref["forum"] == forum and digest(ref["text"].encode()) == ref["text_sha256"],
                    "Historical review mismatch",
                )
                note_key = digest((key + ref["id"]).encode())[:20]
                grade = scores.get(key, {}).get(note_key)
                score, raw = notes[edition][ref["id"]]
                if key in scores:
                    require(
                        grade
                        and grade["revision_ms"] == ref["modified_ms"]
                        and grade["score"] == score,
                        "Wrong score revision",
                    )
                # The extra native PDFs did not have a registered version-binding check.
                reviews.append(
                    review(ref, score, grade["source_version_bound"] if grade else None, raw=raw)
                )
            require(len(reviews) == row["review_count"], "Missing historical reviews")
            identity = (
                row["introduction_sha256"],
                row["pdf_sha256"],
                row["tier"],
                sorted((v["key"], v["modified"], digest(v["text"].encode())) for v in reviews),
            )
            if forum in seen:
                require(
                    identity == seen[forum], "Historical releases disagree on a shared submission"
                )
                continue
            seen[forum] = identity
            carrier = row.get("carrier", "native_pdf")
            source = dict(
                _paper_files(store, row),
                forum=forum,
                carrier=carrier,
                record=store.keep(wire(row)),
                text=store.keep(intro.encode()),
            )
            source["early_reviews"] = store.keep(wire(early[key]))
            if key in scores:
                source["ratings"] = store.keep(wire(scores[key]))
            sections = []
            if key in packets:
                file = group / f"packets/{key}.json"
                source["packet"] = store.save(file, packets.pop(key))
                sections = body(store.load(file, source["packet"]))
                require(sections, "Missing development body")
            yield {
                "source": source,
                "conference": edition,
                "manuscript_version": "unknown" if carrier == "transcript" else "submitted",
                "decision": row["tier"],
                "introduction": mask(intro),
                "body": sections,
                "reviews": reviews,
            }
    require(len(seen) == 1835 and not packets, "Incomplete historical pool")


def published(store):
    folder = Path("fulltext-ruler-stage3a")
    base = Path("test600-work/remote-checkout/data/benchmark")
    registered = {x["blind_id"]: x for x in store.load(folder / "admission.json")}
    papers = {}
    for row in store.load(base / "test.jsonl"):
        papers[row["source"]["sha256"]] = row
    require(len(papers) == len(registered) == 600, "Incomplete CCF archive")
    for key, check in registered.items():
        intake = store.load(folder / f"intake/{key}.json")
        row = papers.pop(intake["source_sha256"])
        pdf = row["source"]
        source = {
            "sha256": store.save(f"benchmark-pdfs/{row['id']}.pdf", pdf["sha256"]),
            "text": store.save(base / row["txt"], row["txt_sha256"]),
            "record": store.keep(wire(row)),
            "url": pdf.get("version_url") or pdf["resolved_url"],
        }
        path = folder / f"packets/{key}.json.gz"
        source["packet"] = store.save(path, check["packet_sha256"])
        intro, sections = "", []
        if check["admitted"]:
            packet = store.load(path, source["packet"])
            intro, sections = mask(packet["introduction"]), body(packet)
            require(intro and sections, "Incomplete admitted CCF manuscript")
        else:
            source["withheld"] = check["reasons"]
        yield {
            "source": source,
            "conference": f"{row['venue']}-{row['year']}",
            "manuscript_version": "published" if pdf["version"] == "published" else "unknown",
            "introduction": intro,
            "body": sections,
        }


def revisions(store):
    seen = set()
    for folder in ("revision-pilot", "revision-pilot-b1"):
        root = Path(folder)
        pairs = store.load(root / "blind_key.json")["pairs"]
        prepared = store.load(root / "prepared.json")["pairs"]
        roster = {r["pair_id"]: r for r in store.load(root / "manifest.jsonl")}
        require(len(roster) == len(pairs) == len(prepared), "Revision roster mismatch")
        for key, info in pairs.items():
            entry = roster[info["pair_id"]]
            require(
                entry["paper_id"] == info["paper_id"] and entry["pair_kind"] == info["pair_kind"],
                "Changed revision pairing",
            )
            new = info["new_slot"]
            versions = []
            for role, slot in (("old_source", "B" if new == "A" else "A"), ("new_source", new)):
                original = store.save(root / entry[role], info["source_sha256"][role])
                view = prepared[key][slot]
                if entry[role].endswith(".txt"):
                    require(
                        store.path(root / entry[role]).read_text().strip() == view["text"],
                        "Revision text does not match the named side",
                    )
                require(
                    digest(view["text"].encode()) == view["text_sha256"], "Changed revision text"
                )
                versions.append({"source": {"sha256": original}, "introduction": view["text"]})
            identity = tuple(x["source"]["sha256"] for x in versions)
            if identity not in seen:
                seen.add(identity)
                yield {"revision": info["pair_kind"], "versions": versions}
    require(len(seen) == 12, "Missing revision pairs")


def export(base, raw, temporary):
    """Freeze normalized private records once, then rebuild without the study directories."""
    store = Originals(base, raw)
    with gzip.GzipFile(temporary, "wb", compresslevel=3, mtime=0) as output:
        for read in (iclr, historical, published, revisions):
            for record in read(store):
                output.write(wire(record) + b"\n")
        for row in legacy.ccf():
            ref = row["source"]
            store.save(f"benchmark-pdfs/{ref['key']}.pdf", ref["sha256"])
        output.write(wire({"originals": sorted(store.keys)}) + b"\n")
    return store.keep(temporary.read_bytes())


def records(raw, key, *, verify=True):
    path = checked_path(raw, key)
    with gzip.open(path, "rb") as data:
        for line in data:
            row = json.loads(line)
            if "originals" in row:
                if verify:
                    for original in row["originals"]:
                        checked_path(raw, original)
                require(not data.read(1), "Unexpected records after inventory")
                return
            yield row
    raise ValueError("Missing private source inventory")
