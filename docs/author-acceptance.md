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
.venv/bin/python -m examples.prebuttal.reproduce "$work/examples"
uv build --out-dir "$work/dist"
uv venv --python 3.12 "$work/wheel"
uv pip install --python "$work/wheel/bin/python" "$work"/dist/*.whl
uv venv --python 3.12 "$work/browser"
uv pip install --python "$work/browser/bin/python" playwright==1.61.0
"$work/browser/bin/python" -m playwright install chromium
mkdir "$work/author"
cd "$work/author"
"$work/wheel/bin/python" "$root/tests/installed_cli.py"
"$work/browser/bin/python" "$root/tests/report_browser.py"
echo "Reports saved under $work/author"
)
```

The installed command reads a local TeX project and a generated PDF with a wrapped quotation. Two cache locks keep both terminal rows active long enough to inspect several timer updates. The check also exercises a missing key, a conflicting output path and a failed review over a previous success. The report under `pdf/` is complete. The report under `tex/` is deliberately incomplete, with the previous result in `tex/history/`.

The `nested/` case covers issue #20. The introduction contains `Fig. 1`, a URL and a Results subsection that repeats an earlier sentence. The reader selects the second occurrence, gives a two-sentence half-point explanation and cites a claim spanning the masked link. Verify that the installed CLI recovers all six cached responses, cites I0004 and retains only the masked link. The audit should explain what the visible text can support.

In `transfer/`, the four cached reads give a mean of 9.125 (displayed as 9.13). The overview should show 211 historical single reads below this mean without assigning a percentile. Open **Compare reads and evidence** under ③. Reads 2 and 4 both give 2.5. Read 2 focuses on noise, while read 4 questions the number of rooms. Check the representative read’s advice against I0002 and I0003. Limiting the claim to two quiet rooms matches the reported test. The text leaves listener preferences in noisy rooms unknown.

At 1280, 375 and 320 CSS pixels, follow an issue to its source, open the rubric, toggle a reference group, expand and collapse the evidence, and inspect the cost and the recovery link. At 320 pixels the old fixed scroll margin could leave the top of a finding behind a three-line navigation bar. Check the visible position after navigation.

## Before releasing

Record the package version, platform, scenario, observed outcome and remaining limits. Review at least one unfamiliar manuscript independently of the fixtures. Record whether you used a local report, a replay or a new model response. Obtain consent before sending manuscript data or incurring charges. A successful replay establishes rendering and recovery for that input. It cannot establish how often the model makes a sound judgment. Verify the published artifact separately if a release is requested.
