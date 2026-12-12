"""Preserve failed transport receipts and retry the same queue entries before admission."""
import fcntl
from .base import OUT,QUOTA,get,save,start
from .acquire import fetch,pool


def transient(r):
    return not r["ok"] and all(e["exit"] in (18,28,52,55,56) or
        e["http"] in (408,502,503,504) for e in r["events"])


def run():
    start(acquire=True)
    queue,records=pool()
    with (OUT/".downloader.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for t,q in queue.items():
            for k in q:
                src=OUT/f"downloads/{k}.json"
                if not src.exists():break
                if not transient(get(src.relative_to(OUT))):continue
                archive=OUT/"transport-failures"/k
                archive.mkdir(parents=True,exist_ok=True)
                idx=len(list(archive.glob("attempt-*.json")))+1
                decision=OUT/f"decisions/{k}.json"
                if decision.exists():
                    if get(decision.relative_to(OUT))["admitted"]:raise ValueError("cannot replace admitted file")
                    decision.rename(archive/f"transient-{idx}.json")
                src.rename(archive/f"attempt-{idx}.json")
                r=fetch(records[k])
                print("restored",t,q.index(k)+1,r["ok"],flush=True)


if __name__=="__main__":
    run()

