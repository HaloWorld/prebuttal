# Prebuttal

Prebuttal shows what a reader understood from your introduction and where the body may fall short of that claim. Start with a sentence you might change. Follow it to the cited text before accepting the advice.

[Read a sample report](docs/examples/6a0e7009/report.md) · [Author guide](docs/README.md) · [Scoring rubric](prebuttal/rubric.en.md) · [What the scores measure](evaluation/evidence.md)

## Review a manuscript

Use Python 3.10 or later. Install from the repository root.

```sh
python -m pip install .
prebuttal --version
```

This source build is `1.3.0.dev1`. The package and report format have separate versions. The [archived examples](docs/README.md#examples) work without a key.

The introduction reader now scores in English. Equivalence with earlier scores is untested. After an upgrade, a normal run may request four new introduction reads. Use [offline replay](docs/README.md#replay-a-cached-review) to reopen earlier results without charges.

**A live review sends screened manuscript text to OpenAI.** Use a manuscript you may share. The default API reader can incur charges. Set `OPENAI_API_KEY` in the environment or a local `.env` file. The reader needs access to `gpt-6.2-sol`.

```sh
prebuttal paper.pdf
prebuttal main.tex -o revision-2
prebuttal intro.txt --intro-only
```

Feedback defaults to English. Use `prebuttal paper.pdf --language zh` for Chinese comments or `--language both` to [switch comments between English and Chinese](docs/README.md#choose-a-feedback-language) in the offline report. Translation can add requests. Both languages share the same scores and verbatim quotations.

Add [First Read](docs/README.md#first-read) with `prebuttal paper.pdf --first-read` to follow one reader through the introduction. The report shows every question, assumption and later change in understanding the reader recorded. This optional pass adds one request per uncached reading unit. It leaves the score unchanged. The offline HTML can show formulas, tables and figures from a matching local manuscript. You can [rebuild a saved report](docs/README.md#typeset-a-saved-reading) without another model call.

To use your ChatGPT account's Codex allowance, check `codex login status` for a ChatGPT login and run `prebuttal paper.pdf --backend codex`. The [Codex CLI reader](docs/README.md#use-codex-cli) has separate cache keys and reports token usage. Prebuttal never switches backends automatically.

The command prints the path to `prebuttal-report/report.html`. Progress, warnings and estimated API cost or Codex usage go to standard error. Use `-q` to hide routine updates. The CLI keeps the previous report in `history/` before replacing it, even when a review is incomplete. Reports, history and caches can contain private text.

[Check a PDF offline](docs/README.md#check-a-pdf-before-sending-it) · [Read the report](docs/README.md#read-the-report) · [Cost and recovery](docs/README.md#cost-and-recovery) · [Python and saved reports](docs/README.md#python-and-saved-reports)

## Repository guide

| Directory | Start here |
| --- | --- |
| [prebuttal](prebuttal/) | Run the author tool and [test the installed package](prebuttal/tests/README.md). |
| [docs](docs/README.md) | Review a manuscript, interpret the report and open the examples. |
| [datasets](datasets/README.md) | Sync original sources locally and select screened manuscripts and human ratings. |
| [evaluation](evaluation/README.md) | Verify the [frozen V1 protocol](evaluation/README.md#scoring-standard-and-frozen-protocol), reference groups and historical benchmarks. |
| [research](research/README.md) | Start a study, check earlier findings or recover an archived experiment. |

From a checkout, run `python -m datasets sync` to [build the local research dataset](datasets/README.md). Use `--offline` to skip downloads. You can review your own manuscript without this step.

## License

Prebuttal's original code and documentation are licensed under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Section 2 excludes Anthropic and other defined parties. This license grants no rights to third-party material, including papers, reviews and excerpts in examples or benchmarks. Their respective terms apply.
