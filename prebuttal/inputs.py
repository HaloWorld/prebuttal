"""Resolve one manuscript without giving its filename, URL or PDF metadata to the reader."""

import io
import json
import re
import unicodedata
from collections import Counter
from itertools import takewhile
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .model import sha
from .source import BIBLIOGRAPHY, markdown, private_section
from .storage import digest, dump, write_bytes

LIMIT = 48 * 1024 * 1024
ARXIV = r"(?:\d{4}\.\d{4,5}|[a-z][a-z.-]+/\d{7})(?:v[1-9]\d*)?"
NOTE = r"[A-Za-z0-9_-]{1,128}"
NUMBER = r"(?:[1-9]\d?(?:\.\d{1,2})*|[IVX]{1,5})"
INTRO = (
    r"(?:introduction(?:\s+and\s+(?:overview|motivation|background))?|引言|绪论|绪論)"
)
APPENDIX = r"(?:appendi(?:x|ces)(?:\s+[A-Z](?:[.: ]+.{1,65})?)?|supplementary material|附录)"
COMMON = re.compile(
    rf"^(?:{INTRO}|abstract|background|related work|preliminaries|methods?|methodology|"
    r"experiments?(?: and results)?|evaluation|results?(?: and discussion)?|discussion|conclusions?"
    r"(?: and (?:future work|discussion|limitations))?|limitations?|references|bibliography|acknowledg(?:e)?ments?|"
    rf"{APPENDIX}|摘要|背景|相关工作|方法|实验|结果|讨论|结论|"
    r"局限性|致[谢謝]|参考文献|參考文獻)[.:：]?$",
    re.IGNORECASE,
)
NUMBERED = re.compile(rf"^({NUMBER})(?:[.)、]\s*|\s+)([^\d\W].{{0,95}})$")
JOINED = re.compile(rf"^({NUMBER})[.)]?({INTRO}|[A-Z][a-z][^\n]{{1,65}})$")


def web_url(value):
    u = urlsplit(value)
    if (
        u.scheme not in ("http", "https")
        or not u.hostname
        or u.username is not None
        or u.password is not None
    ):
        raise ValueError("Use an HTTP or HTTPS paper URL without a username or password.")
    return u


class WebRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        web_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def document_url(value):
    arxiv = re.fullmatch(r"(?:arxiv:\s*)?(" + ARXIV + ")", value, re.IGNORECASE)
    if arxiv:
        return "https://arxiv.org/pdf/" + arxiv[1]
    note = re.fullmatch(r"openreview:\s*(" + NOTE + ")", value, re.IGNORECASE)
    if note or re.fullmatch(r"(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{10,11}", value):
        return "https://openreview.net/pdf?id=" + quote(note[1] if note else value)
    if not re.match(r"^https?://", value, re.IGNORECASE):
        return None
    u = web_url(value)
    host = u.hostname.lower()
    if host in ("arxiv.org", "www.arxiv.org", "export.arxiv.org"):
        path = re.fullmatch(
            r"/(?:abs|pdf|html)/(" + ARXIV + r")(?:\.pdf)?/?",
            unquote(u.path),
            re.IGNORECASE,
        )
        if path:
            return "https://arxiv.org/pdf/" + path[1]
    if host in ("openreview.net", "www.openreview.net") and u.path.rstrip("/") in (
        "/forum",
        "/pdf",
    ):
        ids = parse_qs(u.query).get("id", [])
        if len(ids) != 1 or not re.fullmatch(NOTE, ids[0]):
            raise ValueError("An OpenReview URL needs exactly one paper ID.")
        return "https://openreview.net/pdf?id=" + quote(ids[0])
    return value


def fetch(url):
    request = Request(
        url,
        headers={"User-Agent": "prebuttal/1.0", "Accept-Encoding": "identity"},
    )
    try:
        with build_opener(WebRedirects).open(request, timeout=45) as response:
            data = response.read(LIMIT + 1)
            return data, response.headers.get_content_type()
    except (URLError, OSError) as exc:
        code = getattr(exc, "code", None)
        if code in (401, 403):
            raise ValueError(
                f"The source restricted the download (HTTP {code}). Download the PDF in your browser if you have access, then use its local path."
            ) from None
        raise ValueError(
            f"Could not download the manuscript (HTTP {code})."
            if code
            else "Could not reach the document source. Use a local file."
        ) from None


def section_heading(line):
    if COMMON.fullmatch(line):
        return "", line.rstrip(".:：")
    match = NUMBERED.fullmatch(line) or JOINED.fullmatch(line)
    if match:
        number, title = match.groups()
        if (
            len(title.split()) <= 10
            and not any(unicodedata.category(c) == "Sm" for c in title)
            and not re.search(r"[;!?。！？]|[.,:]$", title)
            and (
                COMMON.fullmatch(title) or title[0].isupper() or not title[0].isascii()
            )
        ):
            return number, title
    return None


def sectioned_text(text, mode, *, require_intro=False):
    """Convert stand-alone section headings to Markdown levels in extraction order."""
    if not require_intro and re.search(r"(?m)^\s*#{1,6}\s+.+", text):
        return markdown(text, mode)
    lines = text.splitlines()
    marked = []
    intro_number = None
    end_seen = False
    after_references = False
    for i, raw in enumerate(lines):
        line = raw.strip()
        # Initials and equations can look like numbered sections. Reopen a
        # bibliography only at an explicit or independently confirmed appendix.
        if after_references:
            if private_section(line) or re.fullmatch(rf"(?i){APPENDIX}[.:：]?", line):
                marked.append("# " + line)
            else:
                marked.append(line.lstrip("#") if line.startswith("#") else raw)
            continue
        if re.fullmatch(NUMBER + r"[.)]?", line) and i + 1 < len(lines):
            candidate = line + " " + lines[i + 1].strip()
            heading = section_heading(candidate)
            if heading and (not end_seen or COMMON.fullmatch(heading[1])):
                lines[i + 1] = candidate
                continue
        heading = section_heading(line)
        if heading:
            number, title = heading
            depth = number.count(".") + 1
            if BIBLIOGRAPHY.fullmatch(title):
                after_references = True
                depth = 1
            if intro_number is None and re.fullmatch(INTRO, title, re.IGNORECASE):
                intro_number = number
            # A PDF can lose a parent heading. "2.1 Results" cannot be a
            # child of "1 Introduction", even at greater depth.
            elif intro_number is not None and not end_seen and not number.startswith((intro_number or "1") + "."):
                end_seen = True
                depth = min(depth, intro_number.count(".") + 1)
            marked.append("#" * depth + " " + title)
        else:
            marked.append(raw)
    if require_intro and not end_seen:
        raise ValueError(
            "Could not identify both the introduction and the next section in the PDF. Use Markdown with headings or structured JSON."
        )
    if intro_number is not None:
        return markdown("\n".join(marked), mode)
    return markdown(text, mode)


def without_line_numbers(pages):
    """Recognize a continuous margin counter repeated at the start of every page."""
    if len(pages) < 2 or not pages[0] or pages[0][0] not in ("000", "001"):
        return pages
    first = int(pages[0][0])
    count = len(list(takewhile(str.isdecimal, pages[0])))
    if count < 10 or any(
        len(lines) <= count or any(line != f"{first + page * count + i:03}" for i, line in enumerate(lines[:count]))
        for page, lines in enumerate(pages)
    ):
        return pages
    return [lines[count:] for lines in pages]


# A numbered contact footnote may sit between columns, in the middle of
# a sentence. Require both the correspondence label and an actual address.
CONTACT_NOTE = re.compile(
    r"(?m)^[1-9]\d?(?=[A-Z][a-z])(?:[^\n]*\n(?!\d+[A-Z])){0,2}[^\n]*\bCorrespondence to:[^\n]*\n"
    r"<?[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}>?\.?(?:\n|$)"
    r"(?:(?:Preliminary work|Under review|Submitted)[\s\S]{0,200}?Do not distribute\.(?:\n|$))?"
)


def pdf_text(pages, bookmarks=()):
    """Omit recurring running headers and the first-page correspondence footnote."""
    split = [
        [line.strip() for line in page.splitlines() if line.strip()] for page in pages
    ]

    split = without_line_numbers(split)

    def running_key(line):
        return re.sub(r"^\d+\s+|\s+\d+$", "", line).strip()

    counts = Counter(
        key
        for lines in split
        for key in {running_key(s) for s in lines[:3] + lines[-3:]}
    )
    text, removed = [], []
    for page_index, lines in enumerate(split):
        if page_index == 0:
            first = "\n".join(lines)
            if contact := CONTACT_NOTE.search(first):
                removed.append(contact[0])
                lines = (first[:contact.start()] + first[contact.end():]).splitlines()
            # Contact blocks at the foot of the title page may follow the first
            # introduction paragraph. Keep scientific text preceding the block.
            start = next(
                (
                    i
                    for i, line in enumerate(lines)
                    if re.search(r"(?i)\bintroduction\s*$|引言$", line)
                ),
                None,
            )
            if start is not None:
                email = next(
                    (
                        i
                        for i in range(max(start + 1, len(lines) - 12), len(lines))
                        if re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", lines[i])
                    ),
                    None,
                )
                if email is not None and not any(
                    COMMON.fullmatch(line) for line in lines[email + 1 :]
                ):
                    begin = email
                    while (
                        begin > start + 1
                        and len(lines[begin - 1].split()) <= 6
                        and not re.search(r"[.!?。]$", lines[begin - 1])
                    ):
                        begin -= 1
                    removed.extend(lines[begin:])
                    lines = lines[:begin]
        for i, line in enumerate(lines):
            edge = i < 3 or i >= len(lines) - 3
            if re.fullmatch(r"\d{1,4}", line) and (i == 0 or i == len(lines) - 1):
                continue
            if (
                edge
                and counts[running_key(line)] >= 2
                and re.search(r"[^\W\d_]{3}", line)
                and (not section_heading(line) or re.search(r"^\d+\s+|\s+\d+$", line))
            ):
                removed.append(line)
                continue
            # Never copy a bookmark into the paper. Use the page and exact
            # printed title to distinguish an appendix from an author's initial.
            label = re.fullmatch(r"A[.]? +(.+)", line)
            if label and (page_index, label[1]) in bookmarks:
                text.append("Appendix")
            text.append(line)
        text.append("")
    return "\n".join(text), "\n".join(dict.fromkeys(removed))


def _pdf_breaks(pages, introduction):
    """Keep layout hints as line numbers only, before identity masking."""
    if not any(re.search(r"\n[ \t]*\n", page) for page in pages):
        return set()
    raw = [line.strip().replace("\u00ad", "") for page in pages for line in page.splitlines()]
    cursor = 0
    breaks = set()
    for index, line in enumerate(introduction.splitlines()):
        if not line.strip() or line.startswith("#"):
            continue
        try:
            match = raw.index(line.strip(), cursor)
        except ValueError:
            continue
        if match and not raw[match - 1]:
            breaks.add(index)
        cursor = match + 1
    return breaks


def pdf_paper(raw, mode):
    try:
        pdf = PdfReader(io.BytesIO(raw), strict=False)
        if pdf.is_encrypted and not pdf.decrypt(""):
            raise ValueError("Decrypt the PDF before submitting it.")
        if len(pdf.pages) > 300:
            raise ValueError("The PDF exceeds the 300-page limit.")
        pages = [page.extract_text() or "" for page in pdf.pages]
        metadata = pdf.metadata
    except (PyPdfError, KeyError, IndexError, TypeError, RecursionError, OSError):
        raise ValueError(
            "Could not extract PDF text. Supply a PDF with selectable text or a Markdown file."
        ) from None
    try:
        bookmarks = {
            (pdf.get_destination_page_number(item), item.title)
            for item in pdf.outline if not isinstance(item, list)
        }
    except (PyPdfError, KeyError, IndexError, TypeError, RecursionError, ValueError, OSError):
        # A broken outline must not make selectable text unreadable.
        bookmarks = set()
    if not any(page.strip() for page in pages):
        raise ValueError("The PDF has no readable text layer. Run OCR or provide text.")
    text, removed = pdf_text(pages, bookmarks)
    paper = sectioned_text(text.replace("\u00ad", ""), mode, require_intro=True)
    # Preserve line breaks for the optional paragraph reader. The score still
    # uses exactly the original, compact extraction above.
    paper.pdf_breaks = _pdf_breaks(pages, paper["introduction"])
    paper["front"] = paper.get("front", "") + "\n" + removed
    author = getattr(metadata, "author", None)
    if (
        isinstance(author, str)
        and author.strip()
        and not re.fullmatch(
            r"(?i)anonymous(?: authors?)?|匿名(?:作者)?", author.strip()
        )
    ):
        paper["front"] = "Authors: " + author + "\n" + paper.get("front", "")
        paper["known_identities"] = [
            s.strip() for s in re.split(r";|,|\s+and\s+", author) if len(s.strip()) >= 3
        ]
    return paper


def parse_document(raw, suffix, kind, mode):
    if len(raw) > LIMIT:
        raise ValueError("The file exceeds the 48 MiB limit.")
    if raw.lstrip()[:5] == b"%PDF-" or suffix == ".pdf" or kind == "application/pdf":
        return pdf_paper(raw, mode)
    if suffix == ".tex" or kind in (
        "text/x-tex",
        "application/x-tex",
        "application/x-latex",
    ):
        raise ValueError("Download the LaTeX project and pass the local path to the main .tex file.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Could not decode the document as UTF-8. Supply a PDF or UTF-8 text.") from None
    if kind == "text/html" or re.match(
        r"\s*<(?:!doctype\s+html|html)\b", text, re.IGNORECASE
    ):
        raise ValueError("The URL returned a web page. Supply a PDF or a direct document link.")
    if suffix == ".json" or kind == "application/json" or text.lstrip().startswith("{"):
        return json.loads(text)
    if suffix in (".md", ".txt", ".markdown") or kind in (
        "text/plain",
        "text/markdown",
    ):
        return sectioned_text(text, mode)
    raise ValueError("Supported inputs include PDFs, local LaTeX files, UTF-8 Markdown, TXT and structured JSON.")


def load_input(value, mode, cache, offline):
    if isinstance(value, dict):
        return value
    if not isinstance(value, (str, Path)):
        raise TypeError("Supply a manuscript path, paper URL, introduction text or structured manuscript.")
    if isinstance(value, str) and value.lstrip().startswith("{"):
        return json.loads(value)
    if isinstance(value, str) and (
        "\n" in value
        or (len(value) > 2048
        and not value.startswith(("https://", "http://")))
    ):
        return sectioned_text(value, mode)
    literal = str(value).strip()
    path = Path(literal).expanduser()
    if isinstance(value, str):
        # An existing local filename takes precedence over a bare identifier.
        local = len(literal.encode()) < 250 and path.is_file()
        url = None if local else document_url(literal)
        if url:
            cached = cache / "documents" / (sha(url) + ".json")
            if offline:
                if not cached.is_file():
                    raise ValueError("The offline cache has no manuscript for this link. Supply a local file.")
                saved = json.loads(cached.read_bytes())
                fingerprint = saved.get("sha256") if isinstance(saved, dict) else None
                if not isinstance(fingerprint, str) or not re.fullmatch(
                    r"[0-9a-f]{64}", fingerprint
                ):
                    raise ValueError("Invalid cached document receipt.")
                data = (cached.parent / fingerprint).read_bytes()
                if digest(data) != saved["sha256"]:
                    raise ValueError("The cached document hash does not match the receipt.")
                return parse_document(data, saved["suffix"], saved["type"], mode)
            data, kind = fetch(url)
            suffix = Path(urlsplit(url).path).suffix.lower()
            paper = parse_document(data, suffix, kind, mode)
            fingerprint = digest(data)
            write_bytes(cached.parent / fingerprint, data)
            dump(cached, {"sha256": fingerprint, "type": kind, "suffix": suffix})
            return paper
        if (
            not local
            and re.search(r"\s", literal)
            and path.suffix.lower()
            not in (".pdf", ".tex", ".json", ".md", ".txt", ".markdown")
        ):
            return sectioned_text(literal, mode)
    if path.suffix.lower() == ".tex":
        from .latex import latex_paper

        return latex_paper(path, mode, LIMIT)
    if path.stat().st_size > LIMIT:
        raise ValueError("The file exceeds the 48 MiB limit.")
    with path.open("rb") as handle:
        return parse_document(handle.read(LIMIT + 1), path.suffix.lower(), "", mode)
