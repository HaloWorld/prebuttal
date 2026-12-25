# Prebuttal

Prebuttal shows what a reader understood from your introduction and where the body may fall short of that claim. Start with a sentence you might change. Follow it to the cited text before accepting the advice.

[Read a sample report](docs/examples/6a0e7009/report.md) · [Author guide](docs/README.md) · [What the scores measure](evaluation/evidence.md)

## Review a manuscript

Use Python 3.10 or later. Install from the repository root.

```sh
python -m pip install .
prebuttal --version
```

This source build is `1.3.0.dev0`. The package and report format have separate versions. The [archived examples](docs/README.md#examples) work without a key.

**A live review sends screened manuscript text to the OpenAI API and can incur charges.** Use a manuscript you may share. Set `OPENAI_API_KEY` in the environment or a local `.env` file. The reader needs access to `gpt-6.2-sol`.

```sh
prebuttal paper.pdf
prebuttal main.tex -o revision-2
prebuttal intro.txt --intro-only
```

The command prints the path to `prebuttal-report/report.html`. Progress, warnings and estimated new cost go to standard error. Use `-q` to hide routine updates. The CLI keeps the previous report in `history/` before replacing it, even when a review is incomplete. Reports, history and caches can contain private text.

[Check a PDF offline](docs/README.md#check-a-pdf-before-sending-it) · [Read the report](docs/README.md#read-the-report) · [Cost and recovery](docs/README.md#cost-and-recovery) · [Python and saved reports](docs/README.md#python-and-saved-reports)

## Repository guide

| Directory | Start here |
| --- | --- |
| [prebuttal](prebuttal/) | Read the [scoring rubric](prebuttal/standards/v1/rubric.md), review its [English translations](evaluation/README.md#scoring-rubric-and-report-translations) and [test the installed package](prebuttal/tests/README.md). |
| [docs](docs/README.md) | Review a manuscript, interpret the report and open the examples. |
| [datasets](datasets/README.md) | Sync original sources locally and select screened manuscripts and human ratings. |
| [evaluation](evaluation/README.md) | Verify the [frozen standard](prebuttal/standards/v1/manifest.json), reference groups and historical benchmarks. |
| [research](research/README.md) | Start a study, check earlier findings or recover an archived experiment. |

From a checkout, run `python -m datasets sync` to [build the local research dataset](datasets/README.md). Use `--offline` to skip downloads. You can review your own manuscript without this step.

## License

Prebuttal's original code and documentation are licensed under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Section 2 excludes Anthropic and other defined parties. This license grants no rights to third-party material, including papers, reviews and excerpts in examples or benchmarks. Their respective terms apply.
