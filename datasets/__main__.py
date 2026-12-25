import argparse
import sqlite3
import sys

from .sync import sync


def main():
    parser = argparse.ArgumentParser(description="Build the local Prebuttal research dataset.")
    parser.add_argument("command", choices=["sync"])
    parser.add_argument(
        "--import-from",
        metavar="LOCAL",
        help="Import the archived studies offline from this private directory.",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Use only the checkout and local archive."
    )
    args = parser.parse_args()
    try:
        return sync(offline=args.offline, import_from=args.import_from)
    except (OSError, ValueError, KeyError, ImportError, sqlite3.Error) as exc:
        print(f"Sync stopped. Previous index unchanged. {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
