"""Local, display-only illustrations. Never pass image bytes or PDF context to a reader."""

import base64
import io
import math
import re
import threading
from collections import defaultdict
from typing import NamedTuple

from .inputs import LIMIT

# PDFium is process-global and cannot be used concurrently across documents.
_PDF_LOCK = threading.Lock()
_CAPTION = re.compile(r"\b(fig(?:ure)?\.?|table)\s+([A-Z]?\d+(?:\.\d+)*|[IVX]+)\s*[.:]\s+", re.I)
_MAX_PIXELS = 16_000_000
_MAX_BYTES = 12 * 1024 * 1024


class Crop(NamedTuple):
    data: str
    span: tuple[int, int] | None


def _png(image):
    """Re-encode only the pixels. Drop profiles, comments, file names and EXIF."""
    buffer = io.BytesIO()
    clean = image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB")
    clean.info.clear()
    clean.thumbnail((2200, 2200))
    clean.save(buffer, "PNG")
    if buffer.tell() > _MAX_BYTES:
        raise ValueError("Image too large.")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _crop(page, rect):
    width, height = page.get_size()
    left, bottom, right, top = rect
    if (page.get_rotation() or not all(math.isfinite(x) for x in (*rect, width, height))
            or not 0 <= left < right <= width or not 0 <= bottom < top <= height
            or max(width, height) > 6000):
        raise ValueError("Ambiguous page geometry.")
    scale = min(3.5, 2100 / max(right - left, top - bottom))
    bitmap = page.render(scale=scale, crop=(left, bottom, width - right, height - top), draw_annots=False)
    try:
        return _png(bitmap.to_pil())
    finally:
        bitmap.close()


def local_image(path):
    """Read a confined, explicitly referenced image, never an embedded program or URL."""
    from PIL import Image

    if path.stat().st_size > LIMIT:
        return None
    if path.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        with _PDF_LOCK, pdfium.PdfDocument(path) as doc:
            if len(doc) == 1:
                page = doc[0]
                return _crop(page, (0, 0, *page.get_size()))
        return None
    with Image.open(path, formats=("PNG", "JPEG", "WEBP")) as image:
        if image.width * image.height > _MAX_PIXELS:
            return None
        return _png(image)


def _letters(text):
    return "".join(c for c in text.casefold() if c.isalpha())


def caption(text):
    """Match by caption content, independently of float order or paragraph number."""
    text = re.sub(r"^(?:\s*\\[a-zA-Z]+\s*)+", "", text)
    label = _CAPTION.match(text)
    return _letters(text[label.end() if label else 0:][:160])[:32]


def _drawing(page, at, table):
    """Find a single adjacent image/form, or aligned rules around a tabular block."""
    import pypdfium2.raw as pdf

    width, height = page.get_size()
    x, y = at
    kinds = [pdf.FPDF_PAGEOBJ_PATH] if table else [pdf.FPDF_PAGEOBJ_IMAGE, pdf.FPDF_PAGEOBJ_FORM]
    candidates = []
    for obj in page.get_objects(filter=kinds, max_depth=1):
        left, bottom, right, top = obj.get_bounds()
        if right - left < width * .13 or left - .23 * width > x or right + 12 < x:
            continue
        if table:
            if top - bottom < 3 and right - left > width * .25:
                candidates.append((left, bottom, right, top))
        elif 12 < top - bottom < .78 * height:
            gap = min(abs(bottom - y), abs(top - y))
            if gap < 88 and (top <= y or bottom >= y):
                candidates.append((gap, (left, bottom, right, top)))
    if not table:
        candidates.sort()
        if candidates and (len(candidates) == 1 or candidates[1][0] > candidates[0][0] + 15):
            return candidates[0][1]
        return None
    # Refuse to join unrelated rules across columns or another float.
    groups = []
    for side in (1, -1):
        lines = sorted((b for b in candidates if side * (b[1] - y) > 0), key=lambda b: abs(b[1] - y))
        if len(lines) < 3 or abs(lines[0][1] - y) > 75:
            continue
        aligned = []
        for b in lines:
            if abs(b[0] - lines[0][0]) > 3 or abs(b[2] - lines[0][2]) > 3:
                break
            if aligned and abs(b[1] - aligned[-1][1]) > height / 4:
                break
            aligned.append(b)
            if len(aligned) >= 3 and b[3] - b[1] >= .95 * (lines[0][3] - lines[0][1]):
                break
        if len(aligned) >= 3:
            groups.append((min(b[0] for b in aligned), min(b[1] for b in aligned),
                           max(b[2] for b in aligned), max(b[3] for b in aligned)))
    return groups[0] if len(groups) == 1 else None


def _equations(textpage, text, records):
    """Use a page crop only for a whole, uniquely located mathematical line."""
    for line in re.finditer(r"[^\r\n]{5,300}", text):
        raw = line[0].strip()
        if (not re.search(r"[=≤≥≠≈∑∫∏]", raw) or len(re.findall(r"[a-zA-Z]{4,}", raw)) > 1
                or len(raw) > 200 or text.count(raw) != 1):
            continue
        key = "".join(raw.split())
        if len(key) < 8:
            continue
        matches = []
        for unit, (compact, offsets) in records.items():
            pos = compact.find(key)
            if pos >= 0:
                if compact.find(key, pos + 1) >= 0:
                    matches.clear()
                    break
                matches.append((unit, (offsets[pos], offsets[pos + len(key) - 1] + 1)))
        if len(matches) != 1:
            continue
        boxes = [textpage.get_charbox(i) for i in range(line.start(), line.end()) if not text[i].isspace()]
        l, b, r, t = (fn(box[i] for box in boxes) for i, fn in enumerate((min, min, max, max)))
        if r - l > 35 and 4 < t - b < 42:
            yield matches[0][0], matches[0][1], (l - 2, b - 3, r + 2, t + 3)


def pdf_images(path, records, *, equations=False):
    """Match captions before rendering. A repeated caption or uncertain box gives no crop."""
    import pypdfium2 as pdfium

    if path.stat().st_size > LIMIT:
        return {}
    wanted = defaultdict(list)
    for record in records:
        if record["kind"] in ("figure", "table"):
            key = caption(record["text"])
            if len(key) >= 10:
                label = _CAPTION.match(record["text"])
                number = label[2].casefold() if label else None
                wanted[(record["kind"], key, number)].append(record["id"])
    lines = {}
    if equations:
        for record in records:
            if record["kind"] in ("formula", "paragraph", "theorem"):
                raw = record["text"]
                offsets = [i for i, c in enumerate(raw) if not c.isspace()]
                lines[record["id"]] = ("".join(raw.split()), offsets)
    matches = defaultdict(list)
    with _PDF_LOCK, pdfium.PdfDocument(path) as doc:
        if len(doc) > 300:
            return {}
        for index in range(len(doc)):
            page = doc[index]
            try:
                textpage = page.get_textpage()
                text = textpage.get_text_range()
                for label in _CAPTION.finditer(text):
                    kind = "table" if label[1].lower() == "table" else "figure"
                    title = _letters(text[label.end():label.end() + 160])
                    for (typ, key, number), ids in wanted.items():
                        if number and number != label[2].casefold():
                            continue
                        if kind == typ and len(ids) == 1 and title.startswith(key):
                            at = textpage.get_charbox(label.start())[:2]
                            rect = _drawing(page, at, kind == "table")
                            matches[ids[0]].append((index, rect, None))
                if equations:
                    for unit, span, rect in _equations(textpage, text, lines):
                        matches[unit].append((index, rect, span))
            finally:
                page.close()
        out = {}
        budget = _MAX_BYTES
        for unit, candidates in matches.items():
            if len(candidates) != 1:
                continue
            index, rect, span = candidates[0]
            if rect is None:
                continue
            page = doc[index]
            try:
                data = _crop(page, rect)
                if len(data) <= budget:
                    out[unit] = Crop(data, span)
                    budget -= len(data)
            except (ValueError, OSError):
                continue
            finally:
                page.close()
        return out
