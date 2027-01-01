"""Typeset delimited TeX in an offline report without changing its source text."""

import re
import unicodedata
from html import escape, unescape
from xml.etree.ElementTree import Element, SubElement, tostring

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


def _tree(tex, display):
    if not tex.strip() or _DEFINITION.search(tex) or "\n\n" in tex:
        return None
    try:
        tree = Converter(display="block" if display else "inline").convert_to_element(tex)
        for node in tree.iter():
            if node.tag not in _TAGS or not _ATTRS.issuperset(node.attrib):
                return None
            if node.tag in _ARITY and len(node) != _ARITY[node.tag]:
                return None
            if node.text:
                # The converter uses numeric character references for operators.
                # Decode them as text, then let the XML serializer escape them.
                node.text = unescape(node.text)
                if node.tag == "mi" and node.text == "~":
                    node.tag, node.text = "mo", "∼"
                # Some sized fences retain their TeX escape in the converter.
                if node.tag == "mo" and node.text in (r"\{", r"\}"):
                    node.text = node.text[1]
                if "\\" in node.text:
                    return None
        return tree
    except Exception:
        # A partial PDF fragment or unsupported command must not lose a report.
        return None


def _markup(tree, raw, display):
    """Preserve raw copy, search and evidence offsets in the light DOM."""
    if tree is None:
        return escape(raw)
    markup = tostring(tree, encoding="unicode", short_empty_elements=False)
    kind = "fr-math fr-display" if display else "fr-math"
    return (f'<span class="{kind}"><template shadowrootmode="open">{markup}</template>'
            f'{escape(raw)}</span>')


def formula(raw, tex, *, display=False):
    return _markup(_tree(tex, display), raw, display)


def _expressions(text, macros):
    """Recognize delimited formulas, preserving literal prices and escaped dollars."""
    for match in MATH.finditer(text):
        raw = match[0]
        if raw.startswith("$") and not raw.startswith("$$") and raw[1].isdigit():
            # A second price can look like the end of an inline formula.
            if text[match.end():match.end() + 1].isdigit() or raw[-2].isspace():
                continue
        if match[1]:
            tex = raw
            if match[1].rstrip("*") in ("math", "displaymath", "equation"):
                tex = raw.split("}", 1)[1].rsplit(r"\end", 1)[0]
        else:
            edge = 1 if raw.startswith("$") and not raw.startswith("$$") else 2
            tex = raw[edge:-edge]
        display = raw.startswith(("$$", r"\[")) or bool(match[1] and match[1] != "math")
        if macros:
            tex = re.sub(r"\\[a-zA-Z]+", lambda m: macros.get(m[0], m[0]), tex)
        yield match.start(), match.end(), tex, display


_SUB = str.maketrans("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")
_SUP = str.maketrans("0123456789+−=()in", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ")


def _linear(node, unicode_scripts):
    """Spell a restricted MathML tree as text. Never infer a tree from prose."""
    if node.tag in ("mi", "mo", "mn"):
        value = node.text or ""
        if node.attrib.get("mathvariant") == "double-struck":
            return value.translate(str.maketrans("CHNPQRZ", "ℂℍℕℙℚℝℤ"))
        if value and "MATHEMATICAL BOLD" in unicodedata.name(value[0], ""):
            return unicodedata.normalize("NFKC", value)
        return value
    if node.tag == "mspace":
        return ""
    children = [_linear(n, unicode_scripts) for n in node]
    if None in children:
        return None
    if node.tag in ("math", "mrow"):
        return "".join(children)
    if node.tag == "mfrac" and all(len(v) == 1 for v in children):
        return "/".join(children)
    if node.tag == "mover" and children[1] == "¯":
        return children[0] + "\u0304"
    if node.tag in ("msup", "msub", "msubsup"):
        result = children[0]
        for i, script in enumerate(children[1:], 1):
            sub = i == 1 and node.tag != "msup"
            alphabet = _SUB if sub else _SUP
            if unicode_scripts and all(ord(c) in alphabet for c in script):
                result += script.translate(alphabet)
            else:
                if len(script) > 1 and not script.isalpha():
                    script = "(" + script + ")"
                result += ("_" if sub else "^") + script
        return result
    return None


def _pattern(value):
    # Allow spacing differences around operators, but never join prose words.
    parts = []
    for i, c in enumerate(value):
        if i and not (value[i - 1].isascii() and c.isascii() and value[i - 1].isalpha() and c.isalpha()):
            parts.append(r"[ \t]*")
        parts.append("[−-]" if c == "−" else re.escape(c))
    return "".join(parts)


def _inline(children):
    tree = Element("math", xmlns="http://www.w3.org/1998/Math/MathML", display="inline")
    SubElement(tree, "mrow").extend(children)
    return tree


def _key(text):
    return re.sub(r"\s+", "", text).replace("-", "−")


def _signature(tree):
    # TeX grouping of a single operator does not change its value.
    return re.sub(rb"<mrow>(<mo>[^<]+</mo>)</mrow>", rb"\1", tostring(tree))


def _context(text, at):
    # A lone letter can also be an article. Require the same preceding words.
    return tuple(re.findall(r"[a-zA-Z]+", text[max(0, at - 48):at])[-2:])


class Typesetter:
    """Render literal TeX and unambiguous transcriptions of source equations."""

    def __init__(self, macros=None, original=""):
        self.macros = macros or {}
        self.skipped = False
        self.aliases = {}
        self.contexts = set()
        for start, _, tex, display in _expressions(original, self.macros):
            if len(tex) > 512 or len(self.aliases) >= 512:
                continue
            for part in re.split(r"\\qquad\b", tex) if display else [tex]:
                tree = _tree(part.strip(), display)
                if tree is None:
                    continue
                self._index(tree, display, _context(original, start))
                # Notes often refer to just one quantity from a longer expression.
                for node in tree.iter():
                    if node.tag in ("msub", "msup", "msubsup") or (
                        node.tag == "mi" and node.text and not node.text.isascii()
                    ):
                        self._index(_inline([node]), False, ())
        patterns = [_pattern(k) for k in sorted(self.aliases, key=len, reverse=True) if self.aliases[k]]
        self.pattern = re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)") if patterns else None

    def _index(self, tree, display, context):
        for scripts in (True, False):
            value = _linear(tree, scripts)
            if not value:
                continue
            key = _key(value)
            if not key or len(key) > 512:
                continue
            if key.isascii() and key.isalpha():
                if len(key) != 1 or not context:
                    continue
                self.contexts.add((key, context))
            elif key.isascii() and not re.search("[A-Za-z]", key):
                continue
            if key not in self.aliases:
                self.aliases[key] = (tree, display)
            elif self.aliases[key]:
                other, block = self.aliases[key]
                if block != display or _signature(other) != _signature(tree):
                    self.aliases[key] = None

    def _matches(self, text, start, end):
        if self.pattern is None:
            return
        for match in self.pattern.finditer(text, start, end):
            raw = match[0]
            key = _key(raw)
            if key.isascii() and key.isalpha() and (key, _context(text, match.start())) not in self.contexts:
                continue
            pair = self.aliases.get(key)
            if pair:
                tree, display = pair
                yield match.start(), match.end(), _markup(tree, raw, display)

    def quote_parts(self, text, quote):
        """Split only between whole MathML siblings, never through a fraction or script."""
        pair = self.aliases.get(_key(text))
        if not pair or quote == text:
            return None
        tree, display = pair
        if len(tree) != 1 or tree[0].tag != "mrow":
            return None
        children = list(tree[0])
        a = text.index(quote)
        b = a + len(quote)
        for scripts in (True, False):
            positions = {0: 0}
            value = ""
            for i, child in enumerate(children, 1):
                value += _key(_linear(child, scripts) or "")
                positions[len(value)] = i
            left = positions.get(len(_key(text[:a])))
            right = positions.get(len(_key(text[:b])))
            if value == _key(text) and left is not None and right is not None and left < right:
                def piece(nodes, raw):
                    return _markup(_inline(nodes), raw, False) if nodes else escape(raw)

                return (piece(children[:left], text[:a]), piece(children[left:right], text[a:b]),
                        piece(children[right:], text[b:]), display)
        return None

    def spans(self, text):
        offset = 0
        for start, end, tex, display in _expressions(text, self.macros):
            yield from self._matches(text, offset, start)
            raw = text[start:end]
            rendered = formula(raw, tex, display=display)
            if rendered == escape(raw):
                self.skipped = True
            yield start, end, rendered
            offset = end
        yield from self._matches(text, offset, len(text))

    def __call__(self, text):
        return render_range(text, list(self.spans(text)), 0, len(text))


def render_range(text, spans, start, end):
    parts = []
    cursor = start
    for a, b, html in spans:
        if start <= a and b <= end:
            parts.extend([escape(text[cursor:a]), html])
            cursor = b
    parts.append(escape(text[cursor:end]))
    return "".join(parts)


def math_text(text):
    return Typesetter()(text)
