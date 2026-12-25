"""Shared sentence and passage boundaries in the screened manuscript."""

import re
from itertools import chain

HEAD = re.compile(r"^[ \t]*(#{1,6})[ \t]+(.+?)[ \t]*$", re.MULTILINE)
_BOUNDARY = re.compile(
    rf"(?P<heading>{HEAD.pattern})|\n[ \t\r]*\n|"
    r"""[。！？]+[”’」』）】"']*|[.!?][”’"')\]]*(?=\s|$)""",
    re.MULTILINE,
)
_ABBREVIATION = re.compile(
    r"\b(?:(?:fig|eq|tab|sec|prop|thm|lem|cor|def|app)s?|e\.g|i\.e|cf|vs|dr|prof)\.$",
    re.IGNORECASE,
)
_AUTHORS = re.compile(r"\bet\s+al\.$", re.IGNORECASE)
_AUTHOR_CONTINUATION = re.compile(r"\s*[\[(0-9a-z]")
# Bound the search for a closing delimiter in incomplete TeX and PDF extracts.
_MATH = re.compile(
    r"(?<!\\)\$\$.{0,8192}?(?<!\\)\$\$|(?<!\\)\$(?:\\.|[^$\\\n]|\n(?!\n)){1,8192}\$|"
    r"\\\(.{0,8192}?\\\)|\\\[.{0,8192}?\\\]|"
    r"\\begin\{((?:math|displaymath|equation|align|alignat|flalign|eqnarray|gather|multline)\*?)\}"
    r".{0,8192}?\\end\{\1\}",
    re.DOTALL,
)


def protect_math(text):
    """Treat each delimited formula as a word without moving any source offset."""
    def mask(match):
        raw = match[0]
        # Unpaired delimiters (including prices) must not swallow a heading.
        return raw if HEAD.search(raw) or "\n\n" in raw else "x" * len(raw)

    return _MATH.sub(mask, text)


def _abbreviation(text, end):
    before = text[max(0, end - 16):end]
    return _ABBREVIATION.search(before) or (
        _AUTHORS.search(before) and _AUTHOR_CONTINUATION.match(text, end)
    )


def sentence_ends(text):
    """Yield exclusive offsets, including both sides of a standalone heading."""
    for match in _BOUNDARY.finditer(text):
        if match["heading"]:
            yield match.start()
        elif match[0] == "." and _abbreviation(text, match.end()):
            continue
        yield match.end()


_HAN = r"\u3400-\u9fff，；、：。！？"
_TOKEN = re.compile(rf"(?P<han>[{_HAN}])|[^\s{_HAN}]+")


def _joins_previous(text, last, token):
    if token[0][0] in "，；、：。！？”’」』）】":
        return True
    if token[0].lower() == "al." and text[max(0, last - 2):last].lower() == "et":
        return True
    return text[last - 1] == "." and _abbreviation(text, last)


def passage_groups(text):
    """Aim for 42 words or 84 Han characters, keeping sentences up to 60 words."""
    masked = protect_math(text)
    start = 0
    for end in chain(sentence_ends(masked), (len(text),)):
        last = start
        tokens = _TOKEN.finditer(masked, start, end)
        start = end
        # Two units per space-delimited word, one per Han character.
        pieces = []
        first = None
        total = units = 0
        comma = None
        for token in tokens:
            if first is None:
                first = token.start()
            elif units >= 84 and not _joins_previous(masked, last, token):
                cut, weight = comma or (last, units)
                pieces.append((first, cut))
                first = cut
                while masked[first].isspace():
                    first += 1
                units -= weight
                comma = None
            last = token.end()
            width = 1 if token["han"] else 2
            units += width
            total += width
            if 60 <= units <= 84 and token[0] in "，；、：":
                comma = last, units
        if first is not None:
            pieces.append((first, last))
            yield pieces, total <= 120
