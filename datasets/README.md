# Research data

Run these commands at the repository root with Python 3.10 or later. The research tools live in the checkout. They use Prebuttal's parser and make no model calls.

```sh
python -m pip install .
python -m datasets sync
```

The first sync verifies the [public snapshots](#public-snapshots) and requests the 120 original CCF PDFs (about 400 MiB) from their source sites. Use `python -m datasets sync --offline` to start with the snapshots alone. A public checkout indexes 2,324 introductions and 1,279 human ratings, without body sections. The [private archive](#private-archive) adds the historical studies when available. The separate 610 historical comments have no verified match to these manuscript versions and stay out of the index.

Run sync again after `git pull`. Each run checks the original bytes, fetches missing or damaged public files when online and rebuilds the local index. Private inputs are never fetched. Set `PREBUTTAL_DATA` to change the default directory `~/.local/share/prebuttal`. Back up `raw/` together with `history.sha256` when present and restrict access to both. An upstream site can change or remove a file. The derived `papers.sqlite3` is replaceable.

- Exit 0 means the selected sync completed. Offline mode skips absent historical PDFs.
- Exit 1 means some historical PDFs failed. The index still uses the separately verified introductions. Rerun to retry.
- Exit 2 means the index could not be built. The previous index and verified downloads remain available.

## Public snapshots

The collection includes the [CCF development set](#ccf-development-set) and four [conference snapshots](peer_editions/). With Prebuttal installed, the `datasets/` directory alone is sufficient for an offline rebuild. Neither the frozen benchmark nor Git history is required. After sync, `sources(key)["manifest"]` points to the collection's copy. The submission and manuscript IDs are unchanged.

| Snapshot | Indexed introductions | Human ratings on those versions |
| --- | ---: | ---: |
| CCF development set | 120 | 0 |
| ICLR 2026 | 266 | 1,030 |
| ICLR 2027 | 1,832 | 0 |
| NeurIPS 2021 | 106 | 249 |
| NeurIPS 2026 | 0 | 0 |

NeurIPS 2026 has a roster and decisions but no verified anonymous inputs. ICLR 2027 was captured before decisions. Empty tables in both snapshots are intentional and required. Missing decisions and scores stay unknown.

Each table uses plain UTF-8 JSONL, one record per line. Larger tables are split at record boundaries for review. Open the manifest for [ICLR 2026](peer_editions/iclr-2026/manifest.json), [ICLR 2027](peer_editions/iclr-2027/manifest.json), [NeurIPS 2021](peer_editions/neurips-2021/manifest.json) or [NeurIPS 2026](peer_editions/neurips-2026/manifest.json) for the ordered files, row counts and SHA-256 hashes. Concatenating the parts in order reproduces the exact decompressed bytes of the original table.

[`legacy.py`](legacy.py) pins each required manifest. Sync checks every file and the links between tables before downloading PDFs. If a required file is missing or changed, restore the indicated snapshot from the same checkout revision and rerun sync. Use [source references](#add-a-source) for additions. Keep the original snapshots intact.

## Read the data

```python
import datasets

papers = datasets.query(conference="NeurIPS-2021", manuscript_version="submitted",
                       decision=["Oral", "Poster"])
key = papers[0]["id"]
paper = datasets.manuscript(key)  # introduction and ordered body sections only
ratings = datasets.reviews(key, before_rebuttal=True)
origin = datasets.sources(key)
```

Only pass `paper` to a reader. Check the screening before blind use. Keep selection metadata, provenance, decisions and human reviews separate. Missing decisions, comments and scores are `None`. An empty body means no screened body is available. Ratings keep the original scale. The timing filter includes the 249 NeurIPS 2021 ratings and excludes the 1,030 ICLR 2026 ratings known only to precede the decision.

`query()` chooses one readable version per submission after filtering. It prefers a body, then an initial submission. Use `all_versions=True` to examine alternatives, `include_unavailable=True` to audit exclusions and `sources(key)` to check other versions and individual review receipts. Use `raw(sha256)` to verify and locate a cached original. Reading withheld text through `manuscript()` raises an error. When inspecting all versions, count distinct `review_sources` IDs to avoid repeating shared reviews.

## Private archive

To reuse an authorized archive, restore `raw/` and `history.sha256` in the data directory, then run `python -m datasets sync --offline`. The archive includes the normalized records and hashes of the originals. No historical checkout, old study directory or extra Python dependencies are needed for this rebuild. A missing or damaged private source stops the sync. Restore it from the backup before retrying.

Only the original custodian needs the one-time import below. It reads the seven studies' local source tree, with `benchmark-pdfs/` and the historical releases under `local/`. Use Python 3.12 with the project dependencies, PyArrow 26.0.1, h5py 3.16.0 and NumPy 2.3.4 installed. The import runs offline and replaces the previous private snapshot after validating the inputs.

```sh
python -m datasets sync --offline --import-from local
```

| Inputs from the seven studies | What the collection preserves |
| --- | --- |
| ICLR 2025 | 1,912 candidates and 6,113 early reviews. Of those, 300 have verified pre-review arXiv v1 PDFs, decisions including withdrawals, body text and 951 reviews. The remaining transcriptions have unknown versions. 19 candidate records lack an introduction. Their 56 reviews remain available for audit. |
| Historical submissions | 1,835 submissions, 6,269 early reviews and 117 bodies. The two historical releases overlap on 729 submissions. The ICLR 2025 pool shares 45 submissions and 153 reviews with this group. |
| Published-paper study | 600 more CCF source PDFs with extracted text. Two papers failed identity checks. The other 598 have readable bodies. No inferred accept/reject labels. |
| Revision pilot | `revisions()` links 12 pairs using 20 distinct texts, including 11 existing CCF introductions. One pair is a real revision and 11 are controls. No human consensus was recorded. Pair-only drafts stay out of `query()`. |

Together with the public snapshots the initial import covers 6,626 submissions. Of these, 6,605 have readable introductions and 1,015 have body text. There are 4,074 known decisions, including withdrawals. The 13,508 ratings include 12,229 with matched review text. Counts refer to distinct submissions and human notes, irrespective of the number of studies that used them. These previously inspected inputs cannot establish fresh independent confirmation.

```python
import datasets

papers = datasets.query(conference="ICLR-2025", manuscript_version="pre_review", has_body=True)
key = papers[0]["id"]
paper = datasets.manuscript(key)
votes = datasets.reviews(key, before_rebuttal=True, version_bound=True)
origin = datasets.sources(key)
pdf = datasets.raw(origin["sha256"])
note = datasets.raw(origin["review_sources"][0]["sha256"])
```

`before_rebuttal` checks review timing. `version_bound` requires evidence tying the manuscript version to the review window. A pre-review copy may differ from the initial submission. To require the latter, also select `manuscript_version="submitted"`. `has_body` indicates that the historical extraction supplied text. Check section coverage for your study. Preserve the exact input hashes when fixing a cohort.

## Add a source

After checking the source terms, create or extend `datasets/sources.jsonl` with one metadata record per manuscript version. Commit only public, stable source references. Keep private URLs, credentials, manuscript text, review text and model outputs out of this file. A new version gets a new SHA-256. Update the same record to add a decision or reviews.

| Field | Value |
| --- | --- |
| `url`, `sha256` | Direct HTTPS link to a PDF, Markdown, text or Prebuttal manuscript JSON and the lowercase SHA-256 of its exact bytes |
| `conference` | Venue and year, e.g. `ICLR-2025` |
| `manuscript_version` | `submitted` for a verified initial submission, `pre_review` for a pre-review copy, `published` or `unknown` |
| `decision` (optional) | `Accept`, `Oral`, `Spotlight`, `Poster`, `Reject`, `Withdrawn` or `Desk Reject` |
| `license` (optional) | Source license, when known. Third-party material retains its own terms. |

For OpenReview, verify that each version belongs to the submission and set `forum` to the same bare submission ID on every version, even when there are no reviews. Each entry in `reviews` contains `url` and `sha256` for one official review JSON note or a single-note response. Set `rebuttal_start_ms` only for a verified cutoff in Unix milliseconds. Only a review last modified before that cutoff qualifies for the timing filter. Inspect the original receipt for other fields.

## CCF development set

[`ccf_dev/`](ccf_dev/) contains introductions extracted from PDFs of 120 papers published in 2023–2025. Each year contributes ten papers per venue group (CCF A, B, C and outside the list). Source PDFs include author preprints and published versions. The [manifest](ccf_dev/dev.jsonl) records the source version, bibliographic details and group for each paper.

To export just the dataset from a checkout, run `git archive -o ccf-dev.tar HEAD:datasets/ccf_dev`. After unpacking, read one JSON object per line in `dev.jsonl`. Resolve each `txt` path relative to the manifest and compare the SHA-256 of the file's original bytes with `txt_sha256`.

The manifest identifies authors, papers and venues. The texts can also contain identifying details. Do not send the raw files to a reviewer. [Reference calibration](../evaluation/README.md#reference-calibration) verifies and anonymizes the introductions before scoring. These papers have already been used for development and cannot serve as a fresh blind test.

## Paths for existing scripts

| Previous repository path | Current repository path |
| --- | --- |
| `evaluation/calibration/data/benchmark/dev.jsonl` | [`datasets/ccf_dev/dev.jsonl`](ccf_dev/dev.jsonl) |
| `evaluation/calibration/data/benchmark/dev/` | [`datasets/ccf_dev/dev/`](ccf_dev/dev/) |
