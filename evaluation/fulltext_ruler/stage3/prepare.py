"""Run the same fixed-cost native-PDF pass on each member, without any model input."""
from __future__ import annotations

from collections import Counter
import gzip
import io
import json
import re

from .common import OUT, digest, put, read, sha, wire
from .inventory import source_text
from .layout import classify, included, load
from .masking import Privacy
from .optical import blind, pdf, roster
from .registration import registered
from .render import alternate, rotated, strip_logo
from ..stage1 import protocol as original


def jpg(page, p, boxes, links, reader, alternate_image=None):
    import pymupdf
    from PIL import Image, ImageDraw
    rect = pymupdf.Rect(0,p["top"],p["width"],p["height"])
    pix = page.get_pixmap(dpi=150, clip=rect, alpha=False)
    im = Image.frombytes("RGB", (pix.width,pix.height), pix.samples)
    if alternate_image is not None:
        whole = page.get_pixmap(dpi=150,alpha=False)
        if abs(whole.width-alternate_image.width)>2 or abs(whole.height-alternate_image.height)>2:
            raise ValueError("incompatible render geometry")
        im = alternate_image.resize((whole.width,whole.height)).crop((pix.x,pix.y,pix.x+pix.width,pix.y+pix.height))
    scale = 150 / 72
    def project(items):
        for x,y,u,v in items:
            if not rect.intersects(pymupdf.Rect(x,y,u,v)):
                continue
            x0, y0 = max(0, x*scale-pix.x), max(0, y*scale-pix.y)
            x1, y1 = min(im.width-1,u*scale-pix.x), min(im.height-1,v*scale-pix.y)
            if x0 <= x1 and y0 <= y1:
                yield x0,y0,x1,y1
    reader.view.draw_masks(im,list(project(links)))
    draw = ImageDraw.Draw(im)
    for x,y,u,v in project(boxes):
        draw.rectangle((x-2,y-2,u+2,v+2), fill="white")
    raw = io.BytesIO()
    im.save(raw,"JPEG",quality=94,subsampling=0)
    buf = raw.getvalue()
    return buf, {"size": list(im.size), "sha256": sha(buf), "url_boxes":len(links),"masks":len(boxes)}


def opt_path(k, n):
    return OUT / "optical" / k / f"{n:04d}.json.gz"


def packet_path(k):
    return OUT / "packets" / (k+".json.gz")


def load_packet(k):
    return json.loads(gzip.decompress(packet_path(k).read_bytes()))


def paper(r, entry, version, warnings):
    import pymupdf
    k = blind(r)
    if entry["blind_id"] != k or digest(pdf(r)) != entry["source_sha256"]:
        raise ValueError("source digest or identity mismatch")
    pgs = load(r)
    reader = Privacy(r)
    flags, notes = set(), Counter()
    if entry["quarantine"]:
        flags.add("identity_intersection")
    blocks, visuals, ocr, pages, proof = [], [], [], [], []
    with pymupdf.open(pdf(r)) as doc:
        if strip_logo(doc):
            notes["publisher_watermark_removed"]+=1
        if len(doc) != len(pgs) or len(doc) != entry["pages"]:
            raise ValueError("page count changed")
        # PyMuPDF's text boxes use unrotated points. Put them in display
        # coordinates before classifying margins and distinguishing plot labels.
        for page,p in zip(doc,pgs,strict=True):
            if page.rotation:
                p["lines"]=[list(pymupdf.Rect(l[:4])*page.rotation_matrix)+l[4:] for l in p["lines"]]
        classify(pgs,r["intro_pages"][0])
        for page, p in zip(doc,pgs,strict=True):
            n = p["page"]
            info = {v:p[v] for v in ("page","role","evidence","mixed","top","reference_start")}
            pages.append(info)
            opt = opt_path(k,n).read_bytes()
            optical = json.loads(gzip.decompress(opt))
            proof.append(sha(opt))
            if p.get("inferred_science"):
                notes["inferred_science"]+=1
            if p.get("implicit_abstract"):
                notes["implicit_abstract"]+=1
            if p["unlocated_front"] and not p.get("cover"):
                flags.add("front_not_located")
            if not included(p,"V-All"):
                continue
            if page.rotation:
                notes["rotated_page"]+=1
            chunks, masks, candidates = reader.native(p)
            _, _, native = rotated(page,p,[],[],page.get_text("words",sort=True))
            backup = alternate(r,n,warnings.get(n,""))
            if backup:
                notes["second_renderer"]+=1
                optical["words"] = backup[0]
            mask, links, text = reader.optical(p, optical["words"], native, masks,candidates)
            ocr.append(text)
            if len(re.findall(r"[A-Za-z]{3,}", "\n".join(chunks))) < 12 and len(text.split())<12:
                notes["sparse_pages"] += 1
            raw, image = jpg(page,p,mask,links,reader,backup[1] if backup else None)
            file = f"visuals/{k}/{n:04d}.jpg"
            if not (OUT / file).exists() or digest(OUT / file)!=image["sha256"]:
                put(file,raw)
            image["file"] = file
            info.update(image)
            info["text_chunks"] = len(chunks)
            visuals.append(n)
            blocks.append({"page": n,"text": f"Printed page {n}","kind":"page","figures":[image]})
            for t in chunks:
                kind = "table" if re.match(r"(?i)^table\s+\d",t) else "paragraph"
                blocks.append({"page": n,"text":t,"kind":kind,"figures":[]})
    intro, catalog = reader.introduction(source_text(r))
    for i,b in enumerate(blocks,1):
        b["id"] = f"B{i:04d}"
    body = "\n".join(b["text"] for b in blocks if b["kind"] != "page")
    signals = {"intro":reader.check(intro),"body":reader.check(body),"optical":reader.check("\n".join(ocr))}
    for name, signal in signals.items():
        flags.update(name+"_"+f for f in signal)
    if not catalog or not original.catalog(catalog) or not set(r["intro_pages"]).intersection(visuals):
        flags.add("no_locatable_introduction")
    words = len(re.findall(r"\b[A-Za-z]{2,}\b",body))
    if not body or not visuals or not any(n >= max(r["intro_pages"]) for n in visuals):
        flags.add("unreadable_body")
    notes.update(reader.gate.quality(body))
    if not original.body_ids(blocks):
        notes["no_legacy_body_boundary"] += 1
    if not any(pg["role"] == "main" for pg in pages):
        flags.add("no_main_pages")
    packet = {"introduction":intro,"intro":catalog,"blocks":blocks,"pages":pages}
    raw = gzip.compress(wire(packet).encode(),mtime=0,compresslevel=3)
    put(packet_path(k).relative_to(OUT),raw)
    audit = {"blind_id": k, "source_sha256": entry["source_sha256"],"introduction_sha256":entry["introduction_sha256"],
             "layout_sha256": digest(OUT/"layout"/(k+".json.gz")),
             "optical_sha256":sha(wire(proof).encode()),"packet_sha256":sha(raw),"pipeline_sha256":version,
             "flags":sorted(flags),"diagnostics":dict(notes),"signals":signals, "body_words":words,
             "intro_chars":len(intro),"text_blocks":len(blocks),"optical_pages":len(proof),
             "roles": dict(Counter(p["role"] for p in pages)), "mask_counts":dict(reader.counts)}
    put("intake/"+k+".json",audit)
    return audit


def version():
    from pathlib import Path
    return sha(wire([digest(Path(__file__).with_name(s+".py"))
                     for s in ("prepare","layout","optical","masking","render")]+[digest(OUT/"render-check.json")]).encode())


def run(part=0, parts=1, *, partial=False):
    registered()
    from ..stage1.bootstrap import environment
    environment()
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    data = read(OUT/"identity-audit.json")
    counts = Counter()
    completed = 0
    missing = 0
    pipeline = version()
    warnings = read(OUT/"render-check.json")
    for i,(r,item) in enumerate(zip(roster(),data,strict=True)):
        if i % parts != part:
            continue
        k = blind(r)
        target = OUT/"intake"/(k+".json")
        if target.is_file() and (a:=read(target))["pipeline_sha256"] == pipeline:
            if a["packet_sha256"] != digest(packet_path(k)):
                raise ValueError("packet changed")
        elif all(opt_path(k,n).is_file() for n in range(1,item["pages"]+1)):
            a = paper(r,item,pipeline,{n:w for j,n,rot,w in warnings if i==j})
        else:
            missing+=1
            continue
        completed+=1
        counts.update(a["flags"])
        if completed%20==0:
            print("checked",completed,"alerts",dict(counts),flush=True)
    if missing and not partial:
        raise ValueError(f"{missing} incomplete optical files")
    print("done",completed,missing,dict(counts),flush=True)


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--part",type=int,default=0)
    parser.add_argument("--parts",type=int,default=1)
    parser.add_argument("--partial",action="store_true")
    run(**vars(parser.parse_args()))
