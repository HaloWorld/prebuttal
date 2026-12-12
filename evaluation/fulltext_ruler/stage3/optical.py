"""Stage 1A optical pass at 140 dpi. Keep word rectangles for redaction of page images."""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from .common import LOCAL, OUT, VAULT, digest, read, sha, put, wire
from .registration import registered

DATA = LOCAL / "dataset-mr/data/benchmark"


def roster():
    entries = [json.loads(line) for line in (DATA / "test.jsonl").read_bytes().splitlines()]
    expected = {f"T-{cell}-{i:02d}": pick["paper"]["id"]
                for cell, group in read(VAULT / "selected.json").items()
                for i, pick in enumerate(group, 1)}
    if len(expected) != 600 or len(entries) != 600 or expected != {r["id"]: r["dblp_key"] for r in entries}:
        raise ValueError("registration mismatch")
    return entries


def pdf(row):
    return VAULT / "verified-pdfs" / (row["id"] + ".pdf")


def blind(row):
    return sha(("stage3a-blind|" + row["source"]["sha256"]).encode())[:24]


def scan_page(raw):
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
                          input=raw, capture_output=True, check=True, timeout=90)
    items = []
    for word in csv.DictReader(io.StringIO(proc.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE):
        if word["level"] != "5" or not (value := word["text"].strip()):
            continue
        x, y, w, h = (int(word[k]) for k in ("left", "top", "width", "height"))
        items.append([x, y, x+w, y+h, value])
    return items


def one(row):
    import pymupdf
    file = pdf(row)
    if not file.resolve(strict=True).is_relative_to(VAULT / "sources") or digest(file) != row["source"]["sha256"]:
        raise ValueError("source digest")
    name = "optical/" + blind(row)
    # PyMuPDF documents are confined to the producer. Only tesseract runs in worker threads.
    with pymupdf.open(file) as doc:
        if len(doc) != row["source"]["pages"]:
            raise ValueError("unexpected page count")
        for i, page in enumerate(doc, 1):
            target = f"{name}/{i:04}.json.gz"
            if (OUT / target).exists():
                continue
            pix = page.get_pixmap(dpi=140, alpha=False)
            yield target, pix.tobytes("pnm")


def worker(target, buf):
    result = {"pixel_sha256": sha(buf), "words": scan_page(buf)}
    put(target, gzip.compress(wire(result).encode(), compresslevel=1, mtime=0))


def run():
    registered()
    from ..stage2.common import deps
    deps()
    records = roster()
    width = min(os.cpu_count() or 4, 9)
    pending = set()
    completed = 0
    with ThreadPoolExecutor(width) as ex:
        for index, row in enumerate(records, 1):
            for filename, buf in one(row):
                pending.add(ex.submit(worker, filename, buf))
                if len(pending) >= 2 * width:
                    done = next(as_completed(pending))
                    pending.remove(done)
                    done.result()
                    completed += 1
            if index % 10 == 0:
                print(index, "papers queued,", completed, "new page checks", flush=True)
        for f in as_completed(pending):
            f.result()
            completed += 1
    print("finished", completed, "pages", flush=True)


if __name__ == "__main__":
    run()
