"""Validate original response text before any sorting or projection."""
from types import SimpleNamespace
from collections import Counter
from jsonschema import Draft202012Validator
from prebuttal import source
from prebuttal.review import intro_result, Evidence, EvidenceError, Unavailable
from ...stage2.review_protocol import parse_output
from .base import require,orig,frozen,packet,wire

VALID={"scored","recognized","unreadable","insufficient"}


def original(body):
    try:
        messages=[i for i in body["output"] if i["type"]!="reasoning"]
        if not messages or any(m["type"]!="message" or m["role"]!="assistant" for m in messages):return ""
        parts=[c for m in messages for c in m["content"]]
        if any(c["type"]!="output_text" for c in parts):return ""
        return "".join(c["text"] for c in parts)
    except (KeyError,TypeError):return ""


def v1_order(a,schema):
    props=schema["properties"]
    return (list(a)==list(props) and list(a).index("reservations_zh")<list(a).index("judgments")
        and list(a["judgments"])==list(props["judgments"]["properties"])
        and all(list(item)==["excerpt_ids","reason_zh","half_step_zh","level"] for item in a["judgments"].values()))


def v1_score(text,a):
    blocks,_,tails=source.numbered_intro(text)
    s=SimpleNamespace(intro=blocks,intro_text=text,joined_tails=tails,paper_type="unknown")
    if a["recognized"]:return "recognized",None
    if a["unusable"]:return "unreadable",None
    try:
        result=intro_result(s,blocks,a,Evidence())
    except EvidenceError:return "invalid_citations",None
    except Unavailable:return "invalid_v1",None
    return "scored",result["total"]


def folded(blocks,bid,q):
    if bid not in blocks:return False
    text=" ".join(blocks[bid].split())
    target=" ".join(q.split())
    return bool(target) and orig.one_occurrence(text,target)


def audit_quotes(pk,a):
    blocks={b["id"]:b["text"] for b in pk["blocks"]}
    rows=orig.citation_diagnostics("B",a,pk,[])["quotes"]
    require(len(rows)==11,"unexpected evidence denominator")
    return dict(quotes=len(rows),exact=sum(v["block_exact"] for v in rows),
        folded=sum(folded(blocks,v["block_id"],v["quote"]) for v in rows),
        locations=dict(Counter(v["location"] for v in rows)),
        strict=all(v["strict"] for v in rows),all_exact=all(v["block_exact"] for v in rows))


def assess(rec,m,pk=None):
    arm=m["arm"]
    status=rec["transport"]
    out=dict(arm=arm,rep=m["rep"],blind_id=m["blind_id"],transport=status,order=False,schema=False,
             state=status if status!="completed" else "invalid_json",score=None,slots=None,audit=None)
    if rec["http_status"]!=200 or status!="completed":return out
    try:
        a=parse_output(rec["original_text"])
        wire(a)
    except (TypeError,ValueError):return out
    if pk is None:pk=packet(m["blind_id"])
    if arm=="claims":
        try:out["slots"]=orig.resolve_slots(a,orig.catalog(pk["intro"]))
        except (ValueError,KeyError,TypeError):return dict(out,state="invalid_selection")
        return dict(out,schema=True,state=a["status"],order=True)
    if arm=="V1":
        schema=frozen.ordered_v1(pk["introduction"])["body"]["text"]["format"]["schema"]
        if not Draft202012Validator(schema).is_valid(a):return dict(out,state="schema")
        out.update(schema=True,order=v1_order(a,schema))
        if not out["order"]:return dict(out,state="invalid_order")
        state,score=v1_score(pk["introduction"],a)
        return dict(out,state=state,score=score)
    state=orig.check_answer("B",a,pk,[])
    if state not in VALID:return dict(out,state=state)
    result=a["result"]
    good=result is None or list(result)==["dimensions","overall","risks"]
    out.update(order=good,schema=True,state=state)
    if state=="scored":
        out.update(score=result,audit=audit_quotes(pk,a))
    return out


def canary_gate(rows):
    arms={a:[r for r in rows if r["arm"]==a] for a in ("B","V1")}
    b,v=arms["B"],arms["V1"]
    same=(len(b)==len(v)==10 and len(rows)==20 and len({r["blind_id"] for r in b})==10
        and {r["blind_id"] for r in b}=={r["blind_id"] for r in v} and all(r["rep"]=="r1" for r in rows))
    clean=all(r["transport"]=="completed" and r["order"] and r["schema"] for r in rows)
    q=[r["audit"] for r in b if r["state"]=="scored"]
    quotes=sum(r["quotes"] for r in q)
    raw=sum(r["exact"] for r in q)
    fold=sum(r["folded"] for r in q)
    recognized=sum(r["state"]=="recognized" for r in b)
    passed=bool(same and clean and all(r["state"] in VALID for r in b) and recognized<=3 and
                quotes>0 and min(raw,fold)*100>=95*quotes and any(r["state"]=="scored" for r in v))
    return {"pass":passed,"states":{a:dict(Counter(r["state"] for r in rs)) for a,rs in arms.items()},
        "order_passed":{a:sum(r["order"] for r in rs) for a,rs in arms.items()},
        "schema_passed":{a:sum(r["schema"] for r in rs) for a,rs in arms.items()},
        "incomplete":sum(r["transport"]=="incomplete" for r in rows),
        "B_recognized":recognized,"exact":raw,"folded":fold,"quotes":quotes}

