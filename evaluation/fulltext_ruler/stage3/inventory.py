"""Identity-only joins, source integrity, and the registered population's label coverage."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import re
import subprocess
import unicodedata
from urllib.parse import parse_qs, urlsplit

from .common import DEV, LOCAL, OUT, VAULT, digest, order, put, read, sha, wire
from .optical import DATA, blind, pdf, roster
from .registration import registered

HIST = LOCAL / "history-text-v2/release"
ROLES = ("dev117", "discovery", "screen", "confirmation")
RANKS = ("A", "B", "C", "outside")


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s).casefold() if c.isalnum())


def fragments(s):
    return re.findall(r"[a-z]{3,}", s.casefold())


def identifiers(urls):
    result = set()
    for s in urls:
        u = urlsplit(s)
        if (u.hostname or "").endswith("openreview.net"):
            result.update("forum:" + v for v in parse_qs(u.query).get("id", []) if v)
        if (u.hostname or "").endswith("arxiv.org"):
            m = re.search(r"/(?:abs|pdf)/(\d{4}\.\d{4,5})", u.path)
            if m:
                result.add("arxiv:" + m[1])
    return result


def pairs(row):
    """Typed keys. Two absent identifiers never constitute a match."""
    keys = set(row.get("ids", ()))
    for field in ("family", "pdf_sha256", "introduction_sha256", "dblp_key", "doi"):
        if row.get(field):
            value = row[field].lower() if field == "doi" else row[field]
            keys.add(field + ":" + value)
    for t in [row["title"], *row.get("aliases", ())]:
        if norm(t):
            keys.add("title:" + norm(t))
    return keys


def intersect(left, right):
    return sorted({v.split(":", 1)[0] for v in pairs(left) & pairs(right)})


def source_text(r):
    txt = DATA / r["txt"]
    if txt != DATA / r["split"] / (r["id"] + ".txt") or txt.is_symlink():
        raise ValueError("manifest path mismatch")
    raw = txt.read_bytes()
    if sha(raw) != r["txt_sha256"]:
        raise ValueError("registered introduction digest mismatch")
    value = raw.decode()
    table = {0x2400 + i: chr(i) for i in range(32) if i not in (9, 10)}
    table[0x2421] = chr(127)
    if sha(value.translate(table).encode()) != r["extracted_txt_sha256"]:
        raise ValueError("unbound text version")
    return value


def benchmark_entry(r, meta):
    urls = [r["source"]["url"], r["source"]["resolved_url"]]
    if meta:
        if (r["dblp_key"] != meta["id"] or r["title"] != meta["title"]
                or r["year"] != meta["year"] or r["venue_series"] != meta["series"]):
            raise ValueError("release differs from frozen selection")
        urls.extend(json.loads(meta["ee"]))
        urls.extend(u for u, _ in meta["routes"])
    ids = identifiers(urls)
    return {"id": r["dblp_key"], "dblp_key": r["dblp_key"], "blind_id": blind(r),
            "title": r["title"], "title_norm": norm(r["title"]), "authors": r["authors"],
            "intro": source_text(r), "introduction_sha256": r["extracted_txt_sha256"],
            "ids": sorted(ids), "doi": r["doi"], "pdf_sha256": r["source"]["sha256"],
            "arxiv_id": next((x[6:] for x in sorted(ids) if x.startswith("arxiv:")), None),
            "roles": ["T" if r["split"] == "test" else "ccf_dev120"]}


def historical():
    with gzip.open(HIST / "inventory.jsonl.gz") as f:
        inventory = {r["blind_id"]: r for r in map(json.loads, f)}
    with gzip.open(HIST / "intros.jsonl.gz") as f:
        introductions = {r["blind_id"]: r["introduction"] for r in map(json.loads, f)}
    dev = {r["blind_id"]: r["family"] for r in read(DEV / "cohorts.lock.json")["papers"]}
    families = read(DEV / "private/target-families.json")
    aliases = defaultdict(set)
    for r in inventory.values():
        if r["role"] in ROLES:
            aliases[r["family"]].add(r["role"])
        if r["blind_id"] in dev:
            assert dev[r["blind_id"]] == r["family"]
            aliases[r["family"]].add("dev117")
    meta = {}
    wanted = {r["id"] for r in inventory.values()}
    for file in [LOCAL / "history-text-v2/raw" / (name + "22.zst") for name in ("iclr", "nips")] + [
        LOCAL / f"historical400/work/cp-iclr{year}.zst" for year in (2023, 2024, 2025)
    ]:
        with subprocess.Popen(["zstd", "-qdc", str(file)], stdout=subprocess.PIPE) as proc:
            for line in proc.stdout:
                r = json.loads(line)
                if r["id"] in wanted:
                    meta[r["id"]] = r["author"].split(";")
            if proc.wait():
                raise ValueError("historical author source")
    result = []
    for k, r in inventory.items():
        extra = families[k]["family"] if k in families else []
        names = meta.get(r["id"], [])
        ids = {"forum:" + r["id"]} | {v for f in extra for v in f["ids"]}
        result.append({**{key: r[key] for key in ("id", "blind_id", "title", "pdf_sha256", "introduction_sha256", "family")},
                       "roles": sorted(aliases[r["family"]]), "original_family": r["family"],
                       "ids": sorted(ids), "aliases": [f["title"] for f in extra],
                       "authors": names, "title_norm": norm(r["title"]), "intro": introductions[k],
                       "arxiv_id": next((x[6:] for x in sorted(ids) if x.startswith("arxiv:")), None)})
    return result, inventory


def comparisons(current, prior):
    """Replay the archived family algorithm including resubmissions and 16-word fingerprints."""
    from scripts.reviewer_criteria.historical_pool.pool_splits import families
    from rapidfuzz.fuzz import ratio
    idx = defaultdict(list)
    for p in prior + current:
        for key in pairs(p):
            idx[key].append(p)
    # Rebuild components jointly, then carry all role labels through registered and reconnected families.
    components = families(prior + current)
    hits = defaultdict(set)
    for component in components:
        targets = [v for v in component if "T" in v["roles"]]
        for r in targets:
            for v in component:
                if v is not r:
                    for role in v["roles"]:
                        hits[r["blind_id"]].add((role, "recomputed_family"))
    for r in current:
        key = r["blind_id"]
        for tag in pairs(r):
            for ref in idx[tag]:
                if ref is not r:
                    for role in ref["roles"]:
                        hits[key].add((role, tag.split(":", 1)[0]))
    for i, row in enumerate(current):
        for candidate in prior + current[:i]:
            if not candidate["roles"]:
                continue
            if ratio(row["title_norm"], candidate["title_norm"], score_cutoff=91):
                for role in candidate["roles"]:
                    hits[row["blind_id"]].add((role, "similar_title"))
                    if role == "T":
                        hits[candidate["blind_id"]].add(("T", "similar_title"))
    return hits


def old_exclusions(row, registered):
    hit = []
    for field, key in (("title_sha256", sha(row["title_norm"].encode())),
                       ("doi_sha256", sha((row.get("doi") or "").lower().removeprefix("https://doi.org/").encode())),
                       ("known_pdf_sha256", row["pdf_sha256"])):
        if key in registered[field]:
            hit.append(field)
    for code in row["ids"]:
        kind, value = code.split(":", 1)
        if value in registered["known_" + kind + "_ids"]:
            hit.append(kind)
    return hit


def table(rows):
    groups = Counter((p["venue"], p["year"], p["rank"], p.get("type", "unregistered")) for p in rows)
    return [{"venue": v, "year": y, "ccf": t, "paper_type": typ, "published": n, "decision_tier": None,
             "with_two_verified_votes": 0} for (v, y, t, typ), n in sorted(groups.items())]


def proportional(rows, n, tag):
    """Budget-only amendment. Allocate by publication year × CCF, never by model outputs."""
    groups = defaultdict(list)
    for p in rows:
        groups[p["year"], p["rank"]].append(p["blind_id"])
    if not len(groups) <= n <= len(rows):
        raise ValueError("stratified sample size out of range")
    remainder = n - len(groups)
    available = max(1, len(rows) - len(groups))
    counts = {k: 1 + (len(g)-1) * remainder // available for k, g in groups.items()}
    priority = sorted(groups, key=lambda k: (-((len(groups[k])-1)*remainder % available), order(str(k), tag)))
    for k in priority[:n - sum(counts.values())]:
        counts[k] += 1
    return [x for k in sorted(groups) for x in sorted(groups[k], key=lambda x: order(x, tag))[:counts[k]]]


def source_check(r):
    f = pdf(r)
    if not f.resolve(strict=True).is_relative_to(VAULT / "sources"):
        raise ValueError("unregistered path")
    return digest(f) == r["source"]["sha256"]


def inventory():
    registered()
    from ..stage1.bootstrap import environment
    environment()
    from ..stage2.common import deps
    deps()
    selected = {p["paper"]["id"]: p["paper"] for picks in read(VAULT / "selected.json").values() for p in picks}
    rows = roster()
    if any(r["review_status"] != "not_collected" or r.get("reviews") or r.get("score") or r.get("type") for r in rows):
        raise ValueError("rating or type coverage changed, review bindings before replay")
    with ThreadPoolExecutor(5) as executor:
        checks = list(executor.map(source_check, rows))
    if not all(checks) or len({blind(p) for p in rows}) != 600:
        raise ValueError("invalid or duplicate source PDF")
    current = [benchmark_entry(p, selected[p["dblp_key"]]) for p in rows]
    ccfs = [benchmark_entry(json.loads(line), None) for line in (DATA / "dev.jsonl").read_bytes().splitlines()]
    old, full = historical()
    counts = Counter(p["role"] for p in full.values())
    if not (len(ccfs) == 120 and len(old) == 1826 and counts["discovery"] == 72 and
            counts["screen"] == counts["confirmation"] == 200):
        raise ValueError("historical coverage changed")
    exclusions = read(DATA / "sampling/historical-exclusions.json")
    hits = comparisons(current, old + ccfs)
    joined = []
    for info, r in zip(rows, current, strict=True):
        key = r["blind_id"]
        for signal in old_exclusions(r, exclusions):
            hits[key].add(("historical_exclusions", signal))
        joined.append({"blind_id": key, "family": r["family"], "source_sha256": r["pdf_sha256"],
                       "introduction_sha256": r["introduction_sha256"], "title_sha256": sha(r["title_norm"].encode()),
                       "forum_ids_available": sum(v.startswith("forum:") for v in r["ids"]),
                       "year": info["year"], "venue": info["venue"], "rank": info["rank"],
                       "format": info["source"]["version"], "pages": info["source"]["pages"],
                       "matches": sorted([list(pair) for pair in hits[key]]), "quarantine": bool(hits[key])})
    put("identity-audit.json", joined, seal=True)
    coverage = {role: {"papers": sum(role in p["roles"] for p in old + ccfs),
                       "named_authors": sum(role in p["roles"] and any(p["authors"]) for p in old + ccfs),
                       "pdf_digests": sum(role in p["roles"] and bool(p["pdf_sha256"]) for p in old + ccfs),
                       "hits": sum(any(m[0] == role for m in p["matches"]) for p in joined)}
                for role in (*ROLES, "ccf_dev120")}
    report = {
        "registered": len(rows), "source_pdf_hashes_verified": sum(checks), "intro_hashes_verified": len(current),
        "manifest_sha256": digest(DATA / "test.jsonl"), "selection_sha256": digest(VAULT / "selected.json"),
        "input_pdf_pages": sum(r["source"]["pages"] for r in rows), "versions": dict(Counter(p["format"] for p in joined)),
        "t_forums": sum(bool(p["forum_ids_available"]) for p in joined),
        "t_arxiv": sum(bool(p["arxiv_id"]) for p in current),
        "t_doi": sum(bool(p["doi"]) for p in current), "families": len({p["family"] for p in joined}),
        "reference_coverage": coverage, "development_registered": 117,
        "total_older_screened_titles": len(exclusions["title_sha256"]),
        "identity_quarantined": sum(p["quarantine"] for p in joined),
        "matches_by_pool_and_field": dict(Counter("/".join(e) for p in joined for e in p["matches"])),
        "n_venues": len({p["venue_series"] for p in rows}), "n_venue_year": len(table(rows)),
        "strata": {str(y): dict(Counter(p["rank"] for p in rows if p["year"] == y)) for y in (2023, 2024, 2025)},
        "published": 600, "rejected": 0, "known_presentation_tier": 0, "registered_contribution_type": 0,
        "review_status": {"not_collected": 600}, "n_bound_ratings_ge2": 0,
        "n_within_edition_decision_pairs": 0, "n_high_poster_pairs": 0,
        "metrics": {k: None for k in ("rho_human", "rho_split", "auc_one", "auc_mean", "high_poster_auc")},
        "human_reference_reason": "Publication-only sample. No individual version-bound ratings or presentation tiers. No reject pairs.",
        "venue_year_table": table(rows),
    }
    put("inventory.json", report)
    print(wire({k:v for k,v in report.items() if k != "venue_year_table"}), flush=True)


if __name__ == "__main__":
    inventory()
