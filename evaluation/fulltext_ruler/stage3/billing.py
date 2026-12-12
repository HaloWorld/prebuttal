"""Local-only cost projections. Neither request submission nor a server token counter is wired in."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal
import gzip
from math import ceil
from pathlib import Path

from prebuttal import reader, storage
from ..stage2.common import tokenizer
from .common import OUT, SEED, digest, put, read, sha, wire
from .inventory import proportional
from .layout import included
from .prepare import load_packet, packet_path, version
from .protocol import CAPS, projection
from .registration import registered
from .replay import POLICIES, patches

TAG = "ccf-cost-only-100"
MODES = ("expected","reserve","stress")
CHANNELS = ("Batch","Sync")


def v1_state(row):
    """Only exact payload fingerprints are considered. Check the answer's actual generated order."""
    paths = {storage.cache_dir(),Path.home()/"Library/Caches/publication-review",
             Path.home()/"Library/Caches/publication_review"}
    status = "absent"
    props = row["body"]["text"]["format"]["schema"]["properties"]
    for root in paths:
        path = root / "answers" / row["custom_id"] / "receipt.json"
        if not path.is_file():
            continue
        status = "unverified"
        rec = read(path)
        try:
            ans = reader.checked_answer(row,rec)
        except reader.Unavailable:
            continue
        if (list(ans) == list(props)
                and rec.get("model") == row["body"]["model"]
                and list(ans["judgments"])==list(props["judgments"]["properties"])
                and all(list(ans["judgments"][k])==list(v["properties"])
                        for k,v in props["judgments"]["properties"].items())):
            return "matching"
        status="order_or_model_mismatch"
    return status


def material(packet, policy, *, verify=False):
    pages = {p["page"]:p for p in packet["pages"]}
    blocks = packet["blocks"]
    text = "\n\n".join("[" + b["id"] + "] " + b["text"] for b in blocks)
    parts = [{"type":"input_text","text":text}]
    sizes, hashes = [], []
    for b in blocks:
        for f in b["figures"]:
            pg = pages[b["page"]]
            if not included(pg,policy):
                continue
            if f["size"] != pg["size"] or f["sha256"] != pg["sha256"]:
                raise ValueError("page metadata drift")
            if verify:
                path = OUT / f["file"]
                if not path.resolve().is_relative_to(OUT/"visuals") or digest(path) != f["sha256"]:
                    raise ValueError("changed page JPEG")
                from PIL import Image
                with Image.open(path) as im:
                    if im.format != "JPEG" or list(im.size) != f["size"]:
                        raise ValueError("JPEG size mismatch")
            parts.extend([{"type":"input_text","text":"Original figure/page from ["+b["id"]+"]"},
                          {"type":"input_image","detail":"high"}])
            sizes.append(f["size"])
            hashes.append(f["sha256"])
    if len(sizes) != sum(included(pg,policy) for pg in pages.values()):
        raise ValueError("incomplete page mapping")
    return parts, sizes, sha(wire(hashes).encode())


def charge(plan, channel, n_in, n_out):
    """Integer microcent accounting with a strict per-request long-context boundary."""
    if channel not in CHANNELS or any(type(t) is not int or t<0 for t in (n_in,n_out)):
        raise ValueError("invalid local count")
    budget = plan["budget"]
    key = channel + ("_long" if n_in>budget["long_above"] else "")
    pair = budget["rates_usd_per_million_max_input_and_output"][key]
    return sum(int(Decimal(str(rate))*100)*tokens for rate,tokens in zip(pair,(n_in,n_out),strict=True))


def estimate(plan, arm, text, sizes):
    c = plan["development"]["visual_calibration"]
    npatch = sum(patches(size) for size in sizes)
    row = {"text": text, "images":len(sizes),"patches":npatch}
    for mode,ratio in zip(MODES,("median","reserve_per_patch","stage1_stress_per_patch"),strict=True):
        visual = ceil(npatch*c[ratio])
        if mode != "expected":
            visual += c["reserve_per_page"]*len(sizes)
        framing = 0 if mode=="expected" else c["reserve_per_request"]
        n_in = text+visual+framing
        n_out = c["expected_output"][arm] if mode=="expected" else CAPS[arm]
        row[mode] = {"visual":visual,"frame":framing,"input":n_in,"output":n_out,
                     "long":n_in>plan["budget"]["long_above"],
                     **{route:charge(plan,route,n_in,n_out) for route in CHANNELS}}
    return row


def count(enc,plan,arm,rep,k,intro,*,policy=None,extra=None):
    parts, sizes, images = extra or ((),[],None)
    row = projection(k, arm, rep, intro, parts)
    encoded = wire(row["body"])
    if "image_url" in row["body"] or "data:image/" in encoded:
        raise ValueError("binary content in a text projection")
    n = len(enc.encode_ordinary(encoded))
    state = v1_state(row) if arm=="V1" else None
    return {"blind_id":k,"arm":arm,"rep":rep,"policy":policy,"custom_id":row["custom_id"],
            "v1_receipt":state,"ordered_wire_sha256":sha(wire(row).encode()),
            "image_sequence_sha256":images,"slot_placeholder":arm=="B",
            **estimate(plan,arm,n,sizes)}


def aggregate(rows):
    if not rows:
        raise ValueError("empty projection")
    s = {k:sum(r[k] for r in rows) for k in ("text","images","patches")}
    s["requests"] = len(rows)
    for mode in MODES:
        stats = {k:sum(r[mode][k] for r in rows) for k in ("visual","frame","input","output","long")}
        stats["max_input"] = max(r[mode]["input"] for r in rows)
        stats["long_papers"] = len({r["blind_id"] for r in rows if r[mode]["long"]})
        for channel in CHANNELS:
            total = sum(r[mode][channel] for r in rows)
            stats[channel+"_usd"] = total / 100_000_000
        s[mode] = stats
    return s


def summarize(rows, n):
    if len({r["custom_id"] for r in rows}) != len(rows) or len(rows) != 3*n+200:
        raise ValueError("missing or duplicated projections")
    by_arm = {name: aggregate([r for r in rows if r["arm"]+"-"+r["rep"]==name])
              for name in ("V1-r1","claims-r1","B-r1","claims-r2","B-r2")}
    first = aggregate([r for r in rows if r["rep"]=="r1" and r["arm"]!="V1"])
    total = aggregate(rows)
    for mode in MODES:
        for route in CHANNELS:
            key = route+"_usd"
            total[mode][route+"_all_in_per_paper"] = total[mode][key]/n
            first[mode][route+"_per_paper"] = first[mode][key]/n
    return {"design":total,"first_read_claims_and_B":first,"by_request_type":by_arm}


def append_projection(records, enc, plan, k, packet, repeat):
    materials = {s:material(packet,s,verify=s=="V-All") for s in POLICIES}
    if len({v[0][0]["text"] for v in materials.values()}) != 1:
        raise ValueError("scientific text differs across policies")
    controls = count(enc,plan,"V1","r1",k,packet["introduction"])
    for policy in POLICIES:
        records[policy].append(dict(controls,policy=policy))
    for rep in ("r1","r2") if repeat else ("r1",):
        claims = count(enc,plan,"claims",rep,k,packet["intro"])
        for policy in POLICIES:
            records[policy].append(dict(claims,policy=policy))
            records[policy].append(count(enc,plan,"B",rep,k,packet["intro"],
                                         policy=policy,extra=materials[policy]))


def allocation(rows, ids):
    picked = set(ids)
    return {str(year):dict(Counter(r["rank"] for r in rows if r["blind_id"] in picked and r["year"]==year))
            for year in sorted({p["year"] for p in rows})}


def run():
    plan=registered()
    from ..stage1.bootstrap import environment
    environment()
    population = read(OUT/"identity-audit.json")
    version_hash = version()
    decisions = read(OUT/"admission.json")
    if len(population)!=600 or len(decisions)!=600:
        raise ValueError("unfinished census")
    selected = []
    for p,d in zip(population,decisions,strict=True):
        k = p["blind_id"]
        intake = read(OUT/"intake"/(k+".json"))
        if (intake["pipeline_sha256"]!=version_hash or p["source_sha256"]!=intake["source_sha256"]
                or d["blind_id"]!=k or d["packet_sha256"]!=digest(packet_path(k))
                or d["packet_sha256"]!=intake["packet_sha256"] or d["admitted"]!= (not d["reasons"])):
            raise ValueError("stale or inconsistent admission")
        if d["admitted"]:
            if p["quarantine"] or d["reasons"]:
                raise ValueError("quarantined paper")
            selected.append(p)
    draw = proportional(selected,100,TAG)
    if len(set(draw))!=100:
        raise ValueError("budget sample count")
    amendment={"scope":"Budget sensitivity only. Never an enrolled repeat sample. No Stage 3B authorization.",
               "user_decision":"仅为预算按年份 × CCF 档次暂抽 100 篇，不作正式确认",
               "protocol_sha256":digest(OUT/"protocol.lock.json"), "seed":SEED, "tag":TAG,
               "strata":allocation(selected,draw), "blind_ids":draw,
               "admission_sha256":digest(OUT/"admission.json"),"formal_repeat_ids":None}
    enc=tokenizer()
    records={s:[] for s in POLICIES}
    ordered={}
    for i,p in enumerate(selected,1):
        k=p["blind_id"]
        packet=load_packet(k)
        append_projection(records,enc,plan,k,packet,k in draw)
        ordered[k]=projection(k,"V1","r1",packet["introduction"])
        if i%100==0:
            print("dry-run",i,flush=True)
    results={}
    for policy, rows in records.items():
        results[policy]=summarize(rows,len(selected))
    for name in ("V1-r1","claims-r1","claims-r2"):
        if len({wire(results[s]["by_request_type"][name]) for s in POLICIES})!=1:
            raise ValueError("control drift")
    for row in records["V-All"]:
        if row["arm"]=="V1" and row["ordered_wire_sha256"]!=sha(wire(ordered[row["blind_id"]]).encode()):
            raise ValueError("V1 wire order drift")
    for policy,rows in records.items():
        if [r["custom_id"] for r in rows]!=[r["custom_id"] for r in records["V-All"]]:
            raise ValueError("unpaired projection")
    # All rows are local token projections. These files cannot be uploaded for execution.
    buf = ("\n".join(wire(r) for rows in records.values() for r in rows)+"\n").encode()
    bill = {"population":len(selected),"cost_only_repeats":len(draw),"amendment":amendment["strata"],
            "formal_eligible_for_paired_confirmation":0,"budget_only":True,
            "cache_matches":dict(Counter(r["v1_receipt"] for r in records["V-All"] if r["arm"]=="V1")),
            "policies":results,"paid_calls":0,"actual_usd":0,"server_counts":0,
            "projection_money_unit":"1e-8 USD in dry-run.jsonl.gz. Summary columns in USD.",
            "rates":plan["budget"]["rates_usd_per_million_max_input_and_output"],
            "visual_calibration":plan["development"]["visual_calibration"]}
    cost_sample=OUT/"budget-only-100.json"
    if not cost_sample.exists():
        put("budget-only-100.json",amendment,seal=True)
    first=read(cost_sample)
    if {**first,"admission_sha256":amendment["admission_sha256"]}!=amendment:
        raise ValueError("budget-only draw drift")
    if first!=amendment:
        old=OUT/"before-footer-check/admission.json"
        if digest(old)!=first["admission_sha256"] or [
            (v["blind_id"],v["admitted"]) for v in read(old)]!=[
            (v["blind_id"],v["admitted"]) for v in decisions]:
            raise ValueError("footer repair changed membership")
    binding={"original_sample_sha256":digest(cost_sample),"admission_sha256":amendment["admission_sha256"],
             "membership_changed":False,"formal_repeat_ids":None,"policy":"Budget only, bound to final sanitized inputs."}
    put("budget-binding.json",binding,seal=True)
    v1={"purpose":"Offline control reconstruction only. No network authorization.","ordered_requests":ordered}
    bill["ordered_v1_sha256"]=digest(put("ordered-v1.json.gz",gzip.compress(wire(v1).encode(),mtime=0)))
    bill["dry_run_sha256"]=digest(put("dry-run.jsonl.gz",gzip.compress(buf,mtime=0)))
    put("billing.json",bill)
    print(wire({s:v["design"]["expected"]["Batch_usd"] for s,v in results.items()}))


if __name__ == "__main__":
    run()
