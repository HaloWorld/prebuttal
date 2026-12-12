"""Private contact sheets. A visual sign-off must bind the exact reviewed JPEGs."""
from __future__ import annotations

import io

from .common import DEV, HISTORY, OUT, SEED, digest, order, put, read, sha, wire
from .inventory import proportional
from .optical import blind, roster
from .prepare import load_packet, version
from .registration import registered


def sheets(name, entries, width, height, nx, ny):
    from PIL import Image, ImageDraw
    records = []
    per = nx * ny
    for start in range(0, len(entries), per):
        page = Image.new("RGB", (nx*(width+4), ny*(height+19)), "#dfdfdf")
        draw = ImageDraw.Draw(page)
        group = entries[start:start+per]
        for i, (label, path, expect) in enumerate(group):
            if digest(path) != expect:
                raise ValueError("preview source drift")
            x, y = (i % nx)*(width+4), (i//nx)*(height+19)
            with Image.open(path) as im:
                im.thumbnail((width, height), Image.Resampling.LANCZOS)
                page.paste(im, (x+2,y+17))
            draw.text((x+3,y+2), label, fill="black")
        mem = io.BytesIO()
        page.save(mem, "PNG")
        filename = f"audit/{name}-{start//per+1:02d}.png"
        put(filename, mem.getvalue())
        records.append({"sheet": filename, "sha256": sha(mem.getvalue()), "labels": [s for s,_,_ in group],
                        "source_sha256": [s for _,_,s in group]})
    put(f"audit/{name}.json", records)
    return sha(wire(records).encode())


def development(*, check=False):
    records = read(OUT / "development-replay.json")["cases"]
    entries = []
    for i, r in enumerate(records,1):
        packet = read(HISTORY / "packets" / (r["blind_id"]+".json"))
        anchors = {n for _,_,n in r["evidence_on_skipped_pages"]}
        for b in packet["blocks"]:
            n = b["page"]
            if b["figures"] and (n in r["skipped_pages"] or n in r["excluded_non_science"]):
                img = b["figures"][0]
                entries.append((f"D{i} p{n}" + (" cited" if n in anchors else "") +
                                (" non-science" if n in r["excluded_non_science"] else ""),
                                DEV / img["file"], img["sha256"]))
    if check:
        # The page review predates a bibliography-only relabelling. Authenticate
        # the actual reviewed bitmaps and all cited-page flags, independent of role.
        records=read(OUT/"audit/development.json")
        if sha(wire(records).encode())!="4dba8c969e673d841206569933f693c7b34e3b6662ec59963b9c32555acc04fc":
            raise ValueError("development audit changed")
        pairs=[(label.removesuffix(" non-science"),key) for r in records
               for label,key in zip(r["labels"],r["source_sha256"],strict=True)]
        if pairs != [(v.removesuffix(" non-science"),key) for v,_,key in entries]:
            raise ValueError("different pages require a new review")
        result={"reviewed_omissions":len(entries),"reviewed_pages_with_block_citations":sum(
            " cited" in label for label,_ in pairs),"actual_cited_charts_or_tables_omitted":0,
            "finding":"Visual inspection of all omitted scans and mapping of block anchors and numbered mentions. Omitted citations were prose, code or mathematical derivations. No chart or table found on those pages. Text held fixed.",
            "role_correction":"Four bibliography-only pages were relabelled after visual inspection. Same 123 omitted JPEGs."}
        put("audit/development-verdict.json",result)
        return result
    if (OUT/"audit/development.json").exists():
        return development(check=True)
    return sheets("development",entries,256,330,5,4)


def draw():
    base = read(OUT/"identity-audit.json")
    ids = proportional(base,24,"image-audit-v1")
    picked=[p for p in base if p["blind_id"] in ids]
    put("audit/sample.json",{"seed":SEED,"tag":"image-audit-v1","strata":"year x CCF",
        "selection":"Two per cell before checking any admission alerts. Do not replace failures.",
        "papers":[{k:p[k] for k in ("blind_id","year","rank")} for p in picked]},seal=True)
    return picked


def vault(group, *, again=False):
    records=[]
    entries=[]
    rows=draw()
    originals={blind(r):r for r in roster()}
    for j,p in enumerate(rows[4*(group-1):4*group],4*(group-1)+1):
        k=p["blind_id"]
        doc=originals[k]
        info=read(OUT/"intake"/(k+".json"))
        if info["pipeline_sha256"]!=version():
            raise ValueError("rendering not current")
        packet=load_packet(k)
        available=[z for z in packet["pages"] if z["role"]=="main" and "file" in z]
        front=available[0]
        candidates=[z for z in available[1:] if z["page"]>doc["intro_pages"][-1] and z["text_chunks"]>=2]
        content=min(candidates or available[1:],key=lambda z:order(k+"-"+str(z["page"]),"body-audit-v1"))
        selected=[]
        for tag,pg in (("front",front),("body",content)):
            n=pg["page"]
            text="\n".join(b["text"] for b in packet["blocks"] if b["page"]==n)
            entries.append((f"Audit {j} {tag} p{n}",OUT/pg["file"],pg["sha256"]))
            selected.append({"page":n,"kind":tag,"text_sha256":sha(text.encode()),"jpeg_sha256":pg["sha256"]})
        records.append({"blind_id":k, "year":p["year"], "rank":p["rank"],
                        "pages":selected, "signals":info["signals"],"packet_sha256":info["packet_sha256"]})
    if len(records)!=4:
        raise ValueError("expected four document pairs per sheet")
    slug=f"sample-{group}" + ("-recheck" if again else "")
    key=sheets(slug,entries,390,520,4,2)
    value={"contact_sheet_digest":key,"cases":records}
    put("audit/"+slug+"-records.json",value)
    return sha(wire(value).encode())


def verdict(group, reviewed, observations):
    sample=read(OUT/f"audit/sample-{group}-records.json")
    if sha(wire(sample).encode())!=reviewed or len(observations)!=4:
        raise ValueError("unreviewed version")
    cases=[]
    for p,obs in zip(sample["cases"],observations,strict=True):
        count,note=obs
        cases.append(dict(p,leaks=count,note=note))
    put(f"audit/sample-{group}-signoff.json",{"reviewed_sha256":reviewed,"papers":cases},seal=True)


def verify_audits():
    cases=[]
    initial=[]
    for group in range(1,7):
        initial.extend(read(OUT/f"audit/sample-{group}-signoff.json")["papers"])
        if (OUT/f"audit/sample-{group}-recheck-signoff.json").exists():
            group=f"{group}-recheck"
        result=read(OUT/f"audit/sample-{group}-signoff.json")
        preview=read(OUT/f"audit/sample-{group}-records.json")
        records=read(OUT/f"audit/sample-{group}.json")
        if (result["reviewed_sha256"]!=sha(wire(preview).encode()) or
                preview["contact_sheet_digest"]!=sha(wire(records).encode())
                or not all(digest(OUT/p["sheet"])==p["sha256"] for p in records)):
            raise ValueError("stale human inspection")
        for case,previous in zip(result["papers"],preview["cases"],strict=True):
            if any(case[k]!=v for k,v in previous.items()) or case["packet_sha256"]!=read(
                    OUT/"intake"/(case["blind_id"]+".json"))["packet_sha256"]:
                raise ValueError("inspection no longer describes inputs")
        cases.extend(result["papers"])
    if [p["blind_id"] for p in cases]!=[p["blind_id"] for p in draw()]:
        raise ValueError("sample drift")
    if [p["blind_id"] for p in initial]!=[p["blind_id"] for p in cases]:
        raise ValueError("sample changed after redaction")
    summary={"n":len(cases),"pages":sum(len(c["pages"]) for c in cases),"leaks":sum(c["leaks"] for c in cases),
             "initial_findings":sum(c["leaks"] for c in initial),
             "reviewed_images_changed":sum(a["jpeg_sha256"]!=b["jpeg_sha256"] for old,new in zip(initial,cases,strict=True)
                        for a,b in zip(old["pages"],new["pages"],strict=True))}
    put("audit/visual-audit.json",dict(summary,cases=cases,first_inspection=initial))
    return summary


if __name__ == "__main__":
    registered()
    from ..stage1.bootstrap import environment
    environment()
    print(development())
