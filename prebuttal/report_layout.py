"""Recover optional presentation data after review. Never rewrite a reading record."""

import re
from collections import defaultdict
from pathlib import Path

from .inputs import LIMIT, load_input
from .latex import COMMENT, latex_paper
from .reading_units import _blocks, reading_units, visible_text
from .report_math import Typesetter
from .report_media import caption, local_image, pdf_images
from .sentences import HEAD
from .source import mask, prepare

_SIMPLE_MACRO = re.compile(
    r"\\(?:newcommand|providecommand)\*?\s*\{\s*(\\[a-zA-Z]+)\s*\}\s*"
    r"\{\s*(\\(?:mathcal|mathbf|mathbb|mathsf|mathit|mathrm)\{[a-zA-Z]\})\s*\}"
)
_IMAGE = re.compile(r"!\[[^\]\n]*\]\(\s*<?([^<>()\n]+?)>?\s*\)")
_MISSING_IMAGE = "Some illustrations could not be matched safely. Check the original manuscript."
_MISMATCH = "The layout source did not match the saved reading. Showing the recorded text."


def _image_file(root, folders, name):
    """Restrict assets to static, local image files inside the manuscript directory."""
    if not name or re.search(r"[\\{}\x00-\x1f:?#%~]", name) or Path(name).is_absolute():
        return None
    suffixes = (".pdf", ".png", ".jpg", ".jpeg", ".webp")
    for folder in folders:
        paths = [folder / name] if Path(name).suffix else [folder / (name + s) for s in suffixes]
        for path in paths:
            path = path.resolve()
            if path.is_relative_to(root) and path.suffix.lower() in suffixes and path.is_file():
                return path
    return None


class _Tex:
    """Hooks for the existing parser, enabled only on the local layout pass."""

    def __init__(self, root):
        self.root = root
        self.macros = {}
        self.floats = []
        self.paths = []
        self.graphics = []

    def definition(self, definition):
        match = _SIMPLE_MACRO.fullmatch(definition)
        if match:
            self.macros[match[1]] = match[2]

    def directories(self, value):
        self.paths = [self.root / item for item in re.findall(r"\{([^{}]*)\}", value)[:16]]

    def graphic(self, folder, value):
        self.graphics.append((folder, value))

    def float_block(self, kind, text, raw):
        # Keep literal ampersands distinct from cell separators after screening.
        text = visible_text(mask(text))
        if kind == "table":
            raw = COMMENT.sub(r"\1", raw)
            hints = [m[0] == "&" for m in re.finditer(r"\\&|&", raw)]
            self.floats.append((kind, text, hints))
        else:
            self.floats.append((kind, text, self.graphics))
            self.graphics = []


def _consistent(units, records):
    """An older transcription can reorder floats and expand reference labels."""
    if [u["text"] for u in units[:len(records)]] == [r["text"] for r in records]:
        return True

    def phrases(rows):
        words = re.findall(r"[^\W\d_]{3,}", " ".join(r["text"].casefold() for r in rows))
        return set(zip(words, words[1:], words[2:], words[3:]))

    original, read = phrases(units), phrases(records)
    common = original & read
    return len(common) >= 8 and len(common) > .45 * len(read)


class Layout:
    def __init__(self, records, source=None, pdf=None):
        self.math = Typesetter()
        self.images = defaultdict(list)
        self.separators = {}
        self.equations = {}
        self.notes = []
        self._budget = 16 * 1024 * 1024
        if not records:
            return
        try:
            path = Path(source).expanduser().resolve() if source else None
            if path and path.suffix.lower() in (".tex", ".md", ".markdown"):
                if not self._match(path, records):
                    self.warn(_MISMATCH)
                    return
                if path.suffix.lower() == ".tex" and not pdf:
                    sibling = path.with_suffix(".pdf")
                    if sibling.is_file() and not sibling.is_symlink():
                        pdf = sibling
            elif path and path.suffix.lower() == ".pdf":
                pdf = pdf or path
            if pdf:
                # Use the compiled manuscript when a figure is generated at build time.
                pending = [r for r in records if not self.images.get(r["id"])
                           and r["id"] not in self.separators and not pipe_table(r["text"])]
                direct = not path or path.suffix.lower() == ".pdf"
                if direct or any(r["kind"] in ("figure", "table") for r in pending):
                    for unit, crop in pdf_images(Path(pdf), pending, equations=direct).items():
                        if crop.span:
                            self.equations[unit] = crop
                        else:
                            self._add(unit, crop.data)
        except Exception:
            # Optional decoders can reject malformed manuscripts independently of the reader.
            self.warn("Some source formatting could not be recovered. Showing the recorded text where needed.")
        if any(r["kind"] == "figure" and not self.images.get(r["id"]) for r in records):
            self.warn(_MISSING_IMAGE)

    def warn(self, message):
        if message not in self.notes:
            self.notes.append(message)

    def _add(self, unit, data):
        if data and len(data) <= self._budget:
            self.images[unit].append(data)
            self._budget -= len(data)
        else:
            self.warn(_MISSING_IMAGE)

    def _file(self, unit, root, folders, name):
        try:
            path = _image_file(root, folders, name)
            if path:
                self._add(unit, local_image(path))
                return True
        except Exception:
            self.warn(_MISSING_IMAGE)
        return False

    def _match(self, path, records):
        root = path.parent
        if path.suffix.lower() == ".tex":
            hints = _Tex(root)
            paper = latex_paper(path, "intro", LIMIT, layout=hints)
        else:
            hints = None
            paper = load_input(path, "intro", root, offline=True)
        text = prepare(paper, "intro").intro_text
        units = reading_units(paper, text, [])
        if not _consistent(units, records):
            return False
        if hints is None:
            self._markdown(root, paper, text, records)
            return True
        transcribed = any(a["text"] != b["text"] for a, b in zip(units, records))
        self.math = Typesetter(hints.macros, text if transcribed else "")
        for kind, block, info in hints.floats:
            if not block:
                continue
            candidates = [r for r in records if r["kind"] == kind and r["text"] == block]
            if not candidates and kind == "figure" and len(caption(block)) >= 10:
                candidates = [r for r in records if r["kind"] == kind and caption(r["text"]) == caption(block)]
            if len(candidates) != 1:
                continue
            unit = candidates[0]["id"]
            if kind == "table" and len(info) == block.count("&"):
                self.separators[unit] = info
            elif kind == "figure":
                for folder, name in info:
                    self._file(unit, root, [root, folder, *hints.paths], name)
        return True

    def _markdown(self, root, paper, text, records):
        pending = []
        index = 0
        text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
        for kind, block in _blocks(paper, text, []):
            pending.extend(m[1] for m in _IMAGE.finditer(block))
            shown = visible_text(HEAD.fullmatch(block)[2] if kind == "heading" else block)
            if not shown:
                continue
            if index >= len(records):
                return
            record = records[index]
            if shown != record["text"]:
                self.warn(_MISMATCH)
                return
            for name in pending:
                if not self._file(record["id"], root, [root], name):
                    self.warn(_MISSING_IMAGE)
            pending.clear()
            index += 1
        if pending and index == len(records):
            for name in pending:
                if not self._file(records[-1]["id"], root, [root], name):
                    self.warn(_MISSING_IMAGE)


def pipe_table(text):
    # Markdown permits omitting both outer pipes. Require a delimiter row in that case.
    return any(line.lstrip().startswith("|") and line.count("|") >= 2
               or re.fullmatch(r"\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)+\s*\|?\s*", line)
               for line in text.splitlines())


def table_rows(text, separators, formulas):
    """Return cell offsets, leaving captions, separators and rules in the original string."""
    rows = []
    pipe = separators is None and pipe_table(text)
    if not pipe and not separators:
        return []
    allowed = set()
    if not pipe:
        allowed = {m.start() for m, keep in zip(re.finditer("&", text), separators) if keep}
    for line in re.finditer(r"[^\n]+", text):
        points = [line.start() + m.start() for m in re.finditer(r"(?<!\\)\|" if pipe else "&", line[0])]
        points = [p for p in points if (pipe or p in allowed) and not any(a <= p < b for a, b, _ in formulas)]
        if not points:
            continue
        left, right = line.span()
        if pipe:
            if not text[left:points[0]].strip():
                left = points.pop(0) + 1
            if points and not text[points[-1] + 1:right].strip():
                right = points.pop()
        cells = [(a + 1, b) for a, b in zip([left - 1, *points], [*points, right])]
        if pipe and all(re.fullmatch(r"\s*:?-{3,}:?\s*", text[a:b]) for a, b in cells):
            if len(rows) != 1 or len(cells) != len(rows[0]):
                return []
            continue
        if len(cells) < 2 or len(cells) > 20 or (rows and len(cells) != len(rows[0])):
            return []
        rows.append(cells)
    # Never hide prose between or after rows as if it were a table rule.
    for i, row in enumerate(rows):
        end = rows[i + 1][0][0] if i + 1 < len(rows) else len(text)
        gap = text[row[-1][1]:end]
        rules = r"[\s|:-]*" if pipe else r"(?:\s|\\(?:toprule|bottomrule|midrule|hline))*"
        if not re.fullmatch(rules, gap):
            return []
    return rows if len(rows) >= 2 else []
