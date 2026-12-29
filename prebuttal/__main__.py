"""Command line for the single-manuscript review."""

import argparse
import sys
from collections import Counter
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from jsonschema import ValidationError

from . import review, save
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
        help="add a sequential introduction read and editorial review (one extra request per unit plus one)",
    )
    p.add_argument("--intro-only", action="store_true", help="skip the body check")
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
                read_rubric()  # Validate the report standard before any paid read.
                result = review(
                    args.manuscript,
                    mode="intro" if args.intro_only else "full",
                    transport="codex" if args.backend == "codex" else "sync",
                    replay=args.replay,
                    first_read=args.first_read,
                    progress=progress,
                )
                progress.start("Writing reports")
                save(result, staged)
                backup = publish(staged, args.out)
    except KeyboardInterrupt:
        print("Review interrupted. Check provider usage before retrying.", file=sys.stderr)
        return 130
    except (ValueError, OSError, ValidationError) as exc:
        detail = exc.message if isinstance(exc, ValidationError) else str(exc)
        if result is None:
            print(f"Review failed. {detail}", file=sys.stderr)
        else:
            print(f"Could not save the report. {detail}", file=sys.stderr)
            print(usage_summary(result["quality"]["billing"]), file=sys.stderr)
            print("Choose a writable output directory with -o. Matching cached responses will be reused.", file=sys.stderr)
        return 2
    if backup and not args.quiet:
        print(f"Previous report saved in {backup}", file=sys.stderr)
    billing = result["quality"]["billing"]
    if billing["receipts"] and (not args.quiet or billing["status"] == "incomplete"):
        print(usage_summary(billing), file=sys.stderr)
    print(args.out / "report.html")
    for module, name in (("intro", "Introduction score"), ("body", "Body review")):
        if result[module]["status"] == "withheld":
            print(f"{name} withheld. {result[module]['reason']}", file=sys.stderr)
    first = result.get("first_read")
    if first and first["status"] == "withheld":
        print(f"First Read withheld. {first['reason']}", file=sys.stderr)
        return 1
    return (
        0
        if result["intro"]["status"] == "ready"
        and result["body"]["status"] != "withheld"
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
