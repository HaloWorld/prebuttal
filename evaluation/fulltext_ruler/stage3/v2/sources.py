"""Reconstruct pre-response votes independently of any published means or post-response ratings."""
from __future__ import annotations

from collections import Counter,defaultdict
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
import gzip
import json
from pathlib import Path
import re
import subprocess
from .base import (ACTIVE,CUT,DAY,DEV,FINAL,JER,LOCAL,LOCK,OUT,QUOTA,REFS,REG,
                   UKP,digest,get,key,read,save,sha,start,wire)

ROOT25="ICLR.cc/2025/Conference"
AID=re.compile(r"\d{4}\.\d{4,5}v1")
TIERS={"Accept ("+name+")":name for name in list(QUOTA)[:3]}


def tier(decision,venueid,venue):
    if venueid==ROOT25 and decision in TIERS and venue=="ICLR 2025 "+TIERS[decision]:
        return TIERS[decision]
    if decision=="Reject" and venueid==ROOT25+"/Rejected_Submission" and venue=="Submitted to ICLR 2025":
        return "Reject"
    if not decision and venueid==ROOT25+"/Withdrawn_Submission" and venue=="ICLR 2025 Conference Withdrawn Submission":
        return "Withdrawn"
    return None


def date_ok(aid,ts,first):
    return bool(isinstance(aid,str) and AID.fullmatch(aid) and aid[:4]<="2410" and
                type(ts) is int and type(first) is int and 0<ts<min(first,CUT))


def official(n,forum):
    if not n or n.get("forum")!=forum or n.get("replyto")!=forum or not n.get("id"):
        return False
    invitations=n.get("invitations") or [n.get("invitation","")]
    return any(re.fullmatch(r"ICLR\.cc/2025/Conference/Submission\d+/-/Official_Review",i) for i in invitations)


def created(n):
    return min((x for x in (n.get("tcdate"),n.get("cdate")) if type(x) is int and x>0),default=None)


def recover(forum,raw,early,ids):
    from ...human import exact_note
    clocks={}
    notes=defaultdict(list)
    flags=Counter()
    for n in raw:
        if not official(n,forum):
            flags["wrong_forum_reply_invitation"]+=1
            continue
        notes[n["id"]].append(n)
        stamp=created(n)
        if not stamp:
            return [],None,{"missing_creation":1}
        clocks[n["id"]]=min(stamp,clocks.get(n["id"],stamp))
    # Include later-edited ballots in the cutoff. The second snapshot must
    # independently account for every review ID, not just retained ballots.
    if not clocks or set(ids)!=set(clocks):
        return [],None,{"missing_or_conflicting_review_ids":1}
    first=min(clocks.values())
    refs={r["id"]:r for r in early}
    if len(refs)!=len(early):
        return [],first,{"duplicate_early_binding":1}
    kept=defaultdict(list)
    for note,variants in notes.items():
        n=variants[0]
        if any(other!=n for other in variants[1:]):
            flags["conflicting_note"]+=1
            continue
        m=n.get("mdate")
        if not isinstance(m,int) or m>=CUT or not clocks[note]<=m:
            flags["late_or_invalid_revision"]+=1
            continue
        if note not in refs:
            flags["no_early_binding"]+=1
            continue
        ref=refs[note]
        binding={**ref,"forum":forum,"text_sha256":sha(ref["text"].encode())}
        result=exact_note(n,binding,"ICLR-2025")
        if not result or result[1] is None or not ref["text"].strip():
            flags["invalid_binding_or_grade"]+=1
            continue
        signer,score=result
        inv=next(x for x in n["invitations"] if x.endswith("/Official_Review"))
        if not signer.startswith(inv.split("/-/")[0]+"/Reviewer_"):
            flags["signature"]+=1
            continue
        kept[signer].append(dict(note_sha256=sha(note.encode()),signer_sha256=sha(signer.encode()),
            created_ms=clocks[note],modified_ms=m,score=score,prose_sha256=binding["text_sha256"],
            raw_sha256=sha(wire(n).encode()),first_response_ms=ref.get("first_author_reply_ms")))
    votes=[]
    for group in kept.values():
        if len(group)==1:
            votes.extend(group)
        else:
            flags["nonunique_signer"]+=len(group)
    return sorted(votes,key=lambda v:v["note_sha256"]),first,dict(flags)


def withdrew_later(snap,votes):
    if not snap or snap["status"]!="Active":
        return False
    entries=[s for s in str(snap.get("rating","")).split(";") if re.fullmatch(r"(?:10|[1-9])(?:\.0+)?",s)]
    return len(entries)>=2 and sum(v["created_ms"]<DAY for v in votes)>=2


def zrows(path):
    with subprocess.Popen(["zstd","-qdc",str(path)],stdout=subprocess.PIPE) as proc:
        for raw in proc.stdout:
            yield json.loads(raw)
        if proc.wait():
            raise ValueError("invalid identity snapshot")


def registry(identifiers):
    import pyarrow as pa
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    keys=pa.array(sorted(identifiers))
    rows={}
    n=0
    for meta in read(REG/"files.json"):
        path=REG/Path(meta["path"]).name
        if digest(path)!=meta["lfs"]["oid"]:
            raise ValueError("arXiv snapshot changed")
        cols=["id","versions","title","abstract","authors_parsed"]
        for batch in pq.ParquetFile(path).iter_batches(32768,columns=cols):
            n+=len(batch)
            for row in batch.filter(pc.is_in(batch.column(0),value_set=keys)).to_pylist():
                v=[s for s in row["versions"] if s["version"]=="v1"]
                if len(v)!=1:
                    continue
                ts=parsedate_to_datetime(v[0]["created"])
                if ts.tzinfo is None:
                    continue
                obj={"ms":int(ts.timestamp()*1000),"registered_v1":v[0]["created"],"title":row["title"],
                     "abstract":row["abstract"],"authors":[" ".join(s for s in a[1:2]+a[:1] if s).strip()
                     for a in row["authors_parsed"] or [] if a]}
                if row["id"] in rows and obj["ms"]!=rows[row["id"]]["ms"]:
                    raise ValueError("ambiguous v1 timestamp")
                rows[row["id"]]=obj
    if n!=3224635:
        raise ValueError("unexpected registry coverage")
    return rows


def extract_intro(raw):
    m=re.search(r"(?im)^#{1,5}\s*(?:[1I]\.?\s*)?introduction\s*$",raw)
    if not m:
        return ""
    return re.split(r"(?m)^#{1,3}\s+",raw[m.end():],1)[0][:18000]


def collect():
    import pyarrow.parquet as pq
    if digest(JER)!=read(LOCAL/"sol-v2-study-release/confirmation-human-sources.json")["ICLR-2025"]["local_sha256"]:
        raise ValueError("jer25 pin mismatch")
    active={r["id"]:r for r in zrows(ACTIVE)}
    final={r["id"]:r for r in zrows(FINAL)}
    early=read(REFS)
    official_by_forum=defaultdict(list)
    note_issues=Counter()
    for batch in pq.ParquetFile(JER).iter_batches(256):
        for r in batch.to_pylist():
            n=json.loads(r["api_raw_review"])
            if not n:
                note_issues["empty"]+=1
            else:
                official_by_forum[r["paper_id"]].append(n)
    pool=[]
    stages=defaultdict(Counter)
    excluded=[]
    known=set()
    counts=Counter()
    mapping={}
    for b in pq.ParquetFile(UKP).iter_batches(128,columns=["paper_id","decision","metadata","arxiv_id","title","reviews","markdown"]):
        for u in b.to_pylist():
            forum=u["paper_id"]
            if forum in known:
                raise ValueError("duplicate ukp forum")
            known.add(forum)
            md=u["metadata"]
            aid=u["arxiv_id"]
            k=key(forum)
            t=tier(u["decision"]["decision"],md["venueid"],md["venue"])
            existing=final.get(forum,{})
            binding=dict(blind_id=k,tier=t)
            def fail(why):
                excluded.append(dict(binding,reason=why))
                counts[why]+=1
            if not t:
                fail("desk_reject" if "Desk" in md["venueid"] else "conflicting_outcome")
                continue
            stages["official"][t]+=1
            if not aid or not AID.fullmatch(aid) or aid[:4]>"2410":
                fail("not_explicit_v1_through_2410")
                continue
            mapping[forum]=aid
            stages["explicit_v1"][t]+=1
            votes,first,issues=recover(forum,official_by_forum[forum],early.get(forum,[]),[x["id"] for x in u["reviews"]])
            note_issues.update(issues)
            if len(votes)<2:
                fail("fewer_than_two_verified_notes")
                continue
            stages["two_votes"][t]+=1
            if t=="Withdrawn" and not withdrew_later(active.get(forum),votes):
                fail("no_positive_post_review_withdrawal_witness")
                continue
            if existing.get("status")!={"Withdrawn":"Withdraw"}.get(t,t):
                fail("final_status_conflict")
                continue
            stages["outcome_bound"][t]+=1
            mm=u["markdown"]["metadata"]
            pool.append(dict(binding,forum=forum,arxiv_id=aid,title=u["title"],authors=existing["author"].split(";"),
                aliases=[existing["title"],mm.get("title") or ""],abstract=existing["abstract"],
                intro=extract_intro(u["markdown"]["content"]),first_ms=first,votes=votes,review_ids=len(u["reviews"]),
                withdrawal_witness={"snapshot":"2024-11-12","state":"Active","n_ratings":len(str(active[forum]["rating"]).split(";")),
                    "final":"Withdraw"} if t=="Withdrawn" else None))
    print("source stages",dict(stages),dict(note_issues),flush=True)
    from .identity import reference
    prior=reference(mapping)
    ids={r['arxiv_id'][:-2] for r in pool}
    ids.update(x[6:] for p in prior for x in p["ids"] if x.startswith("arxiv:"))
    arxiv=registry(ids)
    for p in prior:
        for x in p["ids"]:
            if x.startswith("arxiv:") and (doc:=arxiv.get(x[6:])):
                p["aliases"].append(doc["title"])
                p["abstracts"].append(doc["abstract"])
    before=[]
    for p in pool:
        aid=p["arxiv_id"]
        doc=arxiv.get(aid[:-2])
        if not doc or not date_ok(aid,doc["ms"],p["first_ms"]):
            reason="missing_v1_metadata" if not doc else "v1_not_strictly_before_first_review"
            excluded.append(dict(blind_id=p["blind_id"],tier=p["tier"],reason=reason))
            counts[reason]+=1
            continue
        p.update(submitted_ms=doc["ms"],v1_registered=doc["registered_v1"])
        p["aliases"].append(doc["title"])
        p["authors"]=sorted(set(p["authors"]+doc["authors"]))
        p["abstracts"]=[p.pop("abstract"),doc["abstract"]]
        stages["chronology"][p["tier"]]+=1
        before.append(p)
    if len(before)+len(excluded)!=len(known):
        raise ValueError("source accounting")
    info=dict(ukp=len(known),jer25=pq.ParquetFile(JER).metadata.num_rows,stages=dict(stages),
              dropped=dict(counts),note_diagnostics=dict(note_issues))
    print("chronology",stages["chronology"],dict(counts),flush=True)
    for name,obj in [("private/eligible.json.gz",before),("private/reference.json.gz",prior),
                     ("source-rejections.json",excluded),("funnel.json",info)]:
        save(name,obj,freeze=True)


if __name__=="__main__":
    start()
    collect()

