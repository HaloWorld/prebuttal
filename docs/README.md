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

1. **Is this the claim you meant to lead with?** Each read scores one claim. The opening shows the choice of the read closest to the four dimension means. Open **Compare claims** to see other readings and the claims selected separately for the body check. A reader can notice a result and give another one priority. **Check intro sources** shows the evidence each read cited.
2. **What would you change?** Follow a priority to its source. High-risk body findings come first, then dimensions below 2 on every valid read, then minor body issues. The list stops at three and can be empty.
3. **Why did readers differ?** Open **Compare reads and evidence** on any dimension. Equal scores can hide opposite advice. Check the reasoning and click a passage ID. A verified quote can still be misinterpreted.

Open **Scoring criteria (0–4)** under a recommendation to compare the cited passages with the [English scoring rubric](../prebuttal/rubric.en.md). The rubric explains when a half point is warranted and gives examples at the boundaries between scores. The introduction reader uses these same criteria in English. Feedback is in English and quoted passages retain their original wording.

The introduction score averages at least three valid reads out of four. Each read scores advance, mechanism, evidence and impact from 0 to 4. The body check leaves the total out of 16 unchanged. Open the score for reference groups. The historical papers had one read each. Their scores cannot establish your acceptance probability. The [confirmation study](../evaluation/evidence.md#independent-confirmation-on-200-manuscripts) used earlier reader instructions. **Score equivalence between the English prompt and earlier protocols has not been tested.** A score change across protocols could reflect the change in instructions. Use the same protocol when comparing revisions.

## First Read

Add `--first-read` to see where a reader needed information before the paper supplied it. The check is optional. It leaves the four scores, the body review and their cache keys unchanged.

```sh
prebuttal paper.pdf --first-read
prebuttal main.tex --first-read --backend codex
prebuttal intro.md --intro-only --first-read
prebuttal paper.pdf --first-read --replay en-v1
```

```python
from prebuttal import review, save

report = review("paper.pdf", mode="full", first_read=True)
save(report, "draft-review")
```

**Additional usage.** A fresh read of 12 units adds 13 requests, including the editor. They run in sequence. Each unit resends all earlier units and answers, so long introductions can consume substantially more input tokens and time. API charges or Codex usage appear in the same audit as scoring. The final CLI example above only replays local receipts. Include the same backend and review mode on replay.

**Read the margin.** Open **First Read** beside **Introduction score**. The underline covers the entire edit. Yellow marks the words that prompted a question or an assumption. **Preview edit** shows the suggested wording in context, with inserted or replaced words in green. **Restore original** reverses the preview. Neither action edits the file. On wider screens, the marked passage stays beside its notes as you scroll. On phones, each note follows its passage. The Markdown report pairs each original range with its proposed replacement.

A note distinguishes the reader’s reaction from the editor’s assessment. The first mention, first need and sufficient explanation can occur in different passages. For example, a definition in P04 might clear up an ambiguity that the reader explicitly acknowledges only in P06. The editor can cite P04. Only a recorded change in P06 can establish when the reader noticed. A later explanation alone leaves the reader’s question open. Check the evidence and the suggested wording yourself. Exact quotation checks cannot prove that an edit preserves the meaning of a theorem or result.

**What the reader sees.** One reader receives the next screened introduction unit and the ordered transcript of earlier units and its own replies. Each reply must be verified and saved before the next request. The application sends no abstract, manuscript path, full-paper summary, tools, scores or editor feedback in these calls. Codex uses an ephemeral working directory and a fresh home for each First Read and editor call. Only its existing file login is linked into that home. If the CLI cannot verify ChatGPT login there, the check stops. Use local replay for a strictly offline review.

The coverage line counts introduction units read in sequence. A gap between annotations does not imply that the reader had no questions there. The editor selects only actionable difficulties. Consult the recorded questions and changes in `report.json` for the full sequence.

The offline HTML view typesets delimited LaTeX formulas with MathML in First Read, including in quoted explanations. Unsupported commands and incomplete expressions can appear as source text. The transcript and Markdown preserve the supplied notation.

Blank lines usually separate paragraphs. Keep headings, display math, captions and tables together in reading order. Check the extracted text, especially PDF columns, formulas and LaTeX floats. Images are omitted. For difficult layouts supply corrected Markdown with blank lines between units. The independent editor receives the sealed notes and the screened paper, including readable body text and appendices when available. With `--intro-only`, Python’s default introduction mode or a blocked body, the editor can verify only the introduction.

**Recovery and audit.** A completed check can have no actionable findings. A withheld check shows the reason and keeps any completed score. A missing or invalid step stops the sequence. Check unconfirmed usage before retrying. Rerun the same command to reuse the verified prefix. Editing P10 invalidates that request and every later one. Editing only the body leaves the sequential read reusable. A changed scoring input can still require new scoring calls. A damaged existing receipt must be inspected or restored before reuse.

Schema 2.3.0 adds `first_read` only for requested checks. In `report.json`, `records` contains each unit, request fingerprint and original structured answer. Questions and assumptions have stable IDs such as `P03-Q1` and `P03-A1`. Follow `related_to` and subsequent `changes[].target` to trace a reaction. Each annotation’s first source identifies the highlighted trigger. The remaining sources identify merged observations. The report retains cited body text, the transcript digest and the editorial request fingerprint. Treat these files, the local receipts and the sealed transcript as private. This feature has been tested with synthetic responses. Its judgments have not been validated against human readers.

## Cost and recovery

A first full review with the default options uses up to six reader calls. By default, four introduction reads run alongside claim selection, then a separate reader checks the body. Codex runs the reads one at a time. An introduction-only run uses up to four. A rerun can reuse cached responses and request one additional citation check when a body quotation fails. The first normal run after the switch to English can trigger four new introduction requests even if all earlier reads are cached. The body check can reuse matching responses from the previous author version.

Use `PREBUTTAL_CACHE` to choose the storage directory. API and Codex responses have distinct keys, so changing backends can trigger a full set of new reads. A complete API replay costs $0.00 in new model charges. If a charge is unconfirmed, check provider usage before retrying. Check the audit for missing reads, source failures and costs.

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

**[Report formats](../prebuttal/report.schema.json).** Without First Read, API reviews use schema 2.1.0 and Codex reviews use 2.2.0. With First Read, both use 2.3.0. Codex reports set `quality.billing.backend` to `codex`. Their `new_usd` and receipt `usd` fields are always `null` because API rates do not apply. The billing status describes token usage completeness. The receipt model is the requested model and the response ID identifies the ephemeral thread. All three formats identify the scoring instructions in `intro_protocol` (`en-v1`, `v1-author` or `v1`). Older reports have no such field. Leave it unknown when reading those files.

Use `introduction(report)` for the representative claim, dimension means and citations across versions. The raw `intro.total` is still the score, or `null` when withheld. A ready report stores four ordered `intro.reads` with invalid slots set to `null`. Each dimension points to one-based positions in `intro.passages`. A quotation is `text[start:end]` in its screened block. Scope and result positions refer to that read’s selected support passages.

Older files retain their original content. Schema 1.3 saved individual explanations only for flagged dimensions and kept one suggested edit per dimension. Recover additional readings only from matching cached responses.

## Examples

These are English translations of earlier single reads. Download the HTML to open it locally.

| Manuscript | Introduction | Files |
| --- | ---: | --- |
| Low-rank learning | 6.5 / 16 | [HTML](examples/cebdba6c/report.html) · [Markdown](examples/cebdba6c/report.md) |
| Local Bayesian optimization | 8.5 / 16 | [HTML](examples/6739e450/report.html) · [Markdown](examples/6739e450/report.md) |
| Theoretical lower bound | 10.5 / 16 | [HTML](examples/6a0e7009/report.html) · [Markdown](examples/6a0e7009/report.md) |
