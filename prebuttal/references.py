"""Measured comparison profiles and the integer anchors of the published rubric."""

import json
import math
import re
from pathlib import Path

from .model import INTRO, canonical, sha
from .rubric import STANDARD, integer_criteria

PROFILE_PATH = STANDARD / "reference_profiles.json"
TRANSLATIONS = Path(__file__).with_name("score_levels.en.json")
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


def score_levels():
    """Resolve each English display string against the exact criterion it translates."""
    source = integer_criteria()
    entries = json.loads(TRANSLATIONS.read_bytes())
    if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
        raise ValueError("Invalid score translations.")
    translated = {}
    for entry in entries:
        dim, level, text = entry.get("dimension"), entry.get("level"), entry.get("text")
        key = dim, level
        if not isinstance(dim, str) or type(level) is not int or key not in source:
            raise ValueError("Unknown dimension or level in score translations.")
        if key in translated or not isinstance(text, str) or not text.strip():
            raise ValueError(f"Duplicate or empty score translation for {dim} {level}.")
        expected = sha(canonical([dim, level, source[key], text]))
        if entry.get("pair_sha256") != expected:
            raise ValueError(f"Score translation does not match the rubric for {dim} {level}.")
        translated[key] = text
    if missing := source.keys() - translated.keys():
        dim, level = min(missing)
        raise ValueError(f"Missing score translation for {dim} {level}.")
    return {dim: [translated[dim, level] for level in range(5)] for dim in INTRO}
