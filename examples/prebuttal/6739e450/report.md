# Manuscript review

Manuscript 6739e450 · Schema v1.0.0 · Full manuscript

**Introduction score 8.5 / 16**

Higher than 60.6% of accepted papers (154/254, with 32 tied).

This comparison shows where the introduction ranks among accepted papers. It cannot predict acceptance.

## Central claim

> In Gaussian process local Bayesian optimization, directly choosing the direction with the highest posterior probability of descent improved performance on the synthetic and real functions tested. The comparison method first reduces gradient uncertainty and then steps along the expected gradient.

## What to check first

No high-risk findings. Review 3 minor issues.

Minor issue (3) · External detail (1) · No clear gap (1)

1. [All three ablations use tasks where the complete method beats GIBO. What role does each component play when the method trails?](#risk-robustness-1) Minor issue · Robustness and ablations
2. [Does uniqueness of the most probable descent direction require a nonzero gradient mean?](#risk-rigor-1) Minor issue · Rigor of the argument or design
3. [The blue curve trails several baselines late in the 33D Hopper plot. Does the introduction restrict the comparison to specific tasks and budgets?](#risk-promise_match-1) Minor issue · Evidence for the stated claims

Check each suggestion against the cited passage. A verbatim quote can still leave the interpretation open.

<details><summary>Introduction scores and reference means</summary>

| Reference group | Papers | Advance | Mechanism | Evidence | Impact | Total |
|---|---|---|---|---|---|---|
| This paper | 1 | 2 | 2.5 | 2 | 2 | 8.5 |
| Accepted | 254 | 2.20 | 1.87 | 1.81 | 1.98 | 7.86 |
| Rejected | 78 | 1.88 | 1.62 | 1.42 | 1.86 | 6.78 |
| CCF-A | 27 | 2.15 | 2.09 | 2.06 | 1.94 | 8.24 |
| CCF-B | 29 | 2.19 | 1.90 | 1.55 | 2.07 | 7.71 |
| CCF-C | 29 | 2.02 | 1.93 | 1.31 | 1.93 | 7.19 |
| Outside CCF | 28 | 1.62 | 1.50 | 1.14 | 1.89 | 6.16 |

</details>

## Revising the introduction

<a id="intro-advance"></a>

### ① Advance over prior work 2 / 4

0.20 below the accepted mean

**Main concern** The closed form identifies the direction most likely to descend. The introduction does not establish that it removes an input or fundamental cost that earlier local optimizers required under comparable conditions.

**Suggested revision** Use the same observations to show how the prior method picks a direction, which criterion replaces it, and under which posterior the direction changes.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | The introduction merely asserts novelty or contradicts its own claim of a new capability. |
| 1 | The change is clear, but the closest relevant method or a comparison under matched conditions is missing. |
| 2 \(this paper\) | The introduction explains a specific change from related work under comparable conditions. Routine refinements, component swaps and local gains in performance or efficiency reach at most this level. |
| 3 | The passages identify prior work, a hard requirement or fundamental cost it faced \(or a task it could not perform\), and a comparable result that removes the requirement or cost or achieves that task. A new internal step or better speed or accuracy alone is insufficient. |
| 4 | The passages identify a common limit of a class of approaches, the conditions and matched results. Crossing that limit enables a previously infeasible class of capabilities, overturns a general conclusion or changes feasibility by an order of magnitude. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0007** \[13\], where a Gaussian process \(GP\) is used to model the objective function, and observations are designed to alternate between minimizing the uncertainty in the gradient of the objective at a given location, then moving in the direction of the expected gradient.

> **I0010** Further and perhaps surprisingly, the expected gradient is not necessarily the direction maximizing the probability of descent - in fact, these directions can be nearly orthogonal.

> **I0014** To this end, we derive a closed-form solution for the direction of most likely descent at a given location in the input space under a GP belief about the objective function.

> **I0017** We demonstrate empirically that, across many synthetic and real-world functions, our method outperforms the aforementioned prior realization of this framework and is competitive against other, significantly more complicated baselines.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-mechanism"></a>

### ② How the mechanism works 2.5 / 4

0.63 above the accepted mean

**Main concern** Equal gradient uncertainty can imply different probabilities of descent. The introduction lacks a control isolating whether targeting descent probability caused the performance gain.

**Suggested revision** Describe direction selection and the choice of the next observation separately. Specify the quantity each changes.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | It names a component, goal or slogan, or the stated effect runs counter to the claim. |
| 1 | The change and expected effect are clear, but the key link between them is missing. |
| 2 | The explanation connects the old limitation, the change and its expected effect. A coherent account of a conventional mechanism suffices. |
| 2.5 \(this paper\) | The passages meet level 2 and go further, with one specific requirement left for level 3. |
| 3 | The passages explain how the limitation arises, what changed and the effect. They also explain how this avoids a specific central trade-off or give a control that distinguishes the mechanism from a concrete alternative. |
| 4 | The level 3 account also explains a departure from conventional expectations. A discriminating result, necessity argument or counterexample shows why this particular step determines the outcome. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0007** \[13\], where a Gaussian process \(GP\) is used to model the objective function, and observations are designed to alternate between minimizing the uncertainty in the gradient of the objective at a given location, then moving in the direction of the expected gradient.

> **I0009** Specifically, it turns out that beliefs about the gradient with identical uncertainty may nonetheless have different probabilities of descent along the expected gradient.

> **I0010** Further and perhaps surprisingly, the expected gradient is not necessarily the direction maximizing the probability of descent - in fact, these directions can be nearly orthogonal.

> **I0012** With this insight, we propose a scheme for local Bayesian optimization that alternates between identifying the direction of most likely descent, then moving in that direction.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-support"></a>

### ③ Evidence for the claim 2 / 4

0.19 above the accepted mean

**Main concern** The introduction compares synthetic and real functions but leaves the range of functions, evaluation budget and noise unspecified. It also leaves open when an upper bound on one-step descent probability predicts actual local optimization performance.

**Suggested revision** Tie each gain to a task and query budget. Identify at least one case in which the curve trails a baseline.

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

> **I0007** \[13\], where a Gaussian process \(GP\) is used to model the objective function, and observations are designed to alternate between minimizing the uncertainty in the gradient of the objective at a given location, then moving in the direction of the expected gradient.

> **I0014** To this end, we derive a closed-form solution for the direction of most likely descent at a given location in the input space under a GP belief about the objective function.

> **I0015** We then design a corresponding closed-form acquisition function that optimizes \(an upper bound of\) the one-step maximum descent probability.

> **I0017** We demonstrate empirically that, across many synthetic and real-world functions, our method outperforms the aforementioned prior realization of this framework and is competitive against other, significantly more complicated baselines.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-leverage"></a>

### ④ Significance and impact 2 / 4

0.02 above the accepted mean

**Main concern** The introduction names several costly black-box optimization tasks. Relative performance on the test functions leaves open which previously infeasible downstream tasks become feasible and under what conditions.

**Suggested revision** Identify the expensive objectives constrained by the query budget and the evaluations saved on each task.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | It claims importance, priority or a record score without identifying who faces which constraint. |
| 1 | A concrete difficulty is clear. The affected users, the consequences or how the improvement reaches users remain uncertain. |
| 2 \(this paper\) | The introduction connects a specific problem, the people affected and a direct benefit within this task, implementation or a narrow range of conditions. |
| 3 | The passages identify distinct problems or users facing the same recurring bottleneck and give a verifiable downstream result or a precise general condition guaranteeing a capability. Lists of uses, expected benefits or better scores on the same task are insufficient. |
| 4 | In addition to level 3, the passages specify meaningful downstream work the old constraint prevented and why or when it becomes feasible. They also show success in a substantially different setting or a bounded guarantee that transfers across a class of problems. Field size or the magnitude of a gain alone is insufficient. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0001** The optimization of expensive-to-evaluate, high-dimensional black-box functions is ubiquitous in machine learning, science, engineering, and beyond; examples range from hyperparameter tuning \[16\] and policy search in reinforcement learning \[2, 6\], to configuring physics simulations \[10\].

> **I0002** High-dimensional global optimization faces an inherent difficulty stemming from the curse of dimensionality, as a thorough exploration of the search space becomes exponentially more expensive.

> **I0003** It is more feasible to seek to locally optimize these high-dimensional objective functions, as we can then sidestep this inherent burden.

> **I0017** We demonstrate empirically that, across many synthetic and real-world functions, our method outperforms the aforementioned prior realization of this framework and is competitive against other, significantly more complicated baselines.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="body-heading"></a>

## Body review checklist

<details><summary>Introduction claims checked against the body (3)</summary>

<a id="target-1"></a>

① The posterior expected gradient need not align with the direction that maximizes the probability of descent; the two directions can be nearly orthogonal.

> **A004** the expected gradient is not necessarily the direction maximizing the probability of descent

I = Introduction · B = Body · A = Archived introduction

<a id="target-2"></a>

② The proposed optimizer has a closed-form direction of most likely descent and a closed-form acquisition function that optimizes an upper bound on the one-step maximum descent probability.

> **A005** a corresponding closed-form acquisition function that optimizes \(an upper bound of\) the one-step maximum descent probability

I = Introduction · B = Body · A = Archived introduction

<a id="target-3"></a>

③ The method outperforms the prior local Bayesian optimizer and is competitive with more complicated baselines.

> **A005** our method outperforms the aforementioned prior realization of this framework

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="risk-robustness-1"></a>

### All three ablations use tasks where the complete method beats GIBO. What role does each component play when the method trails?

Minor issue (clarify the text or correct a typo) · Robustness and ablations

**What to check** State the task selection rule. Repeat the ablation on a task where the method trails, or limit the conclusions to tasks where it leads.

> **B0117** on three tasks that MPD outperforms GIBO

I = Introduction · B = Body · A = Archived introduction

<a id="risk-rigor-1"></a>

### Does uniqueness of the most probable descent direction require a nonzero gradient mean?

Minor issue (clarify the text or correct a typo) · Rigor of the argument or design

**What to check** State the mean and covariance conditions next to the proposition. Address tied directions at zero mean separately.

> **B0045** the unique \(up to scaling\) most likely descent direction

I = Introduction · B = Body · A = Archived introduction

<a id="risk-promise_match-1"></a>

### The blue curve trails several baselines late in the 33D Hopper plot. Does the introduction restrict the comparison to specific tasks and budgets?

Minor issue (clarify the text or correct a typo) · Evidence for the stated claims

**What to check** Report early query gains and final returns separately. Use Hopper to illustrate the limits of the advantage.

> **B0105 · Original figure 579926d31fa8** 33D Hopper

I = Introduction · B = Body · A = Archived introduction

<a id="risk-comparators_cost-2"></a>

### Fair comparisons and hidden costs

Details outside the main text · Fair comparisons and hidden costs

The paper directs readers to supplementary code, data and instructions. The main text alone leaves part of the tuning process unverifiable.

**What to check** Name the supplementary files and parameter table. Report the tuning budget and per-query cost for each method.

> **B0154** instructions needed to reproduce the main experimental results \(either in the supplemental material or as a URL\)?

I = Introduction · B = Body · A = Archived introduction

<details><summary>Checked with no clear gap (1)</summary>

<a id="risk-comparators_cost-1"></a>

<details><summary>Did all algorithms repeat runs from the same starting points?</summary>

No clear gap · Fair comparisons and hidden costs

The text explicitly reports shared starting points and ten repetitions.

**What to check** Keep this detail and refer to the paragraph in the caption of the main comparison table.

> **B0098** we run each algorithm ten times from the same set of starting points

I = Introduction · B = Body · A = Archived introduction

</details>

</details>

<details><summary>Technical audit and receipts</summary>

Manuscript 6739e450e2e711dd08d124c8

| Scope | Anonymity | Completeness |
|---|---|---|
| Introduction | Verified archive checks and provenance | Verified archive checks and provenance |
| Body | Verified archive checks and provenance | Verified archive checks and provenance |

Introduction — The archived anonymous manuscript passed the original input checks.

Introduction — This example translates the original scores and reservations and the editor-prepared revision advice and review questions into English.

Body — The corresponding paper and figures passed the archive checks.

Body — The review uses the original body block IDs.

Body — Exact quotation matches and judgment accuracy are assessed separately.

Verified 23 text citations and 1 figure citations by block and file hash. Failed checks — 0. Each use of a passage counts separately.

Each row shows the original receipt. The total includes only new usage and charges for this run.

| Stage | Source | Model | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| Introduction | Archived receipt · Batch | gpt-6.2-sol / medium | 4299 \(cache reads 3729, writes 567\) | 1201 | <span title="$0.0069032">&lt;$0.01</span> |
| Claim selection | Archived receipt · Batch | gpt-6.2-sol / medium | 983 \(cache reads 0, writes 0\) | 468 | <span title="$0.003323">&lt;$0.01</span> |
| Body review | Archived receipt · Batch | gpt-6.2-sol / medium | 16935 \(cache reads 1658, writes 15274\) | 1802 | <span title="$0.0281884">$0.03</span> |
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
