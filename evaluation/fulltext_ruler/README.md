# Full-Text Objective Paper Evaluation Ruler

**Stage 3B failed the independent confirmation test.** The frozen full-text reader outperformed the single-read introduction control on common papers and met the repeatability, quotation and cost requirements. Its agreement with individual reviewers and its ability to distinguish decisions fell short of gate 2. The result is archived as negative. [Decision and paired comparisons](#stage-3b-independent-confirmation) · [Offline checks](#offline-tests-and-reproduction)

**Stage 1B Arm B was frozen during development.** It uses `gpt-6.2-sol` at medium reasoning effort. A first pass selects claims from the anonymous introduction. A second pass reads the numbered body, appendices and figures. It generates seven dimension scores and an overall score before completing four risk checks. The primary score is the untrained mean of the seven dimensions. Across the 117 development first reads, the two passes together cost **$0.063 per paper** on Batch.

The archive contains research code, synthetic test fixtures and aggregate results. Manuscripts, human reviews, identity joins, case notes, literature cards, requests and receipts stay in the Git-ignored `local/` directory.

The [evaluation methodology](../../docs/methodology.md) explains how to interpret these comparisons. The [product evidence](../../docs/evidence.md) covers the released introduction score.

## Cohorts and human reference

The main cohort contains 100 ICLR 2023 submissions in the same initial Markdown/TeX format (`initial_md_tex`). The 50 accepted and 50 rejected papers have exactly the same contribution-type distribution. Each group contains 36 method, 8 theory, 5 empirical and 1 resource paper. Every paper has at least two version-bound early human ratings. The independent native-PDF cohort contains 17 papers, four from ICLR 2023 and 13 from ICLR 2025. The repeatability sample contains 40 main-cohort papers, stratified by decision and type, with 20 accepts and 20 rejects. Each received two independent reads.

On the main cohort, human split-half Spearman correlation was **0.222** and the pairwise single-reviewer correlation was **0.143**. A single reviewer distinguished accepts from rejects with **AUC 0.746**. The mean across reviewers reached **0.923**. These references use different numbers of judgments per paper.

## Stages and spend

| Stage | Work completed | Receipt-based Batch spend (USD) |
| --- | --- | ---: |
| 0 | Replayed historical evidence. 143 papers passed the full-text gate, 121 also had at least two version-bound ratings. Historical scoring arms shared 111 scored papers. | 0.00 |
| 1A | Locked the 100 + 17 cohorts and 40 repeats. Froze 926 pre-cutoff literature cards for 117 papers. | 0.00 |
| 1B | Compared four full-text arms and an introduction control. All 902 requests had usage receipts, including claim selection and repeats. | 36.33034085 |
| 2A | Scanned 3,224,635 arXiv records. Two batches of 117 requests produced 340 direct-prior cards for 107 papers. Ten had zero cards. | 1.15228225 |
| 2B | Compared a risk-first rubric with and without the new cards. Completed 314 requests, including repeats. | 18.16816825 |
| 2C | Repeated Stage 1B Arm B at high reasoning effort. Completed 157 requests using the original claim selections. | 9.86864475 |
| **Development subtotal** | **Stages 0–2C** | **65.52** |
| 3A | Inspected the 600-paper CCF sample. Stopped before scoring and replayed visual policies offline. | 0.00 |
| 3A-v2 | Locked 300 ICLR 2025 native PDFs, 80 repeats and V-Smart. Priced 1,060 planned requests offline. | 0.00 |
| 3B | Completed 1,051 requests across 35 batches. Nine body reads were skipped after recognition during claim selection. | 38.11737755 |
| **Total** | **Full-text research through Stage 3B** | **103.64** |

Development cost **$65.52** to the nearest cent. The unrounded charges were `$65.51943610` for development and `$38.11737755` for confirmation, or **$103.64** in total after rounding. Shared claims, historical controls and the two analyses of the same confirmation cohort count only once.

## Main-cohort comparison

All full-text rows use the first-read seven-dimension mean. The two Spearman columns compare it with the human mean and with an individual human review. AUC compares accepted and rejected papers within the edition. Scores use available papers. Repeat pairs use the common scored subset of the 40 locked papers. MPAD is the mean absolute score change on the 1–10 scale. A jump is an absolute change of at least one point. Quote precision is the fraction of first-read body quotations that match exactly once inside their cited block, using the original text.

| Stage and arm | Scored / 100 | ρ_mean | ρ_one | AUC | Repeat pairs | MPAD | Jump ≥1 | Exact quotes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1B V1 · introduction control | 0 | — | — | — | — | — | — | — |
| 1B A · body and figures | 97 | 0.294 | 0.189 | 0.683 | 40 | 0.143 | 0.0% | 99.4% |
| **1B B · claims and body, medium** | **99** | **0.335** | **0.212** | **0.676** | **40** | **0.161** | **0.0%** | **99.1%** |
| 1B C · body and broad prior cards | 94 | 0.259 | 0.174 | 0.642 | 39 | 0.147 | 0.0% | 99.6% |
| 1B D · claims, body and broad cards | 97 | 0.290 | 0.188 | 0.678 | 40 | 0.125 | 0.0% | 99.0% |
| 2B B2 · risk-first scoring | 85 | 0.284 | 0.180 | 0.636 | 36 | 0.135 | 0.0% | 99.0% |
| 2B D2 · risk-first with direct priors | 87 | 0.205 | 0.137 | 0.632 | 37 | 0.124 | 0.0% | 99.2% |
| 2C B-high · original B at high effort | 98 | 0.288 | 0.192 | 0.672 | 40 | 0.154 | 0.0% | 99.5% |

The Stage 1B V1 control required reservations to be generated before scores. Its serialized schema lost that order. Across both development cohorts 110 replies failed the order check and seven returned recognition abstentions. Its correlation and AUC are undefined. Stage 3B restored and verified the required order. Stage 0's historical controls used an earlier population. On the 111 common papers its numbered introduction baseline, direct full-text read and body verification yielded ρ_mean of 0.315, 0.149 and 0.094, with AUCs of 0.723, 0.712 and 0.671, respectively.

For the frozen Arm B, the main-cohort 95% intervals were 0.139–0.509 for ρ_mean, 0.088–0.337 for ρ_one and 0.578–0.775 for AUC. The `value_weighted_comp` formula, preregistered for Stage 2C and applied to the saved medium scores, raised development AUC to **0.709**. It gives greater weight to originality, importance and community value and deducts a fixed comparator-risk penalty. The equal mean remains the primary endpoint. Agreement was much lower on native PDFs. Arm B scored 16/17, with ρ_mean −0.089 and within-edition AUC 0.464. On the 13 ICLR 2025 papers these were 0.006 and 0.438.

## What the comparisons settled

- **Broad prior cards.** Human-mean agreement fell when broad keyword cards were added to either Stage 1B reader (A to C and B to D). The loss is consistent with the cards drawing attention away from body evidence. The experiment measured ranking performance.
- **Risk-first ordering and venue language.** Stage 2B moved risks before scores and added explicit top-30% and Oral anchors in the same prompt revision. Relative to B, B2 scored fewer papers and ranked them less well. Negative anchoring is a plausible interpretation. The bundled change cannot isolate an effect of order or wording alone. Recognition rose from 1/100 for B to **11/100 for each of B2 and D2**. Total abstentions were **15/100 for B2** and **13/100 for D2**, including four and two insufficient-evidence replies. Among scored papers, any-major-risk flags fell from 88/99 in B to 35/85 in B2.
- **Precise cards in the scoring pass.** Adding the Stage 2A cards to B2 gave no measurable ranking gain. On 82 common papers, D2 minus B2 was −0.046 for ρ_mean (95% interval −0.115 to 0.034) and −0.011 for AUC (−0.059 to 0.039).
- **Reasoning depth.** High effort increased mean output from 1,436 to 2,838 tokens, mean provider response time from 13.3 to 24.6 seconds, and matched review cost by 12.6%. On 98 common main papers, high minus medium was −0.041 for ρ_mean (−0.115 to 0.029) and −0.001 for AUC (−0.048 to 0.041).
- **A separate prior-work report.** Stage 2A used anonymous problem-specific queries, edition-specific pre-cutoff BM25 and verified arXiv v1 text. The selector could return zero cards. Ten papers received none, 26 received one or two, and 81 received three or four. The stratified audit checked 81 cards from 26 papers and found **zero leaks and zero unresolved checks**. In eight side-by-side case reviews, five yielded concrete task or mechanism matches. One case recovered a theoretical precursor but lost a direct comparator. At **$0.00985 per enrolled paper**, retain this retrieval as an independent report module and keep it outside the frozen scoring pass.

## Stage 3A eligibility check

Stage 3A locked the reader, analysis and five promotion gates before opening `test600-work`. The CCF-stratified sample contained **600 published papers across 540 conference editions**, with **zero rejections and zero collected early ratings**. A venue tier cannot replace a paper-level decision or a reviewer score. The confirmation study stopped at $0. Of the 600 papers, 598 were suitable for cost estimates and none could support the registered test. The provisional 100 repeats served only for budgeting.

The offline V-Smart replay used the 17 development PDFs. V-Smart keeps all main-text page images and appendix pages with figures, tables, captions or uncertain graphics. It retains numbered scientific text from both sections. Against V-All, which excludes reference-only pages, image count fell from 373 to 306 and estimated total input fell by 10.85%. Inspection of all 123 pages dropped from the original 429-page run found no cited chart or table missing. The replay measured coverage and estimated cost. It did not test whether scores would stay the same.

## Stage 3A-v2 ICLR 2025 cohort

The replacement study retained the original protocol, thresholds and development coefficients. An addendum locked V-Smart, the two analysis populations and 80 independent repeats. All 300 submissions used native PDFs from the official arXiv v1 archive. Each version predates both the first review on its forum and the review release cutoff of 13 November 2024 at 00:00 UTC. The date check rules out rebuttal edits to that version. It cannot establish byte identity with the original OpenReview submission.

Each paper had at least two distinct official reviewer ratings before author response. Reviews edited at or after the cutoff were excluded. Withdrawals required evidence of reviews while the submission was still active. Stratified sampling used a fixed seed with no replacements. The five tiers were sampled at fixed counts, so their proportions differ from the full conference.

| Decision tier | Enrolled | Independent repeats |
| --- | ---: | ---: |
| Oral | 20 | 6 |
| Spotlight | 30 | 8 |
| Poster | 70 | 18 |
| Reject | 120 | 32 |
| Withdrawn after review | 60 | 16 |
| **Total** | **300** | **80** |

Identity checks set aside 15 possible historical matches and nine within-pool duplicates or near matches. The final sample had **zero detected overlaps** with development, discovery, screen, confirmation or either CCF pool. Some historical records lack common identifiers. The visual audit checked six papers per tier, including the first page and a seeded body page. A follow-up check brought the total to **61 distinct pages from 30 papers**. Rendered images, native text and independent OCR showed **zero residual identity leaks and zero unresolved cases** on those pages.

### Human references for confirmation

Cohort A is primary. It compares 120 accepts with 120 rejections and 60 withdrawals. Cohort B is a sensitivity analysis of the same sample excluding withdrawals, which can reflect factors beyond paper quality. Each paper has equal weight. Reviewer pairs and balanced complementary splits use the same eligible votes.

| Cohort | Papers | Votes | Pairwise ρ_human | Split-half ρ_split | Single-reviewer AUC | Human-mean AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A · 120 vs 180 | 300 | 951 | 0.444 | 0.516 | 0.837 | 0.923 |
| B · 120 vs 120 | 240 | 710 | 0.404 | 0.466 | 0.807 | 0.902 |

Both cohorts share the same accepted papers. For Oral and Spotlight vs Poster, single-reviewer and human-mean AUCs were 0.771 and 0.920. For Oral alone vs Poster, they were 0.804 and 0.921.

## Stage 3B independent confirmation

**Fail in both cohorts. Four of five gates passed.** Only the first-read seven-dimension mean (`equal`) counted toward promotion. Arm B improved on ordered V1 but missed both requirements of gate 2. This negative result closes the study. All 300 papers are retired from tuning and future confirmation. A new architecture needs fresh development data and a newly sealed test cohort.

### Preregistered gates

| Gate and requirement | Cohort A | Cohort B | Verdict A / B |
| --- | --- | --- | --- |
| 1. Paired 95% CI lower bounds for Δρ_mean and ΔAUC both above zero | +0.087 / +0.052 | +0.006 / +0.017 | Pass / Pass |
| 2. ρ_one ≥85% of ρ_human and AUC at or above the cohort floor¹ | ρ_one 0.328 vs 0.378 required, AUC 0.673 vs 0.720 | ρ_one 0.280 vs 0.343 required, AUC 0.643 vs 0.707 | **Fail / Fail** |
| 3. Jump upper bound ≤5%, 95% half-width <0.50, IQR ≥0.70 and modal share <25% | 3.87% / 0.279 / 0.714 / 10.68% | 4.87% / 0.275 / 0.857 / 11.71% | Pass / Pass |
| 4. Pooled whitespace-folded quote precision ≥95% and zero truncations | 98.96% / 0 | 99.03% / 0 | Pass / Pass |
| 5. First-read claims + B per enrolled paper ≤`$0.10` Batch and ≤`$0.20` Sync | `$0.09290` / `$0.18579` | `$0.09445` / `$0.18889` | Pass / Pass |

¹ Both endpoints must pass. The AUC floor is the lower of 0.720 and the single-reviewer AUC minus 0.100. Thresholds were applied before rounding.

### First-read results

V1 used one introduction read with reservations before judgments. Arm B used the same round's claim selections, body, appendix text and V-Smart images. The secondary `value_weighted_comp` rule adjusts dimension weights and subtracts a fixed comparator-risk penalty. `ridge_a1` transfers coefficients fitted on 99 ICLR 2023 development papers. `oof_ridge_a20` uses five folds within each analysis population with preprocessing and fitting confined to the training folds. The two Ridge penalties were fixed at 1 and 20 respectively.

Estimates use available scores. Brackets give 95% intervals from 1,999 paper-level bootstrap draws stratified by original tier, with fixed out-of-fold predictions. The full-denominator AUC bounds count every unobserved pair first as a loss and then as a win. High tier combines Oral and Spotlight.

| Cohort | Score | Scored | ρ_mean | ρ_one | Decision AUC | Full AUC bounds | High vs Poster AUC |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | `V1` | 246 | 0.207 [0.080, 0.331] | 0.165 [0.067, 0.263] | 0.551 [0.484, 0.625] | 0.363–0.704 | 0.576 [0.458, 0.697] |
| A | **equal** | 281 | 0.405 [0.299, 0.502] | 0.328 [0.242, 0.406] | 0.673 [0.610, 0.734] | 0.578–0.719 | 0.639 [0.528, 0.744] |
| A | `value_weighted_comp` | 281 | 0.425 [0.316, 0.520] | 0.345 [0.258, 0.422] | 0.690 [0.628, 0.750] | 0.593–0.734 | 0.650 [0.541, 0.757] |
| A | `ridge_a1` | 281 | 0.446 [0.340, 0.537] | 0.358 [0.275, 0.435] | 0.705 [0.643, 0.766] | 0.605–0.746 | 0.640 [0.527, 0.747] |
| A | `oof_ridge_a20` | 281 | 0.421 [0.318, 0.515] | 0.339 [0.256, 0.419] | 0.698 [0.637, 0.757] | 0.600–0.741 | 0.643 [0.529, 0.753] |
| B | `V1` | 198 | 0.216 [0.077, 0.351] | 0.175 [0.068, 0.282] | 0.556 [0.482, 0.631] | 0.377–0.699 | 0.576 [0.458, 0.697] |
| B | **equal** | 222 | 0.327 [0.198, 0.447] | 0.280 [0.179, 0.374] | 0.643 [0.572, 0.712] | 0.549–0.695 | 0.639 [0.528, 0.744] |
| B | `value_weighted_comp` | 222 | 0.339 [0.213, 0.459] | 0.293 [0.194, 0.388] | 0.660 [0.588, 0.728] | 0.563–0.710 | 0.650 [0.541, 0.757] |
| B | `ridge_a1` | 222 | 0.356 [0.238, 0.474] | 0.305 [0.211, 0.401] | 0.678 [0.610, 0.747] | 0.579–0.725 | 0.640 [0.527, 0.747] |
| B | `oof_ridge_a20` | 222 | 0.335 [0.219, 0.453] | 0.287 [0.194, 0.381] | 0.673 [0.605, 0.741] | 0.575–0.721 | 0.638 [0.529, 0.746] |

### Paired Arm B minus ordered V1

Each difference uses only papers scored by both readers, resampled together. Subtracting the two separate estimates above would mix different sets of papers. The primary gains in ρ_mean and decision AUC persisted after excluding withdrawals. The intervals for high tier vs Poster included zero.

| Cohort | Arm B score | Paired | Δρ_mean [95% CI] | Δρ_one [95% CI] | ΔAUC [95% CI] | ΔHigh vs Poster AUC [95% CI] |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| A | **equal** | 243 | +0.230 [0.087, 0.373] | +0.186 [0.074, 0.295] | +0.138 [0.052, 0.223] | +0.118 [−0.031, 0.265] |
| A | `value_weighted_comp` | 243 | +0.247 [0.106, 0.388] | +0.199 [0.091, 0.306] | +0.157 [0.073, 0.238] | +0.106 [−0.036, 0.252] |
| A | `ridge_a1` | 243 | +0.246 [0.105, 0.382] | +0.193 [0.083, 0.299] | +0.159 [0.077, 0.238] | +0.077 [−0.051, 0.213] |
| A | `oof_ridge_a20` | 243 | +0.211 [0.071, 0.350] | +0.168 [0.058, 0.278] | +0.153 [0.071, 0.234] | +0.072 [−0.066, 0.211] |
| B | **equal** | 195 | +0.176 [0.006, 0.347] | +0.153 [0.019, 0.282] | +0.115 [0.017, 0.209] | +0.118 [−0.031, 0.265] |
| B | `value_weighted_comp` | 195 | +0.176 [0.007, 0.338] | +0.155 [0.030, 0.277] | +0.131 [0.036, 0.222] | +0.106 [−0.036, 0.252] |
| B | `ridge_a1` | 195 | +0.165 [−0.002, 0.325] | +0.142 [0.013, 0.263] | +0.135 [0.042, 0.223] | +0.077 [−0.051, 0.213] |
| B | `oof_ridge_a20` | 195 | +0.131 [−0.044, 0.299] | +0.116 [−0.018, 0.244] | +0.130 [0.036, 0.221] | +0.066 [−0.073, 0.206] |

### Independent repeats and evidence checks

Each second read repeated both claim selection and body scoring. The jump endpoint is an absolute score change of at least one point. The gate used complete pairs and a one-sided exact 95% upper bound. The last column treats all four missing pairs as jumps.

| Cohort | Paired / planned | MPAD | Jump ≥1 | Upper bound | SEM | 95% half-width | ICC(1,1) | r1–r2 ρ | Upper bound if missing pairs jump |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 76/80 | 0.148 | 0.00% | 3.87% | 0.142 | 0.279 | 0.957 | 0.935 | 11.08% |
| B | 60/64 | 0.138 | 0.00% | 4.87% | 0.140 | 0.275 | 0.955 | 0.927 | 13.73% |

In A, averaging two reads changed ρ_mean by +0.017 (95% CI −0.009 to +0.045) and AUC by +0.016 (−0.003 to +0.038). Neither interval established an improvement.

A quotation must occur exactly once in its cited block. The folded check collapses whitespace. A strict review requires every raw quote to pass in the body or appendix. Gate 4 pools quotations across both rounds and checks truncation across all submitted requests.

| Cohort and round | Scored reviews | Quotes | Raw exact | Whitespace folded | Strict reviews |
| --- | ---: | ---: | ---: | ---: | ---: |
| A first read | 281 | 3,091 | 98.54% | 98.93% | 80.07% |
| A both reads | 357 | 3,927 | 98.57% | 98.96% | 80.11% |
| B first read | 222 | 2,442 | 98.65% | 99.06% | 81.53% |
| B both reads | 282 | 3,102 | 98.65% | 99.03% | 81.21% |

The 225 strict first reads in A gave ρ_mean 0.385 and AUC 0.645. An exact match establishes where the evidence appears. It leaves the interpretation open to review.

### Execution and cost

Of 1,060 registered requests, nine body reads were skipped after recognition in claim selection (six first reads and three repeats). They stayed in the enrolled denominators. All 1,051 submitted requests completed with **zero truncations** and no inputs over 272,000 tokens. Receipt-based charges totaled **$38.11737755** against a `$65` cap. Across submitted requests the provider response time was **9 s at P50 and 14 s at P90**, excluding upload and queue time. First-pass V-Smart costs in gate 5 include claims and body scoring. Sync is a conversion of the same usage to synchronous rates.

### Limits of the frozen reader

The following patterns describe cohort A. This test did not isolate their causal effects.

- **Score compression.** `importance` and `originality` tracked human means most closely (ρ 0.431 and 0.398), yet their most common scores accounted for 66.19% and 49.47% of papers. The IQR for importance was zero. `claim_support` varied the most (SD 0.951, nearly tied with experimental soundness at 0.950) despite weaker agreement (ρ 0.239). Equal weights therefore gave the more variable dimensions substantial influence over score differences.
- **Risk labels.** Across 281 first reads and four axes, none of 1,124 checks returned `none`. All observed distinctions came from severity or uncertainty.
- **Selective abstention.** Recognition removed 5/20 Oral papers (25%) from first-read Arm B scores, two during claim selection and three during body scoring. Only 15 Oral papers remained for within-acceptance comparisons.
- **One short scoring pass.** The reader reported seven scores, an overall judgment and four risks in a single response averaging 1,361 output tokens across the 294 first-round body requests, including abstentions. That design leaves little space to test competing explanations or reconcile conflicting evidence. The study did not establish that longer output would improve ranking.

## Offline tests and reproduction

Run from the repository root with the local Python environment. Historical package names predate the rename to `prebuttal`. For Stage 0, expose the original v1.2.0 reader from local Git objects in a temporary directory. The cached research dependencies include NumPy, PyArrow and the tokenizer. Later stages also use their pinned historical source from local Git objects.

```sh
legacy=$(mktemp -d)
git archive v1.2.0 publication_review | tar -x -C "$legacy"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$legacy:$PWD/local/reliability-audit-v1/deps:$PWD/local/history-expand/h5lib${PYTHONPATH:+:$PYTHONPATH}"
py=.venv/bin/python
```

The complete run requires the matching private snapshots. A public checkout alone cannot reproduce the study or run every integration test. With those snapshots available, run the product tests and all nine full-text suites together.

```sh
$py -B -m pytest -q -p no:cacheprovider tests/ evaluation/fulltext_ruler/
```

| Stage | Offline test, relative to `evaluation/fulltext_ruler/` | Offline reproduction from the repository root |
| --- | --- | --- |
| 0 | `test_stage0.py` | `bash evaluation/fulltext_ruler/run.sh` |
| 1A | `test_stage1.py` | `$py -B -m evaluation.fulltext_ruler.stage1 replay` |
| 1B | `test_stage1b.py` | `$py -B -m evaluation.fulltext_ruler.stage1b evaluate`, then `$py -B -m evaluation.fulltext_ruler.stage1b report` |
| 2A | `stage2/test_stage2a.py` | `$py -B -m evaluation.fulltext_ruler.stage2.run replay` |
| 2B | `stage2/test_stage2b.py` | `$py -B -m evaluation.fulltext_ruler.stage2.review evaluate` |
| 2C | `stage2/test_stage2c.py` | `$py -B -m evaluation.fulltext_ruler.stage2.depth evaluate` |
| 3A | [stage3/test_stage3a.py](stage3/test_stage3a.py) | `$py -B -m evaluation.fulltext_ruler.stage3 verify` |
| 3A-v2 | [stage3/v2/test_vault.py](stage3/v2/test_vault.py) | `$py -B -c 'from evaluation.fulltext_ruler.stage3.v2.measure import get, reference; assert reference(get("private/ratings.json")) == get("human.json")'` |
| 3B | [stage3/exam/test_exam.py](stage3/exam/test_exam.py) | `$py -B -m evaluation.fulltext_ruler.stage3.exam.finalize --verify` |

Pass any test file to pytest using the directory prefix `evaluation/fulltext_ruler/`. The Stage 3 commands above verify the original registration and cost scenarios, reproduce the human references, and check the sealed results against saved receipts. They make no model requests. Keep the archived source bytes intact for the integrity checks.

Earlier reproduction commands use the matching private snapshot under `local/fulltext-ruler-stage*/`. Run them on a working copy because they write derived evaluations, audits or reports. The case selections are in `local/archive-research-pr1/inputs/`. For one auxiliary Stage 0 engineering comparison, only the original before-view could be matched to a surviving raw report. The other three views replay their frozen Stage 0 measurements. The archived charges and scoring tables come from the original receipts and evaluations.
