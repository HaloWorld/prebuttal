"""Offline regression tests. Private checks only use signed local study artifacts."""
import gzip
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from . import billing, common as c, inventory, layout, protocol as p, registration
from .masking import name_rule, title_lines
from .replay import labels, patches, POLICIES

LOCAL = pytest.mark.skipif(not c.LOCK.is_file(),reason="private registration unavailable")
INTRO=[{"id":"I001","text":"We show that the proposed synthetic construction satisfies this bound."}]


def test_archived_stage1_source():
    for name in ("protocol.py","experiment.py","common.py"):
        path="evaluation/fulltext_ruler/stage1/"+name
        assert c.sha(subprocess.check_output(["git","show",p.PIN+":"+path],cwd=c.ROOT))==c.digest(c.ROOT/path)


@LOCAL
def test_first_read_registers_after_proposal():
    reg=c.read(c.OUT/"registration.json")
    opened=c.read(c.OUT/"first-open.json")
    assert reg["sha256"]==c.verify_seal()==registration.LOCK_HASH==opened["protocol"]
    assert reg["proposal_sha256"]==registration.PROPOSAL_HASH==c.digest(c.OUT/"experiment-01.md")
    assert reg["created_at"] < opened["utc"] and opened["registration"]==c.digest(c.OUT/"registration.json")
    assert all(c.digest(c.ROOT/k)==v for k,v in c.read(c.LOCK)["files"].items())


@LOCAL
def test_b_and_select_paid_wire_controls():
    spec=c.read(c.LOCK)
    assert p.reference_check()==spec["stage1b_controls"]
    papers,manifest,_=p.archived_data()
    k=papers[0]["blind_id"]
    packet=c.read(c.HISTORY/"packets"/(k+".json"))
    for arm in ("claims","B"):
        raw=gzip.decompress((c.HISTORY/manifest[k+"-"+arm+"-r1"]["path"]).read_bytes())
        ref=json.loads(raw)
        row=p.projection(k,arm,"r1",packet["intro"])
        for field in ("reasoning","model","max_output_tokens","text"):
            assert c.wire(row["body"][field]).encode()==c.wire(ref["body"][field]).encode()
        assert c.wire(row["body"]["input"][0]).encode()==c.wire(ref["body"]["input"][0]).encode()
        assert c.wire(row["body"]["text"]["format"]["schema"]).encode() in raw


def test_prompt_and_risks_order():
    row=p.projection("blind","B","r1",INTRO)
    assert row["body"]["input"][0]["content"]==p.original.GENERAL+"\n"+p.original.RISKS
    assert "Oral" not in p.B_PROMPT and "30%" not in p.B_PROMPT
    assert row["body"]["max_output_tokens"]==5632
    assert row["body"]["reasoning"]=={"effort":"medium"}
    assert row["body"]["model"]=="gpt-6.2-sol"
    schema=c.wire(row["body"]["text"]["format"]["schema"])
    assert schema.index('"dimensions":')<schema.index('"overall":')<schema.index('"risks":')
    assert p.projection("blind","claims","r1",INTRO)["body"]["max_output_tokens"]==1280


def test_v1_evidence_precedes_judgments():
    row=p.projection("x","V1","r1",INTRO[0]["text"])
    b=c.wire(row).encode()
    assert b.index(b'"reservations_zh":')<b.index(b'"judgments":')
    assert b.index(b'"excerpt_ids":')<b.index(b'"reason_zh":')<b.index(b'"half_step_zh":')<b.index(b'"level":')
    assert b!=p.arm_wire(row).encode()
    assert row["body"]["max_output_tokens"]==4000
    with pytest.raises(ValueError):
        p.projection("x","V1","r2",INTRO[0]["text"])


def test_v1_rejects_wrong_order_cache(tmp_path,monkeypatch):
    row=p.ordered_v1("An artificial introduction with an explicit technical claim.")
    path=tmp_path/"answers"/row["custom_id"]/"receipt.json"
    path.parent.mkdir(parents=True)
    path.write_text(c.wire({"model":row["body"]["model"]}))
    monkeypatch.setattr(billing.storage,"cache_dir",lambda:tmp_path)
    monkeypatch.setattr(billing.reader,"checked_answer",lambda *_:{"judgments":{},"reservations_zh":[]})
    assert billing.v1_state(row)=="order_or_model_mismatch"


def test_independent_replicas():
    for arm in ("B","claims"):
        x,y=[p.projection("blind",arm,r,INTRO) for r in ("r1","r2")]
        assert x["custom_id"]!=y["custom_id"]
        assert x["body"]["prompt_cache_key"]!=y["body"]["prompt_cache_key"]
        assert p.controls(x)==p.controls(y)


@LOCAL
def test_slots_fixed_o200k_width():
    enc=billing.tokenizer()
    counts={len(enc.encode_ordinary(c.wire(p.projection("blind","B","r1",INTRO,
                slots=[f"{i:02}","00","00"])["body"]))) for i in range(100)}
    assert len(counts)==1


@LOCAL
def test_development_coefficients_are_reproducible_with_vault_blocked(monkeypatch):
    orig=Path.open
    def dev_only(path,*args,**kwargs):
        assert not path.is_relative_to(c.VAULT)
        assert not path.is_relative_to(c.OUT) or path==c.LOCK
        return orig(path,*args,**kwargs)
    monkeypatch.setattr(Path,"open",dev_only)
    frozen=c.read(c.LOCK)["development"]
    replay=p.development()
    assert replay["training_sha256"]==frozen["training_sha256"]
    for name,n,alpha in (("ridge_a1",7,1),("ridge_plus_risks_a20",11,20)):
        fit=replay["models"][name]
        assert fit["training_n"]==99 and len(fit["columns"])==n and fit["alpha"]==alpha
        for k in ("beta","center","scale","intercept"):
            assert fit[k]==pytest.approx(frozen["models"][name][k],rel=1e-12,abs=1e-12)
    assert replay["visual_calibration"]==frozen["visual_calibration"]
    assert replay["visual_calibration"]["n_native_pdf"]==17


@LOCAL
def test_frozen_gates_and_rates():
    spec=c.read(c.LOCK)
    assert len(spec["promotion_all_required"])==5
    assert spec["scoring"]["secondary"]["comp_num"]==dict(none=0,minor=1,major=2,uncertain=1)
    assert spec["scoring"]["secondary"]["value_weighted_comp"]["weights"]==[2,1.5,.5,1,1,1.5,1]
    assert spec["budget"]["rates_usd_per_million_max_input_and_output"]==p.rates()
    assert not spec["budget"]["stage3b_authorized"]
    assert spec["enrollment"]["policy_chosen"] is None


def test_family_forum_title_and_hash():
    base={"title":"Γ—model", "ids":["forum:F1"],"family":"F","pdf_sha256":"100","introduction_sha256":"200"}
    assert inventory.intersect(base,{"title":"γ model!"})==["title"]
    assert inventory.intersect(base,{"title":"Other","aliases":["Γ model"]})==["title"]
    assert inventory.intersect(base,{"title":"Other","ids":["forum:F1"]})==["forum"]
    for f in ("family","pdf_sha256","introduction_sha256"):
        assert inventory.intersect(base,{"title":"Other",f:base[f]})==[f]
    assert inventory.intersect({"title":"","family":None},{"title":"","family":None})==[]


def test_forum_alias_and_arxiv_version():
    urls=["https://openreview.net/forum?id=X","https://arxiv.org/pdf/2001.01234v3.pdf"]
    assert inventory.identifiers(urls)=={"forum:X","arxiv:2001.01234"}


@LOCAL
def test_observed_joins_and_missing_labels():
    rows=c.read(c.OUT/"identity-audit.json")
    info=c.read(c.OUT/"inventory.json")
    assert len(rows)==len({p["family"] for p in rows})==600
    assert not any(p["matches"] or p["quarantine"] for p in rows)
    assert [info["reference_coverage"][k]["papers"] for k in inventory.ROLES]==[117,72,200,200]
    assert info["n_bound_ratings_ge2"]==info["n_within_edition_decision_pairs"]==0
    assert all(v is None for v in info["metrics"].values())
    assert sum(r["published"] for r in info["venue_year_table"])==600


def test_cost_only_draw_is_reproducible():
    rows=[{"year":year,"rank":rank,"blind_id":f"{year}/{rank}/{i}"}
          for year in (2023,2024,2025) for rank in inventory.RANKS for i in range(50)]
    keys=inventory.proportional(rows,100,billing.TAG)
    assert keys==inventory.proportional(rows[::-1],100,billing.TAG)
    assert len(set(keys))==100
    assert {n for y in billing.allocation(rows,keys).values() for n in y.values()}=={8,9}
    assert len(inventory.proportional(rows,24,"image-audit-v1"))==24


def page(n, texts, evidence=()):
    return {"role":"main","page":n,"width":600,"height":790,"evidence":evidence,
            "lines":[[40,156+i*16,338,169+i*16,s,i,11,True] for i,s in enumerate(texts)]}


def test_mixed_page_main_and_appendix_reentry():
    ps=[page(1,["Abstract","Main results"]),page(2,["Conclusion","References","[1] Work 2022."]),
        page(3,["[2] Work 2021."]),page(4,["A","Proofs of Section 2","Equation"]),
        page(5,["Table 3"],["table"]),page(6,["A plot"],["vector_graphic"]),
        page(7,["Scan"],["embedded_image"])]
    layout.classify(ps)
    assert ps[1]["mixed"] and ps[2]["role"]=="reference_only"
    assert [[x["page"] for x in ps if layout.included(x,s)] for s in POLICIES]==[
        [1,2,4,5,6,7],[1,2,5,6,7],[1,2]]
    with pytest.raises(ValueError):
        layout.included(ps[0],"V-None")


def test_appendix_before_bibliography_and_contents():
    pages=[page(1,["Abstract","References"]),page(2,["Appendix A","Derivations"]),
           page(3,["Another line"]),page(4,["REFERENCES","[2] Work 2021."])]
    layout.classify(pages)
    assert [p["role"] for p in pages]==["main","main","main","reference_only"]


def test_image_features():
    class P:
        class rect:
            width=600
            height=790
        def get_image_info(self):
            return [{"width":100,"height":100,"bbox":[1,1,200,200]}]
        def get_cdrawings(self):
            return [dict(rect=(1,1,100,50),items=[("c",)],type="s")]
    features=layout.visual_features(P(),page(1,["Table 2. Results"])["lines"])
    assert set(features["evidence"])=={"embedded_image","table","caption","vector_graphic"}
    assert patches([17,32])==4


def test_identical_scientific_text_across_visual_policies():
    ps=[page(1,["Abstract"]),page(2,["Appendix A"])]
    ps[1]["role"]="appendix"
    blocks=[]
    for pg in ps:
        pg.update(size=[20,32],sha256="demo")
        blocks.append({"id":f"B{pg['page']:04}","page":pg["page"],"text":"scientific evidence",
                       "figures":[{"size":pg["size"],"sha256":pg["sha256"]}]})
    parts=[billing.material({"blocks":blocks,"pages":ps},s) for s in POLICIES]
    assert len({v[0][0]["text"] for v in parts})==1
    assert [len(v[1]) for v in parts]==[2,1,1]
    assert "image_url" not in c.wire(parts)


def test_figure_and_quote_diagnostics():
    assert labels("Table 3") & labels("Tab. 3 in the supplement")
    anchor={"block_id":"B0001","quote":"A claim"}
    assert not p.original.quote_valid({"B0001":"A\n claim"},anchor)
    assert p.original.quote_valid({"B0001":"A claim","B0002":"A claim"},anchor)
    assert not p.original.quote_valid({"B0001":"A claim A claim"},anchor)


def test_masked_name_across_lines_and_title():
    assert name_rule(["Synthetic Person"]).search("Synthetic\nPerson")
    assert title_lines(["A study of","Synthetic Inputs","Abstract"],"astudyofsyntheticinputs")=={0,1}


@LOCAL
def test_long_rate_and_per_request_reserve():
    plan=c.read(c.LOCK)
    assert billing.charge(plan,"Batch",272000,1)==272000*125+500
    assert billing.charge(plan,"Batch",272001,1)==272001*250+750
    assert billing.charge(plan,"Sync",272001,1)==272001*500+1500
    a=billing.estimate(plan,"B",271990,[])
    assert not a["expected"]["long"] and a["reserve"]["long"] and a["reserve"]["output"]==5632
    assert a["reserve"]["input"]==271990+512
    with pytest.raises(ValueError):
        billing.charge(plan,"Sync",-1,10)


def test_guard_rejects_network_and_external_writes(monkeypatch):
    monkeypatch.setattr(c,"_SEALED",True)
    cases=[("socket.connect",()),("socket.getaddrinfo",()),("socket.sendto",()),
           ("subprocess.Popen",("curl",)),("open",(str(c.LOCK),"w",os.O_WRONLY)),
           ("open",(str(c.ROOT/"prebuttal"/"reader.py"),"w",os.O_WRONLY)),
           ("os.scandir",(str(c.VAULT),)),("os.listdir",(str(c.LOCAL/"benchmark-pdfs"),))]
    for event,args in cases:
        with pytest.raises(PermissionError):
            c.guard(event,args)


def test_marginal_stamp_is_not_a_vertical_axis_label(monkeypatch):
    from . import masking
    class View:
        @staticmethod
        def mask_text(s):
            return s
    monkeypatch.setattr(masking,"original_reader",lambda:(View,None))
    cleaner=masking.Privacy({"authors":[],"title":"Synthetic example for a vertical label"})
    pg=page(1,[])
    pg.update(lines=[[11,100,22,280,"Publisher mark",0,10,False],
                     [240,120,256,265,"Response time (ms)",1,10,False]],
              regions=["main","main"],top=0)
    chunks,boxes,_=cleaner.native(pg)
    assert len(boxes)==1 and chunks==["Response time (ms)"]


def test_rescan_cannot_clear_material_identity(tmp_path,monkeypatch):
    from . import admission
    monkeypatch.setattr(admission,"OUT",tmp_path)
    cache=tmp_path/"audit"/"rescan"
    cache.mkdir(parents=True)
    raw=cache/"v.json"
    raw.write_text("[]")
    flag="body_author_name"
    (cache/"v-review.json").write_text(c.wire(dict(packet_sha256="test",rescan_sha256=c.digest(raw),
                                               finding="inspected",observed_leaks=0,resolved=[flag])))
    with pytest.raises(ValueError,match="invalid clearance"):
        admission.resolve_optical("v",{"pages":[]},{"packet_sha256":"test"},[flag])


def test_no_substitution_of_ccf_for_decision_labels():
    from . import admission
    fake={"n_bound_ratings_ge2":0,"rejected":1,"known_presentation_tier":0}
    with pytest.raises(ValueError,match="human baselines"):
        admission.human_tables(fake,[])
    a={"introduction":"An abstract.","blocks":[{"text":"This paper was accepted for publication."}]}
    assert "independent_status" in admission.scan(a)


def test_publication_footnote_survives_url_mask_only():
    from . import admission,masking
    line="* Version of Record (Proceedings), [URL]"
    assert masking.DISCLOSURE.search(line)
    assert "independent_status" in admission.scan({"introduction":line,"blocks":[]})
    for imprint in ("Paper published under CC license", "Authors reserve their rights to disseminate",
                    "Since the conference publication of this paper", "(CC-BY 4.0) license."):
        assert masking.DISCLOSURE.search(imprint)
    assert not masking.DISCLOSURE.search("The proposed record linkage method uses a frozen numerical rule.")
    assert masking.IMPRINT.search("Authors may use personal and corporate Web sites.")
    assert masking.IMPRINT.search("You must attribute the original work to the venue.")


@LOCAL
def test_additive_budget_uses_three_independent_scenarios():
    plan=c.read(c.LOCK)
    rows=[dict(blind_id=f"synthetic-{ix}",custom_id=f"{ix}-{arm}-{rep}",arm=arm,rep=rep,
               **billing.estimate(plan,arm,1800,[[1200,1660]] if arm=="B" else []))
          for ix in range(100) for rep in ("r1","r2") for arm in ("B","claims","V1")
          if arm!="V1" or rep=="r1"]
    result=billing.summarize(rows,100)
    assert result["design"]["requests"]==500
    assert result["design"]["expected"]["Sync_usd"]==2*result["design"]["expected"]["Batch_usd"]
    assert result["first_read_claims_and_B"]["requests"]==200
    assert result["design"]["stress"]["Batch_usd"]>result["design"]["reserve"]["Batch_usd"]
    with pytest.raises(ValueError):
        billing.summarize(rows+[rows[-1]],100)
