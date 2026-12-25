"""Measured comparison profiles and the English introduction rubric."""

import hashlib
import json
import math
import re
from base64 import urlsafe_b64encode
from importlib import metadata
from pathlib import Path
from typing import NamedTuple

from .model import INTRO
from .rubric import STANDARD

PROFILE_PATH = STANDARD / "reference_profiles.json"
RUBRIC_PATH = Path(__file__).with_name("rubric.en.md")
PROFILE_LABELS = {
    "顶会录用均值": "Accepted",
    "顶会拒稿均值": "Rejected",
    "目录外": "Outside CCF",
}


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def read_profiles(path=None):
    data = json.loads((path or PROFILE_PATH).read_text(encoding="utf-8"))
    if data["dimension_order"] != list(INTRO):
        raise ValueError("Reference dimension order changed")
    profiles = data["profiles"]
    ids = set()
    for p in profiles:
        key = p["id"]
        if (
            not re.fullmatch(r"[a-zA-Z][\w-]*", key, re.ASCII)
            or key in ids
            or not re.fullmatch(r"#[0-9A-Fa-f]{6}", p["color"])
            or not re.fullmatch(r"(?:none|\d+(?:[ ,]+\d+)*|)", p["dash"])
            or type(p["n"]) is not int
            or p["n"] < 1
            or len(p["dims"]) != 4
            or not all(finite_number(x) and 0 <= x <= 4 for x in p["dims"])
            or not finite_number(p["total_mean"])
            or abs(p["total_mean"] - sum(p["dims"])) > 0.021
            or not all(
                isinstance(p[k], str) and p[k].strip()
                for k in ("model", "label", "source_note")
            )
            or type(p["default_on"]) is not bool
        ):
            raise ValueError("Invalid comparison profile: " + key)
        ids.add(key)
        p["label"] = PROFILE_LABELS.get(p["label"], p["label"])
        if key == "accepted" or "total_histogram" in p:
            h = p["total_histogram"]
            if (
                len(h) != 33
                or any(type(n) is not int or n < 0 for n in h)
                or sum(h) != p["n"]
                or abs(
                    sum(i * n / 2 for i, n in enumerate(h)) / p["n"] - p["total_mean"]
                )
                > 0.006
            ):
                raise ValueError("Invalid empirical total distribution: " + key)
    if not {"accepted", "rejected"}.issubset(ids):
        raise ValueError("Missing historical comparison profiles")
    return profiles


def standing(total, accepted):
    hist = accepted["total_histogram"]
    lower = sum(n for tick, n in enumerate(hist) if tick < total * 2)
    ties = sum(n for tick, n in enumerate(hist) if tick == total * 2)
    return lower, ties, sum(hist)


class Rubric(NamedTuple):
    claim: str
    scale: str
    half_points: str
    questions: dict[str, str]
    levels: dict[str, list[str]]
    instructions: str


def standard_text(path: Path, label: str):
    """Use the wheel's own RECORD when installed. A checkout has no package hash."""
    raw = path.read_bytes()
    try:
        files = metadata.files("prebuttal") or ()
    except metadata.PackageNotFoundError:
        files = ()
    for entry in files:
        if entry.name != path.name or entry.locate().resolve() != path.resolve():
            continue
        if entry.hash:
            actual = hashlib.new(entry.hash.mode, raw).digest()
            if urlsafe_b64encode(actual).rstrip(b"=").decode() != entry.hash.value:
                raise ValueError(
                    f"Installed {label} changed. Reinstall Prebuttal and retry."
                )
        break
    return raw.decode("utf-8").replace("\r\n", "\n")


def read_rubric():
    """Build the scoring text and report descriptions from the same named sections."""
    sections = {}
    text = standard_text(RUBRIC_PATH, "English rubric")
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        title, _, body = section.partition("\n")
        title = title.strip()
        if title in sections or ("| Score |" in body and title not in INTRO.values()):
            raise ValueError(f"Unexpected or duplicate rubric section: {title}")
        sections[title] = body.strip().split("\n\n")

    def opening(title):
        paragraph = sections.get(title, [""])[0]
        if not paragraph or "|" in paragraph:
            raise ValueError(f"Missing rubric description: {title}")
        return " ".join(paragraph.splitlines())

    questions = {}
    levels = {}
    for dim, title in INTRO.items():
        questions[dim] = opening(title)
        tables = [block for block in sections[title] if block.startswith("|")]
        if len(tables) != 1:
            raise ValueError(f"Expected one rubric table for {title}.")
        table = tables[0].splitlines()
        if table[:2] != ["| Score | Criterion |", "| --- | --- |"]:
            raise ValueError(f"Invalid rubric table for {title}.")
        rows = {}
        for row in table[2:]:
            match = re.fullmatch(r"\| ([0-4]) \| ([^|]+) \|", row)
            if not match or not match[2].strip() or match[1] in rows:
                raise ValueError(f"Invalid or duplicate rubric level for {title}.")
            rows[match[1]] = match[2].strip()
        if len(rows) != 5:
            raise ValueError(f"Expected rubric levels 0 through 4 for {title}.")
        levels[dim] = [rows[str(i)] for i in range(5)]

    # The preamble and the guide to reading a report are for authors only.
    scoring = ("Central claim", "Score scale", "Evidence and judgment", "Half points", *INTRO.values())
    instructions = []
    for title in scoring:
        opening(title)
        instructions.append("\n\n".join([f"## {title}", *sections[title]]))
    return Rubric(
        opening("Central claim"),
        opening("Score scale"),
        opening("Half points"),
        questions,
        levels,
        "\n\n".join(instructions),
    )
