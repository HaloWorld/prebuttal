# Research

Use one directory per open question. Its README should say what would change our decision, link the [experiment proposal](../.github/ISSUE_TEMPLATE/experiment-proposal.yml) when applicable and give the offline command. Keep private inputs and receipts outside Git. Model responses, experimental groups and run settings belong to the study.

## Closing a study

1. [Account for the data](../AGENTS.md#how-a-study-changes-the-repository) and verify offline reuse from a clean index without this study. Record new and reused inputs, exclusions and missing evidence.
2. Move each reusable result to its destination. Add public source references and shared preparation to [datasets](../datasets/README.md), repeatable checks to [evaluation](../evaluation/README.md), and adopted behavior with tests to [prebuttal](../prebuttal/). Update [the author guide](../docs/README.md) when usage changes.
3. Record the conclusion, limitations and link to a commit containing the complete study below. Include negative results and identify any samples that can no longer serve as fresh tests.
4. Verify the replay entry at that commit. Remove the study directory once the product, data sync and routine checks run without it. Record any private inputs still needed to reproduce the measurements.

## Completed studies

[The private archive](../datasets/README.md#private-archive) makes the papers, human reviews and revision pairs reusable without replaying these studies. The two rubric pilots reused part of the reliability sample. The exploratory analysis reused the same pool. The four-read confirmation used separate submissions. Full-text development overlapped with the introduction studies.

Each link opens the original instructions at `63dcbbb`. The table records the conclusions. Some decisions rely on private run summaries, so the linked protocols alone cannot verify every result. These results concern historical readers. The introduction and full-text studies used different protocols.

| Study | What we learned and kept |
| --- | --- |
| [Introduction score distributions](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/eda_report/README.md) | Across 320 development papers, accepted and rejected papers shared the 7–9 score band. Use individual dimensions to locate gaps. A total cannot supply an acceptance threshold. |
| [Reliability audit](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/reliability_audit/README.md) | A single read did not support half-point distinctions. Averaging three reads still left Oral versus Poster ranking uncertain. Compare the selected claims and evidence across reads. The [independent follow-up](../evaluation/evidence.md#independent-confirmation-on-200-manuscripts) tested averaging directly. |
| [Revision pilot](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/revision_pilot/README.md) | Scoring drafts separately and comparing them in both orders exposed different failure modes. The pilot could not establish that a half-point change reliably indicates an improvement. |
| [V2 checklist](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/rubric_v2_pilot/README.md) | In 120 scheduled reads per rubric, V2 missed 11 and V1 missed 2. The scope item failed frequently without human labels to distinguish errors. The 16-item checklist needed further work on repeatability, discrimination and coverage. V1 stayed in use. [Analysis](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/eda_report/sections.py) |
| [V1.5 wording pilot](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/rubric_v15_pilot/README.md) | On the same 60 development papers, the wording changes missed the repeatability requirement. Keep the original V1 grade boundaries. |
| [Four-read confirmation](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/heldout_k4_confirmation/README.md) | Of 200 initial submissions, 176 had scores from both groups. The single-paper error half-width fell from 1.09 to 0.47 points, yet revision categories changed on 25/176. The product shows individual reads alongside the mean. [Results and limits](../evaluation/evidence.md#independent-confirmation-on-200-manuscripts) |
| [Full-text scoring](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/fulltext_ruler/README.md#offline-tests-and-reproduction) | On 300 ICLR 2025 submissions the full-text score improved on the single-read control but missed the human-reference gate. The product keeps its separate body check. [Decision and intervals](../evaluation/evidence.md#full-text-development-and-independent-confirmation) |

Treat the development and previously opened confirmation samples as used, including the 600 published papers inspected for eligibility. A new confirmation requires a fresh sealed cohort.

## Replay an archived study

From the root of a full Git clone, make a disposable copy to recover the original modules and paths. Use separate copies for the introduction studies and full-text scoring.

```sh
replay_dir=$(mktemp -d)
git clone --local --no-hardlinks --no-checkout . "$replay_dir"
git -C "$replay_dir" switch --detach 63dcbbbdb2cb3d93881a9617f1235e24d82da567
printf '%s\n' "$replay_dir"
```

- **Introduction studies** use the [historical setup](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/reliability_audit/README.md#historical-replay-environment). Follow both restoration steps from the original checkout. The first restores `publication_review` and calibration from `666d37b7`. Four studies also bind the earlier README bytes from `9714b524`. Keep the linked study instructions open before restoring those files.
- **Full-text scoring** uses its [own setup](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/fulltext_ruler/README.md#offline-tests-and-reproduction) with `v1.2.0` and additional historical Git objects. Start from a separate clean copy.

Run the study's offline instructions in `"$replay_dir"` with the listed dependencies. Public code supports selected synthetic checks. [Benchmark V1 and reference calibration](../evaluation/README.md) can be verified on the current checkout.

### Reproducing registered measurements

The original runs also need their private snapshots and receipts. For the four introduction registrations, first restore the reader, calibration and README files described above. Compare the remaining files with each original `request_plan.json`. Five scripts changed when private inputs were separated for publication.

| Location under the custodian's `local/archive-research-pr1/` | Location in the private replay copy |
| --- | --- |
| `original-code/evaluation/reliability_audit/` | `evaluation/reliability_audit/` for `cohorts.py` and `protocol.py` |
| `original-code/evaluation/eda_report/` | `evaluation/eda_report/` for `__main__.py`, `data.py` and `sections.py` |
| `inputs/ccf_types.tsv` | `evaluation/reliability_audit/ccf_types.tsv` |

Restore only files named in the registration being checked. Keep this copy private. Without matching originals, report the missing inputs and leave the registered hashes intact.
