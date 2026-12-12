"""Network-free checks of the confirmation controls."""
from copy import deepcopy
import json
import pytest
from . import base as b, preflight as pre, answers as a


def test_inherited_seals_and_canary():
    co=b.verify()
    assert len(b.PINS)==3
    keys=b.canary(co)
    assert len(set(keys))==10
    assert all(len(set(q)&set(keys))==2 for q in co["tier_ids"].values())
    assert len(co["repeat_ids"])==80


def test_fuse():
    assert b.fuse([0]*1059+["64.99999999"])<b.CAP
    for values in ([0]*1059+["65"],[0]*1059+["65.01"],[0]*1059,[0]*1059+["-1"]):
        with pytest.raises(ValueError):b.fuse(values)


def test_rates():
    assert b.upper(272000,"B")==b.D("0.36816")
    assert b.upper(272001,"B")==b.D("0.7222425")
    for x in [0,-1,None,True]:
        with pytest.raises(ValueError):b.upper(x,"B")


def demo():
    return [dict(arm=arm,rep="r1",blind_id=i,state="scored",schema=True,order=True,transport="completed",
        audit={"exact":11,"folded":11,"quotes":11}) for arm in ("B","V1") for i in range(10)]


def test_canary_stops():
    rows=demo()
    assert a.canary_gate(rows)["pass"]
    for i,field,value in [(0,"schema",False),(10,"order",False),(0,"order",False),(15,"transport","incomplete")]:
        copy=deepcopy(rows)
        copy[i][field]=value
        assert not a.canary_gate(copy)["pass"]
    for r in rows[:3]:r["state"]="recognized"
    assert a.canary_gate(rows)["pass"]
    rows[3]["state"]="recognized"
    assert not a.canary_gate(rows)["pass"]


def test_canary_raw_and_folded():
    x=demo()
    x[0]["audit"]["exact"]=6
    assert a.canary_gate(x)["pass"]
    x[0]["audit"]["exact"]=5
    assert not a.canary_gate(x)["pass"]
    x[0]["audit"].update(exact=11,folded=5)
    assert not a.canary_gate(x)["pass"]


def test_no_nfkc_or_double_hit():
    blocks={"q":"a \nb   ﬁlm. other other"}
    assert a.folded(blocks,"q","a b ﬁlm")
    assert not a.folded(blocks,"q","a b film")
    assert not a.folded(blocks,"q","other")
    assert not a.folded(blocks,"x","a b")


def test_strict_order_read_from_original_text():
    text='{"judgments":1,"reservations_zh":2}'
    assert list(a.parse_output(text))[0]=="judgments"
    with pytest.raises(ValueError):a.parse_output('{"x":0,"x":2}')


@pytest.mark.skipif(not b.path("plan.json").is_file(),reason="requires local dry-run")
def test_partition_and_wire():
    co=b.verify()
    p,ms=pre.manifests(co)
    assert max(p["sizes"].values())<=140000000
    assert len(p["groups"]["claims"])==380
    assert len(p["groups"]["V1"])==290
    assert len(p["groups"]["canary"])==20
    assert all(not x["bound"] for x in ms.values())
    k=co["repeat_ids"][0]
    pk=b.packet(k)
    for rep in ("r1","r2"):
        for arm in ("claims","B"):
            item=ms[f"{k}-{arm}-{rep}"]
            raw=pre.load(item)
            assert raw==pre.build(pk,item)
            row=json.loads(raw)
            assert row["body"]["prompt_cache_key"]=="fulltext3-"+row["custom_id"]
            if arm=="B":
                assert raw.count(b"data:image/jpeg;base64,")==item["images"]
                assert b'"dimensions"' in raw and raw.index(b'"dimensions"')<raw.index(b'"risks"')
    v=b.frozen.ordered_v1(pk["introduction"])
    assert b.wire(v)+"\n"==pre.load(ms[v["custom_id"]]).decode()
    assert v["body"]["max_output_tokens"]==4000
    assert list(v["body"]["text"]["format"]["schema"]["properties"]).index("reservations_zh")<list(
        v["body"]["text"]["format"]["schema"]["properties"]).index("judgments")


from . import dispatch as d


def test_official_usage_both_prices():
    for n in [272000,272001]:
        u={"input_tokens":n,"output_tokens":4000,"input_tokens_details":{"cached_tokens":0,"cache_write_tokens":n}}
        cost,sync=d.charge(u)
        assert cost==b.upper(n,"V1") and sync==2*cost
        u["input_tokens_details"]["cached_tokens"]=1
        with pytest.raises(ValueError):d.charge(u)


def test_full_ledger_no_discount_for_unresolved():
    ledger={i:dict(spent=None,reserved="0.06") for i in range(1060)}
    assert b.D(d.safe_reserve(ledger)["exposure"])==b.D('63.60')
    ledger[0]["reserved"]="1.46"
    with pytest.raises(ValueError):d.safe_reserve(ledger)
    ledger[0]["spent"]="0.01"
    assert b.D(d.safe_reserve(ledger)["exposure"])==b.D("63.55")


def test_no_placeholder_or_double_submission():
    with pytest.raises(ValueError):d.group_data(["a"],{"a":{"arm":"B","bound":False}})
    with pytest.raises(ValueError):d.group_data(["a","a"],{})


def test_ambiguous_create_not_retried(monkeypatch):
    state=dict(sha256="ABC",file_id="one")
    def fake(rows):
        monkeypatch.setattr(d,"fetch",lambda *args:dict(data=rows,has_more=False))
    item=dict(metadata=dict(exam3b_sha256="ABC"),id="job",input_file_id="one")
    fake([])
    with pytest.raises(ValueError):d.lookup(state)
    fake([item,item])
    with pytest.raises(ValueError):d.lookup(state)
    fake([item])
    assert d.lookup(state)=="job"


def test_untrusted_claim_binding():
    cat=[{"slot":"01"},{"slot":"02"}]
    answer=dict(status="scored",slots=dict(first="01",second="00",third="00"))
    assert b.orig.resolve_slots(answer,cat)==["01","00","00"]
    answer["slots"]["third"]="02"
    with pytest.raises(ValueError):b.orig.resolve_slots(answer,cat)
    answer["slots"].update(first="00",third="00")
    answer["status"]="recognized"
    assert b.orig.resolve_slots(answer,cat) is None


from . import independent,metrics,reconcile,report,finalize
from ...stage1 import evaluation as original_eval


def test_jump_exact_limit_and_icc():
    assert metrics.cp_upper(0,80)==pytest.approx(1-.05**(1/80))
    assert metrics.cp_upper(0,64)<.05<metrics.cp_upper(1,80)
    assert metrics.icc([1,2,4],[1,2,4])==pytest.approx(1)
    assert metrics.gate_result([True,None])=="Conditional"
    assert metrics.gate_result([None,False])=="Fail"


def test_withdrawal_pairs_and_missing_auc():
    g=[dict(blind_id=k,tier=t,ratings=[1,2]) for k,t in enumerate(["Poster","Reject","Withdrawn"])]
    m=metrics.estimates(g,{0:8,1:2})
    assert m["auc"]["value"]==1 and m["bounds"]["lower"]==.5 and m["bounds"]["upper"]==1.
    m=metrics.estimates(g,{0:8,1:2,2:10})
    assert m["auc"]["value"]==.5


def test_fold_no_target_leak():
    g=[dict(edition="ICLR-2025",tier="Reject" if i%2 else "Poster",ratings=[i%5+1]*2,
            blind_id=str(i),family=str(i),type="unknown") for i in range(20)]
    x={str(i):[float(i%7)] for i in range(20)}
    a,b2,p=original_eval.oof(g,x,x)
    assert a==b2 and all(not set(s["train_ids"])&set(s["held_out_ids"]) for s in p.values())
    g[0]["ratings"]=[10,10]
    assert a["0"]==original_eval.oof(g,x,x)[0]["0"]


def test_folded_quote_gate_includes_r2():
    z=demo()
    for r in z[:10]:
        r["audit"].update(locations={"main":11},strict=True,all_exact=True)
    z[0]["rep"]="r2"
    z[0]["audit"].update(folded=0,strict=False)
    assert metrics.quote_stats(z[:10])["folded"]["fraction"]==.90


def test_synthetic_end_to_end_evaluation():
    """Fabricated inputs only. Exercise both populations and every registered readout."""
    import random
    rng=random.Random(15)
    g=[]
    answers={}
    receipts={}
    for t,tier in enumerate(b.QUOTA):
        for j in range(10):
            k=f"test-{t}-{j}"
            g.append(dict(blind_id=k,edition="ICLR-2025",tier=tier,k2=j<6,ratings=[8-t,9-t,j+1]))
            for rep in (["r1","r2"] if j<6 else ["r1"]):
                for arm in ["claims","B"]+(["V1"] if rep=="r1" else []):
                    cid=f"{k}-{arm}-{rep}"
                    z=dict(dimensions={n:dict(score=rng.randint(2,10)) for n in b.orig.DIMS},
                        risks={n:dict(level=rng.choice(["minor","major","none","uncertain"])) for n in b.orig.AXES},
                        overall=rng.randint(1,10))
                    doc=dict(arm=arm,rep=rep,blind_id=k,state="scored",transport="completed")
                    answers[cid]=dict(doc,score=z if arm=="B" else rng.randint(2,18),audit=dict(
                        quotes=11,exact=10,folded=11,strict=True,all_exact=True,locations={"main":11}))
                    receipts[cid]=dict(doc,usage=dict(input_tokens=10,output_tokens=8),batch="0.04",sync="0.08",
                        counted_input=10,seconds=5.)
    old={t:dict(n=5,means={d:4 for d in b.orig.DIMS}) for t in ("Poster","Reject")}
    ev=dict(human=metrics.reference(g),historical_13=old)
    for name,group in [("A",g),("B",g[:40])]:
        res=metrics.evaluate(group,answers)
        bill=reconcile.by_cohort(group,receipts)
        res["billing"]=bill
        res["gates"]=metrics.gates(res,ev["human"][name],bill)
        independent.verify_features(group,res,answers)
        x={k:s["equal"] for k,s in res["predictions"]["r1"].items()}
        y=res["predictions"]["V1"]
        alternate=independent.metrics(group,x)
        for field,v in alternate.items():independent.close(v,res["scores"]["equal"][field]["value"])
        independent.verify_bootstrap(group,x,y,res["paired"]["equal"])
        assert res["stability"]["equal"]["n"]==len(group)*6//10
        assert res["gates"]["rows"][3]["state"]=="Pass"
        ev[name]=res
    fake=dict(all=ev["A"]["billing"]["all"],jobs={},unresolved=0,canary=dict(
        exact=105,quotes=110,B_recognized=0,order_passed={"B":10,"V1":10}),
        spent_batch_usd="0",preflight_ceiling="0",after_binding="0")
    s=finalize.summary(ev,fake,dict(receipts=0,metric_tables=22,verified_quotes=0,official_batch_aggregate_checks=0),
                  dict(passed=1,groups={"product":1}))
    md=report.render(ev,s,fake)
    assert "oof_ridge_plus_risks_a20" in md and "口径 B" in md
    assert json.loads(b.wire(ev))["A"]["n"]==50


def test_v1_original_text_enters_product_gate_without_package_symbol_shadowing():
    from prebuttal.model import INTRO
    intro="With a matched budget we find that the new test is more precise."
    item=dict(excerpt_ids=[1],reason_zh="给出范围和结果。",half_step_zh="",level=2)
    ans=dict(main_claim_zh="预算相同时精度更高。",listed_order_tiebreak=False,
        recognized=False,unusable=False,exclusion_reason_zh="",
        reservations_zh={d:"适用范围有限。" for d in INTRO},judgments={d:item for d in INTRO},
        support_roles={"scope":[1],"results":[1]},revisions={d:"给出预算。" for d in INTRO},paper_type="resource")
    meta=dict(arm="V1",rep="r1",blind_id="synthetic")
    rec=dict(transport="completed",http_status=200,original_text=b.wire(ans))
    r=a.assess(rec,meta,dict(introduction=intro))
    assert r["order"] and r["schema"] and r["score"]==8 and r["state"]=="scored"
    ans["reservations_zh"]=ans.pop("reservations_zh")
    rec["original_text"]=b.wire(ans)
    assert a.assess(rec,meta,dict(introduction=intro))["state"]=="invalid_order"

