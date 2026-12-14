# Manuscript review

Manuscript cebdba6c · Schema v1.0.0 · Full manuscript

**Introduction score 6.5 / 16**

Higher than 13.8% of accepted papers (35/254, with 12 tied).

This comparison shows where the introduction ranks among accepted papers. It cannot predict acceptance.

## Central claim

> Near convergence, training deep ReLU networks by mini-batch SGD with weight decay biases the weight matrices toward low rank. Smaller batches tend to produce lower ranks.

## What to check first

Check the high-risk findings first (1).

High risk (1) · Minor issue (3)

1. [Does weight movement between epochs establish persistent mini-batch noise at fixed weights?](#risk-promise_match-1) High risk · Evidence for the stated claims
2. [The introduction describes near-convergence conditions and how rank varies with batch size. It leaves open how stochastic updates and weight decay jointly produce the trend and which alternative explanations can be ruled out.](#intro-mechanism) Mechanism · Single read below level 2
3. [The result advances our understanding of training bias in nonlinear networks. The introduction leaves open whether low-rank bias improves generalization or enables previously infeasible downstream work.](#intro-leverage) Impact · Single read below level 2

[See all body issues (4)](#body-heading)

Check each suggestion against the cited passage. A verbatim quote can still leave the interpretation open.

<details><summary>Introduction scores and reference means</summary>

| Reference group | Papers | Advance | Mechanism | Evidence | Impact | Total |
|---|---|---|---|---|---|---|
| This paper | 1 | 2.5 | 1 | 2 | 1 | 6.5 |
| Accepted | 254 | 2.20 | 1.87 | 1.81 | 1.98 | 7.86 |
| Rejected | 78 | 1.88 | 1.62 | 1.42 | 1.86 | 6.78 |
| CCF-A | 27 | 2.15 | 2.09 | 2.06 | 1.94 | 8.24 |
| CCF-B | 29 | 2.19 | 1.90 | 1.55 | 2.07 | 7.71 |
| CCF-C | 29 | 2.02 | 1.93 | 1.31 | 1.93 | 7.19 |
| Outside CCF | 28 | 1.62 | 1.50 | 1.14 | 1.89 | 6.16 |

</details>

## Revising the introduction

<a id="intro-advance"></a>

### ① Advance over prior work 2.5 / 4

0.30 above the accepted mean

**Main concern** The analysis extends from the top linear layers to all layers. The new result uses SGD with weight decay while the earlier one uses unregularized gradient flow. A direct comparison under matching conditions is missing.

**Suggested revision** Compare the cases covered by the top-layer and all-layer results side by side. State the training conditions needed to compare them.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | The introduction merely asserts novelty or contradicts its own claim of a new capability. |
| 1 | The change is clear, but the closest relevant method or a comparison under matched conditions is missing. |
| 2 | The introduction explains a specific change from related work under comparable conditions. Routine refinements, component swaps and local gains in performance or efficiency reach at most this level. |
| 2.5 \(this paper\) | The passages meet level 2 and go further, with one specific requirement left for level 3. |
| 3 | The passages identify prior work, a hard requirement or fundamental cost it faced \(or a task it could not perform\), and a comparable result that removes the requirement or cost or achieves that task. A new internal step or better speed or accuracy alone is insufficient. |
| 4 | The passages identify a common limit of a class of approaches, the conditions and matched results. Crossing that limit enables a previously infeasible class of capabilities, overturns a general conclusion or changes feasibility by an order of magnitude. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0047** A recent paper \(Le &amp; Jegelka, 2022\) analyzes low-rank bias in neural networks trained with GF \(without regularization\).

> **I0049** As a result, their analysis is only applicable under very specific conditions, such as when the data is linearly separable, and their low-rank analysis is limited to a set of linear layers aggregated at the top of the trained network.

> **I0046** It is not directly related to the mechanism described in this paper, which applies to all layers in the network but only in the presence of regularization and SGD unlike \(Timor et al., 2022\).

> **I0015** 1, we demonstrate that training neural networks with mini-batch SGD and weight decay results in a low-rank bias in their weight matrices.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-mechanism"></a>

### ② How the mechanism works 1 / 4

**Below level 2** · 0.87 below the accepted mean

**Main concern** The introduction describes near-convergence conditions and how rank varies with batch size. It leaves open how stochastic updates and weight decay jointly produce the trend and which alternative explanations can be ruled out.

**Suggested revision** Identify the intermediate step behind the small-batch bias. State which gradient quantity changes and how it enters the weight approximation bound.

For ②, explain how the evaluation distinguishes competing explanations, which assumptions the theorem needs, or how the observations rule out confounders. Avoid inventing a mechanism to raise the score.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | It names a component, goal or slogan, or the stated effect runs counter to the claim. |
| 1 \(this paper\) | The change and expected effect are clear, but the key link between them is missing. |
| 2 | The explanation connects the old limitation, the change and its expected effect. A coherent account of a conventional mechanism suffices. |
| 3 | The passages explain how the limitation arises, what changed and the effect. They also explain how this avoids a specific central trade-off or give a control that distinguishes the mechanism from a concrete alternative. |
| 4 | The level 3 account also explains a departure from conventional expectations. A discriminating result, necessity argument or counterexample shows why this particular step determines the outcome. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0010** This setting considers the case where SGD reaches a point in training where the expected update is small in comparison to the actual weights’ norm.

> **I0011** Our analysis is fairly generic: we consider deep ReLU networks trained with mini- batch SGD for minimizing a differentiable loss function with L2 regularization \(i.e., weight decay\).

> **I0015** 1, we demonstrate that training neural networks with mini-batch SGD and weight decay results in a low-rank bias in their weight matrices.

> **I0016** We theoretically demonstrate that when train- ing with smaller batch sizes, the rank of the learned matrices tends to decrease.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-support"></a>

### ③ Evidence for the claim 2 / 4

0.19 above the accepted mean

**Main concern** The introduction announces a conditional theorem and empirical checks across architectures. It lacks a precise definition of the downward rank trend and a key control isolating the effect of batch size.

**Suggested revision** Define numerical rank. Distinguish the approximation distance bounded by the theorem from the mean rank observed in experiments.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | There is no testable finding, or the result directly contradicts the central claim. |
| 1 | An observation, number or theorem is named. Missing details about the subject, comparison or conditions prevent a judgment about the claim. |
| 2 \(this paper\) | A result or proposition supports a routine conclusion in a bounded setting. The main comparison is clear, though controls or generalization remain limited. |
| 3 | The scope, matching comparison or proposition, and result are explicit. The passages also give a discriminating control for a major confounder, a clear limit on applicability or a counterexample that tests the central conclusion. |
| 4 | The explicit scope and limits match evidence that rules out the strongest alternative. This can be a discriminating control plus independent confirmation in a substantially different setting, or a result under explicit assumptions with a tight bound, necessary condition or counterexample. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0010** This setting considers the case where SGD reaches a point in training where the expected update is small in comparison to the actual weights’ norm.

> **I0011** Our analysis is fairly generic: we consider deep ReLU networks trained with mini- batch SGD for minimizing a differentiable loss function with L2 regularization \(i.e., weight decay\).

> **I0015** 1, we demonstrate that training neural networks with mini-batch SGD and weight decay results in a low-rank bias in their weight matrices.

> **I0016** We theoretically demonstrate that when train- ing with smaller batch sizes, the rank of the learned matrices tends to decrease.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-leverage"></a>

### ④ Significance and impact 1 / 4

**Below level 2** · 0.98 below the accepted mean

**Main concern** The result advances our understanding of training bias in nonlinear networks. The introduction leaves open whether low-rank bias improves generalization or enables previously infeasible downstream work.

**Suggested revision** Specify the training phenomenon the result explains. If generalization gains remain untested, limit the claim to training bias.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | It claims importance, priority or a record score without identifying who faces which constraint. |
| 1 \(this paper\) | A concrete difficulty is clear. The affected users, the consequences or how the improvement reaches users remain uncertain. |
| 2 | The introduction connects a specific problem, the people affected and a direct benefit within this task, implementation or a narrow range of conditions. |
| 3 | The passages identify distinct problems or users facing the same recurring bottleneck and give a verifiable downstream result or a precise general condition guaranteeing a capability. Lists of uses, expected benefits or better scores on the same task are insufficient. |
| 4 | In addition to level 3, the passages specify meaningful downstream work the old constraint prevented and why or when it becomes feasible. They also show success in a substantially different setting or a bounded guarantee that transfers across a class of problems. Field size or the magnitude of a gain alone is insufficient. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0026** A prominent thread in the recent literature revolves around characterizing the implicit regularization of gradient-based optimization in the belief that this is key to generalization in deep learning.

> **I0043** \(2022\) showed that for ReLU networks, GF generally does not minimize rank.

> **I0046** It is not directly related to the mechanism described in this paper, which applies to all layers in the network but only in the presence of regularization and SGD unlike \(Timor et al., 2022\).

> **I0015** 1, we demonstrate that training neural networks with mini-batch SGD and weight decay results in a low-rank bias in their weight matrices.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="body-heading"></a>

## Body review checklist

<details><summary>Introduction claims checked against the body (3)</summary>

<a id="target-1"></a>

① Near convergence, mini-batch SGD with weight decay biases learned weight matrices toward low rank.

> **A003** results in a low-rank bias in their weight matrices

I = Introduction · B = Body · A = Archived introduction

<a id="target-2"></a>

② Smaller mini-batches tend to produce lower-rank learned weight matrices; the introduction promises both a theoretical explanation and empirical validation.

> **A004** with smaller batch sizes, the rank of the learned matrices tends to decrease

I = Introduction · B = Body · A = Archived introduction

<a id="target-3"></a>

③ Mini-batch update noise can persist even when the expected update is near zero: the introduction claims persistence under specified conditions for convolutional networks and even asymptotically for fully connected networks with weight decay and a batch size below the dataset size.

> **A005** SGD noise must always be present, even asymptotically

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="risk-promise_match-1"></a>

### Does weight movement between epochs establish persistent mini-batch noise at fixed weights?

High risk (could undermine the central claim) · Evidence for the stated claims

If these quantities differ, the asymptotic noise claim lacks a direct measurement.

**What to check** Freeze the weights at one checkpoint and report the mean and variance of updates across batches. If the evidence covers only movement between epochs, limit the claim accordingly.

> **B0365** Figure 4: Convergence of MLP-5-2000 trained on CIFAR10. In \(a\) we plot the averaged distance between the weight matrices at epoch t and epoch t + 1

> **B0145** any convergence point of SGD corresponds to the zero function

I = Introduction · B = Body · A = Archived introduction

<a id="risk-robustness-1"></a>

### Several architectures show the low-rank trend. Did the noise experiments change architecture and batch size when they changed datasets?

Minor issue (clarify the text or correct a typo) · Robustness and ablations

**What to check** List which datasets and architectures each experiment crossed. State the limits of generalization beside the conclusion.

> **B0607** We repeated the experiment in Fig. 4 for training the models on

I = Introduction · B = Body · A = Archived introduction

<a id="risk-rigor-1"></a>

### The theorem bounds the distance from the weights to low-rank matrices. At what points during training do its assumptions yield a meaningful bound?

Minor issue (clarify the text or correct a typo) · Rigor of the argument or design

**What to check** State the near-convergence assumption after the theorem. Report a checkpoint’s gradient norm and corresponding distance, or narrow the empirical interpretation.

> **B0079** The following theorem provides an upper bound on the minimal distance between the network’s weight matrices and low-rank matrices.

I = Introduction · B = Body · A = Archived introduction

<a id="risk-comparators_cost-1"></a>

### Did fixing other hyperparameters and the number of epochs give different batch sizes different numbers of updates?

Minor issue (clarify the text or correct a typo) · Fair comparisons and hidden costs

**What to check** Report both epochs and update counts in the comparison table. Describe the training budget and training fit separately.

> **B0368** and leaving the other hyperparameters constant

> **B0608** in each setting to ensure that all models fit the training data perfectly

I = Introduction · B = Body · A = Archived introduction

<details><summary>Technical audit and receipts</summary>

Manuscript cebdba6ce62733ab532db9b9

| Scope | Anonymity | Completeness |
|---|---|---|
| Introduction | Verified archive checks and provenance | Verified archive checks and provenance |
| Body | Verified archive checks and provenance | Verified archive checks and provenance |

Introduction — The archived anonymous manuscript passed the original input checks.

Introduction — This example translates the original scores and reservations and the editor-prepared revision advice and review questions into English.

Body — The corresponding paper and figures passed the archive checks.

Body — The review uses the original body block IDs.

Body — Exact quotation matches and judgment accuracy are assessed separately.

Verified 25 text citations and 0 figure citations by block and file hash. Failed checks — 0. Each use of a passage counts separately.

Each row shows the original receipt. The total includes only new usage and charges for this run.

| Stage | Source | Model | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| Introduction | Archived receipt · Batch | gpt-6.2-sol / medium | 5093 \(cache reads 3729, writes 1361\) | 1317 | <span title="$0.0084757">&lt;$0.01</span> |
| Claim selection | Archived receipt · Batch | gpt-6.2-sol / medium | 1664 \(cache reads 0, writes 1661\) | 480 | <span title="$0.00447925">&lt;$0.01</span> |
| Body review | Archived receipt · Batch | gpt-6.2-sol / medium | 88160 \(cache reads 1658, writes 86499\) | 1993 | <span title="$0.11817465">$0.12</span> |
| New charges this run | — | — | 0 \(cache reads 0, writes 0\) | 0 | <span title="$0">$0.00</span> |

</details>

<details><summary>Rubric and evidence</summary>

### 1. What the review measures

The review examines the scientific claim in the introduction and the evidence in the body. Writing style and formatting do not affect the score.

**Introduction score \(0–16\)** All four dimensions assess the same central claim using only passages from the introduction.

- **① Advance** What can the authors do beyond the closest prior work?
- **② Mechanism** Why does this change address the earlier limitation?
- **③ Evidence** Do the reported results support the full scope of the claim?
- **④ Impact** Who faces this constraint, and what becomes possible when it is lifted?

Each read scores four equally weighted dimensions from 0 to 4 in half-point steps. A 2 marks a sound incremental advance. A 3 requires a substantial contribution backed by the cited passages. A 4 is reserved for rare breakthroughs. Four scores of 2 give 8/16. Accepted papers averaged 7.86/16.

Open “Scoring criteria \(0–4\)” under each recommendation to compare the evidence with the score levels. Half points require evidence beyond the lower level and one specific gap to the next level.

**Body review \(unscored\)** The four checks cover Robustness and ablations, Rigor of the argument or design, Fair comparisons and hidden costs, Evidence for the stated claims. Each finding includes a next step and one of four labels High risk / Minor issue / External detail / No clear gap.

### 2. How the review works

1. **Screen and number the text** By default, local processing removes front-page names and affiliations, acknowledgments and references, and masks email addresses and project links. The reader receives only screened blocks \(I for introduction, B for body\). If the reader recognizes the specific paper, it abstains and the read is marked missing.
2. **Score the introduction** gpt-6.2-sol uses medium reasoning and the frozen V1 rubric without seeing the body. For one central claim it records four reservations, then selects passages, explains each judgment and assigns a score. Claims of priority, SOTA labels and the number of benchmarks earn no credit on their own. From v1.2.0, at least three of four independent reads must be valid to report a mean. The read closest to the four dimension means supplies the quotations and advice. A warning marks scores that straddle 2 or span at least one point. Older reports retain their single-read scores.
3. **Check the body independently** A separate step extracts 1–3 claims from the introduction, each linked to a passage. The body reader checks the claims without seeing the introduction score.
4. **Verify the evidence** Each quotation must match a unique, verbatim span in a numbered block of the screened text. The report stores its character offsets. Only whole introduction excerpts with substantive text may include redaction markers. Claim and body quotations must avoid them. A joined line break can be restored only from a unique source match. Half points require a one-sentence explanation. Dimension ③ needs a citation for the claim scope and, for a score of 2 or above, a result citation. The program checks the format and excerpt IDs. Each withheld module includes a reason. If the introduction fails input checks, the body cannot be checked.

### 3. What the studies found

These historical results describe the original review instructions. The English response instructions have not been independently validated.

#### Ranking accepted and rejected submissions

**Introduction rubric accuracy of 72.3%** Each pair included an accepted and a rejected anonymous submission from the same edition of ICLR or NeurIPS. The same model scored 71.2% reading the full paper directly and 66.9% reading the introduction directly, both below the introduction rubric. Ranking the accepted paper higher earns one point, a tie earns half and chance averages 50%.

The retired body risk sum ranked 65.4% of pairs correctly. A holistic body score reached 67.1%, both below the introduction rubric. Body findings can include correctable typos. They guide revision and do not reduce the introduction score.

**How often each method ranked the accepted paper higher**

| Method | Pairs ranked correctly |
|---|---|
| Introduction rubric | 72.3% |
| Direct full-paper score | 71.2% |
| Direct introduction score | 66.9% |
| Body risk sum \(retired\) | 65.4% |
| Chance | 50% |

All four methods scored 111 anonymous manuscripts, yielding 420 accepted–rejected pairs from the same conference editions.

#### Comparing reference groups

With the same model, accepted papers averaged 7.86, above the 6.78 mean for rejected papers. For 2023–2025 published papers, the means decreased across tiers \(CCF-A 8.24 → CCF-B 7.71 → CCF-C 7.19 → Outside CCF 6.16\). All groups used the same introduction model and rubric. Counts and means include only complete four-dimension scores out of 16.

| Reference group | Scored papers | Mean total | Source |
|---|---|---|---|
| Accepted | 254 | 7.86 | Anonymous ICLR and NeurIPS submissions pooled from two blind evaluations. |
| Rejected | 78 | 6.78 | Anonymous ICLR and NeurIPS submissions pooled from two blind evaluations. |
| CCF-A | 27 | 8.24 | Introductions from papers published in 2023–2025. |
| CCF-B | 29 | 7.71 | Introductions from papers published in 2023–2025. |
| CCF-C | 29 | 7.19 | Introductions from papers published in 2023–2025. |
| Outside CCF | 28 | 6.16 | Introductions from papers published in 2023–2025. |

- **Percentiles and ties** The overview counts accepted papers strictly below your score and reports ties separately. Historical single-read scores use half-point steps. At the 90th percentile \(9.5/16\), 211 of 254 papers scored lower and 19 tied. A score of 9.5 therefore ranks higher than 83.1% of accepted papers.
- **CCF sample sizes** Each tier started with 30 papers. Means exclude recognized manuscripts and those with invalid text or unverifiable citations. These small, cross-disciplinary samples give only a rough comparison.

#### Checking whether citations support judgments

The program locates quotations in the source. An independent model separately checked whether the cited passages alone supported each sampled judgment.

**Share of judgments supported by the cited passages**

| Judgment | Supported by citations |
|---|---|
| Introduction scores | 90.6% |
| Body findings | 89.0% |
| Direct introduction score | 12.5% |

Supported judgments among those checked were 174/192 for individual introduction scores, 170/191 for body findings and 6/48 for direct introduction scores. The samples and denominators differ.

The passages supported 90.6% of introduction scores and 89.0% of body findings. The direct introduction score had 12.5% support. Roughly one in ten rubric scores and body findings lacked sufficient support. Expand the cited passages to check the reasoning yourself.

### 4. Limits and interpretation

- **Read the evidence even after averaging** On 200 held-out manuscripts, the estimated 95% error half-width fell from 1.09 points for one read to 0.47 for four. Differences of at least one point fell from 26.2% to 1.7%. About half of the papers triggered a warning. The three-way revision recommendation changed in 14.2% of paired four-read assessments.
- **Use the score to revise the introduction** On the held-out set, within-edition ranking accuracy was 64.4% for accepted versus rejected papers and 43.0% for Oral versus Poster. Correlation with early human ratings was −0.011. The introduction alone cannot establish experimental strength, proof validity or novelty against outside work.
- **Acceptance probabilities remain unknown** The introduction rubric ranked 72.3% of accepted–rejected pairs correctly. In a separate test of 252 anonymous ICLR 2026 submissions, gpt-6.2-astra used the same rubric and ranked Oral above Poster in 60.8% of pairs. The models and comparison groups differed. Neither study predicts the outcome for an individual paper.
- **Mechanism scores need context** Evaluations, resources and theory papers may score lower on ② because their contribution takes a different form. Review the specific concern before revising.
- **Verify high-risk findings** Notation errors and unclear wording can trigger a high-risk label. Use the cited passage and suggested check to decide whether the issue affects the central claim.

</details>
