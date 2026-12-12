"""Materialize only anonymous V-Smart evidence. The count client has no generation route."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import base64
import gzip
import json
import sys
import time

from .base import (CAP, CAPS, MODEL, MAX_BYTES, SRC, PINS, D, get, path, put, read, wire,
                   require, run_lock, sha, digest, tests_ok, pins, packet, frozen, canary, upper, fuse)
from .. import layout,billing
from ...stage1.dispatch import chunks
from ...stage2.batch import http


def material(pk,expected):
    parts,sizes,signature=billing.material(pk,"V-Smart")
    require(signature==expected["image_sequence_sha256"] and len(sizes)==expected["images"],"page drift")
    images=iter(p for p in pk["pages"] if layout.included(p,"V-Smart"))
    for el in parts:
        if el["type"]=="input_image":
            p=next(images)
            f=SRC/p["file"]
            require(f.resolve().is_relative_to(SRC/"visuals"),"image source")
            raw=f.read_bytes()
            require(sha(raw)==p["sha256"] and raw.startswith(b"\xff\xd8"),"page bytes")
            el["image_url"]="data:image/jpeg;base64,"+base64.b64encode(raw).decode("ascii")
    return parts


def build(pk,m,slots=None):
    arm=m["arm"]
    k=m["blind_id"]
    intro=pk["introduction" if arm=="V1" else "intro"]
    require(arm=="B" or slots is None,"unexpected slots")
    extra=billing.material(pk,"V-Smart")[0] if arm=="B" else []
    projected=frozen.projection(k,arm,m["rep"],intro,extra)
    require(sha(wire(projected).encode())==m["ordered_wire_sha256"],"not original ordered wire")
    row=(frozen.projection(k,arm,m["rep"],intro,material(pk,m),slots=slots) if arm=="B" else projected)
    b=row["body"]
    require(row["custom_id"]==m["custom_id"] and b["model"]==MODEL and b["max_output_tokens"]==CAPS[arm]
            and b["reasoning"]=={"effort":"medium"} and not b.get("tools") and b["store"] is False,
            "wire controls")
    return (wire(row)+"\n").encode()


def store_request(raw,m,bound=False):
    cid=m["custom_id"]
    target=("bound/" if bound else "templates/")+cid+".jsonl"
    require(len(raw)<=MAX_BYTES,"single request too large")
    put(target,raw)
    return dict(m,path=target,sha256=sha(raw),bytes=len(raw),bound=bound)


def plan(co):
    source=json.loads(gzip.decompress((SRC/"ordered-v1.json.gz").read_bytes()))
    projected=[json.loads(l) for l in gzip.decompress((SRC/"dry-run.jsonl.gz").read_bytes()).splitlines()]
    pm={(x["blind_id"],x["arm"],x["rep"]):x for x in projected}
    require(len(pm)==len(projected)==1060,"wrong projection count")
    hashes={r["blind_id"]:r["packet_sha256"] for r in read(SRC/"private/ratings.json")}
    ms={}
    can=canary(co)
    for i,k in enumerate(sorted(hashes),1):
        require(digest(SRC/f"packets/{k}.json.gz")==hashes[k],"paper content changed")
        pk=packet(k)
        require(wire(frozen.ordered_v1(pk["introduction"]))==wire(source[k]),"V1 order")
        for rep in (["r1","r2"] if k in co["repeat_ids"] else ["r1"]):
            for a in (["claims","B","V1"] if rep=="r1" else ["claims","B"]):
                m=pm[k,a,rep]
                raw=build(pk,m)
                cid=m["custom_id"]
                require(cid not in ms and m["policy"]=="V-Smart","duplicate or invalid request")
                ms[cid]=store_request(raw,m)
        if i%100==0:print("dry-run",i,flush=True)
    require(len(ms)==1060,"missing requests")
    can_ids=[cid for cid,m in ms.items() if m["blind_id"] in can and m["arm"]!="claims" and m["rep"]=="r1"]
    groups={"claims":[k for k,m in ms.items() if m["arm"]=="claims"],"canary":can_ids,
            "V1":[k for k,m in ms.items() if m["arm"]=="V1" and k not in can_ids]}
    require(list(map(len,groups.values()))==[380,20,290],"partition mismatch")
    rem=[k for k,m in ms.items() if m["arm"]=="B" and k not in can_ids]
    for n,ids in enumerate(chunks(rem,ms,MAX_BYTES),1):groups[f"body-{n:02d}"]=ids
    sizes={g:sum(ms[k]["bytes"] for k in ids) for g,ids in groups.items()}
    require(max(sizes.values())<=MAX_BYTES and sorted(sum(groups.values(),[]))==sorted(ms),"invalid batch size or coverage")
    doc=dict(pins={p.name:h for p,h in PINS.items()},manifest=digest(put("manifest.json",ms)),cap_usd=str(CAP),
             canary_ids=can,groups=groups,sizes=sizes,requests=1060,policy="V-Smart")
    put("plan.json",doc)
    print("requests",len(ms),"bytes",sizes,"manifest",doc["manifest"],flush=True)


def manifests(co):
    dry=get("plan.json")
    require(dry["manifest"]==digest(path("manifest.json")) and dry["canary_ids"]==canary(co)
            and dry["pins"]=={p.name:h for p,h in PINS.items()} and dry["cap_usd"]==str(CAP),"dry plan mismatch")
    ms=get("manifest.json")
    require(len(ms)==1060 and sorted(sum(dry["groups"].values(),[]))==sorted(ms),"partition")
    return dry,ms


def load(m):
    raw=path(m["path"]).read_bytes()
    require(sha(raw)==m["sha256"] and len(raw)==m["bytes"],"request mismatch")
    return raw


def count_source(m):
    body=json.loads(load(m))["body"]
    return wire({k:body[k] for k in ("model","reasoning","input","text")}).encode()


def count_record(m,allow):
    cid=m["custom_id"]
    target="counts/"+m["sha256"]+".json"
    if not path(target).exists():
        require(allow,"missing official count")
        data=count_source(m)
        for i in range(7):
            try:
                reply=http("POST","responses/input_tokens",data)
                break
            except (RuntimeError,OSError,TimeoutError) as e:
                if (i==6 or (isinstance(e,RuntimeError) and not any(str(c) in str(e)
                    for c in (408,429,500,502,503,504))) or "nodename" in str(e) or "not permitted" in str(e)):raise
                time.sleep(min(60,2**(i+1)))
        require(reply.get("object")=="response.input_tokens","invalid input count")
        upper(reply.get("input_tokens"),m["arm"])
        put(target,dict(custom_id=cid,sha256=m["sha256"],input_sha256=sha(data),response=reply))
    rec=get(target)
    require(rec["custom_id"]==cid and rec["sha256"]==m["sha256"] and rec["response"]["object"]=="response.input_tokens",
            "count binding")
    n=rec["response"]["input_tokens"]
    return dict(sha256=rec["sha256"],input_tokens=n,output_cap=CAPS[m["arm"]],reserved=str(upper(n,m["arm"])),
                receipt=digest(path(target)))


def preflight(ms,allow=False,settled=None,skips=()):
    """Reprice identical payloads by digest. Recount every changed B before upload."""
    tests_ok()
    pins()
    name="recheck.json" if settled is not None else "preflight.json"
    settled=settled or {}
    require(len(ms)==1060 and set(skips).isdisjoint(settled),"check scope")
    items=[(k,m) for k,m in ms.items() if k not in settled and k not in skips]
    counts={}
    for k in skips:require(ms[k]["arm"]=="B","skip only upstream abstention")
    costs=[D(s["batch"]) for s in settled.values()]
    with ThreadPoolExecutor(5) as pool:
        # Keep at most five free requests in flight and stop on any incomplete preflight.
        pending={}
        queue=iter(items)
        def fill():
            while len(pending)<5:
                item=next(queue,None)
                if item is None:return
                k,m=item
                pending[pool.submit(count_record,m,allow)]=k
        fill()
        while pending:
            for t in wait(pending,return_when=FIRST_COMPLETED).done:
                k=pending.pop(t)
                counts[k]=t.result()
                costs.append(D(counts[k]["reserved"]))
                if sum(costs)>=CAP:
                    put("budget-stop.json",dict(at=name,usd=str(sum(costs)),records=len(costs)))
                    raise ValueError("STOP: strict cap reached")
                if allow and (len(counts)%100==0 or len(counts)==len(items)):
                    print(name,len(counts),"of",len(items),"exposure",sum(costs),flush=True)
            fill()
    counts={k:counts[k] for k,m in items}
    total=fuse(costs+[D(0)]*len(skips))
    result=dict(total=str(total),spent=str(sum(D(x["batch"]) for x in settled.values())),limit=str(CAP),
                long=sum(v["input_tokens"]>272000 for v in counts.values()),
                inputs=sum(v["input_tokens"] for v in counts.values()),max_input=max(v["input_tokens"] for v in counts.values()),
                max_outputs=sum(v["output_cap"] for v in counts.values()),checked=len(counts),skipped=list(skips),
                manifest_sha256=sha(wire(ms).encode()),counts=counts)
    if allow:put(name,result)
    require(get(name)==result,"preflight snapshot drift")
    return result


if __name__=="__main__":
    with run_lock() as co:
        if sys.argv[1:]==["--free-counts"]:
            dry,ms=manifests(co)
            require(not path("jobs").exists(),"initial counts already committed")
            preflight(ms,True)
        elif sys.argv[1:] in ([],["--dry-run"]):plan(co)
        else:raise ValueError("unknown preflight action")

