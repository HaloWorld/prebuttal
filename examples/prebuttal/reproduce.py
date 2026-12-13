"""Render the three verified V1 samples without a model, credentials or research data."""

import argparse
import json
from pathlib import Path

from prebuttal import save, validate

SAMPLES = ("cebdba6c", "6739e450", "6a0e7009")
SOURCE = Path(__file__).resolve().parent


def sample(key):
    if key not in SAMPLES:
        raise ValueError("Unknown sample.")
    return validate(json.loads((SOURCE / key / "report.json").read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="output directory for the three samples")
    args = parser.parse_args()
    if args.out.resolve() == SOURCE:
        parser.error("Choose an output directory separate from the original examples.")
    for key in SAMPLES:
        target = args.out / key
        save(sample(key), target)
        for name in ("report.html", "report.md", "report.json"):
            if (target / name).read_bytes() != (SOURCE / key / name).read_bytes():
                raise ValueError(f"{key}/{name} differs from the published sample.")
        print(target / "report.html")


if __name__ == "__main__":
    main()
