"""Detect malformed rendering streams and repeated publisher marks without saving edited PDFs."""
from __future__ import annotations

from .common import OUT, put, read, sha
from .optical import blind, pdf, roster
from .registration import registered

# A repeated publisher logo, verified on the bitmap itself. Never remove a figure by size alone.
STAMP_BITMAP = "523fe7f9b15bd6bc6a4b5cc0ee0d57384774fa3df5c7ef4a6cfa8b9b5de46647"


def strip_logo(doc):
    seen = set()
    for ref in doc[0].get_images():
        if not ref[0] or ref[0] in seen or ref[2:4] != (600,306):
            continue
        seen.add(ref[0])
        if sha(doc.extract_image(ref[0])["image"]) == STAMP_BITMAP:
            doc[0].delete_image(ref[0])
            return True
    return False


def check():
    registered()
    from ..stage1.bootstrap import environment
    environment()
    import pymupdf
    import pypdfium2 as pdfium
    from PIL import Image, ImageChops, ImageStat
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    warnings, stats = [], []
    for index, row in enumerate(roster()):
        with pymupdf.open(pdf(row)) as doc:
            for p in doc:
                p.get_pixmap(dpi=36,alpha=False)
                warn = pymupdf.TOOLS.mupdf_warnings()
                if warn or p.rotation:
                    warnings.append([index, p.number+1,p.rotation,warn[:450]])
    put("render-check.json",warnings)
    rows = roster()
    for i,n,_,_ in warnings:
        with pymupdf.open(pdf(rows[i])) as a, pdfium.PdfDocument(str(pdf(rows[i]))) as b:
            pix = a[n-1].get_pixmap(dpi=120,alpha=False)
            pic = Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
            alt = b[n-1].render(scale=120/72).to_pil().convert("RGB")
            ink = [255-ImageStat.Stat(z.convert("L")).mean[0] for z in [pic,alt]]
            small = [z.resize((128,160),Image.Resampling.BOX).convert("L") for z in [pic,alt]]
            diff = ImageStat.Stat(ImageChops.difference(*small)).mean[0]
            stats.append([i,n,ink,diff])
    put("renderer-crosscheck.json",stats)


def fallback(row, n, dpi):
    import pypdfium2 as pdfium
    with pdfium.PdfDocument(str(pdf(row))) as doc:
        page = doc[n-1]
        return page.render(scale=dpi/72).to_pil().convert("RGB")


def rotated(page, p, masks, urls, words):
    import pymupdf
    if not page.rotation:
        return masks, urls, words
    if p["top"]:
        raise ValueError("rotated front-matter crop")
    def box(values):
        return list(pymupdf.Rect(values[:4])*page.rotation_matrix)
    return list(map(box,masks)),list(map(box,urls)),[box(w)+[w[4]] for w in words]


def alternate(row, page, warnings):
    if not any(s in warnings.lower() for s in ("color space","premature end","any cmaps")):
        return None
    from .optical import scan_page
    import io
    buf = io.BytesIO()
    fallback(row,page,140).save(buf,"PNG")
    pixels = buf.getvalue()
    name = f"second-reader/{blind(row)}/{page:04d}.json"
    if not (OUT/name).exists():
        put(name,{"sha256":sha(pixels),"words":scan_page(pixels)})
    cache = read(OUT/name)
    if sha(pixels) != cache["sha256"]:
        raise ValueError("second-renderer drift")
    return cache["words"],fallback(row,page,150)


if __name__=="__main__":
    check()
