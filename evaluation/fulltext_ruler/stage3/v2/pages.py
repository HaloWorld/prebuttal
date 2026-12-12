"""Native layouts and optical plane of official PDFs. Only OCR tasks use threads."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime,timezone
import os
import re
import sys
import time
from .base import OUT,QUOTA,digest,get,read,save,sha,start,wire
from .acquire import locate,pool
from .sources import date_ok
from .. import layout,optical


def stamp(first,aid,submitted_ms):
    matches=re.findall(r"(?i)arxiv\s*:\s*(\d{4}\.\d{4,5}v\d+)\s*(?:\[[^\]]+\]\s*)?(\d{1,2} \w{3} \d{4})",
                       " ".join(first.split()))
    for ident,when in matches:
        if ident!=aid:continue
        d=datetime.strptime(when,"%d %b %Y").date()
        ts=datetime.fromtimestamp(submitted_ms/1000,timezone.utc)
        # PDF dates can be local to US East. The instant is from registry v1.
        from zoneinfo import ZoneInfo
        if d in {ts.date(),ts.astimezone(ZoneInfo("America/New_York")).date()}:
            return when
    return None


def ocr(filename,raw):
    obj={"pixel_sha256":sha(raw),"words":optical.scan_page(raw)}
    save(filename,obj)


def cache(p,ex):
    import pymupdf
    k=p["blind_id"]
    dl=get("downloads/"+k+".json")
    sig=dl["sha256"]
    if sig!=digest(locate(k)) or dl["url"]!="https://arxiv.org/pdf/"+p["arxiv_id"]:
        raise ValueError("different file or origin")
    info=dict(blind_id=k,source_sha256=sig)
    with pymupdf.open(locate(k)) as doc:
        if not len(doc) or doc.needs_pass or not doc.is_pdf:
            save("native/"+k+".json",dict(info,reason="unreadable_pdf"))
            return
        txt=doc[0].get_text()
        printed=stamp(txt,p["arxiv_id"],p["submitted_ms"])
        if not printed or not date_ok(p["arxiv_id"],p["submitted_ms"],p["first_ms"]):
            save("native/"+k+".json",dict(info,reason="version_stamp_unverified"))
            return
        pages=layout.read_pages(doc)
        info.update(printed=printed,pages=len(pages),reason=None,warnings={})
        work=set()
        for page,pg in zip(doc,pages,strict=True):
            n=pg["page"]
            if page.rotation:
                pg["lines"]=[list(pymupdf.Rect(l[:4])*page.rotation_matrix)+l[4:] for l in pg["lines"]]
                pg["rotation"]=page.rotation
            name=f"optical/{k}/{n:04d}.json.gz"
            if not (OUT/name).exists():
                pix=page.get_pixmap(dpi=140,alpha=False)
                work.add(ex.submit(ocr,name,pix.tobytes("pnm")))
                if len(work)>=16:
                    done,work=wait(work,return_when=FIRST_COMPLETED)
                    for job in done: job.result()
                msg=pymupdf.TOOLS.mupdf_warnings()
                if msg:info["warnings"][str(n)]=msg[:512]
        for f in work:f.result()
    info["layout_sha256"]=digest(save(f"layout/{k}.json.gz",pages))
    info["optical_sha256"]=sha(wire([digest(OUT/f"optical/{k}/{n:04d}.json.gz") for n in range(1,len(pages)+1)]).encode())
    save("native/"+k+".json",info)


def run(follow):
    start()
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    q,records=pool()
    done=0
    pages=0
    activity=time.monotonic()
    with ThreadPoolExecutor(max_workers=min(9,os.cpu_count() or 4)) as ex:
        while True:
            new=0
            for ordered in q.values():
                for k in ordered:
                    if not (OUT/"downloads"/(k+".json")).exists():break
                    if (OUT/"native"/(k+".json")).exists() or not get("downloads/"+k+".json")["ok"]:continue
                    try:
                        cache(records[k],ex)
                    except pymupdf.FileDataError:
                        save("native/"+k+".json",{"blind_id":k,"reason":"corrupt_pdf"})
                    new+=1
                    done+=1
                    info=get("native/"+k+".json")
                    pages+=info.get("pages",0)
                    if done%5==0 or done==1 or info["reason"]: print("OCR",done,pages,info["reason"],flush=True)
                    activity=time.monotonic()
            if not follow or time.monotonic()-activity>360 or (OUT/"cohorts.lock.json").is_file():break
            if not new:time.sleep(3)
    print("OCR completed",done,pages,flush=True)


if __name__=="__main__":
    run("--follow" in sys.argv)

