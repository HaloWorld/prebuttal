"""Pre-registered ICLR confirmation. Analyses use the frozen selection exactly once."""
from collections import Counter
from fractions import Fraction
from statistics import mean
from zlib import crc32
from math import comb,sqrt
import numpy as np
from ... import statistics as st
from ...stage1 import evaluation as stage1
from ...stage2 import depth_metrics as dm, review_metrics as rm
from ..v2.measure import ACCEPT,reference
from .base import QUOTA,LOCK,read,require,orig

TIERS=tuple(QUOTA)
SEED=20261211+crc32(b"ICLR-2025")
TRANSFER=("ridge_a1","ridge_plus_risks_a20")
METHODS=("equal","value_weighted_comp","equal_minus_comp","direct",*TRANSFER,*dm.RIDGES)
METRICS=("rho_mean","rho_one","auc","high_auc","oral_auc")


def boot(g):
    return st.bootstrap([p["tier"] for p in g],SEED,1999)


def ratio(a,b):
    return a/b if b else None


def ranks(g,x,w,single=False):
    if len(g)<3:return np.full(len(w),np.nan)
    pts=[[(x[p["blind_id"]],v) for v in (p["ratings"] if single else [mean(p["ratings"])])] for p in g]
    return st.rank_correlation(pts,w)


def areas(g,x,w):
    result={}
    for name,yes,no in (("auc",ACCEPT,{"Reject","Withdrawn"}),("high_auc",{"Oral","Spotlight"},{"Poster"}),
                        ("oral_auc",{"Oral"},{"Poster"})):
        ix=[i for i,p in enumerate(g) if p["tier"] in yes or p["tier"] in no]
        values=[x[g[i]["blind_id"]] for i in ix]
        flags=[g[i]["tier"] in yes for i in ix]
        result[name]=st.auc(values,flags,w[:,ix])[0]
    return result


def arrays(g,x,w):
    return dict(rho_mean=ranks(g,x,w),rho_one=ranks(g,x,w,True),**areas(g,x,w))


def pairs(g):
    positive=sum(p["tier"] in ACCEPT for p in g)
    return positive*(len(g)-positive)


def auc_bounds(g,ok,auc):
    d,n=pairs(g),pairs(ok)
    wins=n*auc if n else 0
    return dict(full_pairs=d,observed_pairs=n,lower=ratio(wins,d),upper=ratio(wins+d-n,d))


def estimates(g,x):
    ok=[p for p in g if p["blind_id"] in x]
    metrics={k:st.estimate(v) for k,v in arrays(ok,x,boot(ok)).items()}
    return dict(n=len(ok),denominator=len(g),missing=len(g)-len(ok),**metrics,
                bounds=auc_bounds(g,ok,metrics["auc"]["value"]))


def contrast(g,x,y):
    """Use identical paper multiplicities for treatment and reference."""
    ok=[p for p in g if p["blind_id"] in x and p["blind_id"] in y]
    w=boot(ok)
    a,b=arrays(ok,x,w),arrays(ok,y,w)
    return dict(n=len(ok),**{k:st.estimate(a[k]-b[k]) for k in METRICS})


def missing_sensitivity(g,x):
    # Median fill is a descriptive sensitivity, never an attainable bound or the primary estimate.
    values=[x[p["blind_id"]] for p in g if p["blind_id"] in x]
    if not values:return None
    both={p["blind_id"]:x.get(p["blind_id"],float(np.median(values))) for p in g}
    return {m:float(z[0]) if np.isfinite(z[0]) else None for m,z in
            ((name,ranks(g,both,np.ones((1,len(g))),i==1)) for i,name in enumerate(("rho_mean","rho_one")))}


def distribution(values):
    a=list(values)
    if not a:return dict(n=0,mean=None,sd=None,iqr=None,modal_share=None)
    q=st.describe(a)
    return dict(**q,iqr=q["p75"]-q["p25"],modal_share=max(Counter(a).values())/len(a),distinct=len(set(a)))


def transfer(z,fit):
    has_risk=len(fit["columns"])==11
    require(fit["training_n"]==99 and fit["columns"]==[*orig.DIMS,*(orig.AXES if has_risk else ())],
            "development coefficient mismatch")
    center=np.asarray(fit["center"])
    features=np.asarray(rm.features(z,has_risk),float)
    return float(fit["intercept"]+((np.where(np.isfinite(features),features,center)-center)/fit["scale"])@fit["beta"])


def scores(g,records):
    # Stage 1B uses tier != Reject as its binary decision. Preserve the original five strata for all bootstraps.
    folded=[dict(p,type="unknown",family=p["blind_id"],tier="Reject" if p["tier"]=="Withdrawn" else p["tier"])
            for p in g]
    results,proof=dm.score_maps(folded,records)
    fits=read(LOCK)["development"]["models"]
    for rep,lookup in results.items():
        for key,z in lookup.items():
            z.update({name:transfer(records[rep][key],fits[name]) for name in TRANSFER})
            require(set(z)==set(METHODS),"unexpected readout")
    return results,proof


def cp_upper(k,n):
    """One-sided exact 0.95 Clopper-Pearson upper endpoint, no normal approximation."""
    require(0<=k<=n,"jump denominator")
    if n==0:return None
    if k==n:return 1.
    lo,hi=0.,1.
    for _ in range(64):
        p=(lo+hi)/2
        tail=sum(comb(n,j)*p**j*(1-p)**(n-j) for j in range(k+1))
        if tail>.05:lo=p
        else:hi=p
    return (lo+hi)/2


def icc(x,y):
    # One-way random effects, single replicate, fixed K=2.
    if len(x)<2:return None
    within=np.mean((np.asarray(x)-np.asarray(y))**2)/2
    between=2*np.var((np.asarray(x)+np.asarray(y))/2,ddof=1)
    return float((between-within)/(between+within)) if between+within else None


def stability(g,x,y):
    subset=[p for p in g if p["k2"]]
    usable=[p for p in subset if p["blind_id"] in x and p["blind_id"] in y]
    keys=[p["blind_id"] for p in usable]
    n=len(keys)
    gap=len(subset)-n
    if not n:return dict(target=len(subset),n=0,unobserved=gap)
    a=np.array([x[k] for k in keys],float)
    b=np.array([y[k] for k in keys],float)
    # Registered transparent scores lie on rational grids (7, 70, 170 or 1).
    # Count threshold ties exactly, even when the two floats straddle a power of two.
    exact=[(Fraction(x[k]).limit_denominator(1190),Fraction(y[k]).limit_denominator(1190)) for k in keys]
    d=np.asarray([float(abs(i-j)) for i,j in exact])
    midpoint={k:float((i+j)/2) for k,(i,j) in zip(keys,exact)}
    w=boot(usable)
    k=int((d>=1).sum())
    sem=st.estimate(np.sqrt(w@(d*d)/n/2))
    return dict(target=len(subset),n=n,unobserved=gap,mpad=st.estimate(w@d/n),jump_ge_1=st.proportion(k,n),
        cp_upper=cp_upper(k,n),worst_jump=(k+gap)/len(subset),worst_cp_upper=cp_upper(k+gap,len(subset)),
        jump_ge_0_5=st.proportion(int((d>=.5).sum()),n),sem=sem,halfwidth95=1.96*sem["value"],
        icc_1_1=icc(a,b),rho=st.estimate(st.rank_correlation([[(i,j)] for i,j in zip(a,b)],w)),
        k2_minus_k1=contrast(usable,midpoint,x))


def columns(g,rs):
    out={}
    risks={}
    order=[t for t in TIERS if any(v["tier"]==t for v in g)]
    for field in (*orig.DIMS,*orig.AXES,"equal","direct"):
        risk=field in orig.AXES
        def feature(z):
            if risk:return rm.LEVEL[z["risks"][field]["level"]]
            if field in orig.DIMS:return z["dimensions"][field]["score"]
            return dm.transparent(z)[field]
        x={k:feature(z) for k,z in rs.items() if np.isfinite(feature(z))}
        ok=[p for p in g if p["blind_id"] in x]
        means={}
        for t in order:
            vals=[x[p["blind_id"]] for p in ok if p["tier"]==t]
            means[t]=mean(vals) if vals else None
        known=all(s is not None for s in means.values())
        seq=list(means.values())
        monotone=all(a<=b if risk else a>=b for a,b in zip(seq,seq[1:])) if known else None
        out[field]=dict(distribution=distribution(x.values()),means=means,monotone=monotone,
            rho=st.estimate(ranks(ok,x,boot(ok))))
        if risk:
            risks[field]=dict(Counter(z["risks"][field]["level"] for z in rs.values()))
    return dict(columns=out,risk_counts=risks,order=order)


def quote_stats(rows):
    items=[r["audit"] for r in rows if r.get("audit")]
    n=sum(x["quotes"] for x in items)
    loc=Counter()
    for x in items:loc.update(x["locations"])
    return dict(n=len(items),quotes=n,raw=st.proportion(sum(x["exact"] for x in items),n),
        folded=st.proportion(sum(x["folded"] for x in items),n),locations=dict(loc),
        strict=st.proportion(sum(x["strict"] for x in items),len(items)),
        all_exact=st.proportion(sum(x["all_exact"] for x in items),len(items)))


def evaluate(g,answers):
    g=sorted(g,key=lambda p:p["blind_id"])
    ids={p["blind_id"] for p in g}
    bs=[s for s in answers.values() if s["blind_id"] in ids and s["arm"]=="B"]
    v1={r["blind_id"]:r["score"] for r in answers.values() if r["blind_id"] in ids
        and r["arm"]=="V1" and r["state"]=="scored"}
    records={r:{v["blind_id"]:v["score"] for v in bs if v["rep"]==r and v["state"]=="scored"} for r in ("r1","r2")}
    maps,proof=scores(g,records)
    metrics={"V1":estimates(g,v1)}
    paired={}
    sensitivity={"V1":missing_sensitivity(g,v1)}
    quotes={r:quote_stats([v for v in bs if v["rep"]==r]) for r in ("r1","r2")}
    quotes["combined"]=quote_stats(bs)
    strict={v["blind_id"] for v in bs if v["rep"]=="r1" and v["audit"] and v["audit"]["strict"]}
    stability_table={}
    strict_table={}
    for field in METHODS:
        x={k:z[field] for k,z in maps["r1"].items()}
        y={k:z[field] for k,z in maps["r2"].items()}
        metrics[field]=estimates(g,x)
        sensitivity[field]=missing_sensitivity(g,x)
        paired[field]=contrast(g,x,v1)
        strict_table[field]=estimates(g,{k:x[k] for k in strict})
        if field in dm.RAW_METHODS:
            stability_table[field]=stability(g,x,y)
    return dict(n=len(g),scores=metrics,paired=paired,missing_median=sensitivity,
        audit=quotes,strict_sensitivity=strict_table,stability=stability_table,
        diagnostics=columns(g,records["r1"]),predictions=dict(**maps,V1=v1),fold_proof=proof)


def gate_result(conditions):
    if any(x is False for x in conditions):return "Fail"
    return "Conditional" if any(x is None for x in conditions) else "Pass"


def gates(e,h,bill):
    p=e["paired"]["equal"]
    v=e["scores"]["equal"]
    rep=e["stability"]["equal"]
    dist=e["diagnostics"]["columns"]["equal"]["distribution"]
    folded=e["audit"]["combined"]["folded"]["fraction"]
    low=lambda m:p[m]["ci95"][0] if p[m]["ci95"] else None
    rho_cut=.85*h["rho_human"]["value"]
    auc_cut=min(.72,h["auc_one"]["value"]-.10)
    budget=bill["first_read"]
    def ok(x,f):return None if x is None else bool(f(x))
    r1=dict(rho_lo=low("rho_mean"),auc_lo=low("auc"))
    r2=dict(rho_one=v["rho_one"]["value"],min_rho=rho_cut,auc=v["auc"]["value"],min_auc=auc_cut)
    r3=dict(upper=rep.get("cp_upper"),halfwidth95=rep.get("halfwidth95"),iqr=dist["iqr"],mode=dist["modal_share"])
    r4=dict(folded=folded,truncations=bill["all"]["incomplete"])
    r5=dict(batch=budget["batch_per_paper"],sync=budget["sync_per_paper"],unresolved=budget["unresolved"])
    conditions=[
        [ok(a,lambda x:x>0) for a in r1.values()],
        [ok(r2["rho_one"],lambda x:x>=rho_cut),ok(r2["auc"],lambda x:x>=auc_cut)],
        [ok(r3["upper"],lambda x:x<=.05),ok(r3["halfwidth95"],lambda x:x<.5),
         ok(r3["iqr"],lambda x:x>=.7),ok(r3["mode"],lambda x:x<.25)],
        [ok(folded,lambda x:x>=.95),r4["truncations"]==0 if not bill["all"]["unresolved"] else None],
        [r5["batch"]<=.10 if not r5["unresolved"] else None,r5["sync"]<=.20 if not r5["unresolved"] else None]]
    rows=[dict(index=i+1,state=gate_result(c),values=q) for i,(c,q) in enumerate(zip(conditions,[r1,r2,r3,r4,r5]))]
    return dict(rows=rows,verdict=gate_result([x for c in conditions for x in c]))



def old_diagnostic():
    """Compare the historical small-sample direction only. Never fit on these records."""
    from ..common import HISTORY
    from ..protocol import archived_data
    papers,ms,bills=archived_data()
    dev=[p for p in papers if p["cohort"]=="pdf" and p["edition"]=="ICLR-2025"]
    require(len(dev)==13,"development reference")
    reads={t:[] for t in ("Poster","Reject")}
    for p in dev:
        cid=p["blind_id"]+"-B-r1"
        r=read(HISTORY/"receipts"/(cid+".json"))
        require(r["template_sha256"]==ms[cid]["sha256"] and bills[cid]["job_id"]==r["job_id"]
                and r["fingerprint"]==cid and r["status"]=="completed","historical metadata")
        if orig.check_answer("B",r["answer"],None,[])=="scored":reads[p["tier"]].append(r["answer"]["result"])
    return {t:dict(n=len(z),means={d:mean(v["dimensions"][d]["score"] for v in z) for d in orig.DIMS}) for t,z in reads.items()}

