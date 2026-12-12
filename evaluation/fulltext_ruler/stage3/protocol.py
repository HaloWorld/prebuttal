"""Lock the paid Arm B wire format and the ordered product V1 before enrollment."""
from __future__ import annotations

import gzip
import json
from math import ceil
from statistics import mean, median
import subprocess

from prebuttal import reader, source, batch
from ..stage1 import protocol as original
from ..stage1.common import wire as arm_wire
from ..stage1.run_files import COHORT_SHA
from ..stage2 import review_metrics, depth_metrics
from .common import DEV, HISTORY, ROOT, OUT, LOCK, SEED, digest, put, read, sha, wire, verify_seal

PIN = "9714b5241a8f450e598787d9b9a0504475b9585e"
MAIN = "65b1b61a66ac8764185e98cae61bb1b2d23214cc"
MANIFEST = "b784bc5418a8a7a0c74dda40e177f670d404e3f1c76e2bb3dfd904c1aafc4347"
BILL = "0f0b693c405ae6a1a563b2398aa7728b2155a3a7e4dd0192b0884367ef37ddf3"
B_PROMPT = original.GENERAL + "\n" + original.RISKS
CATALOG = "Catalog of exact introduction passages. Assess only the claim-bearing passages at the selected slots.\n"
SLOTS = "Selected introduction claim slots "
CAPS = {"B": 5632, "claims": 1280, "V1": 4000}


def ordered_v1(introduction):
    blocks = source.numbered_intro(introduction)[0]
    row = reader.request_for("v1", {"introduction": blocks})
    schema = row["body"]["text"]["format"]["schema"]
    fields = list(schema["properties"])
    if fields != schema["required"] or fields.index("reservations_zh") >= fields.index("judgments"):
        raise ValueError("V1 reservation order")
    for item in schema["properties"]["judgments"]["properties"].values():
        if list(item["properties"]) != item["required"] or item["required"] != [
            "excerpt_ids", "reason_zh", "half_step_zh", "level"
        ]:
            raise ValueError("V1 evidence order")
    return row


def projection(key, arm, rep, intro, material=(), *, slots=None):
    """No image data in a token projection. Page markers retain the original order."""
    if arm == "V1":
        if rep != "r1":
            raise ValueError("V1 is single-read")
        return ordered_v1(intro)
    cat = original.catalog(intro)
    if not cat or arm not in ("claims", "B") or rep not in ("r1", "r2"):
        raise ValueError("invalid arm, round or empty catalog")
    cid = f"{key}-{arm}-{rep}"
    def part(value):
        return {"type": "input_text", "text": value}
    if arm == "claims":
        parts = [part(arm_wire(intro)), part(arm_wire(cat))]
        schema = original.selectors_schema(cat)
        prompt = original.SELECT
    else:
        # All two-digit choices tokenize identically. Never bind a placeholder as evidence.
        numbers = slots or ["00"] * 3
        parts = [part(CATALOG + arm_wire(cat)), part(SLOTS + arm_wire(numbers)), *material]
        schema = original.schema("B")
        prompt = B_PROMPT
    body = {
        "model": original.MODEL, "store": False, "reasoning": {"effort": "medium"},
        "input": [{"role": "developer", "content": prompt}, {"role": "user", "content": parts}],
        "text": {"format": {"type": "json_schema", "name": "blind_scientific_read", "strict": True,
                            "schema": schema}},
        "max_output_tokens": CAPS[arm], "prompt_cache_key": "fulltext3-" + cid,
    }
    # Only the two original Stage 1B arms use their historical serializer.
    return json.loads(arm_wire({"custom_id": cid, "method": "POST", "url": "/v1/responses", "body": body}))


def controls(row):
    b = row["body"]
    return {"model": b["model"], "effort": b["reasoning"]["effort"], "max_output_tokens": b["max_output_tokens"],
            "prompt": b["input"][0]["content"], "format": b["text"]["format"]}


def archived_data():
    for f, expected in (("cohorts.lock.json", COHORT_SHA), ("request-manifest.json", MANIFEST),
                        ("billing-reconciliation.json", BILL)):
        if digest(HISTORY / f) != expected:
            raise ValueError(f"changed historical {f}")
    if digest(DEV / "cohorts.lock.json") != COHORT_SHA:
        raise ValueError("Stage 1A roster differs")
    return (read(DEV / "cohorts.lock.json")["papers"], read(HISTORY / "request-manifest.json"),
            read(HISTORY / "billing-reconciliation.json")["per_request"])


def reference_check():
    papers, manifest, _ = archived_data()
    p = papers[0]
    k = p["blind_id"]
    packet = HISTORY / "packets" / (k + ".json")
    if digest(packet) != p["packet_sha256"]:
        raise ValueError("dev packet integrity failure")
    intro = read(packet)["intro"]
    examples = {}
    for arm in ("claims", "B"):
        m = manifest[f"{k}-{arm}-r1"]
        raw = gzip.decompress((HISTORY / m["path"]).read_bytes())
        if sha(raw) != m["sha256"]:
            raise ValueError("archived example changed")
        ref = json.loads(raw)
        actual = projection(k, arm, "r1", intro)
        if wire(controls(actual)) != wire(controls(ref)):
            raise ValueError("historical prompt or byte order mismatch")
        if arm == "B":
            if actual["body"]["input"][1]["content"][0] != ref["body"]["input"][1]["content"][0]:
                raise ValueError("catalog format changed")
        elif actual["body"]["input"] != ref["body"]["input"]:
            raise ValueError("claim input format changed")
        examples[arm] = {"template_sha256": m["sha256"], "controls_sha256": sha(wire(controls(ref)).encode())}
    return examples


def development():
    papers, manifest, bill = archived_data()
    records, main, ratios, training, outputs = {}, [], [], [], {a: [] for a in CAPS}
    for p in papers:
        k = p["blind_id"]
        if p["cohort"] == "main":
            main.append(dict(p, ratings=p["bound_scores"]))
        for a in CAPS:
            cid = f"{k}-{a}-r1"
            m = manifest[cid]
            rec = read(HISTORY / "receipts" / (cid + ".json"))
            entry = bill[cid]
            if (rec["status"] != "completed" or rec["model"] != original.MODEL
                    or rec["fingerprint"] != cid or rec["template_sha256"] != m["sha256"]
                    or rec["usage"] != entry["usage"] or rec["job_id"] != entry["job_id"]):
                raise ValueError("unbound development receipt")
            if p["cohort"] == "pdf":
                outputs[a].append(rec["usage"]["output_tokens"])
                if a == "B":
                    ratios.append((rec["usage"]["input_tokens"] - m["text_o200k"]) / m["patches_16"])
            if a == "B" and p["cohort"] == "main":
                state = original.check_answer("B", rec["answer"], None, [])
                if state != entry["semantic"]:
                    raise ValueError("development validation drift")
                if state == "scored":
                    records[k] = rec["answer"]["result"]
                    training.append([k, p["bound_scores"], records[k]])
    if (len(main), len(records), len(ratios)) != (100, 99, 17):
        raise ValueError("invalid training or calibration population")
    fits = {}
    for name, alpha, risks in (("ridge_a1", 1, False), ("ridge_plus_risks_a20", 20, True)):
        fit = review_metrics.transfer(main, [], records, alpha, risks)
        fits[name] = {k: fit[k] for k in ("training_n", "alpha", "center", "scale", "intercept", "beta")}
        fits[name]["columns"] = [*original.DIMS, *(original.AXES if risks else ())]
    return {
        "training_sha256": sha(wire(training).encode()), "source_roster_sha256": COHORT_SHA,
        "manifest_sha256": MANIFEST, "bill_sha256": BILL, "models": fits,
        "target": "Mean of version-bound early ratings on 99 scored development main r1 papers only.",
        "imputation": "Uncertain risk is missing for Ridge. Impute with training mean, use population SD, floor constant SD to 1.",
        "visual_calibration": {
            "n_native_pdf": len(ratios), "patch_pixels": 16, "median": median(ratios), "max": max(ratios),
            "reserve_per_patch": ceil(max(ratios) * 100) / 100, "reserve_per_page": 256,
            "reserve_per_request": 512, "stage1_stress_per_patch": ceil(2 * max(ratios) * 20) / 20,
            "expected_output": {a: ceil(mean(values)) for a, values in outputs.items()},
            "source": "Stage 1B 17 native-PDF r1 receipts, including abstentions. Residual per patch subtracts the full local non-image projection.",
            "estimate": "o200k_base ordered text projection + ceiling of median residual times patches. No cache discount, maximum input rate. Reservation rounds the maximum observed ratio up to 0.01 and adds framing and full output. Also show the historical 2x-maximum stress policy.",
        },
    }


def rates():
    return {name: [float(r.cache_write), float(r.output)] for name, r in (
        ("Batch", batch.BATCH), ("Batch_long", reader.BATCH_LONG),
        ("Sync", reader.SYNC), ("Sync_long", reader.SYNC_LONG))}


def specification():
    files = {}
    for name in ("stage1/protocol.py", "stage1/experiment.py", "stage1/common.py", "statistics.py",
                 "stage1/evaluation.py", "stage2/depth_metrics.py", "stage2/review_metrics.py",
                 "stage1/bootstrap.py", "stage1/cohorts.py"):
        rel = "evaluation/fulltext_ruler/" + name
        data = subprocess.check_output(["git", "show", PIN + ":" + rel], cwd=ROOT)
        if sha(data) != digest(ROOT / rel):
            raise ValueError("Stage 1B source mismatch " + name)
        files[rel] = sha(data)
    for f in ("reader.py", "source.py", "batch.py", "rubric.py", "standards/v1/manifest.json",
              "standards/v1/scoring.json", "standards/v1/rubric.md"):
        rel = "prebuttal/" + f
        data = subprocess.check_output(["git", "show", MAIN + ":" + rel], cwd=ROOT)
        if sha(data) != digest(ROOT / rel):
            raise ValueError("product drift")
        files[rel] = sha(data)
    for f in ("protocol.py", "common.py"):
        rel = "evaluation/fulltext_ruler/stage3/" + f
        files[rel] = digest(ROOT / rel)
    return {
        "study": "Stage 3A / 3B one-shot full-text confirmation v1",
        "base_commit": MAIN, "development_closed": "8b6cf7669562", "arm_b_commit": PIN,
        "files": files, "stage1b_controls": reference_check(), "seed": SEED,
        "budget": {"stage3a_paid_calls": 0, "stage3a_usd": 0, "stage3b_authorized": False,
                   "stage3b_cap_usd": None, "rates_usd_per_million_max_input_and_output": rates(),
                   "long_above": 272000, "canary_papers": 10,
                   "release": "Separate authorization and policy lock. Unit tests, all free server counts, binding recounts, reserve strictly below signed cap, canary with no truncation, valid JSON, ordered V1, >=95% folded block precision. Reconcile all official receipts and unresolved charges."},
        "enrollment": {
            "n": 600, "carrier": "native_pdf", "selection": "Census. Quarantine all confirmed or unresolved family/ID/title/hash intersections with 117 dev, discovery, screen, confirmation and internal duplicates. No replacements.",
            "admission": "Apply label-blind checks to all PDFs. Exclude only unusable source, missing locatable introduction/main body or unresolved identity, institution or decision disclosure. Retain abstentions, insufficient votes and missingness on full denominator.",
            "ratings": "Distinct official pre-rebuttal reviews matching the submitted manuscript version. Exclude subsequent edits and uncertain bindings. Require >=2 for agreement references and paired ranking. Decision metrics use all eligible decisions.",
            "repeat": "100 admitted papers by edition x original tier (at least one per nonempty cell, then proportional largest remainder on remaining capacity). SHA-256 seeded blind order, no reroll. Independent claims and B per repeat.",
            "audit": "At least 24 by the same allocation with an independent seed tag. Inspect cropped first and body images and text.",
            "visuals": {"V-All": "All non-reference-only pages at Stage 1B high detail.",
                        "V-Smart": "All main pages plus appendix images, vector figures and tables. Preserve mixed pages and ambiguous scientific visuals.",
                        "V-MainOnly": "Main page images through last pre-bibliography main content."},
            "policy_chosen": None, "common_text": "All anonymous main and appendix text is fixed across policies. No retrieval. Decide only on offline visual coverage and token estimates before any model run."},
        "reader": {
            "B": controls(projection("example", "B", "r1", [{"id":"I001","text":"We show a testable result for a synthetic example."}])),
            "claims": {"prompt": original.SELECT, "schema_template": json.loads(arm_wire(original.selectors_schema([{"slot": "<two-digit slot>"}]))),
                       "slot_source": "original.catalog(anonymous introduction). Bind same-paper, same-round legal slots only. Abstention skips B.",
                       "model": original.MODEL, "effort": "medium", "max_output_tokens": 1280},
            "B_input": [CATALOG, SLOTS, "Numbered body then high-detail images. No retrieval or venue anchors."],
            "V1": controls(ordered_v1("Synthetic introduction for an ordered schema check.")),
            "V1_rule": "K=1 product request_for(v1) on the identical anonymous introduction, product numbered_intro, original ordered JSON. Never sort V1 fields or restore an invalid reply by reordering.",
            "K": "claims + B r1 and V1 r1 for every admitted paper. Repeat claims + B only on locked 100.",
            "mask": "Blind front matter, author/project, URL and decision clues. No outcome or review in requests. Abstain on recognition."},
        "development": development(),
        "scoring": {
            "primary": "equal = arithmetic mean of seven scores without training", "dimensions": original.DIMS,
            "secondary": {"value_weighted_comp": {"weights": depth_metrics.WEIGHTS, "divisor": 8.5, "subtract_comp": 0.3},
                          "equal_minus_comp": "equal - 0.3 * comp_num", "comp_num": depth_metrics.COMPARATORS,
                          "direct": "independent overall",
                          "transfer": "Apply the two locked development models unchanged without T labels.",
                          "oof": "Secondary only. Five stratified folds by edition, decision and registered type via Stage 1B fold_map. No family/repeat split. Fit imputation, scaler and Ridge on training rows only, alpha 1 and 20 for 7 features and 7+4. No selection."},
            "metrics": "rho_mean vs split half, rho_one vs pairwise human, AUC vs single and mean, high (Oral/Spotlight) vs Poster. Within edition only, pool rho by eligible papers and AUC by comparable pairs. Equal paper mass, midranks, half credit ties. Paired B minus V1 on common papers. Report delta rho_one and CI separately.",
            "uncertainty": "1999 paired percentile bootstrap draws, seed 20261211 + crc32(edition), stratify edition x tier and resample whole paper clusters with all votes, arms and repeats. Never claim a gain if CI includes 0.",
            "missing": "Report counts, all failure and abstention rates, original denominator AUC bounds assigning missing pairs 0/1, rho sensitivity and all-quotes-strict subset.",
            "quotes": "Stage 1B block_id and one_occurrence, raw primary. Diagnostic Unicode whitespace split/join on both sides, no NFKC. Keep otherwise valid scores on misses. Strict sensitivity requires all quotes in main or appendix.",
            "stability": "100 frozen repeats. Paired MPAD, absolute jump >=1, one-sided exact Clopper-Pearson 95% upper bound, SEM sqrt(mean(delta^2)/2), 1.96 SEM, r1-r2 Spearman, SD/IQR/modal share of unrounded r1 equal and dimensions. Report observed pairs and worst missing-jump sensitivity."},
        "promotion_all_required": [
            "Primary equal paired delta rho_mean and delta AUC > 0 with both two-sided 95% CI lower bounds > 0.",
            "rho_one >= 0.85 * rho_human (goal >= rho_human) AND (AUC >= 0.72 OR AUC >= single-human AUC - 0.10).",
            "100-paper K=2: one-sided exact 95% upper bound for jump >=1 <= 0.05 AND 1.96 SEM < 0.50 AND r1 equal IQR >= 0.7 AND modal share < 0.25.",
            "Whitespace-folded block-unique quote rate >= 0.95 AND zero truncations.",
            "B plus claims per first-read paper <= USD 0.10 Batch AND <= USD 0.20 Sync equivalent."],
        "failure": "Conditional / Negative Result on any missed or unassessable gate. Archive permanently. No post-unsealing changes to prompts, weights or thresholds. No use of T to tune."}


def freeze():
    if not LOCK.exists():
        put("protocol.lock.json", specification(), seal=True)
    if not (OUT / "protocol.sha256").exists():
        if read(LOCK) != json.loads(wire(specification())):
            raise ValueError("unfinished lock is not reproducible")
        put("protocol.sha256", (digest(LOCK) + "  protocol.lock.json\n").encode(), seal=True)
    print(verify_seal())


if __name__ == "__main__":
    from .common import offline
    offline()
    freeze()
