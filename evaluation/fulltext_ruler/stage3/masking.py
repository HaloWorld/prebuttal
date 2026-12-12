"""Native and optical privacy checks on author PDFs. No outcomes or reviews are inputs."""
from __future__ import annotations

from collections import Counter
import re
import unicodedata

from .inventory import norm
from .layout import cleaned

ADDRESS = re.compile(
    r"(?i)(?:https?\s*[:/]|www\.|(?:github|gitlab|bitbucket|huggingface|openreview)\s*\.\s*(?:com|org|io|co|net)"
    r"|(?:[\w.+-]+)?@[\w.-]+\.|\b(?:doi\s*[:./]|10\.\d{4,9}/|orcid|mailto:|arxiv\s*[:.]|\d{4}[.]\d{4,5}v\d+))")
AFFILIATION = re.compile(
    r"(?i)\b(?:universit(?:y|ies|é|ät|a)|institute of|laborator(?:y|ies) of|research institute|"
    r"department of|school of|faculty of|college of|national laboratory|research lab|research cent(?:er|re)|"
    r"chinese academy of|correspond(?:ing authors?|ence to)|author.?s? (?:address|affiliation|bio|information)|"
    r"(?:co-?)?first authors?|the authors are (?:at|with|from)|work (?:was )?(?:done|conducted|performed) (?:while|at)|"
    r"equal contributions?|contributed equally|author contributions?|affiliated with|affiliations|"
    r"intern(?:ship)? (?:at|with)|our (?:lab|group|team|institution) at)\b")
DISCLOSURE = re.compile(
    r"(?i)(?:copyright|\u00a9|^(?:c|©)\s*20\d\d\b|creative commons|licensed under|permission to make|"
    r"\bversion\s+of\s+record\b|\b(?:author accepted|accepted|postprint|author)\s+manuscript\b|"
    r"\b(?:paper published|published under|publication rights|authors reserve their rights|"
    r"rights to disseminate|conference (?:version|publication)|publication of this (?:work|paper|article)|"
    r"this (?:paper|article|work) (?:appears|appeared|has appeared)|first published|version (?:appeared|published)|"
    r"published on|publisher version|please cite as|to cite this (?:article|work|paper)|"
    r"correspondence should|manuscript received|paper accepted|published with|ISSN)\b|"
    r"(?:CC[- ]BY(?:[- ]\w+)*\s*[0-9.]+\)?\s*licen[sc]e|creativecommons\.org|^accepted\s*:)|"
    r"\b(?:final|published|peer.reviewed|accepted|camera.ready|official)\s+(?:version|publication)\b|"
    r"\b(?:to appear in|forthcoming in|in the proceedings of|published paper|publisher.s note|"
    r"as published|accepted (?:on|in)|presented (?:at|in)|appears in the proceedings|accepted paper)\b|"
    r"all rights reserved|personal use of this material|author.?s? version|this article has been|"
    r"^proceedings of |^in proceedings of |^ACM Reference Format|published (?:as|in|by|at|online)|"
    r"(?:this (?:work|paper|article)|manuscript) (?:is |has been |was )?(?:accepted|submitted|presented|published)|"
    r"\b(?:accepted|submitted|presented) (?:at|by|to|for|as|in) |under (?:double.blind )?review|camera.ready|"
    r"^received (?:an? |[0-9]|[A-Z][a-z]+ 20)|^preprint(?: |$)|^authorized licensed|"
    r"conference on .*20[12]\d|^20[12]\d .*?(?:IEEE|ACM|conference|symposium)|open access version|"
    r"\b(?:[AI]CL[AR]|NeurIPS|AAAI|IJCAI|CVPR|ICCV|ECCV|ICML|EMNLP|ACL|IEEE|ACM|USENIX|KDD|SIGIR|SIGMOD|WWW|CHI|PMLR)"
    r"['’\s-]*(?:20)?2[0-9]\b|\bISBN\b|ACM ISBN|pre-publication|for peer review)")
FUNDING = re.compile(
    r"(?i)\b(?:grant (?:from|no|agreement|for|numbers?)|grants? [A-Z]{0,6}[-/ ]?[0-9]{3,}|"
    r"this publication has emanated|the authors (?:gratefully )?acknowledge|research (?:is |was )?supported by|"
    r"we (?:would (?:also )?like to )?thank|the authors (?:wish to |would like to )?thank|"
    r"(?:this (?:work|research|project)|one of the authors) (?:is |was |has been )?(?:partly |partially |in part )?"
    r"(?:supported|funded|sponsored)|(?:support(?:ed)?|funded|funding|sponsored) (?:in part )?by (?:the )?"
    r"(?:NSF|NIH|NSFC|national|grant|DARPA|ERC|EPSRC)|(?:funded|financial support|funding) (?:in part )?(?:by|from)|"
    r"(?:grant|award|contract)\s*(?:no\.?|number|#)?\s*(?:[A-Z]{1,8}[- /])?\d{4,}|"
    r"(?:NSF|NSFC|ERC|NIH|EPSRC|DARPA|ANR)[ -](?:[A-Z]{1,8}[- /])?\d{3,})")
BOILER = re.compile(
    r"(?i)^(?:ACM Reference Format|Author[s’' ]* (?:Address|Biography)|Permission to make|"
    r"This work is licensed|Copyright |This (?:paper|article) (?:has been|was) accepted|"
    r"This (?:is the |is an? )?open access|This (?:CVPR|ICCV|WACV)|The (?:copyright|final version)|"
    r"©|Proceedings of (?:the )?\d|Authorized licensed|This is the author)")
IMPRINT = re.compile(
    r"(?i)(?:\bversion\s+of\s+record|creative commons|authors reserve their rights|"
    r"attribute the original work|personal and corporate web|ACM reference format|"
    r"permission to make|copyright holder|publication rights|all rights reserved|"
    r"paper published under|distributed under the terms|rights to disseminate|"
    r"CC[- ]BY(?:[- ]\w+)*\s*[0-9.]+\)?\s*licen[sc]e|ISBN[: ]+97[89])")
LINKWORD = re.compile(r"(?i)(?:@|https?[:/]|www\.|\.(?:com|net|org|io|edu|ac\.\w{2})\b|arxiv[:.]|orcid|github|gitlab|bitbucket|doi[:.]|10\.\d{4,}/)")
HEADER = re.compile(r"(?i)et al[., ]|IEEE|ACM|conference|proceedings|symposium|workshop|journal|preprint|vol\.|©|\b20[12][0-9]\b")
SINGLE = re.compile(r"[\d –-]{1,6}")


def original_reader():
    from scripts.reviewer_criteria.v3_screen import maintext_view as view, gate
    return view, gate


def tidy_author(name):
    return re.sub(r"\s+\d{4}$", "", name).strip()


def authors(row):
    return [tidy_author(a) for a in row["authors"] if len(tidy_author(a).split()) > 1]


def name_rule(names):
    tokens = [re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", name)) for name in names]
    options = [r"[\s._’'‐-]+".join(map(re.escape, a)) for a in tokens if len(a) >= 2]
    return re.compile(r"(?i)(?<!\w)(?:" + "|".join(options) + r")(?!\w)" if options else "(?!)")


def title_lines(lines, title):
    if len(title) < 15:
        return set()
    keys = [norm(s) for s in lines]
    matches = list(re.finditer(re.escape(title), "".join(keys)))
    indices = set()
    if matches:
        pos = 0
        for i, key in enumerate(keys):
            if any(pos < m.end() and pos + len(key) > m.start() for m in matches):
                indices.add(i)
            pos += len(key)
    return indices


class Privacy:
    def __init__(self, row):
        self.names = authors(row)
        self.rule = name_rule(self.names)
        self.surnames = {norm(name.split()[-1]) for name in self.names}
        self.title = norm(row["title"])
        self.meta = {"author": ";".join(self.names), "aff": ""}
        self.view, self.gate = original_reader()
        self.counts = Counter()
        self.suppressed = set()

    def clue(self, line, margin=False):
        s = cleaned(line)
        if DISCLOSURE.search(s) or IMPRINT.search(s):
            return "decision_or_publication"
        if AFFILIATION.search(s) or self.rule.search(s):
            return "author_or_affiliation"
        if FUNDING.search(s):
            return "funding"
        if re.fullmatch(r"(?i).{1,30}\bet al[., ]*",s):
            return "header"
        if margin and (HEADER.search(s) or self.surnames.intersection(map(norm, s.split()))):
            return "header"
        if len(s) > 14 and (margin or len(s) >= 0.8*len(self.title)):
            f = norm(s)
            if len(self.title) > 14 and (self.title in f or margin and len(f) > 16 and f in self.title):
                return "title"
        if ADDRESS.search(s) or re.search(r"(?i)\w\s*(?:@|\[at\]|\(at\))\s*\w", s):
            return "url"
        return None

    def introduction(self, raw):
        lines = []
        raw_lines = raw.splitlines()
        omit = title_lines(raw_lines, self.title)
        for i,line in enumerate(raw_lines):
            found = self.clue(line)
            if i in omit or norm(line) in self.suppressed and len(norm(line)) > 9:
                found = "front_or_footer"
            line = self.view.mask_text(line)
            if found=="url" and self.clue(line) is None:
                found = None
            if found:
                self.counts["intro_" + found] += 1
                line = "[redacted]"
            lines.append(line)
        intro = self.view.mask_text("\n".join(lines)).strip()
        items, line = [], ""
        for part in re.split(r"\n\s*\n|(?<=\.)\s+(?=[A-Z])", intro):
            part = part.strip()
            if not part:
                continue
            if line and len(line) + len(part) > 650:
                items.append(line)
                line = ""
            line = (line + " " + part).strip()
        if line:
            items.append(line)
        return intro, [{"id": f"I{i:03}", "text": s} for i, s in enumerate(items, 1)]

    def native(self, p):
        h = p["height"]
        titles = title_lines([l[4] for l in p["lines"]], self.title)
        groups = {}
        for i, line in enumerate(p["lines"]):
            if p["regions"][i] in ("main", "appendix"):
                groups.setdefault(line[5], []).append(line[4])
        sensitive_blocks = set()
        for group, strings in groups.items():
            s = cleaned(" ".join(strings))
            if (BOILER.search(s) or IMPRINT.search(s) or self.rule.search(s) or FUNDING.search(s) or
                    self.clue(s) in ("author_or_affiliation", "decision_or_publication", "title") and len(s) < 350):
                sensitive_blocks.add(group)
        rectangles, text, url = [], {}, []
        footers = []
        for line in p["lines"]:
            x, y, x1, y1, s, j, size, bold = line
            if (BOILER.search(cleaned(s)) or re.match(r"(?i)^authors?[’' ]+(?:address|contact)",s)) and y > h*.46:
                footers.append((x,y,x1))
        for i,(area, line) in enumerate(zip(p["regions"], p["lines"], strict=True)):
            x, y, x1, y1, s, j, size, bold = line
            if y1 <= p["top"]:
                self.suppressed.add(norm(s))
                continue
            margin = y < h*.132 or y1 > h*.9
            reason = None
            if area not in ("main","appendix"):
                reason = area
            elif ((x1-x < 31 and y1-y > 90 and (x1 < p["width"]*.075 or x > p["width"]*.925))
                    or y1 < h*.046):
                reason = "stamp"
            elif any(y>=top-1 and x1>lo and x<hi and size<=9 for lo,top,hi in footers):
                reason = "footer"
            elif j in sensitive_blocks or i in titles:
                reason = "attribution_block"
            else:
                reason = self.clue(s, margin)
            if reason in ("url", None):
                v = self.view.mask_text(s) if reason or "." in s or "/" in s else s
                if reason == "url" and self.clue(v, margin) == "url":
                    reason = "link_wrap"
                else:
                    text.setdefault(j, []).append(v)
                    if reason == "url" or "[URL]" in v:
                        self.counts["text_link"] += 1
                        url.append(line[:4])
                    continue
            self.counts[reason] += 1
            self.suppressed.add(norm(s))
            rectangles.append(line[:4])
        chunks = []
        for j in sorted(text):
            s = self.view.mask_text("\n".join(text[j])).strip()
            if s and not all(SINGLE.fullmatch(x) for x in s.splitlines()):
                chunks.append(s)
        return chunks, rectangles, url

    def optical(self, p, words, native_words, mask, urls):
        scale = 72/140
        optical = [[*(v*scale for v in w[:4]), w[4]] for w in words]
        links = self.view.word_rects(native_words) + self.view.word_rects(optical)
        for layer in (native_words,optical):
            links.extend(w[:4] for w in layer if LINKWORD.search(w[4]))
        links.extend(p["links"])
        self.counts["address_boxes"] += len(links)
        # Mask a full wrapped line only if the visible URI itself was not boxed.
        for x0, y0, x1, y1 in urls:
            if not any(a<x1 and b<y1 and c>x0 and d>y0 for a,b,c,d in links):
                mask.append([x0,y0,x1,y1])
        pixtext = []
        def shown(w):
            x,y = (w[0]+w[2])/2, (w[1]+w[3])/2
            return y > p["top"] and not any(x0-1 <= x <= x1+1 and y0-1 <= y <= y1+1
                                           for x0,y0,x1,y1 in mask + links)
        # Match visible OCR spans, including text baked into graphics.
        groups = []
        for w in optical:
            if not shown(w):
                continue
            if not groups or abs(w[1]-groups[-1][-1][1])>4 or w[0]<groups[-1][-1][0]-5:
                groups.append([])
            groups[-1].append(w)
        titles = title_lines([" ".join(w[4] for w in group) for group in groups], self.title)
        for i,group in enumerate(groups):
            line = " ".join(w[4] for w in group)
            reason = self.clue(line, group[0][1] < p["height"]*.132 or group[0][3] > p["height"]*.9)
            if reason or i in titles:
                reason = reason or "title"
                self.counts["ocr_" + reason] += 1
                mask.extend(w[:4] for w in group)
            else:
                pixtext.append(line)
        return mask, links, "\n".join(pixtext)

    def check(self, value):
        flags = self.gate.identity(value, self.meta)
        if self.rule.search(cleaned(value)):
            flags.add("author_name")
        if self.title and len(self.title)>16 and self.title in norm(value):
            flags.add("full_title")
        return sorted(flags)
