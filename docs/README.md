# Using Prebuttal

Choose a claim, check how the reader understood it and trace each suggested revision back to the paper. You can start with a [sample report](examples/6a0e7009/report.md) without sharing a manuscript or using an API key.

[Review a manuscript](#review-a-manuscript) · [Check the PDF](#check-a-pdf-before-sending-it) · [Read the report](#read-the-report) · [Cost and recovery](#cost-and-recovery) · [Python](#python-and-saved-reports) · [Examples](#examples)

## Review a manuscript

Use Python 3.10 or later. Install from the repository root. Run all commands in the same Python environment.

```sh
python -m pip install .
prebuttal --version
```

This source build is `1.3.0.dev1`. The package and report format have separate versions. The archived examples below work without a key.

**A live review sends screened manuscript text to the OpenAI API and can incur charges.** Use a manuscript you may share. Set `OPENAI_API_KEY` in the environment or a local `.env` file. The reader needs access to `gpt-6.2-sol`.

```sh
prebuttal paper.pdf
prebuttal main.tex -o revision-2
prebuttal intro.txt --intro-only
```

The command prints the path to `prebuttal-report/report.html`. Progress, warnings and estimated new cost go to standard error. Use `-q` to hide routine updates. The CLI keeps the previous report in `history/` before replacing it, even when a review is incomplete. Reports, history and caches can contain private text.

**Inputs.** Use a PDF with selectable text, the main file of a local LaTeX project, UTF-8 text, Markdown or a manuscript dictionary. For a full paper, mark the introduction and the following section at the same heading level. The reader also accepts arXiv IDs, OpenReview links and direct document URLs. Use a local file if a site requires login.

**[Check the extraction offline](#check-a-pdf-before-sending-it).** Fractions, columns and figures can lose meaning in PDF text. For math-heavy work, prefer TeX or corrected text. Quotations refer to screened passages. Local screening removes front matter, acknowledgments and references and masks recognizable identity clues. Indirect self-citations can still identify a draft. [Input and evidence checks](../evaluation/evidence.md#four-independent-introduction-reads)

## Check a PDF before sending it

Run this on a local file from the same Python environment as the CLI. It uses the author input parser without a reader or a network connection. The output contains private passages. Check one formula, the first result and the last proof against the PDF. Look for text between the references and the first appendix heading. After the references, the parser needs an appendix label or a matching PDF bookmark for a lettered heading. Unlabelled text can be lost. Use TeX or corrected Markdown if any of these checks fail.

```python
from pathlib import Path
from prebuttal.inputs import load_input
from prebuttal.source import prepare

paper = load_input(Path("paper.pdf"), "full", Path.cwd(), offline=True)
source = prepare(paper, "full")
for blocks in (source.intro, source.body):
    for block, text in blocks.items():
        print(block, text)
```

## Read the report

1. **Is this the claim you meant to lead with?** Each read scores one claim. The opening shows the choice of the read closest to the four dimension means. Open **Compare claims** to see other readings and the claims selected separately for the body check. A reader can notice a result and give another one priority. **Check intro sources** shows the evidence each read cited.
2. **What would you change?** Follow a priority to its source. High-risk body findings come first, then dimensions below 2 on every valid read, then minor body issues. The list stops at three and can be empty.
3. **Why did readers differ?** Open **Compare reads and evidence** on any dimension. Equal scores can hide opposite advice. Check the reasoning and click a passage ID. A verified quote can still be misinterpreted.

Open **Scoring criteria (0–4)** under a recommendation to compare the cited passages with the [English scoring rubric](../prebuttal/rubric.en.md). The rubric explains when a half point is warranted and gives examples at the boundaries between scores. The introduction reader uses these same criteria in English. Feedback is in English and quoted passages retain their original wording.

The introduction score averages at least three valid reads out of four. Each read scores advance, mechanism, evidence and impact from 0 to 4. The body check leaves the total out of 16 unchanged. Open the score for reference groups. The historical papers had one read each. Their scores cannot establish your acceptance probability. The [confirmation study](../evaluation/evidence.md#independent-confirmation-on-200-manuscripts) used earlier reader instructions. **Score equivalence between the English prompt and earlier protocols has not been tested.** A score change across protocols could reflect the change in instructions. Use the same protocol when comparing revisions.

## Cost and recovery

A first full review uses up to six requests. Four introduction reads run alongside claim selection, then a separate reader checks the body. An introduction-only run uses up to four. A rerun can reuse cached responses and request one additional citation check when a body quotation fails. The first normal run after the switch to English can trigger four new introduction requests even if all earlier reads are cached. The body check can reuse matching responses from the previous author version.

Use `PREBUTTAL_CACHE` to choose the storage directory. A complete cached review costs $0.00 in new model charges. If a charge is unconfirmed, check provider usage before retrying. Check the audit for missing reads, source failures and costs.

The CLI checks the English rubric and scoring instructions before a new review. If either file is missing or damaged, reinstall Prebuttal and retry. This check leaves existing reports untouched and makes no model requests.

| Exit | Meaning |
| --- | --- |
| 0 | All requested checks completed |
| 1 | Report saved with a missing assessment |
| 2 | Input, download or output failed |
| 130 | Interrupted |

## Replay a cached review

Use the same input, cache directory and review mode as the original run. Add `--intro-only` for an introduction-only review. Each command below uses local files and cached responses only. A missing response stays missing. An unavailable section gives exit code 1, and an uncached URL needs a local file.

| Command | Introduction scoring instructions | Feedback |
| --- | --- | --- |
| `prebuttal paper.pdf --replay en-v1` | Current English rubric | English |
| `prebuttal paper.pdf --replay v1-author` | Previous product with Chinese V1 rubric | English |
| `prebuttal paper.pdf --replay v1` | Frozen Chinese V1 | Chinese |

The previous product and frozen V1 have different request keys. No mode substitutes a response from another prompt. If you have only a saved report, open its HTML directly or load its JSON as shown below. Replaying a review requires the original receipts.

## Python and saved reports

Python defaults to the introduction. Set `mode="full"` to include the body. Use `offline=True` for the current protocol without downloads or new model calls. For an earlier protocol, `review("paper.pdf", mode="full", replay="v1-author")` or `replay="v1"` also forces offline operation. The optional `transport="batch"` uses Batch. The optional `anonymity="strict"` checks the original input for identity clues.

```python
from prebuttal import introduction, review, save

report = review("paper.pdf", mode="full", offline=True)
save(report, "offline-review")
intro = introduction(report)
if intro["status"] == "ready":
    print(intro["total"], intro["claim"])
    for read in intro["items"]["support"].get("read_evidence", []):
        if read and "revision" in read:
            print(read["revision"])
else:
    print(intro["reason"])
```

`save` writes HTML, Markdown and JSON directly to the chosen directory. Use a fresh directory to keep earlier files. To reopen a report, load `report.json` with `json.load` and call `prebuttal.validate(report)`.

**Migrating scripts to [schema 2.1.0](../prebuttal/report.schema.json).** New reports identify the scoring instructions in `intro_protocol` (`en-v1`, `v1-author` or `v1`). Older reports have no such field. Leave it unknown when reading those files.

Use `introduction(report)` for the representative claim, dimension means and citations across versions. The raw `intro.total` is still the score, or `null` when withheld. A ready report stores four ordered `intro.reads` with invalid slots set to `null`. Each dimension points to one-based positions in `intro.passages`. A quotation is `text[start:end]` in its screened block. Scope and result positions refer to that read’s selected support passages.

Older files retain their original content. Schema 1.3 saved individual explanations only for flagged dimensions and kept one suggested edit per dimension. Recover additional readings only from matching cached responses.

## Examples

These are English translations of earlier single reads. Download the HTML to open it locally.

| Manuscript | Introduction | Files |
| --- | ---: | --- |
| Low-rank learning | 6.5 / 16 | [HTML](examples/cebdba6c/report.html) · [Markdown](examples/cebdba6c/report.md) |
| Local Bayesian optimization | 8.5 / 16 | [HTML](examples/6739e450/report.html) · [Markdown](examples/6739e450/report.md) |
| Theoretical lower bound | 10.5 / 16 | [HTML](examples/6a0e7009/report.html) · [Markdown](examples/6a0e7009/report.md) |
