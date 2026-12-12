"""Seal all responses, then open the rating table once for the predeclared analyses."""
import re
import sys
from .base import (PINS, SRC, QUOTA, K2, read, put, path, get, digest, run_lock,
                   require, tests_ok, wire, sha)
from .metrics import reference,evaluate,gates,old_diagnostic
from .reconcile import close,by_cohort
from .independent import verify
from .report import render


def universes():
    rows=read(SRC/"private/ratings.json")
    ids=[p["blind_id"] for p in rows]
    require(len(set(ids))==300 and len(ids)==300 and sum(p["k2"] for p in rows)==80,"cohort")
    return {"A":rows,"B":[r for r in rows if r["tier"]!="Withdrawn"]}


def summary(ev,bill,verified,tests):
    return dict(stage="3B",pins={p.name:h for p,h in PINS.items()},cohort=QUOTA,repeats=K2,
        official="A",sensitivity="B",verdict=ev["A"]["gates"]["verdict"],canary=bill["canary"],
        test_population="ICLR 2025, arXiv v1, V-Smart",budget_usd=65,actual_batch_usd=bill["spent_batch_usd"],
        total=bill["all"],unresolved=bill["unresolved"],human=ev["human"],
        cohorts={k:{**{field:ev[k][field] for field in ("n","scores","paired","stability","audit","gates")},
                    "first_read":ev[k]["billing"]["first_read"]} for k in ("A","B")},
        tests=tests,verification=verified)


def execute(co):
    tests_ok()
    bill,answers=close(co)
    put("sealed-receipts.json",dict(jobs=bill["jobs"],raw_sha256=sha(wire(answers).encode()),
           original_count=bill["all"]["submitted"],signed=digest(path("execution.lock.json"))))
    groups=universes()
    human=reference(groups["A"])
    require(human==read(SRC/"human.json"),"human controls changed")
    ev=dict(human=human,historical_13=old_diagnostic())
    for label,g in groups.items():
        result=evaluate(g,answers)
        result["billing"]=by_cohort(g,bill["rows"])
        result["gates"]=gates(result,human[label],result["billing"])
        ev[label]=result
    verified=verify(ev,bill,answers,groups)
    s=summary(ev,bill,verified,get("tests.json"))
    report=render(ev,s,bill)
    for f,data in [("billing-reconciliation.json",bill),("evaluation.json",ev),
                   ("verification.json",verified),("summary.json",s),("report.md",report.encode())]:
        put(f,data)
    check_links()
    put("closeout.json",{name:digest(path(name)) for name in ("billing-reconciliation.json","evaluation.json",
         "summary.json","report.md","verification.json","tests.json","sealed-receipts.json","execution.lock.json")})
    print("verified",verified,"verdict",s["verdict"],flush=True)


def check_links():
    require(all(path(name).is_file() for name in re.findall(r"\]\(([^)]+)\)",path("report.md").read_text())),
            "broken local file links")


def replay(co):
    for k,h in get("closeout.json").items():require(digest(path(k))==h,"frozen output drift")
    bill,answers=close(co)
    ev=get("evaluation.json")
    require(wire(get("billing-reconciliation.json"))==wire(bill),"receipt replay drift")
    require(wire(verify(ev,bill,answers,universes()))==wire(get("verification.json")),"independent check drift")
    check_links()
    print("independent offline replay passed")


if __name__=="__main__":
    with run_lock() as co:
        if sys.argv[1:]==["--seal"] and not path("closeout.json").exists():execute(co)
        elif sys.argv[1:]==["--verify"]:replay(co)
        else:raise ValueError("choose one-shot --seal or read-only --verify")

