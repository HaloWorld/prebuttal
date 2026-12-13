"""Command line for the single-manuscript review."""

import argparse
import sys
from pathlib import Path

from jsonschema import ValidationError

from . import review, save
from .model import SCHEMA_VERSION
from .progress import cli_progress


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
    p.add_argument("--intro-only", action="store_true", help="skip the body check")
    p.add_argument(
        "-q", "--quiet", action="store_true", help="hide progress but still show errors and reasons for missing results"
    )
    p.add_argument(
        "-o",
        "--out",
        type=Path,
        default=Path("prebuttal-report"),
        help="write reports to this directory (default %(default)s)",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {SCHEMA_VERSION}")
    args = p.parse_args(argv)
    try:
        with cli_progress(sys.stderr, args.quiet) as progress:
            result = review(
                args.manuscript,
                mode="intro" if args.intro_only else "full",
                progress=progress,
            )
            progress.start("Writing reports")
            save(result, args.out)
    except (ValueError, OSError, ValidationError) as exc:
        detail = exc.message if isinstance(exc, ValidationError) else str(exc)
        print(f"Review failed. {detail}", file=sys.stderr)
        return 2
    print(args.out / "report.html")
    for module, name in (("intro", "Introduction score"), ("body", "Body review")):
        if result[module]["status"] == "withheld":
            print(f"{name} withheld. {result[module]['reason']}", file=sys.stderr)
    return (
        0
        if result["intro"]["status"] == "ready"
        and result["body"]["status"] != "withheld"
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
