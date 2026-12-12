"""Single-stream, versioned public GETs only. Stop on connection or site-wide failures."""
from __future__ import annotations

from collections import Counter
from datetime import datetime,timezone
import fcntl
from pathlib import Path
import re
import subprocess
import time
from .base import OUT,QUOTA,check_url
from .base import digest,get,pdf_command,priority,save,sha,start,wire
from .sources import date_ok


def pool():
    from .identity import official_aliases
    seq=get("corrected/queue.lock.json")
    if any(digest(OUT/k)!=s for k,s in seq["digest"].items()):
        raise ValueError("queue evidence drifted")
    records={p["blind_id"]:official_aliases(p) for p in get("private/eligible.json.gz")}
    for t,q in seq["tiers"].items():
        if len(q)!=len(set(q)) or sorted(q,key=lambda k:priority(k,"queue"))!=q or any(records[k]["tier"]!=t for k in q):
            raise ValueError("out of order")
    if len({k for q in seq["tiers"].values() for k in q})!=sum(map(len,seq["tiers"].values())):
        raise ValueError("duplicate queue member")
    return seq["tiers"],records


def locate(k):
    return OUT/"pdf"/(k+".pdf")


def fetch(p):
    aid=p["arxiv_id"]
    if not date_ok(aid,p["submitted_ms"],p["first_ms"]):
        raise ValueError("ineligible v1")
    k=p["blind_id"]
    target="downloads/"+k+".json"
    if (OUT/target).exists():
        record=get(target)
        if record["ok"] and digest(locate(k))!=record["sha256"]:
            raise ValueError("PDF cache changed")
        return record
    cmd=pdf_command(aid)
    result={"blind_id":k,"url":cmd[-1],"ok":False,"events":[]}
    for attempt in range(3):
        if attempt:
            time.sleep(10*2**attempt)
        stamp=OUT/"last-public-get.json"
        if stamp.exists():
            time.sleep(max(0,3.2-(time.time()-get(stamp.name)["ts"])))
        ts=time.time()
        save(stamp.name,{"ts":ts})
        job=subprocess.run(cmd,capture_output=True)
        buf,sep,http=job.stdout.rpartition(b"\n")
        code=int(http) if sep and http.isdigit() else 0
        result["events"].append(dict(start_utc=datetime.fromtimestamp(ts,timezone.utc).isoformat(),
            http=code,exit=job.returncode,seconds=round(time.time()-ts,3)))
        if job.returncode in (5,6,7,35,60,77) or code in (401,403,429):
            save("network-stop.json",dict(last=result["events"][-1],cause=job.stderr.decode(errors="replace")[:150]))
            raise RuntimeError("connectivity or rate stop, no replacement: "+str((job.returncode,code)))
        if job.returncode==0 and code==200 and buf.startswith(b"%PDF-") and b"%%EOF" in buf[-8192:]:
            save(locate(k).relative_to(OUT),buf,freeze=True)
            result.update(ok=True,sha256=sha(buf),size=len(buf))
            break
        if code in (404,410):
            break
    if not result["ok"]:
        result["reason"]="download_or_invalid_pdf"
    save(target,result,freeze=True)
    return result


def next_batch(queues):
    work=[]
    for t,q in queues.items():
        left=QUOTA[t]
        for k in q:
            if not left:break
            if (OUT/"decisions"/(k+".json")).exists():
                if get("decisions/"+k+".json")["admitted"]:
                    left-=1
            elif (OUT/"downloads"/(k+".json")).exists():
                if get("downloads/"+k+".json")["ok"]:
                    left-=1
            else:
                work.append(k)
                left-=1
    return work


def run():
    start(acquire=True)
    with (OUT/".downloader.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        queue,records=pool()
        n=errors=0
        while wanted:=next_batch(queue):
            for k in wanted:
                result=fetch(records[k])
                n+=1
                if result["ok"]:errors=0
                else:errors+=1
                if errors>=3:
                    raise RuntimeError("repeated failed downloads, stop")
                if n==1 or n%10==0 or not result["ok"]:
                    print(n,result["ok"],result["events"][-1],flush=True)
        print("retrieved",n,flush=True)


if __name__=="__main__":
    run()

