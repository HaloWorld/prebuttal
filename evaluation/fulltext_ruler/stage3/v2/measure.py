"""Matched human references, stratified paper bootstrap, and local V-Smart projections."""
from __future__ import annotations

from collections import Counter
from statistics import mean
from zlib import crc32
import sys

from .base import OUT,QUOTA,digest,get,read,save,sha,start,wire
from .enroll import validate
from .. import billing,protocol,layout
from ... import statistics as st
from ...stage2.common import tokenizer

ACCEPT={"Oral","Spotlight","Poster"}


def paired_auc(g,positive):
    import numpy as np
    weights=st.bootstrap([p["tier"] for p in g],st.SEED+crc32(b"ICLR-2025"))
    labels=np.asarray([p["tier"] in positive for p in g])
    averaged,n=st.auc([mean(p["ratings"]) for p in g],labels,weights)
    values=sorted({x for p in g for x in p["ratings"]})
    mass=np.asarray([[p["ratings"].count(x)/len(p["ratings"]) for x in values] for p in g])
    pos=weights[:,labels]@mass[labels]
    neg=weights[:,~labels]@mass[~labels]
    if n<=0:raise ValueError("single-class comparison")
    one=(pos*(neg.cumsum(axis=1)-neg/2)).sum(axis=1)/n
    return dict(pairs=n,auc_mean=st.estimate(averaged),auc_one=st.estimate(one))


def human(group):
    g=sorted(group,key=lambda p:p["blind_id"])
    w=st.bootstrap([p["tier"] for p in g],st.SEED+crc32(b"ICLR-2025"))
    out=dict(n=len(g),tiers=dict(Counter(r["tier"] for r in g)),votes=sum(len(r["ratings"]) for r in g),
        n_by_votes=dict(Counter(str(len(r["ratings"])) for r in g)),
        ordered_pairs=sum(len(r["ratings"])*(len(r["ratings"])-1) for r in g))
    for name,f in [("rho_human",st.human_pairs),("rho_split",st.half_pairs)]:
        out[name]=st.estimate(st.rank_correlation([f(p["ratings"]) for p in g],w))
    out.update(paired_auc(g,ACCEPT))
    out["high_poster"]=paired_auc([p for p in g if p["tier"] in ACCEPT],{"Spotlight","Oral"})
    out["oral_poster"]=paired_auc([p for p in g if p["tier"] in ("Oral","Poster")],{"Oral"})
    return out


def reference(rows):
    return dict(A=human(rows),B=human([p for p in rows if p["tier"]!="Withdrawn"]),
        bootstrap=st.REPS,seed=st.SEED+crc32(b"ICLR-2025"),unit="paper, original strata fixed",
        withdrawal="A: separate fifth stratum counted as negative. B: excluded. Presentation comparisons exclude all negatives.")


def verify_images(packet):
    from PIL import Image
    for page in packet["pages"]:
        if not layout.included(page,"V-All"):continue
        path=OUT/page["file"]
        if not path.resolve().is_relative_to(OUT/"visuals") or digest(path)!=page["sha256"]:
            raise ValueError("changed image")
        with Image.open(path) as im:
            if list(im.size)!=page["size"] or im.format!="JPEG":raise ValueError("image integrity")


def calculate(enc,plan,k,repeat):
    packet=get(f"packets/{k}.json.gz")
    verify_images(packet)
    extra=billing.material(packet,"V-Smart")
    original=protocol.projection(k,"V1","r1",packet["introduction"])
    controls=billing.count(enc,plan,"V1","r1",k,packet["introduction"],policy="V-Smart")
    if controls["ordered_wire_sha256"]!=sha(wire(original).encode()):
        raise ValueError("ordered V1 lost")
    results=[controls]
    for rep in (("r1","r2") if repeat else ("r1",)):
        results.append(billing.count(enc,plan,"claims",rep,k,packet["intro"],policy="V-Smart"))
        results.append(billing.count(enc,plan,"B",rep,k,packet["intro"],policy="V-Smart",extra=extra))
    return original,results


def totals(projected,n,k):
    if len({r["custom_id"] for r in projected})!=len(projected) or len(projected)!=3*n+2*k:
        raise ValueError("request coverage")
    requests={}
    for arm in ("claims-r1","B-r1","V1-r1","claims-r2","B-r2"):
        items=[r for r in projected if r["arm"]+"-"+r["rep"]==arm]
        if len(items)!=(k if arm.endswith("r2") else n):raise ValueError("missing request")
        requests[arm]=billing.aggregate(items)
    initial=billing.aggregate([r for r in projected if r["rep"]=="r1" and r["arm"]!="V1"])
    for mode in billing.MODES:
        for channel in billing.CHANNELS:
            initial[mode][channel+"_per_paper"]=initial[mode][channel+"_usd"]/n
    return dict(design=billing.aggregate(projected),first_read_claims_and_B=initial,
                by_request_type=requests,cache_matches=dict(Counter(
                r["v1_receipt"] for r in projected if r["arm"]=="V1")))


def run():
    plan=start()
    rows=validate()
    if len(rows)!=300 or sum(x["k2"] for x in rows)!=80:raise ValueError("partial cohort")
    refs=reference(rows)
    save("human.json",refs)
    print("human",[(j,refs[j]["rho_human"]["value"],refs[j]["rho_split"]["value"]) for j in "AB"],flush=True)
    enc=tokenizer()
    records=[]
    controls={}
    for i,r in enumerate(rows,1):
        k=r["blind_id"]
        controls[k],cost=calculate(enc,plan,k,r["k2"])
        records.extend(cost)
        if i%50==0:print("projected",i,flush=True)
    bill=totals(records,len(rows),80)
    bill.update(actual_usd=0,server_counts=0,model_requests=0,stage3b_authorized=False,policy="V-Smart",
        rates=plan["budget"]["rates_usd_per_million_max_input_and_output"],pricing_unit="USD. dry-run.jsonl.gz uses units of 1e-8 USD.",
        calibration=plan["development"]["visual_calibration"],
        cohorts_sha256=digest(OUT/"cohorts.lock.json"),binding_sha256=digest(OUT/"binding.json"),
        ordered_v1_sha256=digest(save("ordered-v1.json.gz",controls)),
        dry_run_sha256=digest(save("dry-run.jsonl.gz","".join(wire(r)+"\n" for r in records).encode())))
    save("billing.json",bill)
    print(wire(bill["design"]),flush=True)


if __name__=="__main__":
    run()

