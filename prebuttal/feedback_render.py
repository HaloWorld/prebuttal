"""Prepare language variants for display after checking the original report."""

import html
from typing import NamedTuple

from .feedback import LANGUAGES, feedback_view


class Pair(NamedTuple):
    en: str
    zh: str


def _pair(en, zh):
    # Both views come from one validated report. Only allowlisted prose differs.
    if en == zh:
        return en
    if isinstance(en, dict):
        return {key: _pair(value, zh[key]) for key, value in en.items()}
    if isinstance(en, list):
        return [_pair(a, b) for a, b in zip(en, zh, strict=True)]
    return Pair(en, zh)


def display_view(report, language):
    feedback = report.get("feedback", {})
    if language is None:
        language = feedback["language"] if feedback.get("status") == "ready" else "en"
    if language not in LANGUAGES:
        raise ValueError("Choose a feedback language of en, zh or both.")
    if language == "both":
        view = _pair(feedback_view(report, "en"), feedback_view(report, "zh"))
    else:
        view = feedback_view(report, language)
    if feedback:
        view["feedback"] = {**feedback, "language": language}
    return view


def original(text):
    return text.en if isinstance(text, Pair) else text


def html_text(text, render=html.escape):
    """Keep the two variants separate, including typeset math in reading notes."""
    if isinstance(text, Pair):
        return (f'<span data-feedback><span lang="en">{render(text.en)}</span>'
                f'<span lang="zh-CN" hidden>{render(text.zh)}</span></span>')
    return render(text)
