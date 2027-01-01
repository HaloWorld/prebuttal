"""Public, single-manuscript API. Only the numbered introduction produces a score."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import rubric
from .aggregation import INTRO_RUNS, MIN_VALID_INTRO_RUNS, summarize
from .citations import reselect_body_citations
from .feedback import LANGUAGES, add_feedback
from .inputs import load_input
from .model import (
    AXES,
    CODEX_SCHEMA_VERSION,
    INTRO,
    INTRO_PROTOCOL,
    LEVELS,
    SCHEMA_VERSION,
    TIP,
    TYPES,
    Evidence,
    EvidenceError,
    Passage,
    Reading,
    ReadItem,
    quote_preview,
    validate,
)
from .progress import Progress
from .reader import Reader, Unavailable, billing, english_instructions
from .source import blocked, input_issue, prepare
from .storage import cache_dir


def no_intro(why, typ):
    return {
        "status": "withheld",
        "reason": why,
        "total": None,
        "paper_type": typ,
        "mechanism_tip": "",
        "aggregation": summarize([None] * INTRO_RUNS, INTRO)[0],
    }


def no_body(status, why):
    return {"status": status, "reason": why, "targets": [], "items": None}


def introduction_for(source, reader, stage):
    # A saved assessment names the exact excerpts it read. Keep that request intact.
    if (
        source.joined_tails
        and not reader.has_cached(stage, {"introduction": source.intro})
        and reader.has_cached(stage, {"introduction": source.original_excerpts})
    ):
        return source.original_excerpts
    return source.intro


def selected_citations(source, blocks, ids, evidence):
    if not ids or len(ids) != len(set(ids)):
        evidence.fail("Missing or duplicate introduction excerpt IDs.")
    groups, positions = {}, []
    for n in ids:
        key = f"I{n:04d}"
        if key not in blocks:
            evidence.fail(f"{key} has no verifiable text or excerpt ID.")
        parent = source.joined_tails.get(key, key)
        groups.setdefault(parent, []).append(key)
        positions.append(parent)
    cites = []
    for parent, keys in groups.items():
        # Only join material the reader actually selected. A lone ambiguous tail fails.
        if len(keys) == 1 and keys[0] in source.joined_tails:
            key = keys[0]
            evidence.fail(
                f"{key} “{quote_preview(blocks[key])}” appears more than once in the introduction. "
                f"The reader selected the ending without the start of the sentence in {parent}."
            )
        quote = blocks[keys[0]] if len(keys) == 1 else source.intro[parent]
        # A whole block has an unambiguous ID even if another block says the
        # same thing. Keep the cross-block check for reconstructed older spans.
        scope = source.intro
        if len(keys) == 1 and quote == source.intro[parent]:
            scope = {parent: source.intro[parent]}
        cites.append(evidence.locate(scope, parent, quote, allow_redacted_block=True))
    order = {parent: i for i, parent in enumerate(groups, 1)}
    return cites, [order[parent] for parent in positions]


def intro_result(source, blocks, answer, evidence):
    if answer["recognized"]:
        raise Unavailable("The reader recognized the manuscript.")
    if answer["unusable"]:
        raise Unavailable("The reader could not reliably assess the introduction.")
    typ = source.paper_type if source.paper_type != "unknown" else answer["paper_type"]
    if typ not in TYPES:
        raise ValueError("Invalid manuscript type.")
    items = {}
    original = {
        k: answer[k]
        for k in (
            "main_claim_zh",
            "listed_order_tiebreak",
            "recognized",
            "unusable",
            "exclusion_reason_zh",
            "reservations_zh",
            "support_roles",
        )
    }
    original["judgments"] = {}
    for dim in INTRO:
        raw = answer["judgments"][dim]
        if not answer["revisions"][dim].strip():
            raise Unavailable("Missing introduction revision advice.")
        cites, positions = selected_citations(
            source, blocks, raw["excerpt_ids"], evidence
        )
        if dim == "support" and any(type(i) is not int for group in answer["support_roles"].values() for i in group):
            raise Unavailable("Invalid excerpt position for the scope or results.")
        if dim == "support" and len(cites) != len(positions):
            roles = {}
            for role, indices in answer["support_roles"].items():
                if len(set(indices)) != len(indices) or any(
                    not 1 <= i <= len(positions) for i in indices
                ):
                    raise Unavailable("Invalid excerpt position for the scope or results.")
                roles[role] = list(dict.fromkeys(positions[i - 1] for i in indices))
            original["support_roles"] = roles
        original["judgments"][dim] = {
            "quotes": [v["quote"] for v in cites],
            "reason_zh": raw["reason_zh"],
            "half_step_zh": raw["half_step_zh"],
            "level": raw["level"],
        }
        items[dim] = {
            "score": raw["level"],
            "reservation": answer["reservations_zh"][dim],
            "revision": answer["revisions"][dim],
            "citations": cites,
        }
    if not rubric.accepts(source.intro_text, original, verified_excerpts=True):
        raise Unavailable("A half-point, claim scope or quotation check failed under the introduction rubric.")
    return {
        "status": "ready",
        "reason": "",
        "claim": answer["main_claim_zh"],
        "support_roles": original["support_roles"],
        "paper_type": typ,
        "total": sum(v["score"] for v in items.values()),
        "mechanism_tip": TIP if typ != "method" else "",
        "items": items,
    }


def targets_result(source, blocks, answer, evidence):
    if answer["status"] != "ready" or not 1 <= len(answer["claims"]) <= 3:
        raise Unavailable("No verifiable claims in the introduction.")
    targets = []
    errors_before = len(evidence.errors)
    for c in answer["claims"]:
        if not c["claim"].strip():
            raise Unavailable("An introduction claim is empty.")
        block, quote = c["block"], c["quote"]
        parent = source.joined_tails.get(block, block)
        try:
            # A historical reference still has to occur inside the excerpt the reader saw.
            if block not in blocks or quote not in blocks[block]:
                evidence.locate(blocks, block, quote)
            citation = evidence.locate(
                source.intro, parent, quote, expand=blocks[block] == source.intro[parent],
                claim=True,
            )
        except EvidenceError:
            continue
        targets.append({"claim": c["claim"], "citation": citation})
    evidence.raise_issues(errors_before, "Introduction claim")
    return targets


def body_result(source, answer, targets, evidence):
    if answer["status"] != "ready" or not isinstance(answer["items"], dict):
        raise Unavailable("The reader could not complete the body review.")
    if set(answer["items"]) != set(AXES):
        raise Unavailable("The reader did not return all four body checks.")
    items = {}
    errors_before = len(evidence.errors)
    for axis in AXES:
        findings = []
        for f in answer["items"][axis]:
            if (
                f["level"] not in LEVELS
                or not f["references"]
                or not f["question"].strip()
                or not f["action"].strip()
            ):
                raise Unavailable("A body finding lacks a risk level, next step or evidence.")
            cites = []
            for ref in f["references"]:
                try:
                    cite = evidence.locate(source.body, ref["block"], ref["quote"], expand=True)
                except EvidenceError:
                    continue
                cites.append(cite)
            findings.append(
                {
                    "level": f["level"],
                    "question": f["question"],
                    "action": f["action"],
                    "citations": cites,
                }
            )
        if not findings:
            raise Unavailable("Missing body finding.")
        items[axis] = findings
    evidence.raise_issues(errors_before, "Body citation")
    return {"status": "ready", "reason": "", "targets": targets, "items": items}


def reading(run, answer, blocks: dict[str, str], passages: list[Passage]) -> Reading | None:
    """Keep one claim per read and store each distinct verified span once."""
    if run is None:
        return None
    items: dict[str, ReadItem] = {}
    for dim, item in run["items"].items():
        selected = []
        for cite in item["citations"]:
            block = cite["block"]
            passage = Passage(
                block=block, text=blocks[block], start=cite["start"], end=cite["end"],
                source_sha256=cite["source_sha256"],
            )
            if passage not in passages:
                passages.append(passage)
            selected.append(passages.index(passage) + 1)
        items[dim] = {
            "score": item["score"],
            "passages": selected,
            "reservation": item["reservation"],
            "revision": item["revision"],
            "reason": answer["judgments"][dim]["reason_zh"],
            "half_step": answer["judgments"][dim]["half_step_zh"].strip(),
        }
    return {"claim": run["claim"], "items": items, "support_roles": run["support_roles"]}


def assess_intro(source, reader, evidence, progress):
    blocks = introduction_for(source, reader, "v1")
    reads = reader.read_intro({"introduction": blocks})
    runs, issues, checks = [], [], []
    seen = set()
    for number, read in enumerate(reads, 1):
        local = Evidence()
        result, issue = None, read.issue
        if not issue:
            try:
                result = intro_result(source, blocks, read.answer, local)
            except (Unavailable, EvidenceError, ValueError) as exc:
                issue = str(exc)
        if read.response_id:
            if read.response_id in seen:
                issue = "Duplicate response_id." + (f" {issue}" if issue else "")
            seen.add(read.response_id)
        checks.append({"verified": local.text_count, "failed": len(local.errors)})
        local.errors = [f"Introduction read {number} — {message}" for message in local.errors]
        evidence.extend(local)
        issues.append(issue or None)
        runs.append(None if issue else result)
    scores = [[r["items"][d]["score"] for d in INTRO] if r else None for r in runs]
    aggregation, total, items = summarize(scores, INTRO)
    valid = aggregation["valid_runs"]
    if items is None:
        counts = Counter(issue for issue in issues if issue)
        why = " ".join(f"{reason} (×{count})" for reason, count in counts.items())
        intro = no_intro(
            f"{valid}/{INTRO_RUNS} valid reads. Scoring requires at least {MIN_VALID_INTRO_RUNS}. {why}",
            source.paper_type,
        )
    else:
        main = runs[aggregation["medoid_run"] - 1]
        passages: list[Passage] = []
        intro = {
            "status": "ready", "reason": "", "total": total,
            "paper_type": main["paper_type"], "mechanism_tip": main["mechanism_tip"],
            "reads": [reading(run, read.answer, source.intro, passages) for run, read in zip(runs, reads, strict=True)],
            "passages": passages,
        }
    intro["aggregation"] = {**aggregation, "run_issues": issues, "citation_checks": checks}
    progress.finish("done" if items is not None else "withheld")
    progress.note(f"Valid introduction reads {valid}/{INTRO_RUNS}")
    return intro


def read_body(source, reader, evidence, progress):
    progress.start("Extracting introduction claims")
    blocks = introduction_for(source, reader, "claims")
    claims = reader.read("claims", {"introduction": blocks})
    targets = targets_result(source, blocks, claims, evidence)
    payload = {
        "introduction": blocks,
        "claims": claims["claims"],
        "body": [
            {"block": k, "section": source.sections.get(k, ""), "text": v}
            for k, v in source.body.items()
        ],
    }
    progress.start("Checking the body")
    answer = reader.read("risks", payload)
    progress.finish("done")
    return targets, answer


def run_source(source, mode, reader, progress):
    evidence, body_evidence = Evidence(), Evidence()
    body_reader = reader.branch()
    body_progress = progress.branch()
    body_notes = list(source.body_check["notes"])
    intro_ok = not blocked(source.intro_check)
    body_ok = mode == "full" and intro_ok and not blocked(source.body_check)
    pending_intro = None
    answer = None

    # The executor starts a thread only for a full synchronous review. Claims
    # must pass their citation check before the dependent body request is sent.
    if mode == "full" and intro_ok and not body_ok:
        body_progress.note("Body input incomplete. Only the introduction will be scored.")
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="review-intro") as worker:
        if intro_ok:
            progress.start(f"Scoring the introduction ({INTRO_RUNS} independent reads)")
            if body_ok and reader.transport == "sync":
                pending_intro = worker.submit(
                    assess_intro, source, reader, evidence, progress
                )
            else:
                intro = assess_intro(source, reader, evidence, progress)
        else:
            intro = no_intro("Check the introduction. " + input_issue(source.intro_check), source.paper_type)
            progress.finish("withheld")
        if body_ok:
            try:
                targets, answer = read_body(
                    source, body_reader, body_evidence, body_progress
                )
            except (Unavailable, EvidenceError) as exc:
                body_progress.finish("withheld")
                body = no_body("withheld", str(exc))
        if pending_intro is not None:
            intro = pending_intro.result()

    # The report and cached-only citation repair consume receipts in their
    # logical order, independently of which response arrived first.
    receipts = reader.receipts + body_reader.receipts
    if mode == "intro":
        body = no_body("not_requested", "Introduction-only review.")
    elif not intro_ok:
        body = no_body("withheld", "Resolve the introduction input issue before checking the body.")
    elif not body_ok:
        body = no_body("withheld", "Check the body. " + input_issue(source.body_check))
    elif answer is not None:
        citation_note = ""
        try:
            cached_review = any(r["stage"] == "risks" for r in receipts) and all(
                r["origin"] == "cache" for r in receipts
            )
            old_count = len(body_reader.receipts)
            answer, citation_note = reselect_body_citations(
                answer, source.body, body_reader, body_progress, allow_request=cached_review
            )
            if citation_note:
                body_notes.append(citation_note)
            if len(body_reader.receipts) > old_count:
                body_notes.append(
                    f"Reused findings from body request {receipts[-1]['request_sha256']}. "
                    "The body receipt covers citation reselection."
                )
                # Only a fully cached review can make the extra selection request.
                receipts[-1] = body_reader.receipts[-1]
            body_progress.start("Verifying body citations")
            body = body_result(source, answer, targets, body_evidence)
            body_progress.finish("done")
        except (Unavailable, EvidenceError) as exc:
            body_progress.finish("withheld")
            reason = str(exc)
            if isinstance(exc, EvidenceError) and citation_note:
                reason += "\n" + citation_note
            body = no_body("withheld", reason)
    evidence.extend(body_evidence)
    if evidence.context_notes:
        body_notes.extend(dict.fromkeys(evidence.context_notes))
        progress.note(f"Citations verified using local context {len(evidence.context_notes)}")
    result = {
        "schema_version": CODEX_SCHEMA_VERSION if reader.codex else SCHEMA_VERSION,
        "intro_protocol": reader.protocol,
        "generated_at": date.today().isoformat(),
        "mode": mode,
        "source_id": source.ident,
        "intro": intro,
        "body": body,
        "quality": {
            "introduction": source.intro_check,
            "body": {**source.body_check, "notes": body_notes},
            "citations": evidence.result(),
            "billing": billing(receipts, codex=bool(reader.codex)),
        },
    }
    return validate(result)


def review(
    manuscript,
    *,
    mode="intro",
    anonymity="author",
    transport="sync",
    cache=None,
    offline=False,
    replay=None,
    progress=None,
    first_read=False,
    language="en",
):
    """Review a local path (including a LaTeX main file), public URL/ID, text or dict.

    mode="full" also reviews body risks. anonymity="strict" screens the original
    input. offline=True uses previously saved documents and reader receipts only.
    replay="v1" or "v1-author" selects a historical protocol and implies offline mode.
    transport="codex" uses the local Codex CLI with ChatGPT login and a separate cache key.
    Repeating a cached full review can make one request for failed body citations.
    first_read=True records one reader's questions, assumptions and changes in understanding.
    language="zh" or "both" adds cached Chinese translations after the English review.
    An optional progress(message) callback receives the stages that actually run.
    """
    if mode not in ("intro", "full") or anonymity not in ("author", "strict"):
        raise ValueError("Choose a valid review mode and anonymity setting.")
    if language not in LANGUAGES:
        raise ValueError("Choose a feedback language of en, zh or both.")
    if language != "en" and replay in ("v1", "v1-author"):
        raise ValueError("Historical replays retain their original feedback language.")
    directory = cache_dir(cache)
    notify = progress if isinstance(progress, Progress) else Progress(progress)
    reader = Reader(directory, transport, offline, before_submit=notify.before_submit, replay=replay)
    if reader.protocol == INTRO_PROTOCOL:
        # Fail before a document download or a concurrent claim request can start.
        english_instructions()
    notify.start("Reading manuscript")
    paper = load_input(manuscript, mode, directory, reader.offline)
    notify.start("Checking and numbering passages")
    source = prepare(paper, mode, anonymity)
    result = run_source(source, mode, reader, notify)
    if first_read:
        from .first_read import add_first_read

        add_first_read(result, source, paper, reader.branch(), notify)
        validate(result)
    if language != "en":
        add_feedback(result, language, reader.branch(), notify)
        validate(result)
    return result
