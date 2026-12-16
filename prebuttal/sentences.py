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
_CITATION = re.compile(r"\s*[\[(0-9]")
_MATH = re.compile(
    r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$(?:\\.|[^$\\\n])+\$|"
    r"\\\(.*?\\\)|\\\[.*?\\\]|"
    r"\\begin\{((?:math|displaymath|equation|align|alignat|flalign|eqnarray|gather|multline)\*?)\}.*?\\end\{\1\}",
    re.DOTALL,
)


def protect_math(text):
    """Treat each delimited formula as a word without moving any source offset."""
    return _MATH.sub(lambda match: "x" * len(match[0]), text)


def sentence_ends(text):
    """Yield exclusive offsets, including both sides of a standalone heading."""
    for match in _BOUNDARY.finditer(text):
        if match["heading"]:
            yield match.start()
        elif match[0] == ".":
            end = match.end()
            before = text[max(0, end - 16):end]
            if _ABBREVIATION.search(before) or (
                _AUTHORS.search(before) and _CITATION.match(text, end)
            ):
                continue
        yield match.end()


_HAN = r"\u3400-\u9fff，；、：。！？"
_TOKEN = re.compile(rf"(?P<han>[{_HAN}])|[^\s{_HAN}]+")


def passage_groups(text):
    """Aim for 42 words or 84 Han characters, keeping sentences up to 60 words."""
    masked = protect_math(text)
    start = 0
    for end in chain(sentence_ends(masked), (len(text),)):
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
            elif units >= 84:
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
