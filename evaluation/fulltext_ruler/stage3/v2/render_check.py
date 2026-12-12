"""Verify native renderer warnings against a second engine without modifying PDF bytes."""
from .base import OUT,get,digest,save,start,wire
from .acquire import locate
from .enroll import select


def compare(ids):
    import pypdfium2 as pdfium
    import pymupdf
    from PIL import Image,ImageStat,ImageChops
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    results=[]
    for k in ids:
        receipt=get(f"native/{k}.json")
        warnings=receipt["warnings"]
        if not warnings:continue
        packet=get(f"packets/{k}.json.gz")
        with pymupdf.open(locate(k)) as a,pdfium.PdfDocument(str(locate(k))) as b:
            if len(a)!=len(b) or digest(locate(k))!=receipt["source_sha256"]:
                raise ValueError("page count or source mismatch")
            for p,t in warnings.items():
                n=int(p)
                pix=a[n-1].get_pixmap(dpi=120,alpha=False)
                native=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
                page=b[n-1]
                try:
                    other=page.render(scale=120/72).to_pil().convert("RGB")
                finally:
                    page.close()
                views=[im.convert("L").resize((128,160),Image.Resampling.BOX) for im in (native,other)]
                diff=ImageStat.Stat(ImageChops.difference(*views)).mean[0]
                ink=[255-ImageStat.Stat(img).mean[0] for img in views]
                results.append(dict(blind_id=k,page=n,mean_abs_diff=round(diff,4),ink=ink,
                    sensitive=any(s in t.lower() for s in ("color space","premature end","any cmaps")),
                    role=packet["pages"][n-1]["role"],raw=receipt["source_sha256"]))
    return results


if __name__=="__main__":
    start()
    tiers,_,_,_=select(verify=False)
    rows=compare([k for keys in tiers.values() for k in keys])
    save("audit/renderer-comparison.json",rows)
    print("warned pages",len(rows),"color or stream",sum(r["sensitive"] for r in rows),
          "largest mean absolute difference",max([r["mean_abs_diff"] for r in rows] or [0]))
    print([(r["blind_id"][:6],r["page"],round(r["mean_abs_diff"],2),[round(x,2) for x in r["ink"]])
           for r in rows if r["mean_abs_diff"]>5 or min(r["ink"])<1][:20])

