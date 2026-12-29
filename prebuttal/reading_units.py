"""Recover reading order without reusing or changing the score's sentence excerpts."""

import re

from .sentences import HEAD, protect_math
from .source import RESULT_START, mask

# The visible words in a link are manuscript text. File names, citation keys,
# cross-reference labels and the contents of comments are not.
_LINK = re.compile(r"(!?)\[([^\]\n]*)\](?:\([^)\n]*\)|\[[^\]\n]*\])")
_HIDDEN = re.compile(
    r"<!--.*?(?:-->|\Z)|<[^>\n]+(?:href|src|id)\s*=[^>]*>"
    r"|^[ \t]*\[[^\]\n]+\]:[ \t]+\S+.*?$|\{#[^}\n]+\}"
    r"|\\(?:label|includegraphics|input|include|bibliography|hypertarget)\*?(?:\[[^\]]*\])?\s*\{[^}]*\}",
    re.I | re.M | re.S,
)
_REFERENCE = re.compile(
    r"\\(?:[a-z]*ref[a-z]*|[a-z]*cite[a-z]*|hyperlink)\*?(?:\[[^\]]*\])*\s*\{[^}]*\}"
    r"|\\hyperref\[[^\]]*\]|\[-?@[^\]]*\]",
    re.I,
)
_FLOAT = re.compile(r"^(figure|fig\.|table)\s*(?:[A-Z]?\d+|[IVX]+)\b[.: ]", re.I)
_DISPLAY = re.compile(r"^(?:\$\$|\\\[|\\begin\{(?:equation|align|gather|multline|displaymath))")
_BULLET = re.compile(r"^(?:[-*+]|\d+\.)\s+")
_END = re.compile(r"""[.!?。！？]["')\]]*$""")

PDF_NOTE = (
    "PDF text only. Paragraphs and reading order are inferred from line breaks. "
    "Check columns, running headers, formulas, tables and captions against the PDF. Images were not read."
)
TEX_NOTE = (
    "LaTeX source order may differ from the printed order of floats. "
    "Images are omitted and reference keys are hidden."
)


def visible_text(text):
    text = re.sub(r"<(?:img\b[^>]*|a\s+href\s*=[^>]*|/a)>", "", text, flags=re.I)
    text = _LINK.sub(lambda m: "" if m[1] else m[2], text)
    text = _HIDDEN.sub("", text)
    return _REFERENCE.sub("[reference]", text).strip()


def _kind(line):
    if HEAD.fullmatch(line):
        return "heading"
    if RESULT_START.match(line):
        return "theorem"
    if label := _FLOAT.match(line):
        return "table" if label[1].lower() == "table" else "figure"
    if line.startswith("|") and line.count("|") >= 2:
        return "table"
    if _DISPLAY.match(line):
        return "formula"
    return "paragraph"


def _paragraphs(text, breaks=(), *, split_lines=False):
    lines = text.split("\n")
    protected = protect_math(text)
    kind, start, offset = "paragraph", 0, 0
    for index, line in enumerate(lines):
        stripped = line.strip()
        end = offset + len(line)
        boundary = not offset or protected[offset - 1] == "\n"
        if boundary:
            current = _kind(stripped)
            previous = lines[index - 1].strip() if index else ""
            table = current == kind == "table" and stripped.startswith("|")
            split = (
                not stripped or index in breaks or kind == "heading"
                or (current != "paragraph" and not table)
                or (kind == "table" and previous.startswith("|") and not table)
                or kind == "formula"
                or _BULLET.match(stripped)
                or (split_lines and _END.search(previous) and stripped[:1].isupper()
                    and not re.search(r"\b(?:Fig|Eq|Sec|Dr|et al)\.$", previous))
            )
            if split or not previous:
                if part := text[start:offset].strip():
                    yield kind, part
                start, kind = offset, current
        offset = end + 1
    if part := text[start:].strip():
        yield kind, part


def _blocks(paper, text, notes):
    breaks = getattr(paper, "pdf_breaks", ())
    if hasattr(paper, "pdf_breaks"):
        notes.append(PDF_NOTE)
        if len(text.splitlines()) != len(paper["introduction"].splitlines()):
            breaks = ()  # Removed lines can invalidate original line numbers.
    if hasattr(paper, "reading_blocks"):
        notes.append(TEX_NOTE)
    cursor = 0
    for kind, block in getattr(paper, "reading_blocks", ()):
        # Only use a structural hint if it matches screened text. Never
        # substitute raw LaTeX content for masked or dropped material.
        block = mask(block)
        index = text.find(block, cursor)
        if index == -1 or text.find(block, index + 1) != -1:
            notes.append("Some LaTeX block boundaries could not be recovered unambiguously.")
            continue
        yield from _paragraphs(text[cursor:index])
        cursor = index + len(block)
        yield kind, text[index:cursor]
    yield from _paragraphs(text[cursor:], breaks, split_lines=not hasattr(paper, "reading_blocks"))


def reading_units(paper, text, notes):
    """Use only the screened introduction as a source of model-visible text."""
    if not hasattr(paper, "reading_blocks") and not hasattr(paper, "pdf_breaks"):
        if re.search(r"!\[|<img\b|\\includegraphics", text, re.I):
            notes.append("Images were not read. Check captions and figure references against the original.")
        if "\n" in text and not re.search(r"\n\s*\n", text):
            notes.append("No blank lines separate paragraphs. Check the inferred boundaries between wrapped lines.")
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
    units = []
    for kind, block in _blocks(paper, text, notes):
        visible = visible_text(HEAD.fullmatch(block)[2] if kind == "heading" else block)
        if visible:
            units.append({"id": f"P{len(units) + 1:02d}", "kind": kind, "text": visible})
    notes[:] = list(dict.fromkeys(notes))
    return units
