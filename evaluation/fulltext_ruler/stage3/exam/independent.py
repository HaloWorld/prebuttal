"""Offline secondary implementation. No model client, no fit on evaluation rows."""
from collections import Counter
from math import isclose, sqrt, comb
from statistics import correlation, mean, median
from zlib import crc32
import json
import numpy as np
from .base import D,require,digest,path,get,sha,wire,read,SRC,LOCK,CAPS,orig,packet

FIELDS=("rho_mean","rho_one","auc","high_auc","oral_auc")
POS={"Oral","Poster","Spotlight"}


def close(a,b):
    require((a is None and b is None) or
            (a is not None and b is not None and isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)),
            "independent estimate mismatch: "+str((a,b)))


def check_spend(bill):
    seen=set()
    response_ids=set()
    jobs=set()
    cash=D(0)
    inputs=outputs=0
    aggregated=0
    claims=get("bindings.json")
    tokens=Counter()
    for jid,j in bill["jobs"].items():
        job_tokens=Counter()
        folder="jobs/"+j["group"]+"/"
        provider=get(folder+"provider.json")
        state=get(folder+"state.json")
        require(jid not in jobs and jid==provider["id"]==state["id"]
                and provider["input_file_id"]==state["file_id"] and
                digest(path(folder+"provider.json"))==j["provider_sha256"],"unverified provider job")
        jobs.add(jid)
        for kind,fp in j["originals"].items():
            f=path(folder+kind+".jsonl")
            require(digest(f)==fp and provider[kind],"provider output drift")
            for line in f.read_bytes().splitlines():
                r=json.loads(line)
                cid=r["custom_id"]
                require(cid not in seen and cid in state["ids"],"reused official response")
                seen.add(cid)
                v=bill["rows"][cid]
                rec=get("receipts/"+cid+".json")
                raw=(r.get("response") or {}).get("body") or {}
                text="".join(x["text"] for i in raw.get("output",[]) if i["type"]=="message"
                             for x in i["content"] if x["type"]=="output_text")
                require(rec["job_id"]==v["job_id"]==jid and v["response_id"]==raw.get("id")
                        and rec["original_text"]==text and rec["usage"]==raw.get("usage")
                        and digest(path("receipts/"+cid+".json"))==v["receipt"],"unverified answer or usage")
                u=raw.get("usage")
                if u is None:continue
                require(raw["id"] not in response_ids,"duplicate transaction ID")
                response_ids.add(raw["id"])
                n,o=u["input_tokens"],u["output_tokens"]
                inputs+=n
                outputs+=o
                job_tokens.update(input_tokens=n,output_tokens=o,total_tokens=n+o)
                if v["arm"]=="B":
                    ref=claims[cid]
                    require(ref["claim_response"]==bill["rows"][ref["claims_cid"]]["response_id"]
                            and ref["claims_cid"]==v["blind_id"]+"-claims-"+v["rep"]
                            and ref["sent_sha256"]==v["sha256"],"cross-round binding")
                    a=json.loads(get("receipts/"+ref["claims_cid"]+".json")["original_text"])
                    slots=orig.resolve_slots(a,orig.catalog(packet(v["blind_id"])["intro"]))
                    require(slots and slots==ref["slots"],"missing or mismatched claim")
                detail=u["input_tokens_details"]
                hit=detail["cached_tokens"]
                write=detail.get("cache_write_tokens",0)
                # Integer units of 1e-8 USD per token, independently of ModelRates.
                tokens.update({("long" if n>272000 else "regular")+"_"+name:value for name,value in
                  [("input",n-hit-write),("cache_hit",hit),("cache_write",write),("output",o)]})
                cost=((n-hit-write)*(200 if n>272000 else 100)+hit*(10 if n>272000 else 5)
                    +write*(250 if n>272000 else 125)+o*(750 if n>272000 else 500))
                require(D(cost)/10**8==D(v["batch"]) and D(v["sync"])==D(v["batch"])*2,"line cost")
                cash+=D(cost)/10**8
        summary=provider.get("usage")
        if summary:
            require(all(summary[k]==job_tokens[k] for k in ("input_tokens","output_tokens","total_tokens")),
                    "provider aggregate token totals disagree")
            aggregated+=1
    require(cash==D(bill["spent_batch_usd"]) and inputs==bill["all"]["input_tokens"] and
        outputs==bill["all"]["output_tokens"] and len(response_ids)+bill["all"]["unresolved"]==bill["all"]["submitted"],
        "reconciliation mismatch")
    return dict(receipts=len(seen),unique_billed=len(response_ids),input_tokens=inputs,
                output_tokens=outputs,jobs=len(jobs),cost=str(cash),category_totals=dict(tokens),
                official_batch_aggregate_checks=aggregated)


def midranks(values,weights):
    totals=Counter()
    for x,w in zip(values,weights):totals[x]+=w
    rank={}
    pos=0.
    for x,n in sorted(totals.items()):
        rank[x]=pos+n/2
        pos+=n
    return [rank[x]-pos/2 for x in values]


def corr(x,y,weights):
    if len(x)<3:return None
    a,b=midranks(x,weights),midranks(y,weights)
    xy=sum(i*j*w for i,j,w in zip(a,b,weights))
    xx=sum(i*i*w for i,w in zip(a,weights))
    yy=sum(i*i*w for i,w in zip(b,weights))
    return xy/sqrt(xx*yy) if xx*yy>1e-16 else None


def area(x,y):
    if not x or not y:return None
    return sum((a>b)+.5*(a==b) for a in x for b in y)/len(x)/len(y)


def metrics(group,lookup):
    g=[p for p in group if p["blind_id"] in lookup]
    values=[float(lookup[p["blind_id"]]) for p in g]
    grades=[p["ratings"] for p in g]
    triplets=[(v,y,1./len(s)) for v,s in zip(values,grades) for y in s]
    def select(tiers):return [z for p,z in zip(g,values) if p["tier"] in tiers]
    poster=select({"Poster"})
    return dict(rho_mean=corr(values,list(map(mean,grades)),[1]*len(g)),
        rho_one=corr(*zip(*triplets)) if len(g)>=3 else None,
        auc=area(select(POS),select({"Reject","Withdrawn"})),
        high_auc=area(select({"Oral","Spotlight"}),poster),oral_auc=area(select({"Oral"}),poster))


def verify_bootstrap(group,x,y,pair):
    # Reproduce both primary paired intervals with independent weighted ranks and win counts.
    g=sorted([p for p in group if p["blind_id"] in x and p["blind_id"] in y],key=lambda p:p["blind_id"])
    if len(g)<3:return
    rng=np.random.default_rng(20261211+crc32(b"ICLR-2025"))
    weights=np.zeros((1999,len(g)),float)
    for tier in sorted(set(p["tier"] for p in g)):
        ix=[i for i,p in enumerate(g) if p["tier"]==tier]
        weights[:,ix]=rng.multinomial(len(ix),[1/len(ix)]*len(ix),1999)
    positive=np.array([p["tier"] in POS for p in g])
    h=[mean(p["ratings"]) for p in g]
    def calc(m):
        a=[m[p["blind_id"]] for p in g]
        values=np.asarray(a)
        diff=values[positive,None]-values[~positive][None,:]
        wins=(diff>0)+.5*(diff==0)
        auc=((weights[:,positive]@wins)*weights[:,~positive]).sum(1)/diff.size
        return np.array([corr(a,h,w) for w in weights.tolist()],float),auc
    for metric,l,r in zip(("rho_mean","auc"),calc(x),calc(y)):
        if pair[metric]["ci95"]:
            for a,b in zip(np.nanpercentile(l-r,[2.5,97.5]),pair[metric]["ci95"]):close(a,b)


def verify_features(group,e,answers):
    lookup={(r["blind_id"],r["rep"]):r for r in answers.values() if r["arm"]=="B" and r["state"]=="scored"}
    fits=read(LOCK)["development"]["models"]
    for rep in ("r1","r2"):
        for k,values in e["predictions"][rep].items():
            result=lookup[k,rep]["score"]
            vector=[result["dimensions"][key]["score"] for key in orig.DIMS]
            penalty={"none":0,"minor":.3,"uncertain":.3,"major":.6}[result["risks"]["comparators_cost"]["level"]]
            close(sum(vector)/7,values["equal"])
            close(mean(vector)-penalty,values["equal_minus_comp"])
            close(sum(n*w for n,w in zip(vector,(4,3,1,2,2,3,2)))/17-penalty,values["value_weighted_comp"])
            close(result["overall"],values["direct"])
            features=vector+[{"none":0,"minor":1,"major":2,"uncertain":None}[result["risks"][key]["level"]]
                              for key in orig.AXES]
            for name,fit in fits.items():
                pred=fit["intercept"]+sum((x-c)*beta/s for x,c,beta,s in
                    zip(features,fit["center"],fit["beta"],fit["scale"]) if x is not None)
                close(pred,values[name])
    first=e["predictions"]["r1"]
    for method,proof in e["fold_proof"].items():
        held=[]
        for split in proof.values():
            held+=split["held_out_ids"]
            require(set(first).difference(split["held_out_ids"])==set(split["train_ids"]),"train leakage")
        require(sorted(held)==sorted(p["blind_id"] for p in group),"held-out coverage")
    t=e["stability"]["equal"]
    if t["n"]:
        delta=[abs(first[k]["equal"]-row["equal"]) for k,row in e["predictions"]["r2"].items() if k in first]
        close(mean(delta),t["mpad"]["value"])
        close(sqrt(mean(x*x for x in delta)/2)*1.96,t["halfwidth95"])
        n=len(delta)
        k=sum(round(7*x)>=7 for x in delta)
        z=t["cp_upper"]
        if k<n:close(sum(comb(n,i)*z**i*(1-z)**(n-i) for i in range(k+1)),.05)


def check_quotes(answers):
    checked=0
    for r in answers.values():
        if r["arm"]!="B" or r["state"]!="scored":continue
        texts={b["id"]:b["text"] for b in packet(r["blind_id"])["blocks"]}
        tally=[0,0]
        for kind in ("dimensions","risks"):
            for v in r["score"][kind].values():
                q=v["evidence"]["quote"]
                txt=texts.get(v["evidence"]["block_id"],"")
                for i,(a,b) in enumerate(((txt,q),(" ".join(txt.split())," ".join(q.split())))):
                    if b.strip() and a.find(b)>=0 and a.find(b)==a.rfind(b):tally[i]+=1
                checked+=1
        require(tally==[r["audit"]["exact"],r["audit"]["folded"]],"independent quote audit")
    return checked


def verify(ev,bill,answers,groups):
    result=check_spend(bill)
    result["verified_quotes"]=check_quotes(answers)
    result["metric_tables"]=0
    for label,g in groups.items():
        e=ev[label]
        verify_features(g,e,answers)
        v=e["predictions"]["V1"]
        for name,row in e["scores"].items():
            x=v if name=="V1" else {k:s[name] for k,s in e["predictions"]["r1"].items()}
            observed=metrics(g,x)
            for f in FIELDS:close(observed[f],row[f]["value"])
            result["metric_tables"]+=1
            if name=="V1":continue
            common=[p for p in g if p["blind_id"] in v and p["blind_id"] in x]
            a,b=metrics(common,x),metrics(common,v)
            for f in FIELDS:
                close(a[f]-b[f] if None not in (a[f],b[f]) else None,e["paired"][name][f]["value"])
            if name=="equal":verify_bootstrap(g,x,v,e["paired"][name])
    return dict(result,passed=True,checked_fields=FIELDS,paired_primary_ci_replayed=True)

