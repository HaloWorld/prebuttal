"""Command line for the single-manuscript review."""

import argparse
import json
import sys
from collections import Counter
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from jsonschema import ValidationError

from . import review, save
from .feedback import LANGUAGES
from .model import REPLAY_PROTOCOLS
from .output import publish, stage_reports
from .progress import cli_progress
from .references import read_rubric
from .render import STAGE, fee_text


def installed_version():
    try:
        return version("prebuttal")
    except PackageNotFoundError:
        return "source checkout (not installed)"


def usage_summary(billing):
    counts = Counter(row["origin"] for row in billing["receipts"])
    new = counts["sync"] + counts["batch"] + counts["codex"]
    parts = [f"{new} new", f"{counts['cache']} cached"]
    for origin, label in (
        ("not_submitted", "not submitted"),
        ("unconfirmed_submission", "unconfirmed"),
        ("resumed", "resumed"),
    ):
        if counts[origin]:
            parts.append(f"{counts[origin]} {label}")
    if billing.get("backend") == "codex":
        parts.append("Codex CLI")
        if billing["status"] == "known" or billing["new_input_tokens"] or billing["new_output_tokens"]:
            parts.append(f"{billing['new_input_tokens']} input / {billing['new_output_tokens']} output tokens reported")
        if billing["status"] == "incomplete":
            parts.append("Usage incomplete. Check Codex usage before retrying.")
        parts.append("API pricing does not apply")
        return " · ".join(parts)
    amount = billing["new_usd"]
    parts.append(
        f"Estimated new cost {fee_text(amount)}" if amount is not None
        else "Cost unconfirmed. Check provider usage before retrying."
    )
    return " · ".join(parts)


def layout_source(value):
    """A raw introduction or a remote ID need not be a valid local path."""
    if "\n" in value or len(value) > 2048 or value.lstrip().startswith("{"):
        return None
    try:
        path = Path(value.strip()).expanduser()
        if path.suffix.lower() in (".tex", ".md", ".markdown", ".pdf") and path.is_file():
            return path
    except (OSError, RuntimeError, ValueError):
        return None


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="prebuttal",
        description="Score a manuscript's introduction and check its claims against the body.",
        allow_abbrev=False,
    )
    p.add_argument(
        "manuscript",
        help="file path, paper URL, arXiv or OpenReview ID, or introduction text",
    )
    p.add_argument(
        "--first-read", action="store_true",
        help="read the introduction in order (one extra request per uncached unit)",
    )
    p.add_argument("--render", action="store_true",
                   help="rebuild a saved report.json locally without reading or scoring again")
    p.add_argument("--layout-source", type=Path, metavar="FILE",
                   help="matching local TeX, Markdown or PDF manuscript for First Read display only")
    p.add_argument("--layout-pdf", type=Path, metavar="PDF",
                   help="matching compiled PDF for First Read figures and tables")
    p.add_argument("--intro-only", action="store_true", help="skip the body check")
    p.add_argument(
        "--language", choices=LANGUAGES,
        help="feedback in English (en, default), Chinese (zh) or both. "
             "Chinese translations may require additional requests",
    )
    p.add_argument(
        "--backend", choices=("api", "codex"), default="api",
        help="use the OpenAI API (default) or Codex CLI with a ChatGPT login",
    )
    p.add_argument(
        "--replay", choices=REPLAY_PROTOCOLS,
        help="use local files and cached responses only (en-v1, previous v1-author, or frozen v1)",
    )
    p.add_argument(
        "-q", "--quiet", action="store_true", help="hide progress but still show errors and reasons for missing results"
    )
    p.add_argument(
        "-o",
        "--out",
        type=Path,
        default=Path("prebuttal-report"),
        help="write reports here and preserve earlier reports in history/ (default %(default)s)",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {installed_version()}")
    args = p.parse_args(argv)
    if args.render and (args.first_read or args.intro_only or args.replay):
        p.error("--render uses saved results. Omit --first-read, --intro-only and --replay.")
    if (args.layout_source or args.layout_pdf) and not (args.render or args.first_read):
        p.error("Use --layout-source or --layout-pdf with --first-read or --render.")
    for path, suffixes in ((args.layout_source, (".tex", ".md", ".markdown", ".pdf")), (args.layout_pdf, (".pdf",))):
        if path and (not path.is_file() or path.suffix.lower() not in suffixes):
            p.error("Choose an existing local layout file with the expected extension.")
    result = None
    try:
        with cli_progress(sys.stderr, args.quiet) as progress:
            def before_submit(stage, count):
                label = "Citation reselection" if stage == "risk_citations" else STAGE[stage]
                unit = "request" if count == 1 else "requests"
                warning = "may use Codex quota" if args.backend == "codex" else "may incur charges"
                progress.branch().note(f"{label} · {count} new {unit} {warning}")

            progress.before_submit = before_submit
            with stage_reports(args.out, args.manuscript) as staged:
                source = args.layout_source
                if args.render:
                    from .model import validate

                    result = validate(json.loads(Path(args.manuscript).read_bytes()))
                else:
                    read_rubric()  # Validate the report standard before any paid read.
                    result = review(
                        args.manuscript,
                        mode="intro" if args.intro_only else "full",
                        transport="codex" if args.backend == "codex" else "sync",
                        replay=args.replay,
                        first_read=args.first_read,
                        language=args.language or "en",
                        progress=progress,
                    )
                    if args.first_read and not source:
                        source = layout_source(args.manuscript)
                progress.start("Writing reports")
                save(result, staged, source=source, pdf=args.layout_pdf,
                     language=args.language if args.render else None)
                backup = publish(staged, args.out)
    except KeyboardInterrupt:
        print("Review interrupted. Check provider usage before retrying.", file=sys.stderr)
        return 130
    except (ValueError, OSError, ValidationError) as exc:
        detail = exc.message if isinstance(exc, ValidationError) else str(exc)
        if args.render:
            print(f"Could not rebuild the report. {detail}", file=sys.stderr)
        elif result is None:
            print(f"Review failed. {detail}", file=sys.stderr)
        else:
            print(f"Could not save the report. {detail}", file=sys.stderr)
            print(usage_summary(result["quality"]["billing"]), file=sys.stderr)
            print("Choose a writable output directory with -o. Matching cached responses will be reused.", file=sys.stderr)
        return 2
    if backup and not args.quiet:
        print(f"Previous report saved in {backup}", file=sys.stderr)
    if args.render:
        if not args.quiet:
            print("Rebuilt from saved readings. No requests submitted. Usage in the report is historical.", file=sys.stderr)
        print(args.out / "report.html")
        return 0
    billing = result["quality"]["billing"]
    if billing["receipts"] and (not args.quiet or billing["status"] == "incomplete"):
        print(usage_summary(billing), file=sys.stderr)
    print(args.out / "report.html")
    for module, name in (("intro", "Introduction score"), ("body", "Body review")):
        if result[module]["status"] == "withheld":
            print(f"{name} withheld. {result[module]['reason']}", file=sys.stderr)
    feedback = result.get("feedback")
    if feedback and feedback["status"] == "withheld":
        print(f"Chinese feedback unavailable. {feedback['reason']} English feedback retained.", file=sys.stderr)
    first = result.get("first_read")
    if first and first["status"] == "withheld":
        print(f"First Read withheld. {first['reason']}", file=sys.stderr)
        return 1
    return (
        0
        if result["intro"]["status"] == "ready"
        and result["body"]["status"] != "withheld"
        and (not feedback or feedback["status"] == "ready")
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
