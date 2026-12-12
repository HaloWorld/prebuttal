"""Historical cross-pool identities. Never open a previous test PDF."""
from __future__ import annotations
from collections import Counter,defaultdict
import gzip
import json
from .base import (DEV,LOCAL,LOCK,QUOTA,OUT,digest,get,priority,read,save,sha,start,wire)
from ..inventory import HIST,ROLES,benchmark_entry,historical,norm,pairs
from ..optical import DATA
from .sources import zrows
from ...retrieval import normalize


def reference(mapping):
    manifest=read(LOCK.parent/"inventory.json")
    if digest(DATA/"test.jsonl")!=manifest["manifest_sha256"]:
        raise ValueError("CCF release differs")
    ccfs=[]
    for split,n in [("test",600),("dev",120)]:
        entries=[benchmark_entry(json.loads(line),None) for line in (DATA/(split+".jsonl")).read_bytes().splitlines()]
        if len(entries)!=n:
            raise ValueError("CCF coverage")
        ccfs.extend(entries)
    evidence=read(LOCK.parent/"identity-audit.json")
    for p,reg in zip(ccfs[:600],evidence,strict=True):
        if p["pdf_sha256"]!=reg["source_sha256"] or p["blind_id"]!=reg["blind_id"] or sha(p["title_norm"].encode())!=reg["title_sha256"]:
            raise ValueError("CCF identity history")
        p["family"]=reg["family"]
    old,inv=historical()
    targets=read(DEV/"private/target-families.json")
    abstracts={}
    files=[LOCAL/"history-text-v2/raw"/(name+"22.zst") for name in ("iclr","nips")]+[
        LOCAL/f"historical400/work/cp-iclr{year}.zst" for year in (2023,2024,2025)]
    for file in files:
        for r in zrows(file):
            abstracts[r["id"]]=r.get("abstract","")
    for p in old+ccfs:
        k=p["blind_id"]
        p.setdefault("aliases",[])
        p["abstracts"]=[abstracts.get(p["id"],"")]+[v["abstract"] for v in targets.get(k,{}).get("family",[])]
        if p["id"] in mapping:
            p["ids"].append("arxiv:"+mapping[p["id"]][:-2])
        if p["roles"]==["T"]:
            p["roles"]=["test600-work"]
    if (len(inv)!=1826 or len(targets)!=117 or
        any(sum(r["role"]==role for r in inv.values())!=n for role,n in zip(ROLES[1:],(72,200,200)))):
        raise ValueError("archive membership drift")
    return [r for r in old+ccfs if r["roles"]]



def enriched():
    from ..inventory import identifiers
    from .sources import registry
    refs=get("private/reference.json.gz")
    selection=LOCAL/"test600-work/selected.json"
    if digest(selection)!=read(LOCK.parent/"inventory.json")["selection_sha256"]:
        raise ValueError("CCF identity selection changed")
    m={p["paper"]["id"]:p["paper"] for picks in read(selection).values() for p in picks}
    missing={}
    for r in refs:
        if "test600-work" not in r["roles"]:
            continue
        row=m[r["dblp_key"]]
        if row["title"]!=r["title"]:
            raise ValueError("CCF selection title")
        ids=identifiers([*json.loads(row["ee"]),*(u for u,_ in row["routes"])])
        for aid in ids-set(r["ids"]):
            if aid.startswith("arxiv:"):
                missing[aid[6:]]=r
        r["ids"]=sorted(ids|set(r["ids"]))
        if not any(r["abstracts"]):
            path=LOCK.parent/"packets"/(r["blind_id"]+".json.gz")
            if path.exists():
                blocks=json.loads(gzip.decompress(path.read_bytes()))["blocks"]
                text="\n".join(q["text"] for q in blocks if q["page"]==1 and q["kind"]!="page")
                import re
                before=re.split(r"(?im)^\s*(?:1|I)?\.?\s*introduction\b",text)[0]
                if len(before)>200:
                    r["abstracts"].append(before[:4000])
    if missing:
        for aid,doc in registry(missing).items():
            missing[aid]["abstracts"].append(doc["abstract"])
            missing[aid]["aliases"].append(doc["title"])
    return refs


def link(rows,candidate_count):
    """Join transitively on IDs, prior family, 16-word fingerprints and conservative fuzzy matches."""
    from scripts.reviewer_criteria.historical_pool.pool_splits import families
    from rapidfuzz import fuzz,process
    import numpy as np
    parent=list(range(len(rows)))
    kinds=defaultdict(set)
    def root(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    def join(i,j,reason):
        if i==j:return
        a,b=root(i),root(j)
        if a!=b:parent[b]=a
        kinds[i].add(reason)
        kinds[j].add(reason)
    exact={}
    for i,row in enumerate(rows):
        for tag in pairs(row):
            if tag in exact:
                join(i,exact[tag],tag.split(":",1)[0])
            else:
                exact[tag]=i
    for family in families([dict(r,ix=i) for i,r in enumerate(rows)]):
        for member in family[1:]:
            join(family[0]["ix"],member["ix"],"historical_family")
    for field in ("title","abstract"):
        values=[]
        owners=[]
        boundary=0
        for i,r in enumerate(rows):
            fields=[r["title"],*r["aliases"]] if field=="title" else r["abstracts"]
            for txt in sorted({normalize(s) for s in fields if s and s.strip()}):
                if len(txt)<(4 if field=="title" else 100):
                    continue
                values.append(txt)
                owners.append(i)
            if i+1==candidate_count:boundary=len(values)
        # LCS upper bound used conservatively: quarantine both >=.90 and [.75,.90).
        for lo in range(0,boundary,96):
            mat=process.cdist(values[lo:min(lo+96,boundary)],values[lo:],scorer=fuzz.ratio,
                              score_cutoff=75,dtype=np.float32,workers=6)
            for a,b in zip(*np.nonzero(mat),strict=True):
                if a>=b:continue
                join(owners[lo+a],owners[lo+b],field+("_close" if mat[a,b]>=90 else "_ambiguous"))
        print(field,"screened",len(values),flush=True)
    pools=defaultdict(set)
    for i,row in enumerate(rows):
        pools[root(i)].update(row["roles"])
    return [dict(cluster=root(i),signals=sorted(kinds[i]),pools=sorted(pools[root(i)]))
            for i in range(candidate_count)]


def official_aliases(r):
    # Snapshot position 1 is the heuristic Markdown heading. It is not a title witness.
    cp,_,registry=r['aliases']
    return dict(r,aliases=[cp,registry])


def prepare():
    refs=enriched()
    source=[official_aliases(r) for r in get("private/eligible.json.gz")]
    candidates=[dict(p,id=p["forum"],title_norm=norm(p["title"]),roles=[],
                 ids=["arxiv:"+p["arxiv_id"][:-2],"forum:"+p["forum"]],arxiv_id=p["arxiv_id"][:-2])
                 for p in source]
    by_role={}
    for role,n in zip((*ROLES,"ccf_dev120","test600-work"),(117,72,200,200,120,600)):
        group=[r for r in refs if role in r["roles"]]
        if len(group)!=n:
            raise ValueError("reference coverage "+role)
        by_role[role]=dict(n=n,forum=sum(any(x.startswith("forum:") for x in r["ids"]) for r in group),
                        arxiv=sum(any(x.startswith("arxiv:") for x in r["ids"]) for r in group),
                        abstract_or_front=sum(any(r["abstracts"]) for r in group),
                        introduction=sum(bool(r["intro"]) for r in group))
    print("prior",by_role,flush=True)
    hits=link(candidates+refs,len(candidates))
    audit=[]
    queue={tier:[] for tier in QUOTA}
    used=set()
    ordered=sorted(zip(source,hits,strict=True),key=lambda z:priority(z[0]["blind_id"],"queue"))
    for r,h in ordered:
        k=r["blind_id"]
        cluster=h["cluster"]
        reason="historical_overlap" if h["pools"] else ("internal_duplicate" if cluster in used else None)
        used.add(cluster)
        audit.append(dict(blind_id=k,tier=r["tier"],reason=reason,**h))
        if not reason:
            queue[r["tier"]].append(k)
    counts=Counter(m for r in audit for m in r["pools"])
    result=dict(coverage=by_role,observed_by_pool={role:counts[role] for role in by_role},
                exclusions=dict(Counter(r["reason"] for r in audit if r["reason"])),
                remaining={t:len(keys) for t,keys in queue.items()})
    print(wire(result),flush=True)
    original=get("queue.lock.json")["tiers"]
    before={r["blind_id"]:r for r in get("identity-audit.json")}
    change=[dict(blind_id=r["blind_id"],tier=r["tier"],before=before[r["blind_id"]]["reason"],after=r["reason"])
            for r in audit if r["reason"]!=before[r["blind_id"]]["reason"]]
    delta={}
    for t,n in QUOTA.items():
        a,b=set(original[t][:n]),set(queue[t][:n])
        delta[t]=dict(incoming=sorted(b-a),outgoing=sorted(a-b))
    diff=dict(authorization="User approved removal of inferred Markdown title metadata before final enrollment. Reapply unchanged filters and seeded ordering.",
        initial_sha256=digest(OUT/"queue.lock.json"),initial_counts=get("overlap.json"),status_changes=change,first_choice_change=delta)
    print("status differences",len(change),"new first choices",{t:len(v["incoming"]) for t,v in delta.items()})
    save("corrected/diff.json",diff,freeze=True)
    save("corrected/identity-audit.json",audit,freeze=True)
    save("corrected/overlap.json",result,freeze=True)
    save("corrected/queue.lock.json",dict(tiers=queue,
        digest={n:digest(OUT/n) for n in ["corrected/identity-audit.json","corrected/diff.json","private/eligible.json.gz",
                  "private/reference.json.gz","supplement.lock.json"]}),freeze=True)


if __name__=="__main__":
    start()
    prepare()

