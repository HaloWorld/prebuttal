"""Bind the original protocol and its narrowly scoped ICLR 2025 addendum."""
from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from ..common import LOCAL, ROOT, DEV, LOCK, SEED, digest, order, read, sha, wire
from ..registration import LOCK_HASH

OUT = LOCAL / "fulltext-ruler-stage3a-v2"
UKP = LOCAL / "golden-v2-sources/ukp-iclr2025-train.parquet"
JER = UKP.with_name("jer25-official-note-fields.parquet")
REFS = UKP.with_name("2025-early-reviews.json")
ACTIVE = LOCAL / "history-expand/daily-iclr2025.11122024.jsonl.zst"
FINAL = LOCAL / "historical400/work/cp-iclr2025.zst"
REG = DEV / "public/arxiv-registry"
CUT = int(datetime(2024,11,13,tzinfo=timezone.utc).timestamp()*1000)
DAY = CUT - 86400000
QUOTA = {"Oral":20,"Spotlight":30,"Poster":70,"Reject":120,"Withdrawn":60}
K2 = dict(zip(QUOTA,(6,8,18,32,16),strict=True))
PUBLIC = re.compile(r"https://arxiv\.org/pdf/(\d{4}\.\d{4,5}v1)")
TAG = "stage3a-v2-iclr25"
_ADDENDUM = "supplement.lock.json"
_LOCKED = set()
_NET = False


def save(name,value,*,freeze=False):
    f=OUT/name
    if not f.resolve().is_relative_to(OUT) or f.is_symlink():
        raise ValueError("output escape")
    f.parent.mkdir(parents=True,exist_ok=True)
    data=value if isinstance(value,bytes) else (json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode()
    if f.suffix==".gz":
        data=gzip.compress(data,compresslevel=2,mtime=0)
    if f.exists() and (freeze or f.stat().st_mode & 0o222==0):
        if f.read_bytes()!=data:
            raise ValueError("frozen object drift: "+str(name))
        return f
    with tempfile.NamedTemporaryFile(dir=f.parent,delete=False) as handle:
        handle.write(data)
        tmp=Path(handle.name)
    if freeze:
        tmp.chmod(0o400)
        try:
            os.link(tmp,f)
        finally:
            tmp.unlink()
    else:
        tmp.replace(f)
    return f


def get(name):
    f=OUT/name
    return json.loads(gzip.decompress(f.read_bytes())) if f.suffix==".gz" else read(f)


def protected_plan():
    if digest(LOCK)!=LOCK_HASH:
        raise ValueError("changed Stage 3A lock")
    plan=read(LOCK)
    if plan["seed"]!=SEED or plan["budget"]["stage3b_authorized"]:
        raise ValueError("invalid parent")
    for path,expected in plan["files"].items():
        if digest(ROOT/path)!=expected:
            raise ValueError("source changed: "+path)
    return plan


def supplement(plan):
    return dict(parent_sha256=LOCK_HASH,seed=SEED,namespace=TAG,policy="V-Smart",
        cohort="ICLR-2025",quota=QUOTA,official_K2=K2,
        amendment="User authorized 80 independent repeat pairs to replace 100 for gate 3. All numeric thresholds and the one-sided exact 95% upper bound are unchanged.",
        inherits="All parent reader, scoring, weights, fitted coefficients and promotion clauses by SHA-256.",
        promotion_all_required=plan["promotion_all_required"],
        A="Primary: 120 accepts vs 180 Reject + post-review Withdrawn. Withdrawn is a separate sampling stratum.",
        B="Sensitivity only: 120 accepts vs 120 Reject. Exclude all withdrawals.",
        high="Oral+Spotlight vs Poster, Oral vs Poster (within accepts).",
        ratings="Individual jer25 official notes bound to same forum, reply, unique signature, edit, text and review ID. mdate < 2024-11-13T00:00:00Z, before author response. >=2 votes.",
        withdrawal="Unambiguous final withdrawal. Active with >=2 recorded ratings in 2024-11-12 snapshot, >=2 retained reviews already created before that UTC day.",
        pdf="Official versioned arXiv PDF v1, YYMM <=2410. Registry v1 timestamp < release and < earliest official review creation including later edits. Verify printed stamp. Same-work time witness, not a guarantee of OpenReview byte equality.",
        sampling="SHA256(seed|namespace-purpose|blind_id) ascending within tier, independent purposes queue/repeat/audit/body. No votes in ordering. Only source, identity, readability, introduction and privacy failures can advance the queue.",
        visual_audit={"per_tier":6,"pages":"first + seeded main body, no substitutions"},
        development_fit=False, network="No model requests. Only rate-limited GET of official versioned PDFs.",
        sources={str(p.relative_to(ROOT)):digest(p) for p in (UKP,JER,REFS,ACTIVE,FINAL,REG/'files.json',
            DEV/'cohorts.lock.json',LOCK.parent/'identity-audit.json',LOCK.parent/'inventory.json')})


def priority(value,tag):
    return order(value,TAG+"-"+tag)


def key(forum):
    return priority(forum,"blind")[:24]


def check_url(url):
    m=PUBLIC.fullmatch(url)
    if not m or m[1][:4]>"2410":
        raise PermissionError("only registered arXiv v1 PDFs")
    return m[1]


def guard(event,args):
    if event.startswith("socket.") and event not in {"socket.__new__"}:
        raise PermissionError("no network sockets in vault worker")
    if event=="subprocess.Popen":
        exe,cmd=args[:2]
        if Path(exe).name in {"git","zstd","tesseract"}:
            return
        if _NET and exe=="/usr/bin/curl" and cmd==pdf_command(check_url(cmd[-1])):
            return
        raise PermissionError("unexpected subprocess")
    if event not in {"open","os.mkdir","os.remove","os.rename","os.rmdir","os.link","os.symlink","os.truncate","os.utime","os.chmod","os.listdir","os.scandir"}:
        return
    writing=event not in {"open","os.listdir","os.scandir"} or event=="open" and args[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)
    for name in args[:2] if event in {"os.link","os.rename","os.symlink"} else args[:1]:
        if not isinstance(name,(str,bytes,os.PathLike)):
            continue
        f=Path(os.path.abspath(os.fsdecode(name)))
        if f.is_relative_to(LOCAL/"benchmark-pdfs") or f.is_relative_to(LOCAL/"test600-work/verified-pdfs"):
            raise PermissionError("no legacy PDF access")
        if writing and f.is_relative_to(ROOT) and (not f.is_relative_to(OUT) or f in _LOCKED):
            raise PermissionError("write outside run or sealed file")


def pdf_command(aid):
    url="https://arxiv.org/pdf/"+aid
    check_url(url)
    return ["/usr/bin/curl","-q","--proto","=https","--silent","--show-error","--fail",
            "--connect-timeout","15","--max-time","360","--user-agent",
            "PrebuttalResearch/1.0 (+https://github.com/HaloWorld/prebuttal)",
            "--write-out","\n%{http_code}",url]


def start(*,freeze=False,acquire=False):
    global _NET
    sys.dont_write_bytecode=True
    os.umask(0o077)
    for name in list(os.environ):
        if name.startswith(("OPENAI_","AZURE_OPENAI_")):
            os.environ.pop(name)
    os.environ["OMP_THREAD_LIMIT"]="1"
    if OUT.is_symlink() or OUT.resolve()!=OUT:
        raise ValueError("unsafe v2 path")
    OUT.mkdir(exist_ok=True)
    (OUT/"tmp").mkdir(exist_ok=True)
    tempfile.tempdir=str(OUT/"tmp")
    _NET=acquire
    sys.addaudithook(guard)
    plan=protected_plan()
    loc=OUT/_ADDENDUM
    if freeze:
        save(_ADDENDUM,supplement(plan),freeze=True)
        save("supplement.sha256",(digest(loc)+"\n").encode(),freeze=True)
    if digest(loc)!=(OUT/"supplement.sha256").read_text().strip() or get(_ADDENDUM)!=supplement(plan):
        raise ValueError("amendment or primary data changed")
    _LOCKED.update((loc,OUT/"supplement.sha256"))
    from ...stage1.bootstrap import environment
    environment()
    return plan


if __name__=="__main__":
    start(freeze=True)
    print("parent",LOCK_HASH,"supplement",digest(OUT/_ADDENDUM))

