"""Join provider JSONL, original ordered response text and per-request charges before unblinding."""
from collections import Counter
from statistics import mean
from .base import D,CAP,QUOTA,CAPS,MODEL,read,wire,sha,digest,path,get,put,require,pins,SRC
from .dispatch import local,plan_bound,consume,read_raw,group_data,assess,canary_gate
from .preflight import manifests,preflight
from ... import statistics as st


def tally(items):
    used=[r for r in items if r["usage"] is not None]
    statuses=Counter(r["state"] for r in items)
    expense=sum((D(r["batch"]) for r in used),D(0))
    pair=sum((D(r["sync"]) for r in used),D(0))
    scored=sum(r["arm"]!="claims" and r["state"]=="scored" for r in items)
    selected=sum(r["arm"]=="claims" and r["state"]=="scored" for r in items)
    rec=statuses["recognized"]
    skip=sum(r["transport"]=="skipped" for r in items)
    n=len(items)-skip
    inc=sum(r["transport"]=="incomplete" for r in items)
    times=[v["seconds"] for v in items if v["seconds"] is not None]
    return dict(registered=len(items),submitted=n,completed=sum(r["transport"]=="completed" for r in items),
        skipped=skip,unresolved=n-len(used),valid=scored,claims_ready=selected,incomplete=inc,
        recognized=rec,recognized_fraction=rec/len(items) if items else None,
        other_missing=len(items)-scored-selected-inc-rec,unreadable=statuses["unreadable"],
        insufficient=statuses["insufficient"],statuses=dict(statuses),
        long=sum(r["usage"]["input_tokens"]>272000 for r in used),
        input_tokens=sum(r["usage"]["input_tokens"] for r in used),
        output_tokens=sum(r["usage"]["output_tokens"] for r in used),
        counted_differences=sum(r["usage"]["input_tokens"]!=r["counted_input"] for r in used),
        latency_seconds=st.describe(times),batch_usd=str(expense),sync_usd=str(pair),
        mean_batch_usd=float(expense/n) if n else None)


def by_cohort(all_rows,records):
    ids={p["blind_id"] for p in all_rows}
    tier={p["blind_id"]:p["tier"] for p in all_rows}
    r=[dict(row,tier=tier[row["blind_id"]]) for row in records.values() if row["blind_id"] in ids]
    first=tally([x for x in r if x["arm"]!="V1" and x["rep"]=="r1"])
    first.update(n=len(ids),batch_per_paper=float(D(first["batch_usd"])/len(ids)),
                 sync_per_paper=float(D(first["sync_usd"])/len(ids)))
    levels=[t for t in QUOTA if t in tier.values()]
    by_tier={t:tally([v for v in r if v["tier"]==t]) for t in levels}
    groups=["claims-r1","claims-r2","B-r1","B-r2","V1-r1"]
    by_arm={}
    for tag in groups:
        items=[v for v in r if v["arm"]+"-"+v["rep"]==tag]
        by_arm[tag]=dict(**tally(items),tier={t:tally([v for v in items if v["tier"]==t]) for t in levels})
    return dict(all=tally(r),by_tier=by_tier,by_arm=by_arm,first_read=first)


def receipt_line(cid,m,r,c,state):
    start,end=r["created_at"],r["completed_at"]
    seconds=end-start if end is not None and start is not None else None
    require(seconds is None or seconds>=0,"latency clock")
    return dict(custom_id=cid,blind_id=m["blind_id"],arm=m["arm"],rep=m["rep"],state=state,
        transport=r["transport"],receipt=digest(path("receipts/"+cid+".json")),counted_input=c["input_tokens"],
        reserved=c["reserved"],seconds=seconds,**{k:r[k] for k in
         ("batch","sync","sha256","job_id","response_id","created_at","completed_at","usage","error","incomplete")})


def close(co):
    pins()
    dry,ms=manifests(co)
    initial=preflight(ms)
    groups=dry["groups"]
    claims=local("claims",groups["claims"],ms,initial["counts"])
    ms,skips=plan_bound(dry,ms,claims)
    second=preflight(ms,settled=claims,skips=skips)
    counts={**initial["counts"],**second["counts"]}
    ledger=get("ledger.json")
    answers,entries,jobs={},{},{}
    for group,keys in groups.items():
        ids=[k for k in keys if k not in skips]
        if not ids:continue
        folder="jobs/"+group+"/"
        state=get(folder+"state.json")
        require(state["group"]==group and state["ids"]==ids and state["id"] not in jobs
            and sha(group_data(ids,ms))==state["sha256"],"unexpected group or submitted bytes")
        rows=consume(state,ms,counts,False)
        job=get(folder+"provider.json")
        require(job["request_counts"]["total"]==len(ids),"unexpected request denominator")
        jobs[state["id"]]=dict(group=group,status=job["status"],requests=len(ids),bytes=state["bytes"],
            provider_sha256=digest(path(folder+"provider.json")),request_sha256=state["sha256"],
            counts=job["request_counts"],created=job["created_at"],completed=job.get("completed_at"),
            originals={k:digest(path(folder+k+".jsonl")) for k in ("output_file_id","error_file_id") if job.get(k)})
        for cid,r in rows.items():
            item=ledger["requests"][cid]
            require(cid not in entries and item["spent"]==r["batch"] and item["job"]==state["id"] and
                item["sha256"]==ms[cid]["sha256"],"ledger mismatch")
            ans=assess(r,ms[cid])
            answers[cid]=ans
            entries[cid]=receipt_line(cid,ms[cid],r,counts[cid],ans["state"])
    for cid,status in skips.items():
        m=ms[cid]
        msg=dict(arm="B",rep=m["rep"],blind_id=m["blind_id"],state="upstream_"+status,transport="skipped")
        answers[cid]=dict(msg,audit=None,score=None)
        entries[cid]=dict(msg,usage=None,batch=None,sync=None,seconds=None)
    require(set(answers)==set(ms)==set(entries)==set(ledger["requests"]),"unaccounted requests")
    response_ids=[v["response_id"] for v in entries.values() if v.get("response_id")]
    require(len(response_ids)==len(set(response_ids)),"duplicate receipt")
    canary=canary_gate([answers[cid] for cid in groups["canary"]])
    require(canary==get("canary.json") and canary["pass"],"canary inconsistency")
    bill=tally(list(entries.values()))
    require(D(bill["batch_usd"])==D(ledger["actual_known"])<=D(ledger["exposure"])<CAP,"cap or ledger mismatch")
    data=dict(authorization_usd=str(CAP),preflight_ceiling=initial["total"],counted_inputs=initial["inputs"],
        counted_long=initial["long"],after_binding=second["total"],after_binding_long=second["long"],
        spent_batch_usd=bill["batch_usd"],exposure_usd=ledger["exposure"],remaining=str(CAP-D(ledger["exposure"])),
        jobs=jobs,canary=canary,rows=entries,all=bill,registered=1060,unresolved=bill["unresolved"],
        pricing="Official response.usage, cache reads/writes and ordinary input disjoint, long if input >272000. USD sums at frozen rates, not an account balance.",
        count_template_sha256=digest(path("preflight.json")),recheck_sha256=digest(path("recheck.json")),
        ledger_sha256=digest(path("ledger.json")),execution_sha256=digest(path("execution.lock.json")))
    return data,answers

