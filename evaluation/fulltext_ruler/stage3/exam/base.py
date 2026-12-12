"""Pinned enrollment and private, crash-safe stage 3B files."""
from collections import Counter
from contextlib import contextmanager
from decimal import Decimal as D
import fcntl
import gzip
import json
import os
from pathlib import Path
import sys
import tempfile

from ..common import LOCK, LOCAL, ROOT, digest, read, sha, wire
from ..v2.base import OUT as SRC, QUOTA, K2, priority, protected_plan
from ..v2.enroll import draw
from .. import protocol as frozen
from ...stage1 import protocol as orig

OUT=LOCAL/"fulltext-ruler-stage3b"
PINS={LOCK:"24e8ace188d1821ef1b63cea3f6dd555ac4c441e827529f0079cfeac328c7c88",
      SRC/"supplement.lock.json":"6fa3c86798b94a49cfe12a93660fa0d0a3c6635c7584ef34d241d19dbe6f4bcd",
      SRC/"cohorts.lock.json":"de30e3e588b6aacb1565bc6c147a5f3c451bbddaa8708febb289601b49bb37f3"}
SUMMARY="6cf6e6a2a57d9e0d9470152f19ee56b4af150140156ddea3499f493ed51a0ec0"
CAP=D('65')
MAX_BYTES=140_000_000
CAPS={"claims":1280,"V1":4000,"B":5632}
MODEL='gpt-6.2-sol'


def require(ok,why):
    if not ok:raise ValueError(why)


def path(name):
    p=OUT/name
    require(p.resolve().is_relative_to(OUT) and not p.is_symlink(),"path outside exam")
    return p


def put(name,data,mutable=False):
    f=path(name)
    if not isinstance(data,bytes):
        data=(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode()
    if f.exists() and not mutable:
        require(f.read_bytes()==data,"sealed file changed: "+name)
        return f
    f.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=f.parent,delete=False) as h:
        h.write(data)
        h.flush()
        os.fsync(h.fileno())
        temp=Path(h.name)
    if mutable:temp.replace(f)
    else:
        temp.chmod(0o400)
        try:os.link(temp,f)
        finally:temp.unlink()
    return f


def get(name):
    return read(path(name))


def pins():
    for p,want in PINS.items():
        require(not p.is_symlink() and digest(p)==want,"stop: protocol, supplement or roster drift")
    require(digest(SRC/"summary.json")==SUMMARY,"changed prepared manifest")
    require(frozen.CAPS==CAPS and orig.MODEL==MODEL,"configuration drift")


def verify():
    pins()
    plan=protected_plan()
    summary=read(SRC/"summary.json")
    for p,h in summary["hashes"].items():
        require(digest(SRC/p)==h,"input integrity: "+p)
    add=read(SRC/"supplement.lock.json")
    co=read(SRC/"cohorts.lock.json")
    require(co["parent"]==add["parent_sha256"]==PINS[LOCK] and co["addendum"]==PINS[SRC/"supplement.lock.json"]
        and add["policy"]==co["policy"]=="V-Smart" and add["quota"]==QUOTA and add["official_K2"]==K2
        and plan["promotion_all_required"]==add["promotion_all_required"],"registration mismatch")
    require(plan["budget"]["rates_usd_per_million_max_input_and_output"]==frozen.rates()
        and plan["budget"]["long_above"]==272000,"pricing drift")
    require(frozen.reference_check()==plan["stage1b_controls"],"legacy control mismatch")
    t=co["tier_ids"]
    require({k:len(q) for k,q in t.items()}==QUOTA and len({x for q in t.values() for x in q})==300
        and draw(t,K2,"repeat")==co["repeat_ids"],"roster or repeat mismatch")
    return co


def guard(event,args):
    if event not in ("open","os.listdir","os.scandir","os.remove","os.mkdir","os.replace","os.rename","os.link",
                     "os.symlink","os.rmdir","os.chmod","os.truncate","os.utime"):return
    change=event not in ("open","os.listdir","os.scandir") or (
        event=="open" and args[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
    for name in args[:2] if event in ("os.link","os.rename","os.symlink") else args[:1]:
        if not isinstance(name,(str,bytes,os.PathLike)):continue
        p=Path(os.path.abspath(os.fsdecode(name)))
        if p.is_relative_to(LOCAL/"test600-work") or p.is_relative_to(LOCAL/"benchmark-pdfs"):
            raise PermissionError("sealed historical inputs")
        if change and p.is_relative_to(ROOT) and not p.is_relative_to(OUT):
            raise PermissionError("write blocked outside stage3b")


@contextmanager
def run_lock():
    os.umask(0o077)
    sys.dont_write_bytecode=True
    require(not OUT.is_symlink() and OUT.resolve()==OUT,"unsafe directory")
    pins()
    sys.addaudithook(guard)
    OUT.mkdir(exist_ok=True)
    path("tmp").mkdir(exist_ok=True)
    tempfile.tempdir=str(path("tmp"))
    with path("dispatch.lock").open("a+") as h:
        fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield verify()
        finally:fcntl.flock(h,fcntl.LOCK_UN)


def packet(k):
    return json.loads(gzip.decompress((SRC/f"packets/{k}.json.gz").read_bytes()))


def canary(co):
    return draw(co["tier_ids"],dict.fromkeys(QUOTA,2),"stage3b-canary")


def upper(n,arm):
    require(type(n) is int and n>0 and arm in CAPS,"invalid exact count")
    i,o=(D('2.50'),D('7.50')) if n>272000 else (D('1.25'),D('5'))
    return (i*n+o*CAPS[arm])/1_000_000


def fuse(amounts,size=1060):
    vals=[D(x) for x in amounts]
    require(len(vals)==size and all(x.is_finite() and x>=0 for x in vals),"unresolved or invalid budget")
    total=sum(vals)
    require(total<CAP,"STOP: exposure $"+str(total)+" must be strictly below $65")
    return total


def tests_ok():
    rec=get("tests.json")
    require(rec["passed"] and not rec["failed"] and digest(path("tests.xml"))==rec["sha256"],"offline tests")
    for f,h in rec["scripts"].items():
        require(digest(Path(__file__).parent/f)==h,"tested code changed: "+f)


def certify():
    import xml.etree.ElementTree as ET
    cases=ET.parse(path('tests.xml')).findall(".//testcase")
    by=Counter("exam" if "test_exam" in c.get("classname") else
               "3a-v2" if "test_vault" in c.get("classname") else
               "3a" if "test_stage3a" in c.get("classname") else
               "historical_research" if "evaluation.fulltext_ruler" in c.get("classname") else "product" for c in cases)
    fail=sum(any(c.find(t) is not None for t in ("failure","error","skipped")) for c in cases)
    require(by["product"]>=159 and by["3a"]>=27 and by["3a-v2"]>=26 and by["exam"] and not fail,"incomplete tests")
    scripts={f.name:digest(f) for f in sorted(Path(__file__).parent.glob("*.py"))}
    put("tests.json",dict(passed=len(cases),groups=by,failed=fail,sha256=digest(path("tests.xml")),scripts=scripts),mutable=True)
    print(by,flush=True)


if __name__=="__main__":
    with run_lock():certify()

