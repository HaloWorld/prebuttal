"""Offline tests for amendment, joins, sampling, wire order and expected cost."""
import json
from datetime import datetime,timezone
from pathlib import Path

import pytest
from . import base as b,sources as s,acquire,enroll,identity,measure,pages,packets
from .. import billing,protocol,layout
from ...stage1.bootstrap import environment

LOCAL=pytest.mark.skipif(not b.LOCK.is_file(),reason="requires private parent seal")
INTRO=[{"id":"I001","text":"We characterize the dependence of the estimator on the sample size."}]


@LOCAL
def test_seal_inheritance():
    plan=b.protected_plan()
    assert b.digest(b.LOCK)=="24e8ace188d1821ef1b63cea3f6dd555ac4c441e827529f0079cfeac328c7c88"
    add=b.get("supplement.lock.json")
    assert add==b.supplement(plan)
    assert add["parent_sha256"]==b.LOCK_HASH
    assert add["promotion_all_required"]==plan["promotion_all_required"] and len(add["promotion_all_required"])==5
    assert add["official_K2"]==b.K2 and sum(b.K2.values())==80
    assert add["policy"]=="V-Smart"
    assert protocol.reference_check()==plan["stage1b_controls"]
    assert plan["development"]["models"]["ridge_a1"]["training_n"]==99
    assert plan["development"]["models"]["ridge_plus_risks_a20"]["alpha"]==20


@pytest.mark.parametrize("aid,ts,first,ok",[
    ("2410.11111v1",b.CUT-2,b.CUT-1,True),("2410.11111v1",b.CUT-1,b.CUT-1,False),
    ("2410.11111v1",b.CUT,b.CUT+1,False),("2411.12345v1",1,b.CUT,False),
    ("2410.12345",1,b.CUT,False),("2410.12345v2",1,b.CUT,False),
    ("2410.12345v1",None,b.CUT,False),("2410.12345v1",1,None,False)])
def test_strict_clock(aid,ts,first,ok):
    assert s.date_ok(aid,ts,first) is ok


def test_pdf_version_and_day():
    ts=int(datetime(2024,10,2,13,tzinfo=timezone.utc).timestamp()*1000)
    aid="2410.10000v1"
    assert pages.stamp("arXiv:2410.10000v1 [cs.AI] 2 Oct 2024",aid,ts)
    assert not pages.stamp("arXiv:2410.10000v2 [cs.AI] 2 Oct 2024",aid,ts)
    assert not pages.stamp("arXiv:2410.10000v1 [cs.AI] 5 Oct 2024",aid,ts)


def make(idx,**changes):
    root=s.ROOT25+"/Submission9"
    item=dict(id=str(idx),forum="A",replyto="A",signatures=[root+"/Reviewer_"+str(idx)],
        invitations=[root+"/-/Official_Review"],cdate=b.DAY-1000+idx,mdate=b.CUT-50,
        content={"strengths":{"value":"Good"},"weaknesses":{"value":"Short"},"rating":{"value":"4: Weak"}})
    item.update(changes)
    ref=dict(id=str(idx),text="Good\nShort",modified_ms=item["mdate"],first_author_reply_ms=None)
    return item,ref


def recover(*records):
    environment()
    return s.recover("A",[v[0] for v in records],[v[1] for v in records],[v[0]["id"] for v in records])


def test_earliest_even_if_edited_and_excluded():
    votes,first,issues=recover(make(1,mdate=b.CUT,tcdate=b.DAY-3000),make(2),make(3))
    assert len(votes)==2 and first==b.DAY-3000 and issues["late_or_invalid_revision"]==1
    assert all(v["score"]==4 for v in votes)


def test_bad_binding_and_duplicate_reviewers():
    n,r=make(1)
    assert not recover((n,dict(r,text="unbound")))[0]
    assert not recover((n,dict(r,first_author_reply_ms=n["mdate"])))[0]
    assert not recover((n,dict(r,modified_ms=n["mdate"]+1)))[0]
    assert not recover((n,r),make(2,signatures=n["signatures"]))[0]
    for attr in [{"forum":"C"},{"replyto":"D"},{"signatures":[]},{"invitations":["Fake/Official_Review"]}]:
        assert not recover(make(1,**attr))[0]


def test_withdrawn_requires_prior_ratings():
    vd=s.ROOT25+"/Withdrawn_Submission"
    v="ICLR 2025 Conference Withdrawn Submission"
    assert s.tier("",vd,v)=="Withdrawn" and s.tier("Reject",vd,v) is None
    assert s.tier("",s.ROOT25+"/Desk_Rejected_Submission",v) is None
    votes=recover(make(1),make(2))[0]
    active={"status":"Active","rating":"3;6"}
    assert s.withdrew_later(active,votes)
    assert not s.withdrew_later(dict(active,rating="3"),votes)
    assert not s.withdrew_later(dict(active,status="Withdraw"),votes)
    assert not s.withdrew_later(active,[votes[0],dict(votes[1],created_ms=b.DAY)])


def test_not_an_alias():
    assert identity.official_aliases({"aliases":["official","1 Introduction","arXiv"]})["aliases"]==["official","arXiv"]


def test_pool_intersection_and_transitive_closure():
    environment()
    def paper(idx,title,roles,**extra):
        return dict({"title":title,"aliases":[],"id":str(idx),"ids":[],"authors":[],
            "abstracts":[],"title_norm":title,"roles":roles,"intro":""},**extra)
    abstract="Synthetic text verifying a derivation and an unrelated set of bounds. "*3
    papers=[paper(1,"Synthetic",[],ids=["forum:k"]),paper(2,"Another",[],ids=["arxiv:X"]),
            paper(3,"Third",[],abstracts=[abstract]),paper(4,"Foreign",["test600-work"],ids=["arxiv:X","forum:k"]),
            paper(5,"Fifth",["ccf_dev120"],abstracts=[abstract])]
    hits=identity.link(papers,3)
    assert hits[0]["pools"]==hits[1]["pools"]==["test600-work"]
    assert hits[2]["pools"]==["ccf_dev120"]


def test_order_and_replacements():
    q=["a","b","c","d"]
    verdicts={k:dict(admitted=k!="a",reasons=[] if k!="a" else ["unreadable_pdf"]) for k in q}
    selected,log=enroll.prefix(q,2,verdicts.get)
    assert selected==["b","c"] and len(log)==3
    del verdicts["b"]
    assert enroll.prefix(q,2,verdicts.get)[0]==[]
    assert enroll.draw({"t":q},{"t":2},"audit")==enroll.draw({"t":q[::-1]},{"t":2},"audit")
    assert enroll.draw({"t":q},{"t":3},"audit")!=enroll.draw({"t":q},{"t":3},"repeat")


def test_ordered_projection_and_rounds():
    row=protocol.projection("k","V1","r1",INTRO[0]["text"])
    data=b.wire(row).encode()
    assert data.index(b'"reservations_zh":')<data.index(b'"judgments":')
    assert data.index(b'"excerpt_ids":')<data.index(b'"reason_zh":')<data.index(b'"half_step_zh":')<data.index(b'"level":')
    for arm in ("claims","B"):
        a,c=[protocol.projection("k",arm,r,INTRO) for r in ("r1","r2")]
        assert a["custom_id"]!=c["custom_id"]
        assert a["body"]["prompt_cache_key"]!=c["body"]["prompt_cache_key"]
        assert protocol.controls(a)==protocol.controls(c)
    assert c["body"]["reasoning"]=={"effort":"medium"} and c["body"]["max_output_tokens"]==5632


def test_vsmart():
    def yes(role,evidence=()):
        return layout.included(dict(role=role,evidence=evidence),"V-Smart")
    assert yes("main") and not yes("reference_only",["table"]) and not yes("appendix")
    for kind in ("embedded_image","vector_graphic","table","ambiguous_vector"):
        assert yes("appendix",[kind])


def test_headings():
    environment()
    def line(s,size):return [1,80,200,96,s,1,size,False]
    lines=[line(s,12) for s in ("1","INTRODUCTION")]+[line("text",10)]*8+[line(s,12) for s in ("2","CONTEXT")]
    assert packets.locate_intro([{"lines":lines,"page":1,"height":700}])==((1,1),(1,10))
    assert packets.locate_intro([{"lines":lines[:-2],"page":1,"height":700}]) is None
    lines[1][4]="INTRODCUTION"
    assert packets.locate_intro([{"lines":lines,"page":1,"height":700}])==((1,1),(1,10))
    lines[0][4]="3"
    assert not packets.locate_intro([{"lines":lines,"page":1,"height":700}])


def test_two_outcome_conventions():
    data=[dict(blind_id=str(i),ratings=[x,x],tier=t) for i,(x,t) in enumerate(
            [(8,"Oral"),(7,"Spotlight"),(6,"Poster"),(1,"Reject"),(9,"Withdrawn")])]
    result=measure.reference(data)
    assert result["A"]["auc_mean"]["value"]==.5
    assert result["B"]["auc_one"]["value"]==1
    assert result["A"]["high_poster"]["pairs"]==2 and result["A"]["oral_poster"]["pairs"]==1
    assert result["A"]["rho_human"]["value"]==pytest.approx(1)


@LOCAL
def test_strict_long_context():
    p=b.protected_plan()
    assert billing.charge(p,"Batch",272000,0)==272000*125
    assert billing.charge(p,"Batch",272001,0)==272001*250
    assert p["development"]["visual_calibration"]["n_native_pdf"]==17


def test_reject_every_model_and_unpinned_get(monkeypatch):
    for url in ("https://api.openai.com/v1/responses","https://arxiv.org/pdf/2401.12345",
                "https://arxiv.org/pdf/2401.12345v2","https://arxiv.org/pdf/2411.12345v1",
                "http://arxiv.org/pdf/2401.12345v1"):
        with pytest.raises(PermissionError):b.check_url(url)
    safe=b.pdf_command("2410.12345v1")
    with pytest.raises(PermissionError):b.guard("socket.connect",())
    with pytest.raises(PermissionError):b.guard("subprocess.Popen",(safe[0],safe))
    monkeypatch.setattr(b,"_NET",True)
    b.guard("subprocess.Popen",(safe[0],safe))
    with pytest.raises(PermissionError):b.guard("subprocess.Popen",(safe[0],safe[:-1]+["--data","payload",safe[-1]]))
    with pytest.raises(PermissionError):b.guard("open",(str(b.LOCK),"w",1))


@LOCAL
def test_candidate_queue_is_disjoint():
    q,records=acquire.pool()
    hits={r["blind_id"]:r for r in b.get("corrected/identity-audit.json")}
    ids=[k for t,g in q.items() for k in g]
    assert len(ids)==len({hits[k]["cluster"] for k in ids})
    assert all(not hits[k]["pools"] and not hits[k]["reason"] and enroll.valid_votes(records[k]) for k in ids)
    assert sum(b.QUOTA.values())*3+2*sum(b.K2.values())==1060



def test_retry_only_transient_downloads():
    from .resume import transient
    assert transient({"ok":False,"events":[{"exit":28,"http":0},{"exit":28,"http":200}]})
    assert not transient({"ok":True,"events":[{"exit":0,"http":200}]})
    assert not transient({"ok":False,"events":[{"exit":22,"http":404}]})


def test_section_level_before_labels_and_contents():
    environment()
    def line(s,size=12,bold=False):
        return [1,100,180,112,s,1,size,bold]
    toc=[line("1",10),line("Introduction",10),line("3",10),line("1.1"),line("Other"),
         line("2",10),line("Setup",10)]
    real=[line("1"),line("INTRODUCTION"),line("paragraph",10),line("continued",10),
          line("2D Mask",6,True),line("Method",8,True),line("2 Institute of Science",12,True),
          line("1.1",10,True),line("Related Work",10,True),line("REFERENCE",7),
          line("2"),line("PRELIMINARIES",9.55)]
    pages=[dict(page=i,lines=x,height=700) for i,x in enumerate((toc,real),1)]
    assert packets.locate_intro(pages)==((2,1),(2,10))


def test_coverage_join_keeps_forum_and_extended_abstracts():
    from .report import merge_coverage
    original={"sample":{"n":2,"forum":1,"arxiv":0,"abstract_or_front":0}}
    extra={"sample":{"n":2,"arxiv":1,"abstract_or_front":1,"title_and_intro":2}}
    assert merge_coverage(original,extra)=={"sample":dict(extra["sample"],forum=1)}
    with pytest.raises(ValueError):
        merge_coverage(original,{"sample":{"n":1}})

