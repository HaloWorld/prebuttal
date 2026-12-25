# Evaluation

Use this directory to check a fixed protocol against its recorded evidence. The [author tool](../prebuttal/) ships with the [English scoring standard](../prebuttal/rubric.en.md) and the frozen V1 protocol. Authors can run it without this directory.

- [Benchmark V1](#benchmark-v1) reproduces the signed historical comparisons and verifies the sealed ICLR 2027 predictions.
- [Reference calibration](#reference-calibration) rebuilds all six comparison groups used in the report.

[Results and limits](evidence.md) · [Evaluation methods and adoption criteria](methodology.md) · [Earlier studies](../research/README.md#completed-studies)

Start candidate prompts, metrics and experiments in [research](../research/README.md). Bring a check here when it has fixed inputs, a defined measure and a replay command independent of the study.

## Scoring standard and frozen protocol

Maintain the introduction rubric in **[rubric.en.md](../prebuttal/rubric.en.md)**. It defines the four dimensions, evidence requirements, half points and examples. HTML and Markdown reports read their questions, level descriptions and scoring summaries directly from that document. Each dimension has a named section and a two-column table with one row per integer score. Keep the opening paragraph of each section suitable for the report.

The default author request (`en-v1`) combines the [English reader instructions](../prebuttal/standards/en-v1/reader.md) with the central claim, score scale, evidence, half-point rules and four dimension sections in schema order. The preamble and “Reading the reported score” stay out of the request. Edits to the scoring sections change the request fingerprint. The model, output schema (including the legacy `_zh` field names), feedback language, four reads and three-valid-read minimum are unchanged from the previous author protocol. The separate claim, body and citation checks retain their earlier prompts.

[Offline replay](../docs/README.md#replay-a-cached-review) selects one protocol and requires its exact receipts. The previous author request (`v1-author`) used Chinese instructions and English feedback. The frozen request (`v1`) used Chinese for both. The Python helper `request_for` still reconstructs V1, with `english=True` selecting the former author feedback. The [V1 manifest](../prebuttal/standards/v1/manifest.json) pins the [Chinese rubric](../prebuttal/standards/v1/rubric.md) and other historical files. CI compares the packaged protocol with the [signed benchmark copy](benchmark_v1/reports/reviewer_criteria/historical_pilot3/rubric.md) byte for byte. Preserve their paths and contents.

Review wording changes against the intended scoring conditions. Run `python -m pytest -q prebuttal/tests/test_english_protocol.py prebuttal/tests/test_score_levels.py` for the request contracts and `python -m docs.examples.reproduce "$(mktemp -d)/examples"` for archived reports. An installed wheel also checks the English files against its own `RECORD` hashes when available.

Changes to criteria or model instructions need a separate [experiment proposal](../.github/ISSUE_TEMPLATE/experiment-proposal.yml), versioned assets, request fingerprints and a product version. [Proposal #33](https://github.com/HaloWorld/prebuttal/issues/33) records the English migration and the pending paired study. Historical results and synthetic checks cannot establish score equivalence.

## Benchmark V1

Start at the repository root. The benchmark uses a separate Python 3.12 environment, OpenSSL and system-trusted CA certificates. After setup the verifier runs offline.

```sh
cd evaluation/benchmark_v1
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scripts/reviewer_criteria/verify_formal_offline.py
```

The verifier reconstructs 22 files from Git-tracked materials, including historical tier results and the original 128-position and expanded 512-position seals. Verification requires a byte-for-byte match. Files covered by the signed manifest retain their original bytes, language and relative paths. [Registration](benchmark_v1/reports/reviewer_criteria/formal/protocol.md) · [Results](benchmark_v1/reports/reviewer_criteria/formal/report.md) · [Reproduction steps](benchmark_v1/reports/reviewer_criteria/formal/reproduce.md)

### ICLR 2027 after decisions are released

Of the first 512 positions on the frozen roster, 451 have valid predictions from both readers. The first 128 positions are preserved in the expanded packet. Run the following from `evaluation/benchmark_v1`. The first two commands verify the seals at any time. Run the last only after notification and receipt of official decisions with sources and public timestamps.

```sh
.venv/bin/python scripts/reviewer_criteria/seal2027.py verify
.venv/bin/python scripts/reviewer_criteria/seal2027_512.py verify
.venv/bin/python scripts/reviewer_criteria/after_release.py /path/to/official-decisions.jsonl
```

The release-time gate applies before results are public. The default audit covers all 512 positions and reports unpublished outcomes, withdrawals and missing predictions as registered. Each official label row contains `id`, `label`, `source` and a timezone-aware `published_at`. Early human ratings can be imported independently using the reproduction guide. [Sealed population and summary](benchmark_v1/reports/reviewer_criteria/formal/iclr-2027/v1-512/report.md) · [Timestamp record](benchmark_v1/reports/reviewer_criteria/formal/iclr-2027/v1-512/timestamp.json)

## Reference calibration

From the repository root, the Python standard library is sufficient to check the text fingerprints of 120 development introductions, rebuild six reference profiles from grouped anonymous four-dimensional scores, and compare them with the specified frozen release. The comparison covers per-dimension means, total-score histograms and quantiles.

```sh
python evaluation/calibration/recompute.py prebuttal/standards/v1/reference_profiles.json
```

Both calibration scripts read [`datasets/ccf_dev/`](../datasets/ccf_dev/) by default. An external `--project DIR` passed to `study.py` still selects `DIR/data/benchmark/`. See the [path changes for existing scripts](../datasets/README.md#paths-for-existing-scripts) and the [historical replay instructions](../research/README.md#replay-an-archived-study).

`calibration/grades.json.gz` contains per-paper dimension scores, denominators, missing counts and aggregate provenance hashes. Maintainers with the original billing receipts and research checkout `c5cece92e2ddd1c73f823cb6eac4a5f9d8fbc7fc` can regenerate the export. The data custodian retains private answers and credentials. Only the explicit `submit-dev` action submits new paid requests.

```sh
python evaluation/calibration/study.py aggregate \
  --research-root /path/to/research-checkout --cache /path/to/measured-cache \
  --output /tmp/reference_profiles.json --export-grades /tmp/grades.json.gz
```
