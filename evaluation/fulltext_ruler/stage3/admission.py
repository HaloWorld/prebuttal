"""Publish aggregate counts and complete private, reason-coded denominators."""
from __future__ import annotations

from collections import Counter
import csv
import io
import re

from .common import OUT, digest, put, read, sha, wire
from .layout import included
from .optical import blind, roster
from .prepare import load_packet, packet_path, version
from .registration import registered
from .replay import POLICIES

SCANS = {
    "funding": r"\b(?:grant (?:from|number|agreement)|funded by|funding from|National Science Foundation|NSFC|National Natural Science|research supported by)\b",
    "status": r"\b(?:permission to make|licensed under|author information|creative commons|all rights reserved|ACM Reference Format|published as|conference paper at|author.?s? version|accepted for publication|personal use of this material|version\s+of\s+record|accepted manuscript|accepted paper|to appear in|publisher.s note)\b",
    "address": r"https?[:/]|www\.|arxiv:|\w@\w+\.|\bdoi:?10\.|github[.]com|openreview[.]net",
    "affiliation": r"\b(?:university|department of|institute of)\b",
    "publication_note": r"\b(?:paper published|published under|rights to disseminate|conference (?:publication|version)|publication of this (?:work|article|paper)|publication rights|attribute the original work|personal and corporate web)\b",
}
SCAN_RE={name:re.compile(p,re.I) for name,p in SCANS.items()}


def scan(packet):
    content=packet["introduction"]+"\n"+"\n".join(b["text"] for b in packet["blocks"])
    return ["independent_"+k for k,pat in SCAN_RE.items() if pat.search(content)]


def resolve_optical(k, packet, info, flags):
    # Keep every alert. A signed, item-specific inspection and a second optical
    # pass on all final JPEGs are both necessary to resolve an OCR false match.
    evidence=OUT/"audit"/"rescan"/(k+".json")
    path=OUT/"audit"/"rescan"/(k+"-review.json")
    if not path.is_file():
        return flags
    review=read(path)
    checks=read(evidence)
    if (review["packet_sha256"]!=info["packet_sha256"] or review["rescan_sha256"]!=digest(evidence)
            or review["observed_leaks"]!=0 or not review["finding"]
            or [(p["page"],p["sha256"]) for p in packet["pages"] if "file" in p] !=
               [(p["page"],p["sha256"]) for p in checks] or any(p["flags"] for p in checks)):
        raise ValueError("inconsistent optical adjudication")
    if any(not f.startswith("optical_") or f not in flags for f in review["resolved"]):
        raise ValueError("invalid clearance")
    return sorted(set(flags)-set(review["resolved"]))


def one(k,info,meta,packet):
    if (info["blind_id"]!=k or meta["blind_id"]!=k or info["source_sha256"]!=meta["source_sha256"]
            or info["introduction_sha256"]!=meta["introduction_sha256"]
            or digest(packet_path(k))!=info["packet_sha256"]
            or info["layout_sha256"]!=digest(OUT/"layout"/(k+".json.gz"))):
        raise ValueError("unbound intake")
    pages=packet["pages"]
    if ([p["page"] for p in pages]!=list(range(1,meta["pages"]+1)) or
            info["optical_pages"]!=meta["pages"]):
        raise ValueError("incomplete page coverage")
    if [b["id"] for b in packet["blocks"]]!=[f"B{j:04d}" for j in range(1,info["text_blocks"]+1)]:
        raise ValueError("block numbering drift")
    counts={pol:sum(included(pg,pol) for pg in pages) for pol in POLICIES}
    if counts["V-All"] != sum("file" in pg for pg in pages):
        raise ValueError("page image mismatch")
    alerts=sorted(set(info["flags"]+scan(packet)))
    flags=resolve_optical(k,packet,info,alerts)
    if meta["quarantine"]:
        flags.append("identity_intersection")
    return {"blind_id":k,"admitted":not flags,"screen_alerts":alerts,
            "reasons":sorted(set(flags)),"packet_sha256":info["packet_sha256"],
            "pages":counts,"optical_pages":meta["pages"],"diagnostics":info["diagnostics"],
            "body_words":info["body_words"],"intro_chars":info["intro_chars"],
            "text_blocks":info["text_blocks"],"roles":info["roles"]}


def human_tables(stats,selection):
    if stats["n_bound_ratings_ge2"] or stats["rejected"] or stats["known_presentation_tier"]:
        raise ValueError("re-evaluate the manifest and the available human baselines")
    rows=stats["venue_year_table"]
    counts=Counter((item["venue"],item["year"],item["rank"]) for item in selection)
    results=[]
    for row in rows:
        results.append({**row,
                        "admitted_for_cost":counts[row["venue"],row["year"],row["ccf"]],
                        "oral":None,"spotlight":None,"poster":None,"reject":0,
                        "published_no_tier":row["published"],"bound_pairs":0,"decision_pairs":0,
                        "high_poster_pairs":0, **stats["metrics"]})
    f=io.StringIO()
    writer=csv.DictWriter(f,fieldnames=list(results[0]))
    writer.writeheader()
    writer.writerows(results)
    if sum(r["published"] for r in results)!=600 or sum(r["admitted_for_cost"] for r in results)!=len(selection):
        raise ValueError("incomplete table")
    put("venue-year.csv",f.getvalue().encode("utf-8-sig"))
    return results


def census(*, progress=False):
    registered()
    fingerprint=version()
    data=read(OUT/"identity-audit.json")
    status=read(OUT/"inventory.json")
    rows=roster()
    if len(data)!=600 or status["registered"]!=600:
        raise ValueError("inconsistent enrollment")
    checks=[]
    selected=[]
    masked=Counter()
    mixed=Counter()
    for r,meta in zip(rows,data,strict=True):
        k=blind(r)
        src=OUT/"intake"/(k+".json")
        if not src.is_file() or (a:=read(src))["pipeline_sha256"]!=fingerprint:
            if progress:
                continue
            raise ValueError("unfinished intake")
        packet=load_packet(k)
        d=one(k,a,meta,packet)
        checks.append(d)
        masked.update(a["mask_counts"])
        if d["admitted"]:
            selected.append(meta)
            mixed.update(["mixed"]*sum(p["mixed"] for p in packet["pages"]))
            for pg in packet["pages"]:
                if pg["role"]=="appendix" and included(pg,"V-Smart"):
                    mixed.update(pg["evidence"])
    print("completed",len(checks),"screen alerts",dict(Counter(f for d in checks for f in d["reasons"])),flush=True)
    if progress:
        put("progress.json",checks)
        return
    results=human_tables(status,selected)
    report={"n":len(checks),"eligible_for_dry_run":len(selected),
            "formal_paired_eligibility":0,"confirmation_repeats":None,"budget_repeats":100,
            "held":len(checks)-len(selected),"exclusion_reasons":dict(Counter(f for d in checks for f in d["reasons"])),
            "alerts_before_adjudication":dict(Counter(f for d in checks for f in d["screen_alerts"])),
            "checked_pages":sum(d["optical_pages"] for d in checks),
            "roles":dict(sum((Counter(d["roles"]) for d in checks),Counter())),
            "mask_counts":dict(masked),"diagnostics_papers":dict(Counter(f for d in checks for f in d["diagnostics"])),
            "diagnostics_counts":dict(sum((Counter(d["diagnostics"]) for d in checks),Counter())),
            "images_first_read":{pol:sum(d["pages"][pol] for d in checks if d["admitted"]) for pol in POLICIES},
            "mixed_and_evidence":dict(mixed),"minimum_body_words":min(d["body_words"] for d in checks),
            "minimum_intro_chars":min(d["intro_chars"] for d in checks),
            "pipeline_sha256":fingerprint,"table_sha256":digest(OUT/"venue-year.csv"),
            "edition_size_distribution":dict(Counter(r["published"] for r in results)),
            "per_edition":results}
    put("admission.json",checks)
    put("census.json",report)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--progress",action="store_true")
    census(**vars(parser.parse_args()))
