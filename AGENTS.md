# Prebuttal contributor guidance

## Author-facing work

Begin with the author's task, the failure seen in a normal invocation and an observable acceptance condition. Investigate related failures with a different input. Check package installation, progress over time, failure recovery, cost and evidence whenever the change touches those paths.

Keep the default command simple. Preserve stdout for the report path and use stderr for progress and diagnostics. Preserve verbatim source evidence and distinguish a missing assessment from a clear finding. Keep the runtime package version independent of the JSON schema.

Use [the author walkthrough](prebuttal/tests/README.md) to test a built wheel outside the checkout. Run the tests and reproduce the public examples. For a report change, open the result at desktop and phone widths. Trace a suggestion to its evidence, check the reasoning and record one limitation or counterexample. Use synthetic material in automated checks.

Report which source checks, installed-package checks and release checks ran. Describe any gaps. Only describe a version as released after verifying the published installation.

## What belongs where

- [prebuttal/](prebuttal/) owns the author tool, its shipped standards and product tests.
- [docs/](docs/README.md) teaches authors how to use Prebuttal. Keep research notes with the work.
- [datasets/](datasets/README.md) maintains one growing collection of manuscripts, human reviews and decisions. Venue and year are attributes. Preserve originals and standardize shared fields once.
- [evaluation/](evaluation/README.md) maintains checks we intend to repeat, with stable inputs, criteria and evidence. Pin the exact versions used. Growing the collection must never change a frozen run.
- [research/](research/README.md) holds one directory per open question. Keep experimental splits, model outputs, prompts, derived features and costs with the study.

## How a study changes the repository

The person doing the study carries its results through these steps. Use the existing study entry, without a separate tracking system.

1. **Start with the collection.** Query `datasets` before collecting. Record what was already used in development or confirmation. Obtain explicit scope and budget for any live requests.
2. **Add data as it arrives.** Preserve authorized originals, provenance and hashes outside Git. Add permitted public references and shared preparation to `datasets`. Link different versions of the same submission and count each human review once. Verify the revision, timing and manuscript match separately. Leave missing values unknown. Pass only `datasets.manuscript()` to a reader.
3. **Account for every input before archiving.** Reconcile new, reused, withheld and missing papers, reviews and version pairs. Explain omissions and access limits. Rebuild offline without the study directory and read a sample through `datasets`, including a check against the original. Verify counts and overlaps. If this fails, keep the study open. Use only synthetic fixtures in automated tests.
4. **Keep the result on main.** Move adopted behavior and tests to `prebuttal`, repeatable checks to `evaluation` and usage changes to `docs`. Record the conclusion, limits, data access and exact replay commit in `research/README.md`. Verify replay and run mainline checks without the study. Then retire the process files to Git history. Keep required private receipts separately.

The [first seven studies](research/README.md#completed-studies) moved out of `evaluation`. Their processes remain at `63dcbbb`. The [data import](datasets/README.md#private-archive) preserves the reusable inputs independently of that checkout. The frozen benchmark and existing CCF texts stay in place.

## Evaluation and privacy

Maintain the introduction scoring standard only in [the English rubric](prebuttal/rubric.en.md). The English introduction reader and reports share its criteria. Changes to the scoring sections change model requests and cache keys. Keep the [frozen V1 protocol](prebuttal/standards/v1/) and [signed benchmark](evaluation/benchmark_v1/) unchanged in product work. Use the Chinese rubric only for historical protocols. Follow the experiment proposal process for changes to evaluation criteria, reader prompts or metrics. Separate historical validation from observations on new prompts. Avoid claims of accuracy based on synthetic responses or a single paper.

Use local fixtures or authorized offline receipts for development. Live requests require an explicit scope and budget from the user. Keep private manuscripts, generated reports, caches, credentials, raw receipts and unpublished research out of the commit and public review text.
