"""Independent actual-file and coverage checks. No change to draw order or ratings."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import sys

from .base import DEV,REG,OUT,LOCAL,digest,get,read,save,sha,start,wire
from .identity import enriched,link
from .acquire import pool
from .enroll import validate
from ..inventory import norm
from ..layout import cleaned,front_marker


def extra_refs():
    """Fill gaps only with a local exact title or DOI witness. No CCF query leaves the machine."""
    import pyarrow.parquet as pq
    refs=enriched()
    titles={}
    dois={}
    for i,r in enumerate(refs):
        if any(r["abstracts"]):continue
        if r["title_norm"]:titles[r["title_norm"]]=i
        if r.get("doi"):dois[r["doi"].lower().removeprefix("https://doi.org/")]=i
    added=set()
    if titles:
        for meta in read(REG/"files.json"):
            path=REG/Path(meta["path"]).name
            for batch in pq.ParquetFile(path).iter_batches(32768,columns=["id","title","doi","abstract"]):
                for pos,(title,doi) in enumerate(zip(batch.column(1).to_pylist(),batch.column(2).to_pylist(),strict=True)):
                    idx=dois.get((doi or "").lower().removeprefix("https://doi.org/"))
                    if idx is None:
                        idx=titles.get(norm(title or ""))
                    if idx is None:continue
                    refs[idx]["abstracts"].append(batch.column(3)[pos].as_py())
                    refs[idx]["ids"].append("arxiv:"+batch.column(0)[pos].as_py())
                    refs[idx]["aliases"].append(title)
                    added.add(idx)
    print("additional CCF title/DOI matches",len(added),flush=True)
    save("private/extended-identity.json.gz",refs,freeze=True)


def front(k,info):
    pages=get(f"layout/{k}.json.gz")
    data=[]
    for page in pages[:info["intro_bounds"][0][0]]:
        for i,line in enumerate(page["lines"]):
            if (page["page"],i)==tuple(info["intro_bounds"][0]):break
            data.append(cleaned(line[4]))
    pos=next((i for i,s in enumerate(data) if front_marker(s)=="abstract"),None)
    if pos is None:return " ".join(data),""
    return " ".join(data[:pos])," ".join(data[pos:])[:5000]


def final_check(rows):
    from rapidfuzz.fuzz import ratio,partial_ratio
    from .sources import zrows
    from .base import FINAL
    cp={r["id"]:r["author"].split(";") for r in zrows(FINAL)}
    refs=get("private/extended-identity.json.gz")
    _,source=pool()
    checks=[]
    members=[]
    for r in rows:
        k=r["blind_id"]
        p=source[k]
        info=get(f"decisions/{k}.json")
        first,ab=front(k,info)
        intro=get(f"packets/{k}.json.gz")["introduction"]
        known=[norm(t) for t in [p["title"],*p["aliases"]] if t]
        # Scores below are binding diagnostics only. Never sent to a reviewer.
        title=max(partial_ratio(x,norm(first)) for x in known)
        abstract=max(ratio(norm(ab),norm(x)) for x in p["abstracts"] if x)
        mapped=ratio(norm(p["title"]),norm(p["aliases"][-1]))
        alt=ratio(norm(p["abstracts"][0]),norm(p["abstracts"][1]))
        ukp_intro=ratio(norm(intro),norm(p["intro"])) if p["intro"] else None
        printed=norm(" ".join(l[4] for l in get(f"layout/{k}.json.gz")[0]["lines"]))
        cp_title=norm(p["aliases"][0])
        matched_authors=sum(bool(norm(n)) and norm(n) in printed for n in cp[p["forum"]])
        cp_title_ratio=max(partial_ratio(cp_title,norm(first)),partial_ratio(cp_title,printed))
        cp_abstract_ratio=ratio(norm(ab),norm(p["abstracts"][0]))
        cp_terms=set(norm(t) for t in re.findall(r"\w{2,}",p["aliases"][0]))
        cp_coverage=sum(w in printed for w in cp_terms)/len(cp_terms)
        checks.append(dict(blind_id=k,ukp_intro_match=round(ukp_intro,2) if ukp_intro is not None else None,
            author_witnesses=matched_authors,header_match=round(title,2),abstract_match=round(abstract,2),
            official_title_on_v1=round(cp_title_ratio,2),official_title_token_fraction=round(cp_coverage,5),
            official_abstract_on_v1=round(cp_abstract_ratio,2),
            forum_vs_catalog_title=round(mapped,2),forum_vs_catalog_abstract=round(alt,2),
            review_margin_seconds=(p["first_ms"]-p["submitted_ms"])/1000,
            submission_month=p["arxiv_id"][:4],votes=len(p["votes"]),all_review_ids=p["review_ids"],
            last_mdate=max(v["modified_ms"] for v in p["votes"]),printed=get(f"native/{k}.json")["printed"]))
        members.append(dict(id=p["forum"],roles=[],title=p["title"],aliases=p["aliases"],title_norm=norm(p["title"]),
            ids=["forum:"+p["forum"],"arxiv:"+p["arxiv_id"][:-2]],arxiv_id=p["arxiv_id"][:-2],authors=p["authors"],
            intro=intro,pdf_sha256=r["source_sha256"],abstracts=p["abstracts"]+[ab]))
    matches=link(members+refs,len(members))
    counts=Counter(v["cluster"] for v in matches)
    hits=[dict(blind_id=r["blind_id"],signals=m) for r,m in zip(rows,matches,strict=True)
            if m["pools"] or counts[m["cluster"]]>1]
    coverage={}
    for role in get("corrected/overlap.json")["coverage"]:
        g=[v for v in refs if role in v["roles"]]
        coverage[role]=dict(n=len(g),abstract_or_front=sum(any(v["abstracts"]) for v in g),
            arxiv=sum(any(x.startswith("arxiv:") for x in v["ids"]) for v in g),
            title_and_intro=sum(bool(v["title"] and v["intro"]) for v in g))
    result=dict(n=len(rows),checks=checks,hits=hits,coverage=coverage,
                extended_sha256=digest(OUT/"private/extended-identity.json.gz"),binding=digest(OUT/"binding.json"))
    save("crosscheck.json",result)
    print("coverage",coverage,"new intersections",len(hits),flush=True)
    print("source diagnostics",[(v["blind_id"][:6],v["header_match"],v["abstract_match"],v["forum_vs_catalog_title"],v["forum_vs_catalog_abstract"]) for v in checks if
           (v["header_match"]<75 and v["abstract_match"]<60) or (v["forum_vs_catalog_title"]<75 and v["forum_vs_catalog_abstract"]<65)],flush=True)
    if hits:
        raise ValueError("identity alert, withhold confirmation")
    return result


if __name__=="__main__":
    start()
    if "--references" in sys.argv:extra_refs()
    else:final_check(validate())

