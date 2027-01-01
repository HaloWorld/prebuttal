# Using Prebuttal

Choose a claim, check how the reader understood it and trace each suggested revision back to the paper. You can start with a [sample report](examples/6a0e7009/report.md) without sharing a manuscript or using an API key.

[Review a manuscript](#review-a-manuscript) · [Check the PDF](#check-a-pdf-before-sending-it) · [Read the report](#read-the-report) · [First Read](#first-read) · [Cost and recovery](#cost-and-recovery) · [Python](#python-and-saved-reports) · [Examples](#examples)

## Review a manuscript

Use Python 3.10 or later. Install from the repository root. Run all commands in the same Python environment.

```sh
python -m pip install .
prebuttal --version
```

This source build is `1.3.0.dev1`. The package and report format have separate versions. The archived examples below work without a key.

**A live review sends screened manuscript text to OpenAI.** Use a manuscript you may share. The default API reader can incur charges. Set `OPENAI_API_KEY` in the environment or a local `.env` file. The reader needs access to `gpt-6.2-sol`. You can also [use Codex CLI](#use-codex-cli).

```sh
prebuttal paper.pdf
prebuttal main.tex -o revision-2
prebuttal intro.txt --intro-only
```

The command prints the path to `prebuttal-report/report.html`. Progress, warnings and estimated API cost or Codex usage go to standard error. Use `-q` to hide routine updates. The CLI keeps the previous report in `history/` before replacing it, even when a review is incomplete. Reports, history and caches can contain private text.

**Inputs.** Use a PDF with selectable text, the main file of a local LaTeX project, UTF-8 text, Markdown or a manuscript dictionary. For a full paper, mark the introduction and the following section at the same heading level. The reader also accepts arXiv IDs, OpenReview links and direct document URLs. Use a local file if a site requires login.

**[Check the extraction offline](#check-a-pdf-before-sending-it).** Fractions, columns and figures can lose meaning in PDF text. For math-heavy work, prefer TeX or corrected text. Quotations refer to screened passages. Local screening removes front matter, acknowledgments and references and masks recognizable identity clues. Indirect self-citations can still identify a draft. [Input and evidence checks](../evaluation/evidence.md#four-independent-introduction-reads)

## Choose a feedback language

| Command | HTML | Markdown |
| --- | --- | --- |
| `prebuttal paper.pdf` | English comments | English comments |
| `prebuttal paper.pdf --language zh` | Simplified Chinese comments | Simplified Chinese comments |
| `prebuttal paper.pdf --language both --first-read` | Switch comments with **中文** or **EN** | Each comment in English and Chinese |

All three options work with or without `--first-read`, `--intro-only` and `--backend codex`. In a single-language report the button changes only the interface. In a bilingual report it also changes the overview, search results, margin notes and full report. The browser remembers your interface preference when local storage is available.

Prebuttal runs the usual English review once. It then sends the recorded comments to the same backend for translation. These include the claim, concerns, reasons, half-point explanations and revisions from every valid read, the body claims and findings, and any saved First Read interpretations, questions, assumptions and updates. The translator receives only these fields, which can include private details. No translation goes back into a reading step. The scores, risk levels, original quotations, passage IDs and reading history stay fixed. The scoring rubric and technical audit keep their original wording. Check nuanced translations against the English comments.

**Additional usage.** Each section with comments needs a translation request on a cold cache. Long sections split into smaller requests. The audit lists them under **Chinese feedback**. Chinese and bilingual output share translation receipts. A missing or invalid translation leaves the English report available and returns exit code 1. Check the audit before retrying. Repeat the same command to reuse verified work.

Use `--replay en-v1 --language both` to use cached assessments and translations only. Historical replays retain their original languages. With saved translations, `prebuttal --render prebuttal-report/report.json --language zh -o chinese` creates a Chinese view offline. It preserves the saved JSON. An English-only JSON file has no translation to select. Rerun the original manuscript command with `--language both` and the same cache to add Chinese comments.

## Use Codex CLI

If your API quota runs out, you can explicitly select the [Codex CLI](https://developers.openai.com/codex/noninteractive/) reader. Install `codex` on your PATH and [sign in with ChatGPT](https://developers.openai.com/codex/auth/) using `codex login`. Verify that `codex login status` prints `Logged in using ChatGPT`. Your account needs access to `gpt-6.2-sol` and available Codex usage. We checked the CLI options with Codex 0.179.0 and completed a synthetic review with 0.180.0.

```sh
prebuttal paper.pdf --backend codex
prebuttal intro.txt --intro-only --backend codex
prebuttal paper.pdf --backend codex --replay en-v1
```

The first two commands can use Codex quota. The last command only replays local responses. Prebuttal checks the saved login on the first cache miss, rejects API-key login and omits API keys and access-token overrides from the child environment. It never changes your login or switches backends after a failure. A cached run works without Codex installed.

Each missing read starts a separate ephemeral, read-only `codex exec` in a temporary directory. Prebuttal sends the screened input through stdin, supplies the same scoring instructions and JSON Schema, requests medium reasoning and checks the result and citations locally. It skips user configuration and disables shell commands and web search. Codex can still include its own context, including global `AGENTS.md` instructions. The CLI controls its output length. Scores across backends have not been tested for equivalence. Use the same backend and protocol for revisions.

The terminal and report show Codex token counts. A cached row retains its original usage and adds no tokens to the new total. Token counts cannot tell you how much allowance remains. If the CLI exits unexpectedly or times out, check Codex usage before rerunning. Successful reads stay cached. An incomplete usage warning means the reported counts may be partial.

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

The HTML opens offline on **Overview**. Use **中文** or **EN** to switch the interface language and any [bilingual feedback](#choose-a-feedback-language). Manuscript excerpts stay verbatim. The display follows the system theme until you choose light or dark. On a phone, open **•••** for appearance and help.

1. **Is this the claim you meant to lead with?** **Main result** shows the claim selected by the read closest to the four dimension means. Open **Compare claims** to see other readings and the claims selected separately for the body check. **View sources** opens the cited evidence.
2. **What would you change?** Choose a body finding in **Where to revise**. Follow its evidence, mark it reviewed or try an edit. **Next** follows the order of these findings. **Review priorities** opens the shorter list in **Full report**. That list includes high-risk findings, dimensions below 2 on every valid read and minor issues, in that order. It stops at three and can be empty.
3. **Why did readers differ?** Select a dimension and open **Compare reads and evidence**. Equal scores can hide opposite advice. Check the reasoning and follow a passage ID. A verified quote can still be misinterpreted.

**Compare scores** overlays any combination of the six reference groups. Accepted and rejected papers are selected initially. The browser can remember the interface language, theme, selections and reviewed items locally. Private browsing or browser restrictions on local files may limit persistence. **Try edit** keeps a draft in memory only. Copy it before closing or reloading the page. None of these actions changes the report files.

**Full report** includes all checks, scoring notes, original evidence and the technical audit. Print from any view to include the full report. To open an older review in the new interface, run `prebuttal previous/report.json --render -o reread` and open `reread/report.html`. Rendering a saved review makes no new model requests.

Open **Scoring criteria (0–4)** under a recommendation to compare the cited passages with the [English scoring rubric](../prebuttal/rubric.en.md). The rubric explains when a half point is warranted and gives examples at the boundaries between scores. The introduction reader uses these same criteria in English for every feedback language.

The introduction score averages at least three valid reads out of four. Each read scores advance, mechanism, evidence and impact from 0 to 4. The body check leaves the total out of 16 unchanged. Open the score for reference groups. The historical papers had one read each. Their scores cannot establish your acceptance probability. The [confirmation study](../evaluation/evidence.md#independent-confirmation-on-200-manuscripts) used earlier reader instructions. **Score equivalence between the English prompt and earlier protocols has not been tested.** A score change across protocols could reflect the change in instructions. Use the same protocol when comparing revisions.

## First Read

Add `--first-read` to see how one reader’s understanding changes through the introduction. The check is optional. It leaves the four scores, the body review and their cache keys unchanged.

```sh
prebuttal paper.pdf --first-read
prebuttal main.tex --first-read --backend codex
prebuttal intro.md --intro-only --first-read
prebuttal paper.pdf --first-read --replay en-v1
```

```python
from prebuttal import review, save

report = review("paper.pdf", mode="full", first_read=True)
save(report, "draft-review", source="paper.pdf")
```

A fresh read of 12 units adds 12 requests. Each request includes all prior units and answers, so long introductions can consume substantially more input tokens and time. The audit lists usage alongside the scoring requests. The last CLI example replays local receipts only. Use the same backend as the first run.

### Read the margin

Open **Manuscript** to read the saved introduction in order. Amber highlights mark questions and assumptions. Green marks revisions from body checks. The margin follows the visible text. Select a number for one response or click shared wording to see the linked notes together. **Next** follows passage order after you select a highlight. **Follow text** resumes automatic selection.

A body finding can point to the introduction when an introductory quote from the finding or an explicitly linked claim occurs exactly once in the saved reading. Otherwise the report opens the cited evidence. Without First Read, the manuscript view labels the available excerpts separately.

In **Full report**, open **First Read** beside **Introduction score** for the original transcript. Its legend counts questions, assumptions and later updates. Yellow marks a question and green marks an assumption. Match the numbers to the notes beside the passage, or beneath it on a phone. If two notes share a highlight, each note quotes its own trigger. The Markdown report follows the same order.

Updates appear under the original reaction. For example, a question in P02 might be partly resolved in P04 and reopened in P06. Both changes appear under the P02 question. A revision to a whole passage appears under **Original understanding**. **Related to** connects a new observation to earlier ones. A later definition alone cannot tell us when the reader understood it. Prebuttal only reports changes the reader recorded.

Use the coverage line to check how far the reader got. A passage can have no notes. A question can reflect ordinary curiosity or a reader mistake. You decide which passages merit revision.

### What the reader sees

One reader receives the next screened introduction unit, all earlier units and its own earlier replies. Each reply must be verified and saved before the next request. The application sends no abstract, body, manuscript path, summary, tools or scores in these calls. Full reviews check the body separately. Codex uses an ephemeral working directory and a fresh home for each First Read call. Only its existing file login is linked into that home. If the CLI cannot verify ChatGPT login there, the check stops.

The reader receives text only. Blank lines usually separate paragraphs. Check the extracted reading order, especially PDF columns, math and LaTeX floats. For difficult layouts supply corrected Markdown with blank lines between units.

### Typeset a saved reading

With a local TeX, Markdown or PDF manuscript, `--first-read` automatically uses it to format the HTML after the reading. To see the same notes with a better source, use `--render` with the saved JSON and a separate output directory.

```sh
prebuttal --render draft-review/report.json --layout-source main.tex -o typeset
```

Open `typeset/report.html` and choose **Manuscript**. No model, API key or response cache is needed. Usage figures describe the original review. The score, reading order, source quotations and audit stay intact. Only the HTML gains illustrations and typesetting. The Markdown and JSON retain the original notation.

- **TeX** gives the best results. Prebuttal renders delimited math in passages and notes as MathML, supports simple letter macros, styles theorem statements and separates regular tables into cells. It can match transcribed notation to a unique expression in the introduction. It never runs TeX. Keep the compiled PDF beside the source with the same base name or supply `--layout-pdf build/main.pdf` for figures drawn during compilation.
- **Markdown** supports delimited math, pipe tables and inline image links. TeX graphics and Markdown images must be local PNG, JPEG, WebP or single-page PDF files inside the manuscript directory. Prebuttal embeds the pixels in the HTML. It never fetches remote images.
- **PDF** can supply a crop when a unique caption and adjacent drawing or table rules identify the region. A uniquely located mathematical line can also be shown as an image. Check the crop against the paper, especially for columns or composite figures. Scans without a text layer and complex layouts can lack a usable match.

Use a trusted source from the same revision. Text matching cannot detect every change to a picture. If the layout is uncertain, the report keeps the recorded text. Unsupported formulas can remain in source notation. A quotation across cells keeps the table in transcript form so the entire quotation stays visible. Images are for the author and can contain identifying details. Keep the HTML private.

### Recovery and audit

A missing or invalid step stops the sequence. A partial report shows the reason, the verified notes so far and any completed score. Check unconfirmed usage before retrying. Rerun the same command to reuse the verified prefix. Editing P10 invalidates that request and all later ones. Changing only the body leaves the entire sequential read reusable. A changed scoring input can still require new scoring calls. Inspect or restore a damaged receipt before reuse.

In `report.json`, `first_read.records` contains each unit, request fingerprint and original answer. Follow IDs such as `P03-Q1` and `P03-A1` through `related_to` and `changes[].target`. A target of `P03` refers to the understanding of the entire unit. Each change retains its exact source quotation. A completed read has a transcript digest in `seal_sha256`. Reopening a 2.3.0 report with `save` displays the recorded readings and keeps the historical audit intact.

Treat reports, receipts and the sealed transcript as private. The reader’s judgments have not been validated against human readers.

## Cost and recovery

A first full review with the default options uses up to six reader calls. By default, four introduction reads run alongside claim selection, then a separate reader checks the body. Codex runs the reads one at a time. An introduction-only run uses up to four. A rerun can reuse cached responses and request one additional citation check when a body quotation fails. The first normal run after the switch to English can trigger four new introduction requests even if all earlier reads are cached. The body check can reuse matching responses from the previous author version.

Use `PREBUTTAL_CACHE` to choose the storage directory. API and Codex responses have distinct keys, so changing backends can trigger a full set of new reads. A complete API replay costs $0.00 in new model charges. If a charge is unconfirmed, check provider usage before retrying. Check the audit for missing reads, source failures and costs.

The CLI checks the English rubric and scoring instructions before a new review. If either file is missing or damaged, reinstall Prebuttal and retry. This check leaves existing reports untouched and makes no model requests.

| Exit | Meaning |
| --- | --- |
| 0 | All requested checks completed |
| 1 | Review saved with a missing assessment or unavailable translation |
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

Python defaults to the introduction. Set `mode="full"` to include the body. Use `offline=True` for the current protocol without downloads or new model calls. For an earlier protocol, `review("paper.pdf", mode="full", replay="v1-author")` or `replay="v1"` also forces offline operation. Set `transport="batch"` for Batch or `transport="codex"` for Codex CLI, including when reading its cache. The optional `anonymity="strict"` checks the original input for identity clues.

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

For a bilingual application, keep the original report and select a display view locally. The view resolves the representative read and its evidence like `introduction(report)`. Save the original report to retain the sealed transcript and all languages.

```python
from prebuttal import feedback_view, review, save

report = review("paper.pdf", mode="full", first_read=True, language="both")
save(report, "review")
if report["feedback"]["status"] == "ready":
    for language in ("en", "zh"):
        view = feedback_view(report, language)
        print(view["intro"]["claim"])
```

**[Report formats](../prebuttal/report.schema.json).** Requests for `zh` or `both` use schema 2.5.0. The original English comments stay in place. `feedback.language` records the requested mode. When `feedback.status` is `ready`, `feedback.zh` maps JSON Pointers such as `/intro/reads/0/items/support/revision` and `/first_read/records/0/answer/understanding` to Chinese text. Array indices start at zero. Missing reads and empty half-point fields have no translation. A withheld translation has an empty map and a reason. The billing list includes a `translation` row for each recorded request.

By default, API reviews use schema 2.1.0 and Codex reviews use 2.2.0. With First Read, both use 2.4.0. Codex reports set `quality.billing.backend` to `codex`. Their `new_usd` and receipt `usd` fields are always `null` because API rates do not apply. The billing status describes token usage completeness. The receipt model is the requested model and the response ID identifies the ephemeral thread. All four formats identify the scoring instructions in `intro_protocol` (`en-v1`, `v1-author` or `v1`). Older reports have no such field. Leave it unknown when reading those files.

Use `introduction(report)` for the representative claim, dimension means and citations across versions. The raw `intro.total` is still the score, or `null` when withheld. A ready report stores four ordered `intro.reads` with invalid slots set to `null`. Each dimension points to one-based positions in `intro.passages`. A quotation is `text[start:end]` in its screened block. Scope and result positions refer to that read’s selected support passages.

Older files retain their original content. Schema 1.3 saved individual explanations only for flagged dimensions and kept one suggested edit per dimension. Recover additional readings only from matching cached responses.

## Examples

These are English translations of earlier single reads. Download the HTML to open it locally.

| Manuscript | Introduction | Files |
| --- | ---: | --- |
| Low-rank learning | 6.5 / 16 | [HTML](examples/cebdba6c/report.html) · [Markdown](examples/cebdba6c/report.md) |
| Local Bayesian optimization | 8.5 / 16 | [HTML](examples/6739e450/report.html) · [Markdown](examples/6739e450/report.md) |
| Theoretical lower bound | 10.5 / 16 | [HTML](examples/6a0e7009/report.html) · [Markdown](examples/6a0e7009/report.md) |
