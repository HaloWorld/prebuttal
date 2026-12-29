"""Typeset delimited TeX in an offline report without changing its source text."""

import re
from html import escape, unescape
from xml.etree.ElementTree import tostring

from latex2mathml.converter import Converter

from .sentences import MATH

# Accept only presentation MathML. Manuscripts cannot supply links, styles,
# user-defined commands or arbitrary HTML through the conversion step.
_TAGS = frozenset("""
    math mrow mi mn mo mtext ms mspace mfrac msub msup msubsup msqrt mroot
    mover munder munderover mtable mtr mtd mstyle menclose mpadded mphantom
    mmultiscripts mprescripts none
""".split())
_ATTRS = frozenset("""
    xmlns display displaystyle mathvariant stretchy symmetric fence separator
    accent accentunder movablelimits largeop form lspace rspace width height
    depth scriptlevel linethickness notation rowspacing columnspacing rowalign
    columnalign rowlines columnlines minsize maxsize
""".split())
_ARITY = {
    "mfrac": 2, "msub": 2, "msup": 2, "msubsup": 3, "mroot": 2,
    "mover": 2, "munder": 2, "munderover": 3,
}
_DEFINITION = re.compile(r"\\(?:def|newcommand|newenvironment|DeclareMathOperator)\b")


def formula(raw, tex, *, display=False):
    """Preserve raw copy, search and evidence offsets in the light DOM."""
    if not tex.strip() or _DEFINITION.search(tex) or "\n\n" in tex:
        return escape(raw)
    try:
        tree = Converter(display="block" if display else "inline").convert_to_element(tex)
        for node in tree.iter():
            if node.tag not in _TAGS or not _ATTRS.issuperset(node.attrib):
                return escape(raw)
            if node.tag in _ARITY and len(node) != _ARITY[node.tag]:
                return escape(raw)
            if node.text:
                # The converter uses numeric character references for operators.
                # Decode them as text, then let the XML serializer escape them.
                node.text = unescape(node.text)
                if node.tag == "mi" and node.text == "~":
                    node.tag, node.text = "mo", "∼"
                if "\\" in node.text:
                    return escape(raw)
        markup = tostring(tree, encoding="unicode", short_empty_elements=False)
    except Exception:
        # A partial PDF fragment or unsupported command must not lose a report.
        return escape(raw)
    kind = "fr-math fr-display" if display else "fr-math"
    return (f'<span class="{kind}"><template shadowrootmode="open">{markup}</template>'
            f'{escape(raw)}</span>')


def math_text(text):
    """Render complete formulas only, preserving literal prices and escaped dollars."""
    parts = []
    offset = 0
    for match in MATH.finditer(text):
        raw = match[0]
        if raw.startswith("$") and not raw.startswith("$$") and raw[1].isdigit():
            # A second price can look like the end of an inline formula.
            if text[match.end():match.end() + 1].isdigit() or raw[-2].isspace():
                continue
        parts.append(escape(text[offset:match.start()]))
        if match[1]:
            tex = raw
            if match[1].rstrip("*") in ("math", "displaymath", "equation"):
                tex = raw.split("}", 1)[1].rsplit(r"\end", 1)[0]
        else:
            edge = 1 if raw.startswith("$") and not raw.startswith("$$") else 2
            tex = raw[edge:-edge]
        display = raw.startswith(("$$", r"\[")) or bool(match[1] and match[1] != "math")
        parts.append(formula(raw, tex, display=display))
        offset = match.end()
    return "".join(parts) + escape(text[offset:])
