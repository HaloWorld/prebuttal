# Prebuttal

Prebuttal helps authors check a manuscript before submission. It scores the introduction, checks promises against the body, and shows the passages behind each judgment. Earlier versions used the names `intro-metrics-benchmark` and `publication-review`.

**[How we design and test an evaluation](docs/methodology.md) · [Measured performance and limits](docs/evidence.md)**

| Track | What is available |
| --- | --- |
| Author tool | Four independent introduction reads produce a score out of 16. An optional body check flags risks. The source version uses English for the CLI, reader feedback and reports. Quotations keep their original language. The released v1.2.0 wheel uses Chinese. |
| Full-text evaluation research | On 300 ICLR 2025 submissions in native PDF format, the frozen reader significantly outperformed a single introduction-only V1 read on papers both scored. It met the repeatability, quotation and cost targets but missed the threshold for agreement and discrimination relative to human reviewers. [Stage 3B is archived as a negative result.](evaluation/fulltext_ruler/README.md#stage-3b-independent-confirmation) |

The four introduction dimensions measure the advance over the closest prior work, how the mechanism addresses a limitation, how the evidence supports the claim, and the importance and potential impact of the advance. Each read assigns 0–4 points per dimension in 0.5-point steps. A paper needs at least three valid reads out of four to receive a mean score. Body checks cover robustness across settings and ablations, rigor of the derivation or design, fairness and hidden cost of comparisons, and evidence for the stated promises. Body findings and missing body evidence leave the introduction score intact. [36-second report demo with citations, reference groups and rubric](https://github.com/user-attachments/assets/03619e20-3e0e-4500-9abd-d469bc378023)

### How to use the score

On 200 independent confirmation manuscripts, averaging four introduction reads reduced the estimated 95% error half-width for a single paper from 1.09 to 0.47 points. Single reads differed by at least one point in 26.2% of cases. Between independent four-read means, this fell to 1.7%. About half of the papers still triggered a dimension-level boundary flag. The three-way revision recommendation, based on the number of dimensions below 2, changed for 14.2% of paired papers.

Within an edition, the score ranked an accept above a reject in 64.4% of comparable pairs, including half credit for ties. The Oral–Poster figure was 43.0%. Agreement with early human mean ratings was close to zero (Pearson −0.011, Spearman −0.014). Use a flagged passage to decide what to revise. An introduction alone cannot establish experimental strength, validity of a derivation or novelty against external work. The score is unsuitable for predicting acceptance or replacing full-paper review. [Evidence and denominators](docs/evidence.md)

## Installation and first run

Use Python 3.10 or later. Live reads require an `OPENAI_API_KEY` with access to `gpt-6.2-sol`. Set it in the environment or in a `.env` file in the working directory. The environment takes precedence. The offline example reports open without a key.

For the English version, install from the repository root. The frozen V1 rubric and scoring rules remain unchanged. The validation results above describe the original reader instructions. The English response instructions have not been independently validated. [Releases and downloads](https://github.com/HaloWorld/prebuttal/releases)

```sh
python -m pip install .
prebuttal --version
```

This checkout prints `prebuttal 1.3.0.dev0` and writes reports using schema v1.3.0. If the command still shows 1.2.0, check the active environment and run `python -m prebuttal --version` from outside the repository with the Python interpreter used for installation.

```sh
prebuttal paper.pdf
prebuttal paper.pdf -o my-review
prebuttal intro.txt --intro-only
prebuttal arXiv:1706.03762v7
prebuttal 'https://openreview.net/forum?id=Bkg6RiCqY7' --out openreview-review
```

### CLI options

| Argument | Default | Effect |
| --- | --- | --- |
| `manuscript` | Required | Path, URL, identifier or text of one introduction. |
| `--intro-only` | Off | Score the introduction and skip the body check. The CLI otherwise runs both. |
| `-q`, `--quiet` | Off | Hide progress and routine cost messages. Errors, unconfirmed costs, missing results and the report path remain visible. |
| `-o OUT`, `--out OUT` | `prebuttal-report` | Write the current report here. Keep earlier versions together under `OUT/history/`. |
| `--version` | | Print the installed version and exit. |
| `-h`, `--help` | | Print help and exit. |

An interactive terminal updates a cyan spinner and elapsed time in place for each active step. Finished steps show their duration and a green ✓ for completion, yellow ! for missing or interrupted work, or red × for failure. Set `NO_COLOR=1` to disable colors. Redirecting standard error gives one line per step. Standard output contains the HTML report path.

Downloads and reader receipts go to the user's system cache. Set `PREBUTTAL_CACHE` to choose another directory. The older `PUBLICATION_REVIEW_CACHE` name is also supported. The CLI announces missing reads before contacting the model and summarizes new requests, cached responses and estimated new cost. A complete replay costs $0.00. A connection failure can leave charges unconfirmed. Check provider usage before retrying. For a strictly offline run use `review(..., offline=True)` in Python.

**Upgrading from Chinese reviews.** The first English review of an existing manuscript makes new billable requests and may produce a different score. The old cache remains intact. Rendering an existing JSON report preserves its original feedback.

### Reports and exit codes

| File | Use |
| --- | --- |
| `report.html` | Open locally to inspect quotes, switch reference groups and expand the rubric. |
| `report.md` | Review the text in an editor or share revision notes with coauthors. |
| `report.json` | Read scores, risks, quote locations and billing evidence from a script. |

**Reviewing a revision.** The CLI checks the output directory before requesting any reads. If the new files differ, it copies the previous set into a timestamped subdirectory of `history/` before replacing them, even for an incomplete result. The terminal prints the backup location. History contains manuscript excerpts and has no automatic expiry. Share only the intended files. The Python `save()` function writes directly to the directory you supply.

**What to check first.** The overview links to at most three checks. High-risk body findings come first, followed by introduction dimensions below level 2 on every valid read, then minor body issues. Within each group, checks follow the rubric or checklist order. An older single-read report labels that limitation. Scores that cross level 2 between reads carry a warning on the dimension card. Reference group means provide context only. The list can be empty. Check the cited passage and its context before accepting a suggestion.

**Reading the comparison.** The overview compares your mean across three or four valid reads with historical scores from one read per accepted paper. It counts scores strictly below your mean and shows exact matches when present. The historical scores move in half-point steps, so different means can have the same count. These counts cannot establish a percentile for a multi-read mean. [Reference data](docs/evidence.md)

**Investigating disagreement.** The read closest to the four dimension means supplies the main claim, concerns and suggested revisions. A warning appears when valid scores on a dimension straddle 2 (one below 2 and one at least 2) or span at least one point. Follow **Where reads differed** in the overview or open **Compare reads and evidence** under the warning. Check how each read interpreted the claim, why it gave that score and which passages it used. Two reads can give the same score for different reasons.

The six required top-level fields are `schema_version`, `mode`, `source_id`, `intro`, `body` and `quality`. They identify the contract version, reading mode and numbered introduction, then store the four introduction dimensions and total, body findings, and the input, citation and billing audits. A missing `intro.total` is `null`. Body status is `ready`, `withheld` or `not_requested`. Reports from v1.1.0 also carry `generated_at`, and a text citation can carry up to 400 characters of context. Older reports can still be opened and rendered. [Example JSON](examples/prebuttal/6a0e7009/report.json) · [Report schema](prebuttal/report.schema.json)

Since schema v1.2.0, `intro.aggregation` records the valid count, read totals and representative read. Schema v1.3.0 adds `read_evidence` to each `intro.items` entry with a `boundary_warning` of `true`. Its four slots match `run_scores` in order. Missing reads are `null`. Rendering older JSON preserves the evidence it contains. To recover details from matching cached responses, run `review(manuscript, offline=True)` with the same input and cache.

Each introduction score cites whole numbered passages verbatim. If two passages have identical wording, their IDs distinguish them. Reusing the same ID within a dimension is invalid. The reader is asked to justify a half point in one sentence. The author tool accepts one to three sentences totaling at most 600 characters. An integer score still requires an empty half-point explanation.

A whole introduction passage may include `[URL]` or `[redacted]` if substantive text remains. A claim quotation with a marker must be unique and verbatim in the screened introduction. It must contain at least six visible Han characters or three words with at least 12 letters in total. The audit flags these matches. Check the visible words against the claim. The tool cannot verify hidden content. Body quotations must avoid redaction markers.

When a word-count split creates a repeated sentence ending, the tool rejoins it to the preceding passage. A cached review that selected both pieces can recover the continuous quote on rerun. Selecting only the repeated fragment still gives a missing result.

If a body quotation joins a wrapped line with a space, Prebuttal can restore the original line break when the passage matches uniquely across the body. It saves the exact source text and offsets. A quotation that appears once in the cited paragraph and also elsewhere can be extended with adjacent text from that paragraph and verified locally. Both repairs are recorded in the audit and incur no model cost.

For any remaining failure, the terminal and report show the quote, block identifier and reason, including an absent match, multiple matches in the block or identical context across blocks. If the block contains an alternative passage, rerunning the same full-review command can reuse the review and request at most one additional citation reselection. A missing block, an abstention on reselection or a failed recheck leaves the body result withheld.

Exit code `0` means all requested modules completed, `1` means a report was saved with a missing module, and `2` means input, download or output failed. An interrupted review returns `130`. The terminal and report identify the reason for missing results.

| English translation of an earlier single read | Introduction score | Files (download HTML to open locally) |
| --- | ---: | --- |
| Low-rank learning | 6.5 / 16 | [HTML](examples/prebuttal/cebdba6c/report.html) · [Markdown](examples/prebuttal/cebdba6c/report.md) |
| Local Bayesian optimization | 8.5 / 16 | [HTML](examples/prebuttal/6739e450/report.html) · [Markdown](examples/prebuttal/6739e450/report.md) |
| Theoretical lower bound | 10.5 / 16 | [HTML](examples/prebuttal/6a0e7009/report.html) · [Markdown](examples/prebuttal/6a0e7009/report.md) |

## Manuscript inputs

- **PDF and links.** Supply a local PDF with a text layer, an old- or new-style arXiv ID with an optional version, an OpenReview forum/PDF URL or `openreview:ID`, or a direct HTTP(S) document URL. OpenReview may return 403 on networks that require login or human verification. In that case, download the PDF you are authorized to access and pass its local path.
- **LaTeX.** Both the v1.2.0 wheel and the source installation accept `prebuttal main.tex` or `review("main.tex", mode="full")`. Mark the introduction in UTF-8 source with `\section{Introduction}` or `\section{引言}`. Pass the main file of a split project. The tool follows in-project `\input` and `\include` directives in order and needs no TeX compiler.
- **Text, Markdown and JSON.** A plain introduction needs no heading when passed to `prebuttal intro.txt --intro-only`. Use an English or Chinese introduction heading and identifiable body sections in a full Markdown paper. A theory paper may keep its own headings if its result statements, proofs and conclusions are recognizable. For JSON, use the fields in the Python example below.
- **Extraction and masking.** A PDF must expose the introduction and the following section. Apply OCR to scans first. Check columns, equations, tables, embedded images and attachments against the original, or supply corrected Markdown or JSON. Limits are 48 MiB per document and 300 pages per PDF. Author masking excludes front matter, acknowledgments and the bibliography, and masks recognizable email addresses, project links and known identities. Indirect self-citations can still identify a paper. Supply `front`, `known_identities` and `own_urls` in JSON to assist screening.

Keep introduction subsections below the introduction heading in Markdown and LaTeX. For example, `## Results` under `# Introduction` belongs to the introduction. Use `# Results` to start the body. Unnumbered PDF headings can still be ambiguous. Check the cited passages if the extracted structure differs from the original.

The author tool separates heading lines, recognizes common academic abbreviations and splits Chinese sentences without requiring spaces. It keeps ordinary sentences of up to 60 words together and treats common delimited TeX formulas as single units. Changes to numbered passages change the request fingerprint. An online rerun can incur new charges even if the manuscript is unchanged.

Relative TeX paths resolve first against the main file's directory, then against the including file's directory. Missing files, cycles and paths outside the project produce errors. Expansion is capped at 48 MiB, 256 file reads and 32 inclusion levels. Citations refer to extracted, masked, numbered text. Equations retain TeX notation. Supply a compiled PDF when interpretation relies on custom macros, conditional compilation or images.

## Time and cost

Both transports use `gpt-6.2-sol` with medium reasoning. An initial full review takes up to **six requests**. The default synchronous transport starts four introduction reads in parallel with claim selection. The body check starts after the claims have been verified. Elapsed time follows the slower of the two paths. Batch groups uncached introduction rounds in one batch and uses two further batches for claim selection and the body check.

On the 200-paper introduction confirmation set, four reads averaged **$0.037 per paper on Batch**, or **$0.074 at synchronous rates** for the same usage. A full review adds the measured cost of claims and body verification. A complete cache supports offline replay. An explicit body-citation reselection is billed separately. Length, output tokens and queue time affect cost and latency. Keep the cache in your user directory because it may contain downloads and receipts. [Model pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [Batch processing window](https://platform.openai.com/docs/guides/batch)

## Python API

`review()` defaults to `mode="intro"`. Use `mode="full"` for the body check, `anonymity="strict"` for strict double-blind screening and `transport="batch"` for Batch. Use `offline=True` to replay local or cached inputs and receipts. Set `cache` to select a cache directory for one call.

```python
from prebuttal import review, save

report = review("paper.pdf", mode="full")
save(report, "my-review")
print(report["intro"]["total"])  # None when missing

# Pass a dictionary when the manuscript is already structured.
report = review(
    {
        "introduction": intro_text,
        "paper_type": "empirical",
        "body": [
            {"section": "Methods", "text": method_text},
            {"section": "Results", "text": result_text},
            {"section": "Discussion", "text": discussion_text},
        ],
    },
    mode="full",
    anonymity="strict",
    transport="batch",
)
```

`review()` accepts a path, link, ID, introduction text or manuscript dictionary. Optional `paper_type` values are `method`, `theory`, `resource`, `empirical` and `unknown`. Import `validate` from `prebuttal` to check a report. `SCHEMA_PATH` locates the installed schema.

## Repository map

| Entry | Contents |
| --- | --- |
| [Author tool](prebuttal/) | Installable CLI and Python package. [Frozen V1 rubric, reference data and contract manifest](prebuttal/standards/v1/manifest.json) |
| [Author walkthrough](docs/author-acceptance.md) | Reproduce the installed CLI and browser checks with synthetic manuscripts and no API key. |
| [CCF development set](datasets/README.md) | A standalone manifest and 120 introduction texts used to calibrate four reference groups. |
| [Evaluation index](evaluation/README.md) | Benchmark V1, reference calibration, the sealed first 512 ICLR 2027 predictions, the closed introduction studies and full-text development. |
| [Pre-V1 research archive](https://github.com/HaloWorld/prebuttal/tree/b81ac28c4f40f3ee981146215a6865e8e6483604) | The `archive/pre-v1-research` tag preserves the repository and commit history before the product split. |
