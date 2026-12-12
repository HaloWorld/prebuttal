"""One-shot Batch reservations. No terminal row may be submitted twice."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock,Event
from urllib.parse import urlencode
import json
import time
import uuid
import sys

from prebuttal import batch,reader
from .base import (D,MODEL,MAX_BYTES,CAP,CAPS,require,put,get,path,sha,digest,wire,tests_ok,pins,
                   run_lock,fuse,packet,orig)
from .preflight import manifests,preflight,build,store_request,load,http
from ...stage2.batch import credential
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from .answers import original,assess,canary_gate,VALID
from ...stage2.batch import actual

APPROVED="--authorized-65"
PLAN="d0983098b2caa7c10095a9a52fdec0fa3fa1abb6c8e7f778a65a104912cac2ab"


def fetch(endpoint,raw=False):
    for trial in range(8):
        try:return http("GET",endpoint,raw=raw)
        except (OSError,RuntimeError,TimeoutError) as e:
            if trial==7 or (isinstance(e,RuntimeError) and not any(str(code) in str(e)
                            for code in (408,429,500,502,503,504))):raise
            time.sleep(min(60,2**trial))


def lookup(state):
    args={"limit":100}
    matches=[]
    while True:
        result=fetch("batches?"+urlencode(args))
        matches.extend(row for row in result["data"] if
                       (row.get("metadata") or {}).get("exam3b_sha256")==state["sha256"])
        if not result["has_more"]:break
        args["after"]=result["data"][-1]["id"]
    require(len(matches)==1 and matches[0]["input_file_id"]==state["file_id"],
            "ambiguous creation: reconcile remote before proceeding, never resubmit")
    return matches[0]["id"]


def charge(u):
    usage=batch._usage({"usage":u})
    long=usage["input_tokens"]>272000
    usd=(reader.BATCH_LONG if long else batch.BATCH).cost(usage)
    sync=(reader.SYNC_LONG if long else reader.SYNC).cost(usage)
    require(usd==actual(u) and sync==2*usd and (u.get("total_tokens") is None or
        u["total_tokens"]==usage["input_tokens"]+usage["output_tokens"]),"usage cost disagreement")
    return usd,sync


def compact(m,row,job,count):
    resp=row.get("response") or {}
    body=resp.get("body") or {}
    u=body.get("usage")
    cost=sync=None
    if u is not None:
        cost,sync=charge(u)
        require(body.get("model")==MODEL and body.get("max_output_tokens")==CAPS[m["arm"]]
             and (body.get("reasoning") or {}).get("effort")=="medium" and body.get("id")
             and u["output_tokens"]<=CAPS[m["arm"]] and cost<=D(count["reserved"])
             and (m["arm"]=="V1" or body.get("prompt_cache_key")=="fulltext3-"+m["custom_id"]),
             "STOP: uncovered expense or wrong paid configuration")
    require(count["sha256"]==m["sha256"] and row.get("custom_id")==m["custom_id"],"unbound usage")
    return dict(custom_id=m["custom_id"],sha256=m["sha256"],job_id=job,response_id=body.get("id"),
        transport=body.get("status","failed_or_missing"),http_status=resp.get("status_code"),
        error=(body.get("error") or row.get("error") or {}).get("code"),
        incomplete=body.get("incomplete_details"),usage=u,model=body.get("model"),original_text=original(body),
        created_at=body.get("created_at"),completed_at=body.get("completed_at"),
        batch=str(cost) if u is not None else None,sync=str(sync) if u is not None else None)


def plan_bound(dry,ms,settled,save=False):
    """Only real same-round claims from the sealed first batch. Never invent selections."""
    require(list(settled)==dry["groups"]["claims"] and len(settled)==380,"incomplete claims")
    binds={}
    skipped={}
    final=dict(ms)
    for cid,r in settled.items():
        cm=ms[cid]
        k,rep=cm["blind_id"],cm["rep"]
        bid=k+"-B-"+rep
        m=ms[bid]
        require(r["custom_id"]==cid==k+"-claims-"+rep and r["sha256"]==cm["sha256"]
             and cm["arm"]=="claims" and m["blind_id"]==k and m["rep"]==rep and r["batch"] is not None
             and r["model"]==MODEL and r["response_id"],"wrong claim provenance")
        pk=packet(k)
        s=assess(r,cm,pk)
        require(s["state"] in VALID,"STOP: unvalidated claim receipt")
        slots=s["slots"]
        proof=dict(claims_cid=cid,receipt_sha256=digest(path("receipts/"+cid+".json")),
                   claim_response=r["response_id"],slots=slots)
        if slots is None:
            skipped[bid]=s["state"]
            binds[bid]=dict(proof,skipped=s["state"])
            continue
        if save:
            raw=build(pk,m,slots=slots)
            require(len(raw)==m["bytes"],"selection changed encoded size")
            final[bid]=store_request(raw,m,True)
        else:
            f="bound/"+bid+".jsonl"
            final[bid]=dict(m,bound=True,sha256=digest(path(f)),path=f)
        binds[bid]=dict(proof,sent_sha256=final[bid]["sha256"])
    if save:put("bindings.json",binds)
    require(binds==get("bindings.json"),"claim binding drift")
    return final,skipped


def group_data(ids,ms):
    require(ids and len(ids)==len(set(ids)),"empty or duplicate group")
    parts=[]
    for k in ids:
        m=ms[k]
        require(m["arm"]!="B" or m["bound"],"never pay for a placeholder")
        parts.append(load(m))
    buf=b"".join(parts)
    require(len(buf)<=MAX_BYTES and buf.count(b"\n")==len(ids),"invalid upload size")
    return buf


def upload(form,boundary):
    # 140 MB uploads may take longer than short control requests. Reject redirects.
    secret=credential()
    require(secret.encode() not in form,"unsafe upload")
    req=Request(batch.ORIGIN+"files",form,method="POST",
        headers={"Content-Type":"multipart/form-data; boundary="+boundary})
    req.add_unredirected_header("Authorization","Bearer "+secret)
    try:
        with build_opener(batch._NoRedirect).open(req,timeout=900) as response:
            return json.loads(response.read())
    except HTTPError as error:
        error.close()
        raise RuntimeError("HTTP "+str(error.code)) from None


def submit(group,ids,ms,gate):
    fn="jobs/"+group+"/state.json"
    buf=group_data(ids,ms)
    frozen=dict(group=group,ids=ids,sha256=sha(buf),bytes=len(buf))
    state=get(fn) if path(fn).exists() else frozen.copy()
    require(all(state[k]==v for k,v in frozen.items()),"job changed, stop")
    seal="jobs/"+group+"/intent.json"
    if path(seal).is_file():
        require(state.get("file_id") and get(seal)==dict(**frozen,file_id=state["file_id"]),
                "unresolved previous upload")
        if not state.get("id"):state["creating"]=True
    if state.get("id"):return state
    if state.get("creating"):
        state["id"]=lookup(state)
    else:
        if not state.get("file_id"):
            boundary=uuid.uuid4().hex
            head=(f'--{boundary}\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
                  f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="exam3b-{group}.jsonl"\r\n'
                  'Content-Type: application/jsonl\r\n\r\n').encode()
            form=head+buf+("\r\n--"+boundary+"--\r\n").encode()
            for i in range(5):
                gate()
                try:
                    obj=upload(form,boundary)
                    break
                except (TimeoutError,OSError,RuntimeError) as e:
                    if i==4 or isinstance(e,RuntimeError) and not any(str(t) in str(e)
                        for t in (408,429,500,502,503,504)):raise
                    # Only a file upload may be repeated. No Batch create has been attempted.
                    time.sleep(3*2**i)
            require(obj["bytes"]==len(buf) and obj["purpose"]=="batch","upload mismatch")
            state.update(file_id=obj["id"])
            put(fn,state,mutable=True)
        gate()
        state["creating"]=True
        put(fn,state,mutable=True)
        put(seal,dict(**frozen,file_id=state["file_id"]))
        job=http("POST","batches",wire(dict(input_file_id=state["file_id"],endpoint="/v1/responses",
                completion_window="24h",metadata=dict(exam3b_sha256=state["sha256"],group=group))).encode(),
                extra={"Idempotency-Key":"exam3b-"+state["sha256"]})
        state["id"]=job["id"]
    state["creating"]=False
    put(fn,state,mutable=True)
    print("submitted",group,len(ids),flush=True)
    return state


def verify_job(st,b):
    require(st["id"]==b["id"] and st["file_id"]==b["input_file_id"]
        and b["metadata"]["exam3b_sha256"]==st["sha256"] and b["metadata"]["group"]==st["group"]
        and b["endpoint"]=="/v1/responses","wrong provider job")


def read_raw(st,b,remote):
    raw={}
    for kind in ("output_file_id","error_file_id"):
        if not b.get(kind):continue
        fn="jobs/"+st["group"]+"/"+kind+".jsonl"
        if not path(fn).exists():
            require(remote,"missing original output")
            data=fetch("files/"+b[kind]+"/content",True)
            for ln in data.splitlines():json.loads(ln)
            put(fn,data)
        for ln in path(fn).read_bytes().splitlines():
            r=json.loads(ln)
            cid=r.get("custom_id")
            require(cid in st["ids"] and cid not in raw,"unknown or duplicate output row")
            raw[cid]=r
    return raw


def consume(st,ms,counts,remote):
    name="jobs/"+st["group"]+"/"
    fn=name+"provider.json"
    if remote and not path(name+"settled.json").exists():
        last=None
        while True:
            b=fetch("batches/"+st["id"])
            verify_job(st,b)
            put(fn,b,mutable=True)
            state=(b["status"],b["request_counts"])
            if state!=last:
                print(st["group"],*state,flush=True)
                last=state
            if b["status"] in batch.TERMINAL:break
            time.sleep(25)
    b=get(fn)
    verify_job(st,b)
    require(b["status"] in batch.TERMINAL,"job still pending")
    raw=read_raw(st,b,remote)
    settled={}
    for k in st["ids"]:
        r=compact(ms[k],raw.get(k,{"custom_id":k}),st["id"],counts[k])
        dest="receipts/"+k+".json"
        if remote:put(dest,r)
        require(wire(get(dest))==wire(r),"stored receipt drift")
        settled[k]=r
    seal=dict(provider=digest(path(fn)),job_id=st["id"],received=len(raw),expected=len(st["ids"]),
              output=sha(wire(settled).encode()),unresolved=[k for k,v in settled.items() if v["batch"] is None])
    if remote:put(name+"settled.json",seal)
    require(seal==get(name+"settled.json"),"settlement integrity")
    return settled


def local(group,ids,ms,counts):
    st=get("jobs/"+group+"/state.json")
    require(st["ids"]==ids and st["group"]==group,"group lock")
    return consume(st,ms,counts,False)


def safe_reserve(ledger):
    actuals=[D(v["spent"]) for v in ledger.values() if v.get("spent") is not None]
    total=fuse(v["reserved"] if v.get("spent") is None else v["spent"] for v in ledger.values())
    return {"actual_known":str(sum(actuals)),"exposure":str(total),"settled":len(actuals),"ceiling":str(CAP)}


class Ledger:
    def __init__(self,ms,counts,settled,skips):
        self.mutex=Lock()
        self.stop=Event()
        self.records={}
        self.counts=counts
        for cid,m in ms.items():
            if cid in settled:
                self.records[cid]=dict(sha256=m["sha256"],spent=settled[cid]["batch"],reserved=None,job=settled[cid]["job_id"])
            elif cid in skips:self.records[cid]=dict(sha256=None,spent="0",reserved="0",skipped=skips[cid])
            else:
                c=counts[cid]
                require(c["sha256"]==m["sha256"] and D(c["reserved"])>0,"count identity or reservation")
                self.records[cid]=dict(sha256=m["sha256"],spent=None,reserved=c["reserved"])
        # Restore completed groups from immutable originals, including after interrupted collection.
        for f in sorted(path("jobs").glob("*/settled.json")):
            st=get("jobs/"+f.parent.name+"/state.json")
            if f.parent.name=="claims" and settled:continue
            self.update(consume(st,ms,counts,False))
        self.commit()

    def commit(self):
        bill=safe_reserve(self.records)
        put("ledger.json",dict(**bill,requests=self.records),mutable=True)

    def update(self,done):
        with self.mutex:
            for cid,r in done.items():
                item=self.records[cid]
                require(item["sha256"]==r["sha256"] and
                        item.get("job",r["job_id"])==r["job_id"] and
                        item.get("spent") in (None,r["batch"]),"duplicate attempt")
                item.update(job=r["job_id"],spent=r["batch"])
            self.commit()

    def gate(self):
        with self.mutex:
            require(not self.stop.is_set(),"paid queue paused")
            pins()
            safe_reserve(self.records)


def process(group,ids,ms,ledger):
    try:
        ledger.gate()
        state=submit(group,ids,ms,ledger.gate)
        rows=consume(state,ms,ledger.counts,True)
        ledger.update(rows)
        return rows
    except Exception:
        ledger.stop.set()
        raise


def run(mode,co):
    tests_ok()
    dry,ms=manifests(co)
    require(dry["manifest"]==PLAN and digest(path("plan.json"))==
            "1783f311b4dfb7cee661a8c801070b813ab98de3702e1144dca0714f6d2ed568","unregistered requests")
    put("execution.lock.json",dict(limit="65.0",plan=digest(path("plan.json")),pins=dry["pins"],
        official="A",sensitivity="B",gate3="80 official independent pairs, original upper bound and thresholds",
        gate4="User confirmed both B rounds pooled. Separate r1 and r2 diagnostics. All requests count for truncation.",
        gate5="claims-r1 plus B-r1 per enrolled paper, by analysis cohort",
        folds="Stage 1B fold_map on each universe. Registered type unavailable, one unknown stratum. Withdrawn is a negative in A. Bootstrap remains stratified by the original five or four tiers.",
        terminal_action="No rerun. No replacement. Inconclusive if not assessable. Any missed gate precludes promotion."))
    groups=dry["groups"]
    pre=preflight(ms)
    if mode=="claims":
        require(not path("bindings.json").exists(),"claims phase complete")
        ledger=Ledger(ms,pre["counts"],{}, {})
        rows=process("claims",groups["claims"],ms,ledger)
    else:rows=local("claims",groups["claims"],ms,pre["counts"])
    final,skips=plan_bound(dry,ms,rows,save=mode in ("claims","recount"))
    print("claims valid",len(rows),"skips",len(skips),"spent",sum(D(r["batch"]) for r in rows.values()),flush=True)
    if mode=="claims":return
    counted=preflight(final,mode=="recount",rows,skips)
    ledger=Ledger(final,counted["counts"],rows,skips)
    if mode=="recount":return
    require(not set(skips).intersection(groups["canary"]),"canary unavailable, do not redraw")
    if mode=="canary":
        result=process("canary",groups["canary"],final,ledger)
    else:result=local("canary",groups["canary"],final,counted["counts"])
    check=canary_gate([assess(v,final[k]) for k,v in result.items()])
    put("canary.json",check)
    print("canary",wire(check),flush=True)
    require(check["pass"],"STOP: canary failed")
    if mode=="canary":return
    require(mode=="finish","invalid phase")
    remaining=[(g,[k for k in q if k not in skips]) for g,q in groups.items() if g not in ("claims","canary")]
    with ThreadPoolExecutor(4) as pool:
        tasks=[pool.submit(process,g,ids,final,ledger) for g,ids in remaining if ids]
        for job in tasks:job.result()
    print("complete",safe_reserve(ledger.records),flush=True)


if __name__=="__main__":
    require(len(sys.argv)==3 and sys.argv[1] in ("claims","recount","canary","finish") and
            sys.argv[2]==("--free-counts" if sys.argv[1]=="recount" else APPROVED),"no paid action by default")
    with run_lock() as co:run(sys.argv[1],co)

