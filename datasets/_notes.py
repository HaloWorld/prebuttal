"""Recover individual overall ratings at exactly the registered pre-response revisions."""

import io
import json
import pickle
import re
from datetime import datetime, timezone

from prebuttal.storage import digest as sha

# From the archived human source receipts. Never deserialize an unpinned HDF file.
HDF = {
    "ICLR-2023": "979d41b0b52704b88d0ce2533c27da1d345625ec54a36c9030aa7e75f7097cb7",
    "NeurIPS-2022": "a6fb8bff3144fd7bb9bb8888766b303defb2cfca5ef12e97fcf397735e80c609",
}
ARCHIVES = {
    "ICLR-2022": "history-text-v2/raw/jer22-notes.parquet",
    "NeurIPS-2022": "history-text-v2/raw/neurips22-notes.h5",
    "ICLR-2023": "history-expand/fed23-complete.h5",
    "ICLR-2024": "golden-v2-sources/iclr2024-nov11-reviews.jsonl",
    "ICLR-2025": "golden-v2-sources/jer25-official-note-fields.parquet",
}
CLOSE = {
    "ICLR-2022": "2021-11-09T07:59:00",
    "NeurIPS-2022": "2022-07-26T16:00:00",
    "ICLR-2023": "2022-11-04T00:00:00",
    "ICLR-2024": "2023-11-11T00:00:00",
    "ICLR-2025": "2024-11-13T00:00:00",
}


class ArrayReader(pickle.Unpickler):
    """The pinned legacy HDF5 stores arrays of OpenReview dictionaries as objects."""

    def find_class(self, module, name):
        import numpy as np

        if module in ("numpy.core.multiarray", "numpy._core.multiarray") and name in (
            "_reconstruct",
            "scalar",
        ):
            return getattr(np._core.multiarray, name)
        if module in ("numpy.core.numeric", "numpy._core.numeric") and name == "_frombuffer":
            return np._core.numeric._frombuffer
        if module == "numpy" and name in ("ndarray", "dtype"):
            return getattr(np, name)
        raise ValueError("unexpected class in pinned HDF archive")


def selected_notes(store, edition, target):
    path = store.path(ARCHIVES[edition])
    if edition in HDF:
        import h5py

        data = path.read_bytes()
        if sha(data) != HDF[edition]:
            raise ValueError("Unexpected historical review archive")

        cols = {}
        with h5py.File(io.BytesIO(data), "r") as file:
            g = file["df"]
            for name in g:
                if not name.endswith("_items"):
                    continue
                items = g[name]
                decoded = (
                    ArrayReader(io.BytesIO(items[0].tobytes())).load()
                    if items.dtype.kind == "O"
                    else items[()]
                )
                fields = [x.decode() if isinstance(x, bytes) else x for x in decoded.tolist()]
                wanted = [(i, f) for i, f in enumerate(fields) if f == "id" or str(f).isdigit()]
                if wanted:
                    ds = g[name[:-5] + "values"]
                    arr = (
                        ArrayReader(io.BytesIO(ds[0].tobytes())).load()
                        if ds.dtype.kind == "O"
                        else ds[()]
                    )
                    cols.update({f: arr[:, i] for i, f in wanted})
        ids = cols.pop("id")
        for i, forum in enumerate(ids):
            if forum in target:
                for column in cols.values():
                    n = column[i]
                    if isinstance(n, dict) and n.get("forum") == forum:
                        yield n
    elif ARCHIVES[edition].endswith(".parquet"):
        import pyarrow.parquet as pq

        for batch in pq.ParquetFile(path).iter_batches(
            batch_size=192, columns=["paper_id", "api_raw_review"]
        ):
            for row in batch.to_pylist():
                if row["paper_id"] in target:
                    raw = row["api_raw_review"]
                    n = json.loads(raw) if isinstance(raw, str) else raw
                    if n and n.get("forum") == row["paper_id"]:
                        yield n
    else:
        with path.open() as stream:
            for line in stream:
                for n in json.loads(line)["notes"]:
                    if n.get("forum") in target:
                        yield n


def value(obj):
    return obj.get("value") if isinstance(obj, dict) else obj


def rating(content):
    grades = set()
    for field in (
        "rating",
        "recommendation",
        "overall_rating",
        "overall_recommendation",
        "overall",
    ):
        v = value(content.get(field))
        if v is None:
            continue
        m = re.fullmatch(r"\s*(10|[1-9])(?:\.0+)?(?:\s*[:：\-–].*)?\s*", str(v), re.DOTALL)
        if not m:
            return None
        grades.add(int(m[1]))
    return grades.pop() if len(grades) == 1 else None


def exact_note(n, ref, edition):
    forum = ref["forum"]
    if (
        n.get("id") != ref["id"]
        or n.get("forum") != forum
        or n.get("replyto") != forum
        or n.get("ddate")
    ):
        return None
    signatures = tuple(sorted(s for s in n.get("signatures", []) if "reviewer" in s.lower()))
    prefix = edition.replace("-", ".cc/") + "/Conference/"
    inv = n.get("invitations") or [n.get("invitation", "")]
    if len(signatures) != 1 or not any(
        x.startswith(prefix) and x.endswith("/Official_Review") for x in inv
    ):
        return None
    if ref.get("reviewer") and set(ref["reviewer"]) != set(signatures):
        return None
    content = n["content"]
    fields = {
        "ICLR-2022": ["main_review"],
        "NeurIPS-2022": ["strengths_and_weaknesses"],
        "ICLR-2023": ["strength_and_weaknesses"],
    }.get(edition, ["strengths", "weaknesses"])
    prose = "\n".join(str(value(content[k])) for k in fields if value(content.get(k))).strip()
    modified = n.get("mdate") if edition == "ICLR-2025" else n.get("tmdate") or n.get("mdate")
    if modified != ref["modified_ms"] or sha(prose.encode()) != ref["text_sha256"]:
        return None
    close = datetime.fromisoformat(CLOSE[edition]).replace(tzinfo=timezone.utc).timestamp() * 1000
    if (
        modified >= close
        or ref.get("first_author_reply_ms")
        and modified >= ref["first_author_reply_ms"]
    ):
        return None
    return rating(content)
