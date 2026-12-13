# Prebuttal contributor guidance

## Author-facing work

Begin with the author's task, the failure seen in a normal invocation and an observable acceptance condition. Investigate related failures with a different input. Check package installation, progress over time, failure recovery, cost and evidence whenever the change touches those paths.

Keep the default command simple. Preserve stdout for the report path and use stderr for progress and diagnostics. Preserve verbatim source evidence and distinguish a missing assessment from a clear finding. Keep the runtime package version independent of the JSON schema.

Use [the author walkthrough](docs/author-acceptance.md) to test a built wheel outside the checkout. Run the tests and reproduce the public examples. For a report change, open the result at desktop and phone widths. Trace a suggestion to its evidence, check the reasoning and record one limitation or counterexample. Use synthetic material in automated checks.

Report which source checks, installed-package checks and release checks ran. Describe any gaps. Only describe a version as released after verifying the published installation.

## Evaluation and data

Keep the frozen standard and benchmark unchanged in product work. Follow the experiment proposal process for changes to evaluation criteria, reader prompts or metrics. Separate historical validation from observations on new prompts. Avoid claims of accuracy based on synthetic responses or a single paper.

Use local fixtures or authorized offline receipts for development. Live requests require an explicit scope and budget from the user. Keep private manuscripts, generated reports, caches, credentials, raw receipts and unpublished research out of the commit and public review text.
