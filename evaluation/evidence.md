# Evidence for the scores

The introduction score helps authors locate writing and evidence gaps. The studies below used earlier readers and prompts. The English introduction scorer (`en-v1`) has no paired validation against the previous product (`v1-author`) or frozen V1. Historical repeatability results apply only to the tested instructions. [Pending agreement study](https://github.com/HaloWorld/prebuttal/issues/33) The experimental full-text score has a different scale, reader protocol and development population. The tables below identify the population behind each comparison. [Evaluation methodology](methodology.md)

## Four independent introduction reads

Frozen V1 scores the advance over the closest prior work, the mechanism that addresses a limitation, the fit between the claim and its evidence, and the importance and impact of the advance. Each ranges from 0 to 4 in half-point steps. A half point requires an explanation of what exceeds the lower grade and what is still missing for the higher grade. A support score needs a citation for scope. Scores of 2 or above also need one for the result.

In v1.2.0 at least three of four independent reads must be valid. The total is the mean of their equal-weight four-dimension sums, out of 16. The read closest to the four dimension means supplies the default claim, quotes and advice. A tie selects the earlier round. [English scoring standard](../prebuttal/rubric.en.md) · [Frozen V1 protocol](README.md#scoring-standard-and-frozen-protocol)

### Independent confirmation on 200 manuscripts

Two separate groups of four reads, A and B, scored each of 200 anonymous initial conference submissions. Group A returned scores for 182 papers, group B for 177, and both groups for 176. This historical introduction study used a separate cohort from the full-text confirmation below.

| Measurement | Result |
| --- | --- |
| Single-paper 95% error half-width | 1.09 points for one read, 0.47 for a four-read mean |
| Absolute difference of at least one point | 26.2% for single reads, 1.7% for independent four-read means |
| Revision category changed between A and B | 25/176 (14.2%, 95% interval 9.3%–19.3%) |
| Same-edition accept vs reject | AUC 0.644 (95% interval 0.509–0.769) |
| Same-edition Oral vs Poster | AUC 0.430 |
| Agreement with early human mean ratings | Within-edition Pearson −0.011 and Spearman −0.014 (Spearman 95% interval −0.160 to 0.136) |

A dimension raises a boundary flag when it straddles 2 or its valid scores span at least 1 point. About half the papers in each group triggered at least one flag. The revision category records whether zero, one or at least two dimension means fall below 2. Read the representative passages before acting on a flag. The accept–reject interval lay above chance, while the Oral–Poster comparison and agreement with human means did not support finer ranking. Strong experiments, valid derivations and external novelty require evidence beyond the introduction. [Confirmation protocol and analysis](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/heldout_k4_confirmation/README.md)

### What citation verification establishes

The audit counts selections checked per read, including failed reads. A passage ID distinguishes identical whole introduction passages. For support, scope and result numbers refer to positions within that read’s selected passages. A half-point explanation can contain one to three sentences and up to 600 characters. The historical V1 results above use the original verification protocol.

Once text is screened, a quoted span must match the indicated block. A whole introduction block may include `[URL]` or `[redacted]` if substantive text remains. A claim quotation with a complete marker needs a unique match and at least six visible Han characters or three visible words totaling at least twelve letters. Body quotes must avoid these markers.

For a body quotation, a wrapped line can be restored from a unique match. An ambiguous quotation can be extended with adjacent words in its own block. These local repairs preserve the original text and offsets. If verification still fails, the audit identifies the passage and reason. A missing assessment leaves the corresponding claim unresolved.

A successful check establishes where the words occur. Read them in context to judge what they establish. For example, an author who reports two quiet rooms has supplied no evidence about noisy rooms, even if a reader cites the correct paragraph.

## Historical tier discrimination

Benchmark V1 asks whether two papers from different tiers of the same edition are ordered correctly. A correct order earns 1 and a tie earns 0.5. Each row uses the papers valid for all three readers. The ICLR row retains the cohort label from the Chinese v1.2.0 report (252 papers).

| Edition and common sample | Four-dimension rubric | Direct introduction read | Early human reviews |
| --- | ---: | ---: | ---: |
| ICLR 2026，252 篇 | 60.8% | 66.0% | 82.3% |
| NeurIPS 2021, 67 papers | 67.4% | 65.1% | 84.0% |

At ICLR the rubric minus the direct read was −5.2 percentage points (95% interval −12.2 to +1.7). The corresponding NeurIPS interval also crossed zero. These results do not establish parity with direct reading. Human reviewers could read the full paper and contributed to the decisions. The historical benchmark used Astra at high reasoning effort. The product uses Sol at medium effort. These pairwise rates describe the registered reader and population and do not give an individual paper an acceptance probability. [Benchmark V1 results and original answers](benchmark_v1/reports/reviewer_criteria/formal/report.md)

## Checks on the product reader

On 111 common, valid, anonymous historical manuscripts, there were 420 comparable within-edition accept–reject pairs. The Sol reader ordered 72.3% correctly with the numbered four-part introduction rubric, 71.2% with a direct full-text read, 66.9% with a direct introduction read and 65.4% with the sum of four body-risk axes. The endpoint here is the accept–reject decision. The preceding table uses presentation tiers.

On a separate sample, an independent model judged 174/192 introduction assessments and 170/191 body-risk findings to be supported by the cited passage. An exact string match identifies the evidence. Whether that evidence warrants the interpretation requires a separate judgment. The Chinese revision advice in the three display examples was edited from verified original answers. [Frozen product validation data](../prebuttal/standards/v1/validation.json)

## Reference groups in the report

The historical product-reader reference comprises 254 accepted papers and 78 rejected papers, each scored once. Among accepted papers the 90th percentile of these single reads was 9.5/16. The overview counts historical totals strictly below the current mean. Averages of 9.125, 9.25, 9.375 and 9.5 all have 211 historical totals below them. Only 9.5 has exact matches (19). The other three fall between half-point steps. The report uses the unrounded score for this comparison and shows only observed matches.

These counts describe the historical sample. Estimating a percentile for a mean would require a reference distribution with the same repeated reads and validity rules. The historical four-read confirmation above used a separate cohort.

A second development reference submitted 30 published papers in each of four CCF categories. A, B, C and outside the list had 27, 29, 29 and 28 valid papers, respectively. Venue, year, availability, reader settings and missing scores all affect these distributions. [Reference calibration and replay](README.md#reference-calibration)

Body checks independently report risks and conditions to verify. The report records missing bodies, attachments or receipts and the reason. Locations refer to the extracted, anonymized and numbered text. Authors should check the interpretation, derivation and experimental conclusion against the paper.

## Full-text development and independent confirmation

**Development.** Stage 1B Arm B scored 99/100 ICLR 2023 papers in one carrier format. Its seven-dimension mean had ρ_mean 0.335, ρ_one 0.212 and accept–reject AUC 0.676. On that cohort the human split-half and pairwise references were 0.222 and 0.143, and single-human AUC was 0.746. Agreement on the separate native-PDF companion was much lower (16/17 scored, ρ_mean −0.089). [Development comparisons](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/fulltext_ruler/README.md#main-cohort-comparison)

**Independent test.** Stage 3A inspected 600 published papers sampled by CCF tier across 540 conference editions. There were no rejections or early human ratings, so scoring stopped before any model call. Stage 3A-v2 enrolled 300 independent ICLR 2025 submissions with pre-review arXiv v1 PDFs and at least two early ratings each. The primary comparison grouped 60 post-review withdrawals with 120 rejections against 120 accepts.

Stage 3B tested the frozen Arm B mean against one introduction-only V1 read with reservations generated before scores. Arm B scored 281 papers and V1 scored 246. On the 243 papers both scored, **Δρ_mean was +0.230** (95% CI +0.087 to +0.373) and **ΔAUC was +0.138** (+0.052 to +0.223). Both intervals exclude zero. This comparison concerns the single-read control. The released product averages multiple reads.

| Primary cohort | Arm B | Promotion requirement | Same-cohort human reference |
| --- | ---: | ---: | --- |
| Agreement with the human mean, ρ_mean | 0.405 | Paired improvement tested in gate 1 | 0.516 split-half |
| Agreement with one reviewer, ρ_one | 0.328 | ≥0.378 | 0.444 between reviewers |
| Accept vs reject or withdrawal, AUC | 0.673 | ≥0.720 | 0.837 for one reviewer |

**Stage 3B failed one of five gates.** The paired improvement, repeatability, quotation and cost requirements were met. Both measures in the human-reference gate fell short. Excluding withdrawals gave the same verdict on 240 papers (ρ_one 0.280, AUC 0.643). The study is archived as a negative result. The 300 papers are retired from tuning and future confirmation. [Gates, missing-score bounds, paired intervals and costs](https://github.com/HaloWorld/prebuttal/blob/63dcbbbdb2cb3d93881a9617f1235e24d82da567/evaluation/fulltext_ruler/README.md#stage-3b-independent-confirmation)
