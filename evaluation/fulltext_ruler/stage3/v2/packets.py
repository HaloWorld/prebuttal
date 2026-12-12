"""Label-blind intake. Share the 3A layout, native masks, OCR, JPEGs and page classifier."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import sys
import time

from .base import OUT,digest,get,read,save,sha,start,wire
from .acquire import locate,pool
from .. import admission,layout,masking,prepare,render,optical
from ..inventory import norm
from ...stage1 import protocol

SECOND=re.compile(r"(?i)^(?:2|II)(?:[.)]?(?:\s+|(?=[A-Z]))[A-Z]\S*.{0,129}|[.)]?)$")
NEXT=re.compile(r"(?i)^(?:related work[s]?|background(?: and .+)?|preliminaries|motivation|method(?:s|ology)?|problem (?:statement|formulation|setup)|setup|model|our approach|setting|technical overview|theoretical framework|notations?)[:.]?$")
START=re.compile(r"(?i)^(?:[i1][.)]?\s*)?I\s*N\s*T\s*R\s*O\s*D\s*U\s*C\s*T\s*I\s*O\s*N(?:\s+(?:and|&|to) .{1,72})?[.:]?$")
PRIVATE=re.compile(r"(?i)\b(?:correspondence|mail address|corresponding|equal contribution|work done|joint first|author contributions?|project (?:web)?(?:page|site)|personal (?:web)?page|affiliation|co.lead authors?|contributed equally|research internship|internship at)\b|(?:\w|})\s*@\s*[a-z0-9-]+\.")
ANON_LINK=re.compile(r"(?i)(?:\S+\.(?:github|gitlab)\.io\b|\b(?:github|gitlab|openreview|huggingface)[. ](?:com|net|co)/|https?\s*:\s*//|www\.|arxiv\s*:\s*[0-9]|\b[12]\d{3}\.\d{4,5}v\d+\b)")
STAMP=re.compile(r"(?i)arxiv\s*:?\s*\d{4}\.\d{4,5}v\d+")
FOOT=re.compile(r"(?i)(?:preprint|draft version|work in progress|not for distribution|anonymous submission|submitted for|proceedings of|working paper|correspondence to|published as|conference paper|under review|[A-Z]+@|©|equal contribution|work done|the authors|author list)")


class VaultReader(masking.Privacy):
    def __init__(self,row):
        super().__init__(row)
        self.alt=[norm(s) for s in row["aliases"] if len(norm(s))>16]
        self.markers=set()
    def clue(self,line,margin=False):
        s=layout.cleaned(line)
        if PRIVATE.search(s) or STAMP.search(s) or (margin and FOOT.search(s)):
            return "private_marker"
        if ANON_LINK.search(s) and not re.search(r"(?i)https?://",s):
            return "private_link"
        if margin and len(s)>18 and any(t in norm(s) for t in self.alt):
            return "title"
        return super().clue(line,margin)

    def native(self,p):
        clean=dict(p,regions=list(p["regions"]))
        private=set()
        for i,l in enumerate(p["lines"]):
            x,y,u,v,s,block,size,_=l
            if STAMP.search(s) or (p["page"]==1 and (u-x<38 and v-y>55) and x<p["width"]*.1):
                clean["regions"][i]="margin_stamp"
            elif PRIVATE.search(s) or (p["page"]==1 and y>p["height"]*.6 and size<=9.2 and
                  (re.search(r"(?i)\b(?:contact|affiliation|correspond|authors?|institution|performed at|work was|during|while at)\b|[@†‡]",s))):
                private.add(block)
        for i,l in enumerate(p["lines"]):
            if l[5] in private:clean["regions"][i]="attribution"
        chunks,mask,links=super().native(clean)
        if p["page"]==1:
            # Also remove the leftmost printed band when the stamp is part of a bitmap.
            mask.append([0,0,p["width"]*.052,p["height"]])
        return chunks,mask,links


def numbered_intro(lines,pos):
    # A transposition in a first-level heading must not turn a readable introduction into a replacement.
    from rapidfuzz.distance import DamerauLevenshtein
    n,_,l=lines[pos]
    value=layout.heading(l[4]).upper()
    prev=lines[pos-1] if pos else None
    split=bool(prev and prev[0]==n and re.fullmatch(r"(?:1|I)[.)]?",prev[2][4])
               and abs(prev[2][1]-l[1])<8 and abs(prev[2][6]-l[6])<1)
    if not split and not re.match(r"^(?:1|I)[.)]?\s+",value):return False
    word=re.sub(r"^(?:1|I)[.)]?\s+","",value)
    return (l[6]>=11 or l[7]) and DamerauLevenshtein.distance(word,"INTRODUCTION")==1


def locate_intro(pgs):
    """Prefer a matching top-level section 2 over a caption, list, or subsection."""
    lines=[(p["page"],i,l) for p in pgs if p["page"]<=10 for i,l in enumerate(p["lines"])]
    starts=[j for j,(n,_,l) in enumerate(lines) if n<=5 and
            (START.fullmatch(layout.heading(l[4])) or numbered_intro(lines,j))]
    for pos in starts:
        n,i,l=lines[pos]
        h=l[6]
        # A contents entry followed by a page number is not the actual section.
        if (pos+1<len(lines) and re.fullmatch(r"[0-9]+",lines[pos+1][2][4]) and
                any(j>pos and lines[j][0]>n and lines[j][2][6]>=h for j in starts)):
            continue
        fallback=None
        for j in range(pos+4,len(lines)):
            m,idx,x=lines[j]
            s=layout.heading(x[4])
            if x[1]>pgs[m-1]["height"]*.914 or x[1]<20:continue
            if x[6]<min(h-.7,10.0) and not x[7]:continue
            if layout.REF.fullmatch(s):break
            if fallback is None and NEXT.fullmatch(s) and (x[7] or x[6]>=h-.3):
                fallback=(n,i),(m,idx)
            if abs(x[6]-h)>.4 or not SECOND.fullmatch(s) or x[7]!=l[7]:continue
            if re.fullmatch(r"(?:2|II)[.)]?",s):
                if j+1>=len(lines):continue
                next_page,_,nxt=lines[j+1]
                # Small caps may be set at 80% of the size of the numeral.
                if (m!=next_page or abs(nxt[1]-x[1])>8 or nxt[6]<x[6]*.77 or
                    not re.search(r"[A-Za-z]{2}",nxt[4])):continue
            elif not re.match(r"^(?:2|II)[.)]?\s+[A-Za-z]",s):continue
            return (n,i),(m,idx)
        if fallback:return fallback
    return None


def from_section(pgs,bounds,reader):
    start_at,until=bounds
    pieces=[]
    for p in pgs:
        n=p["page"]
        if not start_at[0]<=n<=until[0]:continue
        indices=[i for i in range(len(p["lines"])) if start_at<(n,i)<until and p["regions"][i]=="main"]
        if not indices:continue
        part={**p,"lines":[p["lines"][i] for i in indices],"regions":["main"]*len(indices)}
        texts,_,_=reader.native(part)
        pieces.extend(texts)
    plain="\n\n".join(pieces)
    return reader.introduction(plain)


def pipeline():
    return sha(wire([digest(Path(m.__file__)) for m in (layout,masking,prepare,render,optical,admission)]
                    +[digest(Path(__file__)),digest(Path(__file__).with_name("identity.py"))]).encode())


def process(k,row,version):
    import pymupdf
    native=get("native/"+k+".json")
    if native["reason"]:
        return dict(admitted=False,reasons=[native["reason"]])
    if digest(locate(k))!=native["source_sha256"] or native["layout_sha256"]!=digest(OUT/f"layout/{k}.json.gz"):
        raise ValueError("PDF or native plane drift")
    pages=get("layout/"+k+".json.gz")
    bounds=locate_intro(pages)
    if not bounds:
        return dict(admitted=False,reasons=["no_locatable_introduction"])
    layout.classify(pages,bounds[0][0])
    secure=VaultReader(row)
    flags=set()
    diagnostics=Counter()
    blocks=[]
    images=[]
    visible=[]
    proof=[]
    with pymupdf.open(locate(k)) as doc:
        if render.strip_logo(doc):diagnostics["publisher_watermark_removed"]+=1
        for page,p in zip(doc,pages,strict=True):
            n=p["page"]
            optname=f"optical/{k}/{n:04d}.json.gz"
            proof.append(digest(OUT/optname))
            record={tag:p[tag] for tag in ("page","role","evidence","mixed","top","reference_start")}
            images.append(record)
            if p["unlocated_front"] and not p.get("cover"):flags.add("front_not_located")
            if not layout.included(p,"V-All"):continue
            chunks,mask,links=secure.native(p)
            _,_,words=render.rotated(page,p,[],[],page.get_text("words",sort=True))
            optics=get(optname)["words"]
            mask,links,seen=secure.optical(p,optics,words,mask,links)
            visible.append(seen)
            if len(seen.split())<12 and len(" ".join(chunks).split())<12:diagnostics["sparse_page"]+=1
            raw,img=prepare.jpg(page,p,mask,links,secure)
            filename=f"visuals/{k}/{n:04d}.jpg"
            if not (OUT/filename).exists() or digest(OUT/filename)!=img["sha256"]:
                save(filename,raw)
            img["file"]=filename
            record.update(img,text_chunks=len(chunks))
            blocks.append({"page":n,"text":f"Printed page {n}","kind":"page","figures":[img]})
            for s in chunks:
                kind="table" if re.match(r"(?i)^table\s+\d",s) else "paragraph"
                blocks.append({"page":n,"text":s,"kind":kind,"figures":[]})
    if sha(wire(proof).encode())!=native["optical_sha256"]:
        raise ValueError("optical plane drift")
    intro,catalog=from_section(pages,bounds,secure)
    body="\n".join(b["text"] for b in blocks if b["kind"]!="page")
    signals={name:secure.check(s) for name,s in [("intro",intro),("body",body),("optical","\n".join(visible))]}
    for name,issues in signals.items():
        flags.update(name+"_"+flag for flag in issues)
    if not catalog or not protocol.catalog(catalog) or not re.search(r"\b[A-Za-z]{4,}\b",intro):
        flags.add("no_locatable_introduction")
    if not body or not any(p["role"]=="main" for p in images):
        flags.add("unreadable_body")
    for i,b in enumerate(blocks,1):b["id"]=f"B{i:04d}"
    diagnostics.update(secure.gate.quality(body))
    if not protocol.body_ids(blocks):diagnostics["no_legacy_body_boundary"]+=1
    packet=dict(introduction=intro,intro=catalog,blocks=blocks,pages=images)
    flags.update(admission.scan(packet))
    if ANON_LINK.search(body+"\n"+intro):flags.add("unresolved_link")
    path=save(f"packets/{k}.json.gz",packet)
    return dict(admitted=not flags,reasons=sorted(flags),intro_bounds=bounds,
        native_sha256=digest(OUT/f"native/{k}.json"),packet_sha256=digest(path),signals=signals,
        raw_pdf_sha256=native["source_sha256"],intro_chars=len(intro),text_blocks=len(blocks),
        diagnostics=dict(diagnostics),roles=dict(Counter(p["role"] for p in images)),mask_counts=dict(secure.counts),
        included=sum(layout.included(p,"V-Smart") for p in images),optical_pages=len(pages))


def prepare_one(k,p,version):
    dl=get("downloads/"+k+".json")
    bare={name:p[name] for name in ("title","authors","aliases")}
    old=OUT/f"decisions/{k}.json"
    prior=read(old) if old.exists() else None
    original=None
    if prior and prior["admitted"] and prior["pipeline_sha256"]!=version:
        if (OUT/"cohorts.lock.json").exists():
            raise ValueError("intake locked")
        path=OUT/f"packets/{k}.json.gz"
        if prior["packet_sha256"]!=digest(path):
            raise ValueError("packet drift before reprocessing")
        original=get(path.relative_to(OUT))
    decision=process(k,bare,version) if dl["ok"] else dict(admitted=False,reasons=[dl["reason"]])
    if prior and prior["pipeline_sha256"]!=version:
        if prior["admitted"] and prior["packet_sha256"]!=decision.get("packet_sha256"):
            updated=get(f"packets/{k}.json.gz")
            if (not decision["admitted"] or tuple(map(tuple,prior["intro_bounds"]))==decision["intro_bounds"]
                    or original["blocks"]!=updated["blocks"] or original["pages"]!=updated["pages"]):
                raise ValueError("previously admitted body, images or privacy status changed")
            save(f"section-audit/{k}.json",dict(before=prior,after=decision,
                body_and_pages_unchanged=True,reason="Prefer first-level matching section numerals over contents entries, diagram labels, list items and subsections."),freeze=True)
        if prior["reasons"]!=decision["reasons"]:
            save(f"boundary-review/{k}.json",{"before":prior,"after":decision,"decision":"Recheck first-level section label against adjacent numbering before considering a substitute."})
    decision.update(blind_id=k,pipeline_sha256=version,download_sha256=digest(OUT/f"downloads/{k}.json"))
    save(f"decisions/{k}.json",decision)
    return decision


def run(follow):
    start()
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    queue,records=pool()
    last=time.monotonic()
    version=pipeline()
    done=0
    while True:
        work=0
        for q in queue.values():
            for k in q:
                if not (OUT/f"downloads/{k}.json").exists():break
                if (OUT/f"decisions/{k}.json").exists() and get(f"decisions/{k}.json")["pipeline_sha256"]==version:continue
                if not (OUT/f"native/{k}.json").exists() and get(f"downloads/{k}.json")["ok"]:continue
                decision=prepare_one(k,records[k],version)
                last=time.monotonic()
                work+=1
                done+=1
                if not decision["admitted"] or done%10==0 or done==1:
                    print(done,k[:6],decision["reasons"],decision.get("intro_chars"),flush=True)
        if not follow or time.monotonic()-last>360 or (OUT/"cohorts.lock.json").is_file():break
        if not work:time.sleep(3)
    print("intake complete",done,flush=True)


if __name__=="__main__":
    run("--follow" in sys.argv)

