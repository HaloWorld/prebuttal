# Reviewing Prebuttal as an author

An author should be able to install Prebuttal, review a paper, check the evidence for a suggested change and review a revision without losing the previous result. Test this sequence from outside the checkout.

## Findings from the author walkthrough

The baseline was the wheel built at `7d87b1c`. These cases use public or synthetic inputs. No live model is needed.

| Impact | Reproduction on the baseline | Acceptance condition |
| --- | --- | --- |
| Lost work | Save a successful review, then use the same output directory for an incomplete one. Only the last three files remain. | Keep the earlier files together and print their location. Preserve the usual path for the current result. |
| Wasted requests | Pass an existing file as `-o`. The error appears after scoring. | Reject unusable destinations before any request. |
| Misleading advice | Give every dimension a score at or above its reference mean and remove high risks. The overview still assigns three priorities. | Show actual findings and explain the reason for each flag. Reference means provide context only. Allow an empty list. |
| Unclear cost | Replay a complete cache. A zero total appears as less than one cent. A miss can trigger a new request without warning. | Distinguish new, cached and unconfirmed work. Announce missing reads before sending them. Show zero exactly. |
| Hard to recover | Run `prebuttal '{"introduction":"Short."}'`. Only the technical audit explains the failed check. The body navigation link disappears. | Explain the failed check in the terminal and report. Make the missing section accessible without opening the audit. |
| Interrupted review | Replace the usage object in a synthetic body receipt with an empty object and replay it. The old reader raises a missing-key exception. | Retain the valid introduction, identify the faulty receipt and avoid a replacement request. |
| Ambiguous upgrade | Compare `prebuttal --version` in the released wheel and baseline build. Both report the schema version. | The executable reports its package version. Old JSON reports retain their format version. |

## Reading the result

For a fresh input, read the overview before consulting the code. Follow the first flagged issue to the passage and the proposed edit. Check whether the quote supports the concern in context, whether the claim has the right scope, and whether the author can act without inventing evidence. Record counterexamples even if the quotation is verbatim. A report with no flags must still explain what was checked.

Use a different input from the one that motivated the fix. Include a difficult layout or a partial failure. Compare a repeat run with the first one. Check the current report, the old report, costs and recovery instructions. A changed score alone cannot establish that a revision helped. Results from an earlier reader prompt cannot establish quality under a new prompt.

[Check the extracted PDF text](../../docs/README.md#check-a-pdf-before-sending-it) before evaluating a suggestion.

## Reproduce the package checks

Run from the repository root with Python 3.12, uv and a POSIX terminal. Dependencies and Chromium require downloads on first use. All manuscript and model inputs are synthetic. The browser runs with networking disabled.

```sh
(
set -eu
root="$PWD"
work="$(mktemp -d)"
export OPENAI_API_KEY="" PREBUTTAL_CACHE="$work/cache"
uv sync --locked --python 3.12
.venv/bin/python -m pytest -q
.venv/bin/python -m docs.examples.reproduce "$work/examples"
uv build --out-dir "$work/dist"
uv venv --python 3.12 "$work/wheel"
uv pip install --python "$work/wheel/bin/python" "$work"/dist/*.whl
uv venv --python 3.12 "$work/browser"
uv pip install --python "$work/browser/bin/python" playwright==1.61.0
"$work/browser/bin/python" -m playwright install chromium
mkdir "$work/author"
cd "$work/author"
"$work/wheel/bin/python" "$root/prebuttal/tests/installed_cli.py"
"$work/browser/bin/python" "$root/prebuttal/tests/report_browser.py"
echo "Reports saved under $work/author"
)
```

In the installed HTML, start with **Overview**. Follow the first body finding to its quotation in **Manuscript**. The browser check exercises both interface languages in light and dark modes, changes the system preference while reading, and switches languages at a selected passage. It also checks the reference overlays, temporary drafts, overlapping annotations, review state and print layout. Use **Full report** for the original checks below.

The installed command reads a local TeX project and a generated PDF with a wrapped quotation. Two cache locks keep both terminal rows active long enough to inspect several timer updates. The check also exercises a missing key, a conflicting output path and a failed review over a previous success. The report under `pdf/` is complete. The report under `tex/` is deliberately incomplete, with the previous result in `tex/history/`.

The same TeX paper runs through `--backend codex` with only a local test executable on PATH. Open `codex/` and follow the first priority to the single recording environment. The audit should show six new turns, 600 input tokens and 150 output tokens, with no dollar estimate. In `codex-replay/` all six rows come from the Codex cache and add zero tokens. The stub simulates login, responses and usage. These checks establish neither model access nor scoring quality.

The PDF report should identify `en-v1` and explain the limit on historical comparisons next to the score. Replay with `--replay en-v1` and check for six cached responses. Switch to `--replay v1-author` in the same synthetic cache. Only the two body responses match. The introduction should be withheld with no new charge. The [protocol tests](test_english_protocol.py) also exercise complete and missing caches for both historical modes.

The `nested/` case covers issue #20. The introduction contains `Fig. 1`, a URL and a Results subsection that repeats an earlier sentence. The reader selects the second occurrence, gives a two-sentence half-point explanation and cites a claim spanning the masked link. Verify that the installed CLI recovers all six cached responses, cites I0004 and retains only the masked link. The audit should explain what the visible text can support.

In `pdf/`, open **Compare claims**. The introduction reader selected one claim to score. The body check made its own selection. Expand the claim about recording environments to read its source. If the introduction score is withheld, the body check can still show the claims it assessed.

In `transfer/`, use **Check intro sources** to see the passages selected for evidence, including I0003. That sentence rules out a test in noisy rooms. Open **Compare reads and evidence** under ③. Reads 2 and 4 both give 2.5. Read 2 focuses on noise. Read 4 questions the number of rooms. Open the reasoning and follow a passage ID back to the source. Limiting the claim to two quiet rooms matches the reported test. Preferences in noisy rooms remain unknown.

Open the score for the historical comparison. The mean is 9.125, displayed as 9.13. The report should count 211 historical single reads below it without assigning a percentile. For a second case with four identical scores, run `prebuttal/tests/test_report_comparisons.py`. The conflicting edits and the source contradicting one of them must survive even without a score warning.

At widths of 1600, 1280, 831, 768, 375 and 320 CSS pixels, follow an issue to its source, open the rubric, toggle a reference group, expand and collapse the evidence and inspect cost and recovery. At 320 pixels, check that the navigation fits on one line and the target appears below it.

## First Read walkthrough

Compare `ordinary/` and `reading/` for the synthetic listening study. The six ordinary receipts and scores agree. Five sequential receipts follow in `reading/`. Open **First Read** and check for two questions, one assumption and two updates. At phone widths each group of notes follows its passage. In `long-notes/`, center note 02 on a wide screen. Its phrase in P02 should remain visible despite the long note above it. Return to the score to check the open disclosures, reference profile and rubric.

Follow the assumption in P02 about equal numbers of judgments. P03 says each site contributes the same number of listeners. The recorded correction belongs under P02. The transfer question in P04 refers back to the first question about rooms. P05 resolves the transfer question by identifying microphones. The reader recorded no resolution for P01. These scripted reactions test attribution and rendering.

The introduction-only replay in `intro-reading/` reuses the entire transcript. In `partial/` the fifth receipt is missing. The report shows four units, all three notes and only the P03 correction. The score survives. The prefix tests in `test_first_read.py` compare serialized requests across opposite continuations, verify receipt writes before advancing and check the same order with a local Codex executable. They also exercise failed writes, damaged caches, overlapping quotations and changes to earlier interpretations.

Open `illustrated/` and follow question 01 to the headset row of the table. The device label alone says nothing about the scope of the bound in P01. The illustration belongs to P02 and the reader received only the caption. Check that the formulas in the text and note render, the literal ampersand stays in the first heading and narrow screens repeat the column labels beside the values. The locally rebuilt `rebuilt/` files should match byte for byte. The synthetic cases in `test_report_layout.py` also cover ambiguous PDF regions, images outside the manuscript directory and quotations spanning cells.

## Feedback languages

Open `both/report.html` and switch between English and Chinese. Follow the first body finding to B0002. The single recording environment warrants checking the scope of the transfer claim. It cannot establish that transfer failed. The passage and score should stay fixed while the question and action change language. Mark the finding reviewed, type a draft and switch back. Both should survive. Search for the Chinese wording of the P03 correction and check that it remains attached to the P02 assumption.

For this synthetic case the installed check reuses the 11 English receipts and adds three scripted translation receipts. Both `both/` and `zh/` replay all 14 offline. Only the bilingual HTML switches the comments. Compare both Markdown files and the byte-for-byte rebuild in `both-rebuilt/`. The source tests also cover a failed translation, altered IDs and a missing cache. These fixtures check attribution and recovery. They cannot establish translation quality.

## Before releasing

Record the package version, platform, scenario, observed outcome and remaining limits. Review at least one unfamiliar manuscript independently of the fixtures. Record whether you used a local report, a replay or a new model response. Obtain consent before sending manuscript data or incurring charges. A successful replay establishes rendering and recovery for that input. It cannot establish how often the model makes a sound judgment. Verify the published artifact separately if a release is requested.
