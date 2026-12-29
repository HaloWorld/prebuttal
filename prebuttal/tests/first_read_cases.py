"""Synthetic, offline cases shared by source and installed-package checks."""

import json

from author_cases import INTRO_TEXT, PAPER, answers, fake_transport

PARAGRAPHS = [
    INTRO_TEXT,
    "We balance the panel across sites. Each listener rates the same pairs.",
    "Each site contributes the same number of listeners. The ratings are blinded.",
    "The listener hears one recording at a time. We report a transfer rate for unseen conditions.",
    "The transfer rate measures agreement across microphones, with room acoustics held fixed.",
]
DRAFT = {**PAPER, "introduction": "\n\n".join(PARAGRAPHS)}


def observation(key, quote, thought, *related):
    return {"id": key, "quote": quote, "thought": thought, "related_to": list(related)}


def change(key, quote, thought, kind="resolved"):
    return {"target": key, "quote": quote, "thought": thought, "kind": kind}


def note(understanding="I follow the comparison.", *, questions=(), assumptions=(), changes=()):
    return dict(status="ready", understanding=understanding, questions=list(questions),
                assumptions=list(assumptions), changes=list(changes))


def readings():
    return [
        note("Listeners compare recordings.", questions=[
            observation("P01-Q1", "unseen recording conditions", "Does the test cover unfamiliar rooms?")
        ]),
        note("The test uses several sites.", assumptions=[
            observation("P02-A1", "balance the panel", "I assumed equal numbers of judgments per site.")
        ]),
        note("The panel sizes match.", changes=[
            change("P02-A1", "the same number of listeners", "The unit of balance is a person.", "corrected")
        ]),
        note("The study reports transfer.", questions=[
            observation("P04-Q1", "transfer rate", "Which part of the recording setup changes?", "P01-Q1")
        ]),
        note("They vary the microphones.", changes=[
            change("P04-Q1", "agreement across microphones", "The variation is between microphones.")
        ]),
    ]


def first_batch(notes=None, requests=None):
    """Run the real request builder, schema checks, cache and accounting."""
    replies = answers()
    notes = readings() if notes is None else notes

    def run(rows, cache):
        results = {}
        for row in rows:
            if requests is not None:
                requests.append(row)
            wire = row["body"]
            if wire["text"]["format"]["name"] == "publication_first_read":
                turns = json.loads(wire["input"][1]["content"])["turns"]
                replies["first_read"] = notes[len(turns) // 2]
            results.update(fake_transport(replies, [])([row], cache))
        return results

    return run


def picture(path):
    from PIL import Image, PngImagePlugin

    data = PngImagePlugin.PngInfo()
    data.add_text("Author", "Unscreened author")
    Image.new("RGB", (36, 16), (19, 142, 82)).save(path, pnginfo=data)


def tex_source(path):
    path.write_text(r"""\documentclass{article}
\newcommand{\vB}{\mathbf{B}}
\graphicspath{{plots/}}
\begin{document}
\section{Introduction}
""" + PARAGRAPHS[0] + r"""
The error on the unseen panel obeys $\vB \le x_i^2$.

\begin{figure}
\includegraphics{private-plot}
\caption{Errors for the two listening panels.}
\end{figure}

\begin{theorem}The same inequality holds for all microphones.\end{theorem}

\begin{table}
\caption{Errors by device.}
\begin{tabular}{cc}
Device \& setting & Error\\
Headset & $x_i^2$\\
Speaker & $y_i^2$\\
\end{tabular}
\end{table}
\section{Results}Never show this passage.
\end{document}""")
    (path.parent / "plots").mkdir()
    picture(path.parent / "plots" / "private-plot.png")
