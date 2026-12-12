"""Remove only selected image pairs from the historical paid B projections."""
from __future__ import annotations

import base64
import gzip
import json
from math import ceil
import re
from statistics import mean

from ..stage1.protocol import evidence_fields
from ..stage2.common import tokenizer
from .common import DEV, HISTORY, LOCAL, digest, put, read, sha, wire
from .layout import classify, included, read_pages
from .protocol import archived_data
from .registration import registered

POLICIES = ("V-All", "V-Smart", "V-MainOnly")
LABEL = re.compile(r"(?i)\b(fig(?:ure)?s?|tab(?:le)?s?|algorithm|listing|chart)\.?\s*([A-Z]?\.?\d+(?:[.]\d+)?|[IVX]+)\b")


def labels(text):
    return {(w[:3].lower(), v.casefold().replace(".", "")) for w, v in LABEL.findall(text)}


def patches(size):
    return ceil(size[0] / 16) * ceil(size[1] / 16)


def dev_replay(plan):
    import pymupdf
    enc = tokenizer()
    papers, manifest, bill = archived_data()
    with gzip.open(LOCAL / "history-text-v2/release/inventory.jsonl.gz") as f:
        index = {p["blind_id"]: p for p in map(json.loads, f)}
    cases = []
    for p in papers:
        if p["cohort"] != "pdf":
            continue
        k = p["blind_id"]
        cid = k + "-B-r1"
        pdf_path = LOCAL / "history-expand" / index[k]["pdf_path"]
        packet_path = HISTORY / "packets" / (k + ".json")
        m = manifest[cid]
        raw = gzip.decompress((HISTORY / m["path"]).read_bytes())
        rec = read(HISTORY / "receipts" / (cid + ".json"))
        if (digest(pdf_path) != index[k]["pdf_sha256"] or digest(packet_path) != p["packet_sha256"]
                or sha(raw) != m["sha256"] or rec["template_sha256"] != m["sha256"]
                or rec["status"] != "completed" or rec["usage"] != bill[cid]["usage"]):
            raise ValueError("native PDF replay integrity")
        with pymupdf.open(pdf_path) as doc:
            pages = classify(read_pages(doc))
        blocks = read(packet_path)["blocks"]
        page_map = {b["id"]: b["page"] for b in blocks}
        figs = [(b["id"], b["page"], f) for b in blocks for f in b["figures"]]
        if [n for _, n, _ in figs] != list(range(1, len(pages)+1)):
            raise ValueError("unmatched page marker")
        body = json.loads(raw)["body"]
        parts = body["input"][1]["content"]
        if len(parts) != 3 + len(figs)*2:
            raise ValueError("inconsistent historical image pairs")
        for i, (bid, n, f) in enumerate(figs):
            marker, image = parts[3+2*i:5+2*i]
            if (marker["text"] != f"Original figure/page from [{bid}]" or image["detail"] != "high"
                    or sha(base64.b64decode(image.pop("image_url").split(",", 1)[1])) != f["sha256"]
                    or digest(DEV / f["file"]) != f["sha256"]):
                raise ValueError("replay no longer matches the archive")
        expected_patches = sum(patches(f["size"]) for _,_,f in figs)
        if (expected_patches != m["patches_16"] or
                len(enc.encode_ordinary(wire(body))) != m["text_o200k"]):
            raise ValueError("archived input count drift")
        obs = rec["usage"]["input_tokens"]
        ratio = (obs - m["text_o200k"]) / expected_patches
        calibration = plan["development"]["visual_calibration"]
        if not (0 < ratio <= calibration["max"]):
            raise ValueError("calibration mismatch")
        result = {"blind_id": k, "historical": {"images": len(pages), "input": obs},
                  "status": rec["answer"]["status"], "cited_blocks": [], "skipped_pages": [],
                  "missed_caption_matches": [], "evidence_on_skipped_pages": []}
        for policy in POLICIES:
            selected = [i for i, pg in enumerate(pages) if included(pg, policy)]
            body["input"][1]["content"] = parts[:3] + [z for i in selected for z in parts[3+2*i:5+2*i]]
            text = len(enc.encode_ordinary(wire(body)))
            units = sum(patches(figs[i][2]["size"]) for i in selected)
            result[policy] = {"input": text + round(ratio * units), "images": len(selected),
                              "median_projection": text + ceil(calibration["median"] * units)}
        keep = {pg["page"] for pg in pages if included(pg, "V-Smart")}
        skip = {pg["page"] for pg in pages if included(pg, "V-All")} - keep
        result["skipped_pages"] = sorted(skip)
        result["excluded_non_science"] = sorted({pg["page"] for pg in pages} - keep - skip)
        if result["status"] == "scored":
            for name, anchor, explanation in evidence_fields("B", rec["answer"]["result"]):
                bid = anchor["block_id"]
                n = page_map.get(bid)
                result["cited_blocks"].append([name, bid, n])
                if n not in keep:
                    result["evidence_on_skipped_pages"].append([name, bid, n])
                cited = labels(explanation + "\n" + anchor["quote"])
                for pg in pages:
                    if pg["page"] in keep:
                        continue
                    for l in pg["lines"]:
                        if LABEL.match(l[4]) and (cited & labels(l[4])):
                            result["missed_caption_matches"].append([name, pg["page"]])
        cases.append(result)
    if len(cases) != 17:
        raise ValueError("incomplete native replay")
    def compare(base):
        offered = sum(v[base]["input"] for v in cases)
        smart = sum(v["V-Smart"]["input"] for v in cases)
        return {"base_images": sum(v[base]["images"] for v in cases),
                "smart_images": sum(v["V-Smart"]["images"] for v in cases),
                "base_input": offered, "smart_input": smart, "pooled_fraction_saved": 1-smart/offered,
                "mean_images_saved": mean(v[base]["images"]-v["V-Smart"]["images"] for v in cases),
                "mean_fraction_saved": mean(1-v["V-Smart"]["input"]/v[base]["input"] for v in cases)}
    summary = {"n": len(cases), "scored": sum(v["status"]=="scored" for v in cases),
               "citations": sum(len(v["cited_blocks"]) for v in cases),
               "omitted_anchors": sum(len(v["evidence_on_skipped_pages"]) for v in cases),
               "omitted_cited_caption_matches": sum(len(v["missed_caption_matches"]) for v in cases),
               "vs_non_reference": compare("V-All"), "vs_archived_all_pages": compare("historical")}
    put("development-replay.json", {"summary": summary, "cases": cases})
    return summary


if __name__ == "__main__":
    status = registered()
    from ..stage1.bootstrap import environment
    environment()
    print(wire(dev_replay(status)))
