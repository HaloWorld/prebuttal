"""Read the structure of a local LaTeX manuscript without running a TeX engine."""

import re
from pathlib import Path

from pylatexenc import latexwalker as lw
from pylatexenc.latex2text import LatexNodes2Text
from pylatexenc.macrospec import EnvironmentSpec, MacroSpec, ParsedMacroArgs

from .source import INTRO_TITLE, clean_title, markdown, private_section

HEADINGS = {"chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4}
AUTHORS = {"author", "authorrunning", "IEEEauthorblockN", "icmlauthor", "name"}
AFFILIATIONS = {
    "affil",
    "affiliation",
    "institute",
    "address",
    "IEEEauthorblockA",
    "icmlaffiliation",
}
METADATA = AUTHORS | AFFILIATIONS | {"email", "thanks", "authornote"}
OPAQUE = {
    "comment",
    "verbatim",
    "verbatim*",
    "Verbatim",
    "lstlisting",
    "minted",
    "filecontents",
    "filecontents*",
    "tikzpicture",
}
DEFINITIONS = {
    "newcommand": "*{[[{",
    "renewcommand": "*{[[{",
    "providecommand": "*{[[{",
    "newenvironment": "*{[[{{",
    "renewenvironment": "*{[[{{",
    "DeclareMathOperator": "*{{",
    "def": "#{",
    "gdef": "#{",
    "edef": "#{",
    "xdef": "#{",
}
DROP = {
    "label",
    "includegraphics",
    "bibliographystyle",
    "usepackage",
    "documentclass",
    "maketitle",
    "title",
    "date",
    "graphicspath",
    "lstinputlisting",
    "inputminted",
    "verb",
    "index",
}
FORMATTING = {
    "textbf",
    "textit",
    "textrm",
    "textsf",
    "texttt",
    "textsc",
    "textnormal",
    "emph",
    "underline",
    "mbox",
    "caption",
}
THEOREMS = {
    "theorem": "Theorem",
    "lemma": "Lemma",
    "proposition": "Proposition",
    "corollary": "Corollary",
    "claim": "Claim",
}
CITES = {
    "cite",
    "citep",
    "citet",
    "citealt",
    "citealp",
    "citeauthor",
    "citeyear",
    "citeyearpar",
    "citenum",
    "autocite",
    "parencite",
    "textcite",
    "nocite",
    "Citep",
    "Citet",
    "Citeauthor",
}
LOCATOR = re.compile(
    r"(?:section|lemma|theorem|proposition|corollary|chapter|page) [0-9]+(?:\.[0-9]+)*",
    re.ASCII | re.IGNORECASE,
)
MATH_ENVS = {
    "math",
    "displaymath",
    "equation",
    "align",
    "alignat",
    "flalign",
    "eqnarray",
    "gather",
    "multline",
}
ANONYMOUS = re.compile(
    r"(?i)^(?:anonymous(?: authors?)?(?: submission)?|匿名(?:作者)?)\W*$"
)
COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)%[^\n]*(?:\n|$)")
STRUCTURAL_MACRO = re.compile(
    r"\\(?:chapter|(?:sub)*section|input|include|bibliography|appendix|author|affiliation)\b"
)
# Ignoring an unknown layout switch in the preamble is safe only when its
# arguments cannot choose manuscript inputs, identities, or later switches.
PREAMBLE_EFFECT = re.compile(
    r"\\(?:"
    + "|".join(sorted(METADATA))
    + r"|includeonly|newif|[A-Za-z@]+(?:true|false))\b"
)
# Some templates open the same float in both branches and close it only once.
# Fold only layout options so the structural parser sees a balanced environment.
FLOAT_OPTIONS = (
    r"(?:\s*\[(?:[!htbpH]+|\s*scale\s*=\s*[\d.]+\s*)\])?"
    r"(?:\s*\\(?:scriptsize|footnotesize|small|normalsize)\b)?\s*"
)
FLOAT_OPENERS = re.compile(
    r"(?m)^[ \t]*\\if[A-Za-z@]+\s+\\begin\s*\{(table\*?|figure\*?|tikzpicture)\}"
    + FLOAT_OPTIONS
    + r"\\else\s*\\begin\s*\{\1\}"
    + FLOAT_OPTIONS
    + r"\\fi\b"
)


class DefinitionArgs:
    """Skip literal macro bodies, whose two halves may contain unmatched environments."""

    def __init__(self, spec):
        self.spec = spec

    def parse_args(self, w, pos, parsing_state=None):
        start = pos
        for kind in self.spec:
            try:
                token = w.get_token(
                    pos, environments=False, include_brace_chars=[("[", "]")]
                )
                while token.tok == "comment":
                    pos = token.pos + token.len
                    token = w.get_token(
                        pos, environments=False, include_brace_chars=[("[", "]")]
                    )
            except lw.LatexWalkerEndOfStream:
                if kind in "*[":
                    continue
                raise
            if kind in "*[" and token.arg != kind:
                continue
            # Primitive definitions have parameters before the replacement group.
            if kind == "#":
                while token.tok != "brace_open":
                    token = w.get_token(token.pos + token.len, environments=False)
                pos = token.pos
                continue
            pos = token.pos + token.len
            if token.tok == "brace_open":
                stack = [token.arg]
                while stack:
                    brackets = [("[", "]")] if stack[-1] == "[" else []
                    token = w.get_token(
                        pos, environments=False, include_brace_chars=brackets
                    )
                    pos = token.pos + token.len
                    if token.tok == "brace_open":
                        stack.append(token.arg)
                    elif token.tok == "brace_close":
                        stack.pop()
        return ParsedMacroArgs(), start, pos - start


class LiteralEnvironment:
    def __init__(self, name):
        self.end = r"\end{" + name + "}"

    def parse_args(self, w, pos, parsing_state=None):
        end = w.s.find(self.end, pos)
        if end < 0:
            raise ValueError("Unclosed LaTeX environment. Check the source or use a PDF.")
        return ParsedMacroArgs(), pos, end - pos


class InputArgs:
    """TeX permits both a braced filename and a space-delimited one."""

    def parse_args(self, w, pos, parsing_state=None):
        token = w.get_token(pos, environments=False)
        while token.tok == "comment":
            token = w.get_token(token.pos + token.len, environments=False)
        if token.tok == "brace_open":
            arg, _, size = w.get_latex_braced_group(
                token.pos, parsing_state=parsing_state
            )
        else:
            match = re.match(r"[^\s%{}\\]+", w.s[token.pos :])
            if not match:
                raise ValueError(
                    "LaTeX includes require static paths. Supply a complete project or a PDF."
                )
            size = len(match[0])
            arg = w.make_node(
                lw.LatexCharsNode,
                chars=match[0],
                pos=token.pos,
                len=size,
                parsing_state=parsing_state,
            )
        return ParsedMacroArgs(argspec="{", argnlist=[arg]), pos, token.pos + size - pos


def parser_context():
    specs = dict.fromkeys(METADATA, "[{")
    specs.update(dict.fromkeys(CITES, "*[[{"))
    specs.update(dict.fromkeys(FORMATTING, "{"))
    specs.update(
        {
            "icmlauthor": "{{",
            "icmlaffiliation": "{{",
            "href": "{{",
            "bibliographystyle": "{",
            "includegraphics": "*[{",
            "newtheorem": "*{[{[",
            "caption": "[{",
            "paragraph": "*[{",
            "graphicspath": "{",
            "includeonly": "{",
            "lstinputlisting": "[{",
            "inputminted": "[{{",
            "newif": "{",
            "ifthenelse": "{{{",
            "inst": "{",
            "orcidID": "{",
            "orcidlink": "{",
            "IEEEauthorrefmark": "{",
            "textsuperscript": "{",
        }
    )
    macros = [MacroSpec(name, spec) for name, spec in specs.items()]
    macros.extend(
        MacroSpec(name, DefinitionArgs(spec)) for name, spec in DEFINITIONS.items()
    )
    macros.extend(MacroSpec(name, InputArgs()) for name in ("input", "include"))
    context = lw.get_default_latex_context_db()
    context.add_context_category(
        "prebuttal",
        macros=macros,
        environments=[
            EnvironmentSpec(name, LiteralEnvironment(name)) for name in OPAQUE
        ],
        prepend=True,
    )
    return context


CONTEXT = parser_context()


def argument(node, index=-1):
    args = node.nodeargd.argnlist
    return args[index] if args else None


def literal(node):
    if isinstance(node, lw.LatexGroupNode):
        text = node.latex_verbatim()[1:-1]
    else:
        text = node.latex_verbatim() if node else ""
    return COMMENT.sub(r"\1", text)


def resolved(path):
    try:
        return path.resolve()
    except RuntimeError as exc:  # pathlib on Python 3.10–3.12
        raise ValueError("There is a symlink cycle in the LaTeX file path.") from exc


class Manuscript:
    def __init__(self, root, limit, layout=None):
        self.layout = layout
        self.root = root
        self.remaining = limit
        self.files = 0
        self.front = []
        self.identities = []
        self.has_intro = False
        self.intro_depth = None
        self.heading = None
        self.citation_ids = {}
        self.private_depth = None  # Heading level, or 0 inside a private environment.
        self.in_figure = False
        self.structural_macros = set()
        self.theorems = THEOREMS.copy()
        self.reading_blocks = []
        # Each frame holds its explicit closing command (if any) and switch values.
        self.switch_scopes = [(None, {"iftrue": True, "iffalse": False})]
        self.inline = LatexNodes2Text(math_mode="verbatim")

    def read(self, path, parents=(), preamble=False, math=False):
        if not path.is_relative_to(self.root) or path in parents:
            raise ValueError("A LaTeX include is outside the main file directory or creates a cycle.")
        if self.files >= 256 or len(parents) >= 32:
            raise ValueError("The LaTeX project exceeds 256 file reads or 32 levels of includes.")
        if not path.is_file():
            raise ValueError(f"Missing LaTeX source file {path.name}. Supply the complete project or a PDF.")
        with path.open("rb") as handle:
            raw = handle.read(self.remaining + 1)
        self.remaining -= len(raw)
        self.files += 1
        if self.remaining < 0:
            raise ValueError("The expanded LaTeX project exceeds the size limit.")
        text = FLOAT_OPENERS.sub(r"\\begin{\1}", raw.decode("utf-8-sig"))
        walker = lw.LatexWalker(text, latex_context=CONTEXT, tolerant_parsing=False)
        chain = (*parents, path)
        nodes = []
        pos = 0
        while pos < len(text):
            chunk, _, size = walker.get_latex_nodes(pos=pos, read_max_nodes=1)
            if not chunk:
                break
            pos += size
            node = chunk[0]
            if getattr(node, "environmentname", None) == "document":
                self.render(nodes, chain, preamble=True)
                return self.render_group(node.nodelist, chain, preamble=preamble)
            nodes.extend(chunk)
        if any(getattr(n, "macroname", None) == "documentclass" for n in nodes):
            raise ValueError("Could not locate the LaTeX document. Supply the main .tex file or a PDF.")
        return self.render(nodes, chain, preamble=preamble, math=math)

    def include(self, node, chain, preamble, math):
        name = literal(argument(node)).strip()
        if (
            not name
            or re.search(r"[\\{}\x00-\x1f:%#~]", name)
            or Path(name).is_absolute()
        ):
            raise ValueError("LaTeX includes must use static relative paths within the project.")
        rel = Path(name)
        if not rel.suffix:
            rel = rel.with_suffix(".tex")
        # TeX normally resolves from the project root. Also accept sibling fragments.
        child = resolved(self.root / rel)
        if not child.is_relative_to(self.root) or not child.exists():
            child = resolved(chain[-1].parent / rel)
        if not child.is_relative_to(self.root):
            raise ValueError("A LaTeX include is outside the main file directory.")
        if rel.suffix.lower() == ".bbl":
            return self.private_block("References", r"\bibliography")
        if self.in_figure and rel.suffix.lower() == ".pdf_tex":
            return ""  # Inkscape's text overlay belongs to the illustration.
        if rel.suffix.lower() != ".tex":
            raise ValueError("LaTeX includes only support .tex source files.")
        return self.read(child, chain, preamble=preamble, math=math)

    def metadata(self, node):
        name = node.macroname
        arg = argument(node, 0 if name == "icmlauthor" else -1)
        chunks = []
        lines = []
        nested = False
        for child in getattr(arg, "nodelist", [arg]):
            command = getattr(child, "macroname", "")
            if command in METADATA:
                nested = True
                lines.append(self.metadata(child))
                chunks.append("\n")
            elif command in ("and", "And", "AND", "\\"):
                chunks.append("\n")
            elif command not in (
                "inst",
                "orcidID",
                "orcidlink",
                "IEEEauthorrefmark",
                "textsuperscript",
            ):
                chunks.append(self.inline.node_to_text(child))
        parts = re.split(r"[,;\n]|\s+and\s+", "".join(chunks))
        if (
            name in AUTHORS
            and not nested
            and literal(arg).strip()
            and not any(part.strip() for part in parts)
        ):
            lines.append("Authors: [unresolved]")
        for part in parts:
            value = part.strip()
            if not value or ANONYMOUS.fullmatch(value):
                continue
            if name in AUTHORS | AFFILIATIONS or name == "email":
                label = "Affiliations" if name in AFFILIATIONS else "Authors"
                lines.append(f"{label}: {value}")
                if len(value) >= 2:
                    self.identities.append(value)
            else:
                lines.append(
                    ("Acknowledgments\n" if name in {"thanks", "authornote"} else "")
                    + value
                )
        return "\n".join(lines)

    def append_citation(self, node, out):
        if (
            node.macroname == "nocite"
            or not self.has_intro
            or self.private_depth is not None
        ):
            return
        # Split only top-level commas. Never render commands or nested groups in keys.
        arg = argument(node)
        plain = (lw.LatexCharsNode, lw.LatexSpecialsNode)
        keys = "".join(
            literal(n) if isinstance(n, plain) else "?"
            for n in getattr(arg, "nodelist", [arg])
            if not isinstance(n, lw.LatexCommentNode)
        )
        refs = []
        for item in keys.split(","):
            key = item.strip()
            if re.fullmatch(r"[\w.:+/@-]+", key):
                number = self.citation_ids.setdefault(key, len(self.citation_ids) + 1)
                refs.append(f"R{number}")
            else:
                refs.append("citation")
        note = literal(argument(node, 2) or argument(node, 1)).strip().replace("~", " ")
        suffix = ", " + note if LOCATOR.fullmatch(note) else ""
        # Keep "et al.[R1]" in one sentence without changing the shared splitter.
        if out and out[-1] == "~" and node.parsing_state.s.endswith("~", 0, node.pos):
            out[-1] = "" if len(out) > 1 and out[-2].endswith((".", "!", "?")) else " "
        out.append("[" + ",".join(refs) + suffix + "]")

    def private_block(self, title, content):
        # A scoped bibliography or acknowledgment must not swallow later paragraphs.
        depth, previous = self.heading or (1, "")
        text = re.sub(r"(?m)^#{1,6}[ \t]+", "", content)
        if self.intro_depth is not None:
            self.front.append(title + "\n" + text)
            return "\n\n"
        block = "\n" + "#" * (depth + 1) + " " + title + "\n" + text + "\n"
        if previous:
            block += "#" * depth + " " + previous + "\n"
        return block

    def environment(self, node, chain, math):
        env = node.environmentname
        if env in OPAQUE:
            return ""
        private = env in (
            "thebibliography", "acks", "acknowledgments", "acknowledgements"
        )
        previous = self.heading, self.intro_depth, self.private_depth
        if private:
            self.private_depth = 0
        math_env = env.rstrip("*") in MATH_ENVS
        previous_figure = self.in_figure
        self.in_figure = self.in_figure or env.rstrip("*") in ("figure", "subfigure")
        try:
            content = self.render_group(node.nodelist, chain, math=math or math_env)
        finally:
            self.in_figure = previous_figure
            if private:
                self.heading, self.intro_depth, self.private_depth = previous
        if env in self.theorems:
            return "\n" + self.theorems[env] + ". " + content + "\n"
        if env == "proof":
            return "\nProof. " + content.strip() + " □\n"
        if private:
            title = "References" if env == "thebibliography" else "Acknowledgments"
            return self.private_block(title, content)
        if math or math_env:
            # Keep the original delimiters and any array/alignment specification.
            raw = node.latex_verbatim()
            if node.nodelist:
                first, last = node.nodelist[0], node.nodelist[-1]
                raw = (
                    raw[: first.pos - node.pos]
                    + content
                    + raw[last.pos + last.len - node.pos :]
                )
            return COMMENT.sub(r"\1", raw)
        return content

    def active_nodes(self, nodes, preamble):
        active = [True]
        global_prefix = False
        for n in nodes:
            name = getattr(n, "macroname", "")
            expected_end, switches = self.switch_scopes[-1]
            global_assignment = global_prefix
            if not isinstance(n, lw.LatexCommentNode) and not (
                isinstance(n, lw.LatexCharsNode) and not n.chars.strip()
            ):
                global_prefix = name == "global" and active[-1] is True
            if name == "newif":
                if active[-1] is True:
                    switches[literal(argument(n)).strip().lstrip("\\")] = False
                continue
            if name.startswith("if") and name not in ("iff", "ifthenelse"):
                active.append(active[-1] and switches.get(name))
                continue
            if name in ("else", "fi") and len(active) == 1:
                raise ValueError("Unmatched LaTeX conditional. Check the source or use a PDF.")
            if name == "else":
                if active[-1] is not None:
                    active[-1] = active[-2] and not active[-1]
                continue
            if name == "fi":
                active.pop()
                continue
            if active[-1] is False:
                continue
            if active[-1] is None or name == "ifthenelse":
                if preamble:
                    raw = COMMENT.sub(r"\1", n.latex_verbatim())
                    if not (
                        PREAMBLE_EFFECT.search(raw) or STRUCTURAL_MACRO.search(raw)
                    ):
                        continue
                raise ValueError(
                    "A LaTeX conditional requires compilation. Supply the PDF for the intended version."
                )
            if name in ("begingroup", "bgroup"):
                closer = "endgroup" if name == "begingroup" else "egroup"
                self.switch_scopes.append((closer, switches.copy()))
                continue
            if name in ("endgroup", "egroup"):
                if expected_end != name:
                    raise ValueError("Unmatched LaTeX group boundary. Supply the compiled PDF.")
                self.switch_scopes.pop()
                continue
            if name == "global":
                continue
            toggle = re.fullmatch(r"(.+?)(true|false)", name)
            if toggle and "if" + toggle[1] in switches:
                # A global assignment supersedes any enclosing local overrides.
                scopes = (
                    self.switch_scopes if global_assignment else self.switch_scopes[-1:]
                )
                for _, scope in scopes:
                    scope["if" + toggle[1]] = toggle[2] == "true"
                continue
            if name == "endinput":
                break
            yield n
        if len(active) != 1:
            raise ValueError("Unclosed LaTeX conditional. Check the source or use a PDF.")

    def check_group_end(self):
        if self.switch_scopes[-1][0] is not None:
            raise ValueError("Unmatched LaTeX group boundary. Supply the compiled PDF.")

    def render_group(self, nodes, chain, preamble=False, math=False):
        # Includes render in their caller's scope. Only a TeX group adds a frame.
        depth = len(self.switch_scopes)
        self.switch_scopes.append((None, self.switch_scopes[-1][1].copy()))
        try:
            content = self.render(nodes, chain, preamble=preamble, math=math)
            self.check_group_end()
            return content
        finally:
            del self.switch_scopes[depth:]

    def render(self, nodes, chain, preamble=False, math=False):
        out = []
        for n in self.active_nodes(nodes, preamble):
            name = getattr(n, "macroname", "")
            if name in ("input", "include"):
                out.append(self.include(n, chain, preamble, math))
            elif name in METADATA:
                metadata = self.metadata(n)
                if preamble:
                    self.front.append(metadata)
                elif metadata:
                    out.append("\n\n" + metadata + "\n\n")
            elif name == "newtheorem":
                env, title = (literal(argument(n, i)) for i in (1, 3))
                if title.lower() in THEOREMS:
                    self.theorems[env] = THEOREMS[title.lower()]
            elif name in DEFINITIONS:
                # Never mistake text following a macro-generated section for introduction prose.
                definition = COMMENT.sub(r"\1", n.latex_verbatim())
                if self.layout is not None and preamble:
                    self.layout.definition(definition)
                declared = re.match(
                    r"\\[A-Za-z@]+\*?\s*\{?\s*\\([A-Za-z@]+)", definition
                )
                if declared and STRUCTURAL_MACRO.search(definition, declared.end()):
                    self.structural_macros.add(declared[1])
            elif name in self.structural_macros:
                raise ValueError(
                    "LaTeX macros generate sections, author names or includes. Supply the compiled PDF."
                )
            elif name == "includeonly":
                raise ValueError(
                    "This LaTeX project selects chapters with includeonly. Supply the full manuscript or a PDF."
                )
            elif (
                preamble
                and isinstance(n, (lw.LatexGroupNode, lw.LatexEnvironmentNode))
                and getattr(n, "environmentname", "") not in OPAQUE
            ):
                self.render_group(n.nodelist, chain, preamble=True)
            elif self.layout is not None and name == "graphicspath":
                self.layout.directories(literal(argument(n)))
            elif (self.layout is not None and name == "includegraphics"
                  and self.in_figure and self.intro_depth and not preamble):
                self.layout.graphic(chain[-1].parent, literal(argument(n)))
            elif preamble or isinstance(n, lw.LatexCommentNode) or name in DROP:
                continue
            elif name in CITES:
                if not math:
                    self.append_citation(n, out)
            elif name in HEADINGS:
                # Re-parsing with default macro specs can expose citation keys as text.
                title = " ".join(self.inline.node_to_text(argument(n)).split())
                depth = HEADINGS[name]
                self.heading = (depth, title)
                if self.private_depth is None or depth <= self.private_depth:
                    self.private_depth = depth if private_section(title) else None
                if INTRO_TITLE.search(clean_title(title)):
                    self.has_intro = True
                    self.intro_depth = depth
                elif self.intro_depth is not None and (
                    depth <= self.intro_depth or private_section(title)
                ):
                    self.intro_depth = None
                out.append("\n" + "#" * HEADINGS[name] + " " + title + "\n")
            elif name in ("bibliography", "printbibliography"):
                out.append(self.private_block("References", "\\" + name))
            elif name == "appendix":
                self.heading = (1, "Appendix")
                self.intro_depth = None
                if self.private_depth:
                    self.private_depth = None
                out.append("\n# Appendix\n")
            elif name == "href":
                address, label = n.nodeargd.argnlist
                out.append(
                    literal(address)
                    + " ("
                    + self.render_group(getattr(label, "nodelist", [label]), chain)
                    + ")"
                )
            elif name == "url":
                out.append(literal(argument(n)))
            elif (name in FORMATTING or name == "paragraph") and not math:
                arg = argument(n)
                out.append(
                    self.render_group(arg.nodelist, chain)
                    if isinstance(arg, lw.LatexGroupNode)
                    else literal(arg)
                )
            elif isinstance(n, lw.LatexEnvironmentNode):
                content = self.environment(n, chain, math)
                out.append(content)
                # Record structure separately. Never add delimiters to scoring text.
                env = n.environmentname.rstrip("*")
                if self.layout is not None and self.intro_depth and env in ("figure", "table"):
                    self.layout.float_block(env, content.strip(), n.latex_verbatim())
                if self.intro_depth and content.strip() and not math:
                    if env in ("figure", "table"):
                        self.reading_blocks.append((env, content.strip()))
                    elif env in self.theorems:
                        self.reading_blocks.append(("theorem", content.strip()))
            elif isinstance(n, lw.LatexGroupNode):
                out.append(
                    n.delimiters[0]
                    + self.render_group(n.nodelist, chain, math=math)
                    + n.delimiters[1]
                )
            elif isinstance(n, lw.LatexMathNode):
                out.append(
                    n.delimiters[0]
                    + self.render_group(n.nodelist, chain, math=True)
                    + n.delimiters[1]
                )
            elif not math and name in ("par", "\\", "item"):
                out.append("\n\n" if name == "par" else "\n")
            elif not math and name in ("%", "&", "_", "#", "$", "{", "}"):
                out.append(name)
            elif not math and name in (
                "'",
                "`",
                "^",
                "~",
                '"',
                "c",
                "v",
                "H",
                "k",
                "r",
                "u",
            ):
                out.append(self.inline.node_to_text(n))
            elif name and n.nodeargd and n.nodeargd.argnlist:
                args = [a for a in n.nodeargd.argnlist if a is not None]
                text = self.render(args, chain, math=math)
                first = args[0] if args else None
                # Keep the command and its letter argument distinct without adding a word.
                if (
                    math
                    and n.macro_post_space
                    and re.fullmatch(r"[A-Za-z]+", name)
                    and isinstance(first, lw.LatexCharsNode)
                    and re.fullmatch(r"[A-Za-z]", first.chars)
                    and text.startswith(first.chars)
                ):
                    text = "{" + first.chars + "}" + text[1:]
                out.append("\\" + name + text)
            else:
                out.append(n.latex_verbatim())
        return "".join(out)


def latex_paper(path, mode, limit, *, layout=None):
    reader = Manuscript(resolved(path.parent), limit, layout)
    try:
        text = reader.read(resolved(path))
        reader.check_group_end()
    except UnicodeDecodeError:
        raise ValueError("LaTeX source files must use UTF-8.") from None
    except (lw.LatexWalkerError, RecursionError):
        raise ValueError("Could not parse the LaTeX document. Check the source or use a PDF.") from None
    if not reader.has_intro:
        raise ValueError(
            r"Use \section{Introduction} in the main .tex project or supply a PDF."
        )
    paper = markdown(text, mode)
    paper.reading_blocks = reader.reading_blocks
    paper["front"] = "\n".join([*reader.front, paper.get("front", "")])
    paper["known_identities"] = list(dict.fromkeys(reader.identities))
    return paper
