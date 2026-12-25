"""Read one local text manuscript and prepare separate, numbered views."""

import re
from dataclasses import dataclass
from itertools import groupby, islice
from urllib.parse import urlsplit

from .model import TYPES, canonical, sha
from .sentences import HEAD, passage_groups

# Chinese punctuation can separate a URL from the next sentence without a space.
URL = re.compile(
    r"(?i)(?:https?://|www\.|(?<![\w.])(?:[\w-]+\.)+"
    r"(?:org|com|edu|net|io|ai|co|dev|ac\.[a-z]{2}|cn|uk|de|fr)(?=/|\b))"
    r'[^\s<>{}\[\]"\\。，、；：！？（）“”‘’「」『』《》【】…]*'
)
OWN = re.compile(
    r"(?i)(?:\bour (?:source code|code|repository|project(?: page| website)?|implementation|data and code)\b"
    r"|\b(?:the )?(?:code|implementation|project page) (?:is |are |can be )?(?:publicly )?(?:available|released|found)\b"
    r"|\bwe (?:release|publish|open.source) (?:our|the) (?:code|project|implementation)\b"
    r"|本(?:文|研究|项目).{0,12}(?:代码|主页))(?:\s+(?:is|are|can|be|publicly|available|released|found|here|at|on|github))*[\s:：,\[\]()<>]*$"
)
OWN_AFTER = re.compile(
    r"(?i)^\s*[,，(（*\[]\s*(?:our (?:code|project|implementation|repository)|本(?:文|项目)(?:代码|主页))\b"
)
MARKERS = [
    (
        r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?im:^\s*(?:authors?|affiliations?|作者|单位)\s*[:：]\s*(?!anonymous|匿名)\S)",
        "Found an author, affiliation or email marker.",
    ),
    (
        r"(?im:^\s*[#\s\d.]*acknowledg[e]?ments?\s*[:.]?\s*$)|\b(?:we (?:thank|acknowledge)|corresponding author|work (?:was )?(?:done|performed) (?:during|while)|(?:supported|funded) by (?:a |the )?(?:grant|NSF|NIH|ERC))\b|(?:^|\n)[#\s]*致谢(?:\s|$)|(?:基金|资助)编号",
        "Found acknowledgments, funding information or an author footnote.",
    ),
    (
        r"(?m:^\s*(?:department of |school of |university of |[\w -]{2,55} university(?:\s*[,;\d]|\s*$)))|\b(?:NSF|NIH|ERC|NSFC)[ -](?:[A-Za-z]{2,6}[- ]?)?\d{4,}\b",
        "Found an affiliation or grant number.",
    ),
    (
        r"(?im:^\s*(?:published (?:as|at|in)|accepted (?:as|at|to|for presentation)|camera[- ]ready (?:copy|version)|to appear (?:in|at))\b)|\b(?:our (?:paper|work)|this (?:paper|submission)) (?:was|has been|is) accepted\b|(?:本文|本稿).{0,8}已(?:被)?录用",
        "The text may disclose publication or acceptance status.",
    ),
]
INTRO_TITLE = re.compile(r"(?i)^(?:introduction|引言|绪论)\b")
EVIDENCE_SECTION = re.compile(
    r"(?i)method|approach|model|theor|analy|experiment|result|evaluat|proof|setting|benchmark|framework|方法|理论|分析|实验|结果|评测|证明"
)
END_SECTION = re.compile(
    r"(?i)conclu|discussion|limitation|summary|结论|总结|讨论|局限"
)
RESULT_SECTION = re.compile(
    r"(?i)result|experiment|empirical|proof|theorem|derivation|analysis|finding|evaluation|实验|结果|定理|推导|证明|分析|评测"
)
BIBLIOGRAPHY = re.compile(
    r"(?i)references(?: and notes)?|bibliography|参[考攷]文献|參考文獻"
)
BACKGROUND_SECTION = re.compile(
    r"(?i)^(?:preliminaries|background|related work|notation)\b|^(?:预备知识|背景|相关工作)"
)
RESULT_START = re.compile(
    r"(?im)^[ \t]*(?:theorem|lemma|proposition|corollary|claim|定理|引理|命题|推论)"
    r"[ \t]*(?:(?:\d+|[A-Z])(?:\.\d+)*[ \t]*)?(?=[.(:：（。]|$)"
)
PROOF_START = re.compile(
    r"(?im)(?:^|(?<=[.。]))[ \t]*(?:proof(?: (?:sketch|outline))?(?: of (?:the )?"
    r"(?:theorem|lemma|proposition|corollary|claim)(?: [\w.-]+)?)?|证明)"
    r"[ \t]*(?:[.:：。]|$)"
)
PROOF_END = re.compile(
    r"(?i)[□∎◻■]|⊓[ \t]*⊔|\bQ\.?E\.?D\b\.?|证毕[。.]?|\bas (?:claimed|desired)\.|"
    r"\b(?:(?:completes|finishes) (?:the|our) proof|proves (?:the (?:claim|bound|theorem|lemma)|"
    r"(?:theorem|lemma) \d+(?:\.\d+)*))(?: of (?:theorem|lemma) \d+(?:\.\d+)*)?[.!]"
)
DEFERRED_PROOF = re.compile(
    r"(?i)^(?:see (?:the )?(?:appendix|supplement|full version)|we (?:omit|defer|refer)\b|"
    r"(?:the )?(?:proof|details) (?:is |are )?(?:omitted|deferred)|(?:证明)?(?:略去|见附录))"
)


def _historical_groups(text):
    """Preserve the original V1 split for the archived research protocol."""
    boundaries = [
        m.end() for m in re.finditer(r'(?<=[.!?])\s+(?=[A-Z0-9“"(\[])|\n\s*\n', text)
    ]
    start = 0
    for end in [*boundaries, len(text)]:
        words = list(re.finditer(r"\S+", text[start:end]))
        if words:
            yield [
                (
                    start + words[n].start(),
                    start + words[min(n + 41, len(words) - 1)].end(),
                )
                for n in range(0, len(words), 42)
            ]
        start = end


def _repeated(text, span):
    start, end = span
    tail = text[start:end]
    return text.find(tail) != start or text.find(tail, start + 1) >= 0


def excerpt_groups(text, *, replay=False):
    for pieces, short in passage_groups(text):
        # Keep the IDs of formerly rejoined ambiguous tails for cache replay.
        if short and len(pieces) > 1 and not (replay and _repeated(text, pieces[-1])):
            pieces = [(pieces[0][0], pieces[-1][1])]
        yield pieces


def excerpts(text):
    return [span for group in excerpt_groups(text) for span in group]


def numbered_intro(text, *, author=False):
    """Archived studies use the historical split. Product inputs use sentence boundaries."""
    excerpts_by_id, blocks, tails = {}, {}, {}
    groups = excerpt_groups(text, replay=True) if author else _historical_groups(text)
    for group in groups:
        for start, end in group:
            key = f"I{len(excerpts_by_id) + 1:04d}"
            excerpts_by_id[key] = blocks[key] = text[start:end]
        if len(group) > 1 and _repeated(text, group[-1]):
            # Restore the cut in the original sentence, including its whitespace.
            parent = f"I{len(excerpts_by_id) - 1:04d}"
            tails[key] = parent
            blocks[parent] = text[group[-2][0] : end]
            del blocks[key]
    return blocks, excerpts_by_id, tails


PRIVATE = re.compile(
    r"(?i)^(?:acknowledg(?:e)?ments?|references(?: and notes)?|bibliography|"
    r"funding(?: statement)?|author (?:contributions?|information|affiliations?)|"
    r"conflicts? of interest|competing interests|致[谢謝]|参[考攷]文献|參考文獻|作者贡献|资助声明)\s*[.:：]?$"
)
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
STAMP = re.compile(
    r"(?i)\barxiv\s*:\s*(?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v\d+)?(?:\s+\[[^\]\n]+\])?"
)
AUTHOR_NOTE = "Local screening excluded front matter, acknowledgments and references and masked recognizable contact details, identity clues and URLs. Citation offsets refer to the screened text."


def private_section(title):
    title = re.sub(r"[ \t]+#+$", "", title.strip().lstrip("#").strip())
    return bool(PRIVATE.fullmatch(clean_title(title)))


def identity_pattern(name):
    # Chinese names and institutions commonly adjoin Han characters without spaces.
    if re.search(r"[\u3400-\u9fff]", name):
        return re.escape(name)
    return r"(?<!\w)" + re.escape(name) + r"(?!\w)"


def redact(text, identities):
    lines = []
    for line in text.splitlines():
        if private_section(line):
            break
        # A standalone byline identifies its author even after the name is masked.
        if re.match(r"(?i)^\s*(?:authors?|affiliations?|作者|单位)\s*[:：]", line):
            continue
        line = EMAIL.sub("[redacted]", line)
        line = STAMP.sub("[redacted]", line)
        for name in sorted(identities, key=len, reverse=True):
            line = re.sub(
                identity_pattern(name), "[redacted]", line, flags=re.IGNORECASE
            )
        line = mask(line)
        # Drop identifying boilerplate, keeping the adjacent scientific sentences.
        parts = re.split(r"(?<=[.!?。！？])(?=\s|[^\x00-\x7f])", line)
        lines.append(
            "".join(
                part
                for part in parts
                if not any(
                    re.search(pattern, part, re.IGNORECASE) for pattern, _ in MARKERS
                )
            )
        )
    return "\n".join(lines).strip()


def normalized_urls(text):
    return re.sub(r"(?i)(https?)\s*:\s*/\s*/\s*", r"\1://", text)


def mask(text):
    def hide(m):
        clean = m[0].rstrip(".,;:!?)")
        return "[URL]" + m[0][len(clean) :]

    return URL.sub(hide, normalized_urls(text))


def reasons(text, identities, own_urls):
    result = [
        label for pattern, label in MARKERS if re.search(pattern, text, re.IGNORECASE)
    ]
    if any(re.search(identity_pattern(v), text, re.IGNORECASE) for v in identities):
        result.append("Found a listed author or institution.")
    clean = normalized_urls(text)
    for link in URL.finditer(clean):
        address = link[0].rstrip(".,;)").lower()
        url = address if "://" in address else "//" + address
        if urlsplit(url).hostname == "anonymous.4open.science":
            continue
        before = clean[max(0, link.start() - 130) : link.start()]
        after = clean[link.start() + len(address) : link.end() + 80]
        # A third-party link is allowed. Ownership is checked before masking.
        if (
            OWN.search(before.replace("[", "").replace("]", ""))
            or OWN_AFTER.search(after)
            or any(
                address.rstrip("/") == v.lower().rstrip("/")
                or address.startswith(v.lower().rstrip("/") + "/")
                for v in own_urls
            )
        ):
            result.append("Found an identifiable project link belonging to the authors.")
            break
    return list(dict.fromkeys(result))


def clean_title(s):
    return re.sub(
        r"^\s*(?:(?:\d+(?:\.\d+)*|[IVX]+)[.)]?\s+|[一二三四五六七八九十]+[、.]\s*)",
        "",
        s,
    ).strip()


class _SectionedPaper(dict):
    """Keep the parsed heading depth out of the public manuscript JSON fields."""

    intro_depth: int


def markdown(text, mode):
    matches = list(HEAD.finditer(text))
    idx = next(
        (i for i, m in enumerate(matches) if INTRO_TITLE.search(clean_title(m[2]))),
        None,
    )
    if idx is None:
        if mode == "full" or matches:
            message = "Mark the introduction with a Markdown heading or supply the introduction field in JSON."
            if not matches:
                message += " For introduction text alone, add --intro-only."
            raise ValueError(message)
        return {"introduction": text}
    m = matches[idx]
    end = next(
        (
            i
            for i in range(idx + 1, len(matches))
            if len(matches[i][1]) <= len(m[1])
            or private_section(matches[i][2])
        ),
        len(matches),
    )
    stop = matches[end].start() if end < len(matches) else len(text)
    paper = _SectionedPaper(front=text[: m.start()], introduction=text[m.end() : stop].strip())
    paper.intro_depth = len(m[1])
    if mode == "full":
        paper["body"] = []
        hierarchy = {}
        for i in range(end, len(matches)):
            h = matches[i]
            depth = len(h[1])
            hierarchy = {
                level: title for level, title in hierarchy.items() if level < depth
            }
            hierarchy[depth] = h[2]
            title = next(
                (name for name in hierarchy.values() if private_section(name)), None
            )
            title = title or " / ".join(hierarchy.values())
            content = text[
                h.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)
            ].strip()
            for paragraph in re.split(r"\n\s*\n", content):
                if paragraph.strip():
                    paper["body"].append({"section": title, "text": paragraph.strip()})
    return paper


def text_problem(s):
    if not s.strip():
        return "No readable text."
    if len(s.strip()) < 40:
        return "The text is too short to identify a scientific claim."
    if s.count("\ufffd") > max(3, len(s) // 300) or "\x00" in s:
        return "The text appears corrupted."
    return ""


def complete_theory_body(body, sections, bibliography_at):
    """Look for a stated result and a finished argument in the scientific text."""
    tail = next(reversed(body.values()), "").rstrip()
    # Without a following bibliography, an earlier lemma cannot vouch for a cut-off ending.
    ends_in_proof = any(m.end() == len(tail) for m in PROOF_END.finditer(tail))
    keys = islice(body, len(body) if ends_in_proof else bibliography_at)
    grouped = [
        (title, "\n".join(body[k] for k in group))
        for title, group in groupby(keys, key=sections.__getitem__)
    ]
    readable_titles = {
        title for title, text in grouped if title.strip() and not text_problem(text)
    }
    if len(readable_titles) < 2:
        return False

    previous = ""
    for title, text in grouped:
        headings = [clean_title(h) for h in title.split(" / ")]
        if any(BACKGROUND_SECTION.search(h) or private_section(h) for h in headings):
            previous = ""
            continue
        # A PDF or Markdown heading can put the proof in the next section.
        section = headings[-1] + "\n" + text
        context = (
            previous + "\n" + section
            if PROOF_START.fullmatch(headings[-1])
            else section
        )
        previous = section
        for result in RESULT_START.split(context)[1:]:
            parts = PROOF_START.split(result, maxsplit=2)
            if len(parts) < 2 or len(parts[0].strip()) < 16:
                continue
            proof = parts[1].strip()
            end = PROOF_END.search(proof)
            if (
                end
                and not text_problem(proof[: end.start()])
                and not DEFERRED_PROOF.match(proof)
            ):
                return True
    return False


def main_heading(s):
    return bool(
        re.match(
            r"(?i)^(?:methods?|methodology|experiments?|results?|proofs?|conclusions?|discussion|references|方法|实验|结果|结论|参考文献)(?:$|\s|[:：])",
            s,
        )
    )


def foreign_intro_heading(line, intro_depth=None):
    s = line.strip()
    heading = HEAD.fullmatch(s)
    if heading and intro_depth is not None and len(heading[1]) > intro_depth:
        return False
    title = clean_title(s.lstrip("#").strip())
    if s.startswith("#") or title != s:
        return main_heading(title)
    return main_heading(title) and len(title.rstrip(":：.").split()) == 1


SCREEN_NOTE = "Screening covers the supplied text, explicit identity markers and known identities."
BODY_NOTE = "The review covers readable body text, tables and included appendices. Check figures, external supplements and proof correctness separately."


def check(raw, identities, urls, limitations):
    identity = reasons(raw, identities, urls)
    return {
        "anonymity": "blocked" if identity else "screened",
        "completeness": "blocked" if limitations else "screened",
        "notes": identity
        + limitations
        + [SCREEN_NOTE],
    }


def off():
    return {"anonymity": "not_requested", "completeness": "not_requested", "notes": []}


def blocked(checks):
    return "blocked" in (checks["anonymity"], checks["completeness"])


def input_issue(checks):
    return " ".join(note for note in checks["notes"] if note not in (SCREEN_NOTE, AUTHOR_NOTE, BODY_NOTE))


@dataclass
class Source:
    ident: str
    paper_type: str
    intro: dict[str, str]
    original_excerpts: dict[str, str]
    joined_tails: dict[str, str]
    intro_text: str
    body: dict[str, str]
    sections: dict
    intro_check: dict
    body_check: dict


def malformed_table(text):
    """Only compare a table's own rows, identified by a Markdown divider."""
    for has_pipe, lines in groupby(text.splitlines(), key=lambda line: "|" in line):
        if not has_pipe:
            continue
        rows = [re.split(r"(?<!\\)\|", line.strip().removeprefix("|").removesuffix("|")) for line in lines]
        if len(rows) < 2 or not all(re.fullmatch(r"\s*:?-+:?\s*", c) for c in rows[1]):
            continue
        if any(len(row) != len(rows[1]) for row in rows):
            return True
    return False


def prepare(paper, mode, anonymity="author"):
    if anonymity not in ("author", "strict"):
        raise ValueError("anonymity must be author or strict.")
    if mode not in ("intro", "full"):
        raise ValueError("mode must be intro or full.")
    permitted = {
        "front",
        "introduction",
        "body",
        "paper_type",
        "known_identities",
        "own_urls",
    }
    if not isinstance(paper, dict) or set(paper) - permitted:
        raise ValueError("The manuscript JSON contains unknown fields.")
    intro = paper.get("introduction", "")
    front = paper.get("front", "")
    typ = paper.get("paper_type", "unknown")
    if not isinstance(intro, str) or not isinstance(front, str) or typ not in TYPES:
        raise ValueError("Invalid introduction, front matter or paper type.")
    identities = paper.get("known_identities", [])
    urls = paper.get("own_urls", [])
    if not all(
        isinstance(v, list) and all(isinstance(s, str) and s.strip() for s in v)
        for v in (identities, urls)
    ):
        raise ValueError("known_identities and own_urls must be lists of nonempty strings.")
    front_for_check = front if anonymity == "strict" else ""
    if anonymity == "author":
        intro = redact(intro, identities)
    problem = text_problem(intro)
    limitations = [problem] if problem else []
    depth = paper.intro_depth if isinstance(paper, _SectionedPaper) else None
    if any(foreign_intro_heading(line, depth) for line in intro.splitlines()):
        limitations.append("The introduction includes other section headings. Check its boundaries.")
    if re.search(
        r"(?m)^[A-Z][a-zA-Z'’-]+(?:[ \t]+[A-Z]\.)?[ \t]+[A-Z][a-zA-Z'’-]+(?:\s*[,¹²*†]|[ \t]*$)",
        "\n".join(
            line
            for line in front_for_check.splitlines()
            if not re.search(r"(?i)\banonymous\b|匿名", line)
        ),
    ):
        limitations_front = ["The front matter may include author names."]
    else:
        limitations_front = []
    ic = check(front_for_check + "\n" + intro, identities, urls, limitations)
    if anonymity == "author":
        ic["notes"].append(AUTHOR_NOTE)
    if limitations_front:
        ic["anonymity"] = "blocked"
        ic["notes"].extend(limitations_front)
    intro = mask(intro)
    ib, original_excerpts, joined_tails = numbered_intro(intro, author=True)
    body = {}
    sections = {}
    bc = off()
    if mode == "full":
        rows = paper.get("body", [])
        malformed = False
        if not isinstance(rows, list):
            rows = []
            malformed = True
        raw = []
        bibliography_at = 0
        for i, row in enumerate(rows, 1):
            if (
                not isinstance(row, dict)
                or set(row) != {"section", "text"}
                or any(not isinstance(x, str) for x in row.values())
            ):
                malformed = True
                continue
            k = f"B{i:04d}"
            raw.append(row["section"] + "\n" + row["text"])
            if private_section(row["section"]):
                if BIBLIOGRAPHY.search(row["section"]) and row["text"].strip():
                    bibliography_at = len(body)
                continue
            if anonymity == "author":
                text = redact(row["text"], identities)
                if not text.strip() and row["text"].strip():
                    continue
                body[k] = text
                sections[k] = redact(row["section"], identities)
            else:
                body[k] = mask(row["text"])
                sections[k] = mask(row["section"])
        joined = (
            "\n\n".join(raw)
            if anonymity == "strict"
            else "\n".join(sections[k] + "\n" + v for k, v in body.items())
        )
        problem = text_problem("\n".join(body.values()))
        lim = [problem] if problem else []
        if malformed:
            lim.append("Each body block needs section and text strings.")
        if any(not x.strip() for x in body.values()):
            lim.append("The body contains an empty block.")
        usual_sections = all(
            any(pattern.search(h) for h in sections.values())
            for pattern in (RESULT_SECTION, EVIDENCE_SECTION, END_SECTION)
        )
        if not usual_sections and not complete_theory_body(
            body, sections, bibliography_at
        ):
            lim.append("The body needs identifiable results and a conclusion or discussion, or clearly delimited theoretical statements and proofs.")
        if any(malformed_table(text) for text in body.values()):
            lim.append("Inconsistent table column counts. Supply the original table.")
        bc = check(front_for_check + "\n" + joined, identities, urls, lim)
        if anonymity == "author":
            bc["notes"].append(AUTHOR_NOTE)
        bc["notes"].append(BODY_NOTE)
    # A body revision changes its reader request fingerprint, while the same
    # anonymous introduction remains joinable across the two product modes.
    return Source(
        ident=sha(canonical(original_excerpts))[:24],
        paper_type=typ,
        intro=ib,
        original_excerpts=original_excerpts,
        joined_tails=joined_tails,
        intro_text=intro,
        body=body,
        sections=sections,
        intro_check=ic,
        body_check=bc,
    )
