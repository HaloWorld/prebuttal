# CCF development set

[`ccf_dev/`](ccf_dev/) contains introductions extracted from PDFs of 120 papers published in 2023–2025. Each year contributes ten papers per venue group (CCF A, B, C and outside the list). Source PDFs include author preprints and published versions. The [manifest](ccf_dev/dev.jsonl) records the source version, bibliographic details and group for each paper.

To export just the dataset from a checkout, run `git archive -o ccf-dev.tar HEAD:datasets/ccf_dev`. After unpacking, read one JSON object per line in `dev.jsonl`. Resolve each `txt` path relative to the manifest and compare the SHA-256 of the file's original bytes with `txt_sha256`.

The manifest identifies authors, papers and venues. The texts can also contain identifying details. Do not send the raw files to a reviewer. [Reference calibration](../evaluation/README.md#reference-calibration) verifies and anonymizes the introductions before scoring. These papers have already been used for development and cannot serve as a fresh blind test.

## Paths for existing scripts

| Previous repository path | Current repository path |
| --- | --- |
| `evaluation/calibration/data/benchmark/dev.jsonl` | [`datasets/ccf_dev/dev.jsonl`](ccf_dev/dev.jsonl) |
| `evaluation/calibration/data/benchmark/dev/` | [`datasets/ccf_dev/dev/`](ccf_dev/dev/) |
