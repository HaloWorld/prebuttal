"""Lock the first admissible rows, then derive disjoint-purpose audit and repeat draws."""
from __future__ import annotations

from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

from .base import (OUT,LOCK,LOCK_HASH,K2,QUOTA,SEED,TAG,digest,get,priority,read,
                   save,sha,start,wire)
from .acquire import pool,locate
from .sources import date_ok
from .packets import pipeline
from ..layout import included


def draw(tiers,counts,purpose):
    if set(tiers)!=set(counts): raise ValueError("strata mismatch")
    chosen=[]
    for tier,n in counts.items():
        if len(set(tiers[tier]))<n:raise ValueError("short stratum")
        chosen.extend(sorted(tiers[tier],key=lambda k:priority(k,purpose))[:n])
    if len(set(chosen))!=sum(counts.values()):raise ValueError("repeated draw")
    return chosen


def valid_votes(p):
    votes=p["votes"]
    return (date_ok(p["arxiv_id"],p["submitted_ms"],p["first_ms"])
        and len(votes)>=2 and len({v["signer_sha256"] for v in votes})==len(votes)==len({v["note_sha256"] for v in votes})
        and all(p["first_ms"]<=v["created_ms"]<=v["modified_ms"]<CUT and
                (not v["first_response_ms"] or v["modified_ms"]<v["first_response_ms"]) and
                1<=v["score"]<=10 for v in votes)
        and (p["tier"]!="Withdrawn" or (p["withdrawal_witness"]["state"]=="Active"
              and p["withdrawal_witness"]["n_ratings"]>=2 and sum(v["created_ms"]<DAY for v in votes)>=2)))


from .base import CUT,DAY


def verify_member(k,p,v):
    if not valid_votes(p):
        raise ValueError("invalid ballot timing or manuscript")
    if (digest(locate(k))!=v["raw_pdf_sha256"] or digest(OUT/f"native/{k}.json")!=v["native_sha256"]
            or digest(OUT/f"packets/{k}.json.gz")!=v["packet_sha256"]):
        raise ValueError("paper material changed")
    download=get(f"downloads/{k}.json")
    native=get(f"native/{k}.json")
    if (not native["printed"] or native["source_sha256"]!=v["raw_pdf_sha256"] or
        download["sha256"]!=v["raw_pdf_sha256"] or download["url"]!="https://arxiv.org/pdf/"+p["arxiv_id"]):
        raise ValueError("file binding")
    if any(v["signals"].values()):raise ValueError("privacy alert")


def prefix(q,limit,lookup):
    accepted=[]
    log=[]
    for i,k in enumerate(q,1):
        if len(accepted)==limit:break
        verdict=lookup(k)
        if verdict is None:break
        if verdict["admitted"]!= (not verdict["reasons"]):raise ValueError("ambiguous decision")
        log.append(dict(position=i,blind_id=k,reasons=verdict["reasons"],admitted=verdict["admitted"]))
        if verdict["admitted"]:accepted.append(k)
    return accepted,log


def select(verify=True):
    seq,records=pool()
    code=pipeline()
    decisions={}
    def current(k):
        path=OUT/f"decisions/{k}.json"
        if not path.exists():return None
        d=read(path)
        if d["pipeline_sha256"]!=code:raise ValueError("unreplayed redaction updates")
        if d["blind_id"]!=k or d["download_sha256"]!=digest(OUT/f"downloads/{k}.json"):
            raise ValueError("unbound decision")
        decisions[k]=d
        return d
    selected={}
    log={}
    for tier,q in seq.items():
        selected[tier],log[tier]=prefix(q,QUOTA[tier],current)
    ids=[x for group in selected.values() for x in group]
    hits={r["blind_id"]:r for r in get("corrected/identity-audit.json")}
    for k in ids:
        if hits[k]["reason"] or hits[k]["pools"] or hits[k]["tier"]!=records[k]["tier"]:
            raise ValueError("family overlap")
        if verify:verify_member(k,records[k],decisions[k])
    for array in [[hits[k]["cluster"] for k in ids],[records[k]["forum"] for k in ids],
                  [records[k]["arxiv_id"] for k in ids],[decisions[k]["raw_pdf_sha256"] for k in ids]]:
        if len(set(array))!=len(ids):raise ValueError("duplicate enrolled identity")
    return selected,log,decisions,records


def picked_pages(k):
    pack=get(f"packets/{k}.json.gz")
    main=[r for r in pack["pages"] if r["role"]=="main" and included(r,"V-Smart")]
    first=main[0]
    bound=get(f"decisions/{k}.json")["intro_bounds"][1][0]
    body=[p for p in main[1:] if p["page"]>=bound and p["text_chunks"]>=2]
    return [first,min(body or main[1:],key=lambda p:priority(k+"-"+str(p["page"]),"body"))]


def roster(selected):
    r2=draw(selected,K2,"repeat")
    visual=draw(selected,dict.fromkeys(QUOTA,6),"audit")
    return dict(parent=LOCK_HASH,addendum=digest(OUT/"supplement.lock.json"),queue=digest(OUT/"corrected/queue.lock.json"),
        seed=SEED,namespace=TAG,policy="V-Smart",tier_ids=selected,repeat_ids=r2,audit_ids=visual,
        inspection_pages={k:[x["page"] for x in picked_pages(k)] for k in visual})


def lock():
    selected,log,decisions,records=select()
    sizes={t:len(v) for t,v in selected.items()}
    print("qualified prefix",sizes,"inspected",{t:len(v) for t,v in log.items()},flush=True)
    if sizes!=QUOTA:raise ValueError("incomplete fixed queues")
    # Freeze sample membership separately from redaction revision and billing.
    choice=roster(selected)
    if (OUT/"cohorts.lock.json").exists() and get("cohorts.lock.json")!=choice:
        raise ValueError("never change audit sample to resolve a leak")
    save("cohorts.lock.json",choice,freeze=True)
    save("admission.json",log)
    rows=[]
    for t,group in selected.items():
        for k in group:
            info=decisions[k]
            p=records[k]
            rows.append(dict(blind_id=k,tier=t,edition="ICLR-2025",k2=k in choice["repeat_ids"],
                packet_sha256=info["packet_sha256"],source_sha256=info["raw_pdf_sha256"],
                first_ms=p["first_ms"],submitted_ms=p["submitted_ms"],votes=p["votes"],
                ratings=[v["score"] for v in p["votes"]],decision_sha256=digest(OUT/f"decisions/{k}.json")))
    save("private/ratings.json",rows)
    save("binding.json",dict(pipeline=pipeline(),files={k:digest(OUT/k) for k in (
        "cohorts.lock.json","admission.json","private/ratings.json","corrected/queue.lock.json","supplement.lock.json")}))


def validate():
    binding=get("binding.json")
    if binding["pipeline"]!=pipeline() or any(digest(OUT/k)!=h for k,h in binding["files"].items()):
        raise ValueError("enrollment binding drift")
    selected,log,decisions,records=select()
    co=get("cohorts.lock.json")
    if log!=get("admission.json") or co!=roster(selected):raise ValueError("enrollment changed")
    rows=get("private/ratings.json")
    if [r["blind_id"] for r in rows]!=[k for t in selected.values() for k in t]:
        raise ValueError("paper order")
    for r in rows:
        k=r["blind_id"]
        if (r["votes"]!=records[k]["votes"] or r["ratings"]!=[v["score"] for v in records[k]["votes"]]
                or r["tier"]!=records[k]["tier"] or r["k2"]!=(k in co["repeat_ids"])
                or digest(OUT/f"decisions/{k}.json")!=r["decision_sha256"]
                or r["packet_sha256"]!=decisions[k]["packet_sha256"]):
            raise ValueError("rating evidence changed")
    return rows


if __name__=="__main__":
    start()
    lock()

