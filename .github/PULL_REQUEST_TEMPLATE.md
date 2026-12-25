## Change and scope

Describe what changed, who is affected and which behavior a reviewer should verify.

## Experiment proposal

For changes to an evaluation standard, prompt or metric, link the registered Experiment Proposal issue (`#123`). Give the frozen comparator, the single changed variable and the registered promotion gate. Include the common-paper effect, its paired 95% interval, coverage and verdict when results are available. For other changes, enter “Not applicable” and the reason.

When closing a study, link its conclusion and replay commit in `research/README.md`. Report new, reused, withheld and missing inputs, and verify offline data reuse without the study directory. Identify adopted checks or product changes.

## Offline verification

Give the exact offline reproduction command and result, followed by the test command and its passed, failed and skipped counts. Use aggregate results or synthetic examples.

## Author walkthrough

For product changes, follow `prebuttal/tests/README.md`. Describe the installed package check, the failure or recovery scenario and what the author can now do. Include an example of a recommendation checked against its source, or explain why it does not apply. Distinguish synthetic fixtures, cached reviews, new reads and published releases. Note any untested behavior.

## Frozen assets and private data

- [ ] I verified that this diff leaves `prebuttal/standards/v1/` and `evaluation/benchmark_v1/` byte-for-byte intact.
- [ ] I verified that this PR contains no private `local/` files, manuscripts, identities, human reviews, credentials or raw API receipts.
