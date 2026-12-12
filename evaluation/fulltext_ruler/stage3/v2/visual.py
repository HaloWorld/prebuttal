"""Blind inspection pairs. Do not resample if a masking rule must change."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import io
import json
import re
from .base import OUT,QUOTA,digest,get,read,save,sha,start,wire
from .acquire import pool
from .enroll import draw,picked_pages,select
from .packets import ANON_LINK,PRIVATE,STAMP,VaultReader
from ..admission import SCAN_RE
from ..optical import scan_page
from ..masking import name_rule,authors,AFFILIATION


def scan(s,reader):
    checks={"person":reader.rule,"affiliation":AFFILIATION,"stamp":STAMP,
            "private":PRIVATE,"address":ANON_LINK,**SCAN_RE}
    result={k:len(list(pat.finditer(s))) for k,pat in checks.items() if pat.search(s)}
    result.update({k:1 for k in reader.check(s)})
    return result


def inspect(case):
    from PIL import Image
    k,n,filename,checksum,native,identity=case
    path=OUT/filename
    if digest(path)!=checksum:raise ValueError("new image")
    with Image.open(path) as im:
        buf=io.BytesIO()
        im.convert("RGB").save(buf,"PPM")
        words=scan_page(buf.getvalue())
    ocr=" ".join(v[4] for v in words)
    r=VaultReader(identity)
    a,b=scan(native,r),scan(ocr,r)
    evidence=save(f"audit/text/{k}-{n:04d}.json.gz",dict(ocr=ocr,native=native,jpeg=checksum))
    return dict(blind_id=k,page=n,jpeg=checksum,file=filename,text_planes=digest(evidence),native_alerts=a,ocr_alerts=b)


def montage(batch,num):
    from PIL import Image,ImageDraw
    w,h=700,900
    im=Image.new("RGB",(2*(w+4),2*(h+24)),"#DDE1E4")
    draw=ImageDraw.Draw(im)
    for i,r in enumerate(batch):
        x=(i%2)*(w+4)
        y=i//2*(h+24)
        with Image.open(OUT/r["file"]) as source:
            source.thumbnail((w,h),Image.Resampling.LANCZOS)
            im.paste(source,(x+2,y+22))
        draw.text((x+5,y+4),f'{r["index"]:02} {r["kind"]} p{r["page"]}',fill="#151515")
    raw=io.BytesIO()
    im.save(raw,"PNG")
    fp=save(f"audit/pairs-{num:02d}.png",raw.getvalue())
    return {"sheet":num,"sha256":digest(fp),"pages":[v["jpeg"] for v in batch]}


def generate(tier):
    chosen,_,_,records=select(verify=False)
    if len(chosen[tier])!=QUOTA[tier]:
        raise ValueError("tier not complete")
    keys=draw({tier:chosen[tier]},{tier:6},"audit")
    ix=list(QUOTA).index(tier)
    sample=[{"blind_id":k,"pages":[p["page"] for p in picked_pages(k)]} for k in keys]
    save(f"audit/sample-{ix}.lock.json",sample,freeze=True)
    tasks=[]
    for k in keys:
        pack=get(f"packets/{k}.json.gz")
        for p in picked_pages(k):
            n=p["page"]
            native="\n".join(b["text"] for b in pack["blocks"] if b["page"]==n and b["kind"]!="page")
            if n==sample[keys.index(k)]["pages"][0] and n!=1:
                raise ValueError("front page needs inspection")
            tasks.append((k,n,p["file"],p["sha256"],native,
                {name:records[k][name] for name in ("title","aliases","authors")}))
    # Import reader modules once before entering the OCR pool.
    VaultReader(tasks[0][-1])
    with ThreadPoolExecutor(6) as ex:
        audit=list(ex.map(inspect,tasks))
    for i,row in enumerate(audit):
        row.update(index=ix*6+1+i//2,kind=["front","body"][i%2])
    sheets=[montage(audit[i:i+4],ix*3+1+i//4) for i in range(0,12,4)]
    save(f"audit/inspection-{ix}.json",dict(tier=tier,records=audit,sheets=sheets))
    print(tier,"sheets",[s["sheet"] for s in sheets],"alerts",[(r["index"],r["page"],r["native_alerts"],r["ocr_alerts"])
          for r in audit if r["native_alerts"] or r["ocr_alerts"]],flush=True)


def sign(tier):
    ix=list(QUOTA).index(tier)
    doc=get(f"audit/inspection-{ix}.json")
    if any(r["native_alerts"] or r["ocr_alerts"] for r in doc["records"]):
        raise ValueError("unresolved text alert, inspect before clearance")
    for sheet in doc["sheets"]:
        if digest(OUT/f'audit/pairs-{sheet["sheet"]:02d}.png')!=sheet["sha256"]:
            raise ValueError("stale visual inspection")
    save(f"audit/confirmed-{ix}.json",{"tier":tier,"source":digest(OUT/f"audit/inspection-{ix}.json"),
        "visual_pages":len(doc["records"]),"residual":0,"review":"Visual inspection of rendered anonymized page pairs; automated native and independent OCR text check."})


def additional_pages():
    """Keep all earlier inspections when an introduction boundary is corrected."""
    co=get("cohorts.lock.json")
    _,records=pool()
    tasks=[]
    for i,tier in enumerate(QUOTA):
        for rec in get(f"audit/sample-{i}.lock.json"):
            k=rec["blind_id"]
            if k not in co["tier_ids"][tier] or k not in co["audit_ids"]:
                raise ValueError("changed audit members")
            for n in co["inspection_pages"][k]:
                if n in rec["pages"]:continue
                pack=get(f"packets/{k}.json.gz")
                p=pack["pages"][n-1]
                native="\n".join(b["text"] for b in pack["blocks"] if b["page"]==n and b["kind"]!="page")
                result=inspect((k,n,p["file"],p["sha256"],native,
                    {name:records[k][name] for name in ("title","aliases","authors")}))
                tasks.append(dict(result,index=co["audit_ids"].index(k)+1,kind="body",tier=tier))
    save("audit/additional.json",tasks)
    print("Additional pages after structural checks",[(v["index"],v["page"],v["file"],v["ocr_alerts"],v["native_alerts"]) for v in tasks])


def sign_extra():
    rows=get("audit/additional.json")
    if any(v["native_alerts"] or v["ocr_alerts"] or v["jpeg"]!=digest(OUT/v["file"]) for v in rows):
        raise ValueError("unresolved supplementary alert")
    save("audit/additional.confirmed.json",dict(source=digest(OUT/"audit/additional.json"),visual_pages=len(rows),residual=0))


def verify():
    co=get("cohorts.lock.json")
    pages=[]
    for i,tier in enumerate(QUOTA):
        audit=get(f"audit/inspection-{i}.json")
        verdict=get(f"audit/confirmed-{i}.json")
        if verdict["residual"] or verdict["source"]!=digest(OUT/f"audit/inspection-{i}.json"):
            raise ValueError("unsigned or unresolved")
        for r in audit["records"]:
            k,n=r["blind_id"],r["page"]
            packet=get(f"packets/{k}.json.gz")
            native="\n".join(b["text"] for b in packet["blocks"] if b["page"]==n and b["kind"]!="page")
            text=f"audit/text/{k}-{n:04d}.json.gz"
            if (r["jpeg"]!=digest(OUT/r["file"]) or r["text_planes"]!=digest(OUT/text)
                or r["jpeg"]!=packet["pages"][n-1]["sha256"] or native!=get(text)["native"]
                or k not in co["tier_ids"][tier] or r["native_alerts"] or r["ocr_alerts"]):
                raise ValueError("render verification changed")
            pages.append(dict(tier=tier,**r))
    frozen=[(s["blind_id"],n) for i in range(5) for s in get(f"audit/sample-{i}.lock.json") for n in s["pages"]]
    if [(r["blind_id"],r["page"]) for r in pages]!=frozen or [k for k,_ in frozen[::2]]!=co["audit_ids"]:
        raise ValueError("original sample was changed")
    expected=[(k,n) for k in co["audit_ids"] for n in co["inspection_pages"][k]]
    extras=get("audit/additional.json")
    verdict=get("audit/additional.confirmed.json")
    if (verdict["residual"] or verdict["source"]!=digest(OUT/"audit/additional.json")
        or [(v["blind_id"],v["page"]) for v in extras]!=[p for p in expected if p not in frozen]):
        raise ValueError("incomplete supplementary check")
    for r in extras:
        k,n=r["blind_id"],r["page"]
        packet=get(f"packets/{k}.json.gz")
        native="\n".join(b["text"] for b in packet["blocks"] if b["page"]==n and b["kind"]!="page")
        text=f"audit/text/{k}-{n:04d}.json.gz"
        if (r["jpeg"]!=digest(OUT/r["file"]) or r["text_planes"]!=digest(OUT/text)
            or r["jpeg"]!=packet["pages"][n-1]["sha256"] or native!=get(text)["native"]
            or r["native_alerts"] or r["ocr_alerts"]):
            raise ValueError("extra inspection drift")
    lookup={(x["blind_id"],x["page"]):x for x in pages+extras}
    if len(expected)!=60 or len(lookup)!=len(frozen)+len(extras):raise ValueError("page count")
    return dict(n=30,pages=60,by_tier=dict.fromkeys(QUOTA,6),residual=0,unresolved=0,
        selection_replacements=0,native_and_independent_ocr_checked=True,total_distinct_pages=len(lookup),
        records=[lookup[p] for p in expected],retained_initial_pages=[lookup[p] for p in frozen if p not in expected])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("tier",choices=[*QUOTA,"additional"])
    parser.add_argument("--confirm-after-visual-review",action="store_true")
    args=parser.parse_args()
    start()
    if args.tier=="additional":
        (sign_extra if args.confirm_after_visual_review else additional_pages)()
    else:
        (sign if args.confirm_after_visual_review else generate)(args.tier)

