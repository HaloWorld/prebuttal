# Evaluation

Use this directory to check a fixed protocol against its recorded evidence. The [author tool](../prebuttal/) reads its own [versioned standard](../prebuttal/standards/v1/manifest.json). Its users do not need to run these checks.

- [Benchmark V1](#benchmark-v1) reproduces the signed historical comparisons and verifies the sealed ICLR 2027 predictions.
- [Reference calibration](#reference-calibration) rebuilds all six comparison groups used in the report.

[Results and limits](evidence.md) · [Evaluation methods and adoption criteria](methodology.md) · [Earlier studies](../research/README.md#completed-studies)

Start candidate prompts, metrics and experiments in [research](../research/README.md). Bring a check here when it has fixed inputs, a defined measure and a replay command independent of the study. Retain the original V1 paths and bytes. A new author-facing standard needs its own versioned assets, fingerprints and product version.

## Scoring rubric and report translations

The reader uses [the Chinese V1 rubric](../prebuttal/standards/v1/rubric.md) for scoring. The [signed benchmark copy](benchmark_v1/reports/reviewer_criteria/historical_pilot3/rubric.md) is a historical snapshot. CI compares the two files byte for byte. The installed package needs only its own copy.

The [English catalog](../prebuttal/score_levels.en.json) supplies the integer-level descriptions in HTML and Markdown reports. The reader never receives these translations. Each entry identifies a dimension and a level. Its fingerprint covers both texts, including emphasis in the original Markdown cell. To inspect a translation from the repository root, run the following with the project dependencies installed.

```python
import json
from prebuttal.model import canonical, sha
from prebuttal.references import TRANSLATIONS
from prebuttal.rubric import integer_criteria

dim, level = "support", 3
source = integer_criteria()[dim, level]
entry = next(e for e in json.loads(TRANSLATIONS.read_bytes())
             if (e["dimension"], e["level"]) == (dim, level))
print(source, entry["text"], sep="\n")
print(sha(canonical([dim, level, source, entry["text"]])))
```

Check that the English preserves the conditions and exceptions before updating that entry's `pair_sha256`. The check detects changed pairings. It cannot judge translation quality. A scoring change requires a new versioned standard and the [experiment proposal process](../.github/ISSUE_TEMPLATE/experiment-proposal.yml).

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
