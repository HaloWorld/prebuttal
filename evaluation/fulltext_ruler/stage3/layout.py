"""Read native text, locate true mixed pages, and detect non-text appendix evidence."""
from __future__ import annotations

from collections import Counter
import gzip
import json
import re
import unicodedata

from .common import OUT, digest, put, wire
from .optical import blind, pdf, roster
from .registration import registered

REF = re.compile(r"(?i)^(?:(?:[0-9]+|[IVX]+)[.):]?\s*)?(?:references?(?: and notes)?|bibliography|literature cited|works cited|references cited)[.:]?$")
APP = re.compile(r"(?i)^(?:appendi(?:ces|x)|supplement(?:ary|al)(?: (?:material|information|results|document|data))?)(?:$|[ :.–—-].{0,120}$)")
LETTER = re.compile(r"^(?:[A-Z](?:\.\d+){0,2}[.):]?|[IVX]+[.)])\s+[A-Z][^\n]{2,115}$")
ACK = re.compile(r"(?i)^(?:[0-9IVX.]+\s*)?(?:acknowledg[e]?ments?|funding(?: statement)?|author contributions?|conflicts? of interest|competing interests|declaration of interests?|author information)(?:\s*$|[.:—])")
CAPTION = re.compile(r"(?im)^\s*(?:fig(?:ure)?|table|tab|algorithm|plate|scheme|listing|chart)\.?\s*(?:[A-Z]\.?)?(?:\d+|[IVX]+)(?:[\s.:()–—-]|$)")
ABSTRACT = re.compile(r"(?i)^(?:abstract|summary)(?:$|[ .:—–-])")
INTRO = re.compile(r"(?i)^(?:[1i][.)]?\s*)?introduct(?:ion|ory remarks)(?:$|[ .:—–-])")
BIB_ITEM = re.compile(r"^(?:\[\d+]|[1-9]\d{0,2}\.\s+[A-Z]|(?:[A-Z][a-zA-Z’'-]+,?\s+){1,4}.*(?:19|20)\d\d[.a-z) ]|[A-Z]\.\s+[A-Z])")
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
SPECIAL = re.compile(r"(?i)^(?:broader impact|impact statement|ethical considerations|reproducibility (?:statement|checklist)|limitations|data availability|technical details|additional experiments|proofs? of .{1,80})\.?$")


def cleaned(text):
    return " ".join(unicodedata.normalize("NFKC", text).replace("\u00ad", "").split())


def heading(s):
    return re.sub(r"\s+", " ", cleaned(s).strip("# \n")).strip()


def front_marker(s):
    if ABSTRACT.match(heading(s)) or re.match(r"(?i)^a\s*b\s*s\s*t\s*r\s*a\s*c\s*t\b", s):
        return "abstract"
    if INTRO.match(heading(s)):
        return "intro"
    return None


def column_order(lines, width):
    # Avoid reading the upper-right bibliography before the lower-left conclusion.
    centered = width / 2
    left = [l for l in lines if l[2] < centered + 9 and len(l[4]) > 28]
    right = [l for l in lines if l[0] > centered - 9 and len(l[4]) > 28]
    if min(len(left), len(right)) >= 4:
        return sorted(lines, key=lambda a: (a[0] > centered - 9, round(a[1], 1), a[0]))
    return sorted(lines, key=lambda a: (round(a[1], 1), a[0]))


def visual_features(page, lines):
    w, h = page.rect.width, page.rect.height
    images = [d["bbox"] for d in page.get_image_info() if d["width"] >= 5 and d["height"] >= 5]
    rects = [list(r) for r in images if r[2]-r[0] >= 7 and r[3]-r[1] >= 7 and r[1] < h and r[3] > 0]
    paths = page.get_cdrawings()
    segments, curves, rules, upright, shaded, complex_paths = 0, 0, 0, 0, 0, 0
    for path in paths:
        x0, y0, x1, y1 = path["rect"]
        if y1 < 0.03 * h or y0 > 0.97 * h:
            continue
        dx, dy = x1-x0, y1-y0
        if max(dx, dy) < 3:
            continue
        if dx > 42 and dy < 2.5:
            rules += 1
        if dy > 13 and dx < 2.5:
            upright += 1
        if dx > 5 and dy > 5:
            segments += len(path["items"])
            curves += sum(it[0] == "c" for it in path["items"])
            shaded += int("f" in path["type"])
            complex_paths += int(max(dx, dy) > 22)
    text = "\n".join(l[4] for l in lines)
    column_rows = Counter(round(l[1] / 3) for l in lines if len(l[4]) < 35 and re.search(r"\d", l[4]))
    numeric_grid = sum(n >= 3 for n in column_rows.values()) >= 2
    reasons = []
    if rects:
        reasons.append("embedded_image")
    if curves or upright >= 2 or complex_paths >= 2 or segments >= 8 or shaded >= 3:
        reasons.append("vector_graphic")
    if rules >= 3 or numeric_grid or re.search(r"(?im)^tab(?:le)?\.?\s*(?:[A-Z]\.?)?(?:\d+|[IVX]+)\b", text):
        reasons.append("table")
    if CAPTION.search(text):
        reasons.append("caption")
    if complex_paths or upright or segments:
        if not reasons:
            reasons.append("ambiguous_vector")
    return {"evidence": reasons, "image_rects": rects, "rules": rules, "paths": len(paths)}


def read_pages(doc):
    import pymupdf
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    pages = []
    for i, page in enumerate(doc, 1):
        lines = []
        w, h = page.rect.width, page.rect.height
        for j, block in enumerate(page.get_text("dict", flags=flags, sort=True)["blocks"]):
            for line in block.get("lines", []):
                text = "".join(s["text"] for s in line["spans"]).strip()
                if not text:
                    continue
                size = max(round(s["size"], 2) for s in line["spans"])
                bold = any(s["flags"] & 16 for s in line["spans"])
                lines.append([*map(lambda x: round(x, 2), line["bbox"]), text, j, size, bold])
        links = [list(a["from"]) for a in page.get_links() if a.get("uri") and a.get("from")]
        pages.append({"page": i, "width": w, "height": h, "lines": column_order(lines, w),
                      "links": links, **visual_features(page, lines)})
    return pages


def transition(s, following, state, bold):
    value = heading(s)
    if REF.fullmatch(value):
        return "references"
    if ACK.match(value):
        return "private"
    if APP.fullmatch(value) and (bold or len(value) < 36 or value.isupper()) and not re.search(
            r"[),;]|[.]\s+[A-Za-z]", value) and not re.search(
            r"(?i)\b(?:contains|shows|provides|gives|describes|lists|reports|presents|includes|we|for more)\b", value):
        return "appendix"
    if state in ("references","private") and re.match(r"(?i)^(?:paper checklist|additional material|missing proofs?|proofs? of section)\b",value):
        return "appendix"
    if state in ("references","private") and re.fullmatch(r"[A-Z](?:\.\d+)*\.?",value) and (
            bold or following.isupper()):
        return "appendix"
    if state in ("references", "private") and (((SPECIAL.fullmatch(value) or value.lower()=="contents")
            and (bold or value[:1].isupper())) or (
            (LETTER.fullmatch(value) or re.fullmatch("[A-Z][.]?", value) and following.isupper())
            and (bold or value.isupper()) and not re.search(r"\b(?:19|20)\d\d\b|,|[a-z]\.$", value))):
        return "appendix"
    return state


def classify(pages, intro_page=1):
    state = "main"
    margins = Counter()
    def token(line):
        return re.sub(r"\d+", "#", cleaned(line[4]).lower())
    for p in pages:
        margins.update({token(l) for l in p["lines"] if l[1] < p["height"]*.14 or l[3] > p["height"]*.92})
    # Disambiguate a contents entry / figure label from the bibliography.
    years = [sum(bool(YEAR.search(l[4])) for l in p["lines"]) for p in pages]
    headings = [(p["page"],l[6]) for p in pages for l in p["lines"] if REF.fullmatch(heading(l[4]))]
    def strength(h):
        n,size=h
        return (sum(years[n-1:n+1])>=10, size, n)
    ref_start = max(headings,key=strength)[0] if headings else None
    for p in pages:
        for k in ("transitions", "inferred_science", "cover", "implicit_abstract"):
            p.pop(k, None)
        lines = p["lines"]
        h = p["height"]
        first = p["page"] == 1 or pages[p["page"]-2].get("cover", False)
        marks = [(l[1], front_marker(l[4])) for l in lines if front_marker(l[4])]
        start = min((y for y, k in marks if k == "abstract"), default=None)
        if start is None and first:
            start = min((y for y, k in marks if k == "intro"), default=None)
        separate_cover = (first and p["page"] < intro_page and p["page"] < len(pages)
                          and any(front_marker(l[4]) == "abstract" for l in pages[p["page"]]["lines"]))
        if first and start is None and p["page"] < intro_page and not separate_cover:
            # Unlabelled publisher abstracts have long prose or a teaser figure
            # after a large-font author list. A separate publisher cover has neither.
            body = [l for l in lines if l[1] > h*.17 and len(l[4]) >= 85 and l[6] <= 10.5]
            if len(body) >= 3:
                end = max((l[3] for l in lines if l[6] >= 10.6 and l[1] < body[0][1]
                           and l[2]-l[0] > 60), default=0)
                if end:
                    start = min(end + 5, body[0][1])
                    p["implicit_abstract"] = True
        p["top"] = max(0, start - 1) if first and start is not None else 0
        p["unlocated_front"] = first and start is None
        if p["page"] < intro_page and start is None and first:
            p["cover"] = True
        tagged = []
        hits = Counter()
        before = state
        for i, line in enumerate(lines):
            x0,y0,x1,y1,s,_,_,bold = line
            if (p.get("cover") or y0 < p["top"] - 0.5 or
                    ((y0 < h*.14 or h-y1 < h*.09) and
                     ((margins[token(line)] >= 2 and len(s) > 4 and len(token(line)) > 3)
                      or re.fullmatch(r"[\d –-]{1,6}",s))
                     and not REF.fullmatch(heading(s)) and not APP.fullmatch(heading(s)))):
                tagged.append("furniture")
                continue
            nxt = lines[i+1][4] if i+1 < len(lines) else ""
            new = transition(s, nxt, state, bold)
            if ref_start and p["page"] < ref_start and new == "appendix":
                new = "main"
            if state in ("references","private") and re.fullmatch(r"[A-Z](?:\.\d+)*\.?",heading(s)) and (
                    line[6] >= 11.5 and nxt and nxt[0].isupper()):
                new = "appendix"
            if new != state and i and abs(lines[i-1][1]-y0) < 1.5 and not lines[i-1][4].isdigit():
                # A word embedded in a reference line is not a heading.
                if lines[i-1][0] < x0 and x0-lines[i-1][2] < 28:
                    new = state
            if new == "references" and state != "references" and ref_start and p["page"] != ref_start:
                new = state
            if new != state:
                p.setdefault("transitions", []).append([state, new, i])
            state = new
            tagged.append(state)
            if len(heading(s)) >= 2:
                hits[state] += 1
        p["regions"] = tagged
        # A page containing scientific prose before the reference heading is a main page.
        if p.get("cover"):
            role = "cover"
        elif hits["main"]:
            role = "main"
        elif hits["appendix"]:
            role = "appendix"
        elif not hits and before in ("main", "appendix") and p["evidence"]:
            role = before
        elif state == "references" and ref_start and p["page"] > ref_start and (
                years[p["page"]-1] < 2 and len(lines)>12 and
                sum(bool(BIB_ITEM.match(l[4])) for l in lines) < 4):
            # Protect an unlabelled mathematics appendix after a bibliography.
            role = state = "appendix"
            p["inferred_science"] = True
            p["regions"] = [role if t == "references" else t for t in tagged]
        elif state in ("private", "references") and p["evidence"] and (
                CAPTION.search("\n".join(l[4] for l in lines)) or
                (("embedded_image" in p["evidence"] or "vector_graphic" in p["evidence"])
                 and not any(BIB_ITEM.match(l[4]) for l in lines))):
            role = "appendix" if before != "main" else "main"
            bibliography = sum(bool(re.search(
                r"^\[\d+\]|\b(?:arXiv|Proc|pages|pp|doi|Proceedings|IEEE|ACM)\b", l[4])) for l in lines)
            mixed = bibliography >= 4 or years[p["page"]-1] > 8
            if mixed:
                # A floated figure can interrupt a bibliography. Preserve its
                # image and caption, then resume the bibliography on the next page.
                p["regions"] = [role if CAPTION.match(l[4]) or not (
                    BIB_ITEM.match(l[4]) or YEAR.search(l[4]) or re.search(
                        r"\b(?:arXiv|Proc|pages|pp|doi|Proceedings|IEEE|ACM)\b", l[4])) else t
                    for l,t in zip(lines,tagged,strict=True)]
                p["float"] = True
            else:
                p["regions"] = [role if t in ("references","private") else t for t in tagged]
            p["inferred_science"] = True
            if not mixed:
                state = role
        else:
            role = "reference_only" if hits["references"] else "private_only"
        p["role"] = role
        if ref_start and p["page"] < ref_start and role == "appendix":
            p["role"] = "main"
        p["reference_start"] = ref_start
        p["mixed"] = bool(((hits["main"] or hits["appendix"]) and hits["references"]) or p.get("float"))
    return pages


def included(page, strategy):
    if strategy not in ("V-All", "V-Smart", "V-MainOnly"):
        raise ValueError("unknown visual policy")
    if page["role"] == "main":
        return True
    return page["role"] == "appendix" and (strategy == "V-All" or strategy == "V-Smart" and bool(page["evidence"]))


def load(row):
    return json.loads(gzip.decompress((OUT / "layout" / (blind(row)+".json.gz")).read_bytes()))


def run():
    registered()
    from ..stage2.common import deps
    deps()
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    for ix, row in enumerate(roster(), 1):
        target = "layout/" + blind(row) + ".json.gz"
        if not (OUT / target).exists():
            if digest(pdf(row)) != row["source"]["sha256"]:
                raise ValueError("changed source")
            with pymupdf.open(pdf(row)) as doc:
                data = read_pages(doc)
                put(target, gzip.compress(wire(data).encode(), compresslevel=1, mtime=0))
        if ix % 50 == 0:
            print("native layouts", ix, flush=True)


if __name__ == "__main__":
    run()
