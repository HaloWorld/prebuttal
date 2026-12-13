# Manuscript review

Manuscript 6a0e7009 · Schema v1.0.0 · Full manuscript

**Introduction score 10.5 / 16**

Higher than 95.7% of accepted papers (243/254, with 5 tied).

This comparison shows where the introduction ranks among accepted papers. It cannot predict acceptance.

## Central claim

> Some pushforwards of a standard Gaussian through a single-hidden-layer ReLU network resist learning by polynomial-time statistical query \(SQ\) algorithms in the worst case. This holds even with logarithmically many ReLUs per output coordinate and polynomially bounded weights.

## What to check first

Check the high-risk findings first (1).

High risk (1) · Minor issue (2) · External detail (2)

1. [Does duplicating output coordinates preserve the claimed Gaussian indistinguishability?](#risk-promise_match-1) High risk · Evidence for the stated claims
2. [For which noise scales and moment orders does separation persist after smoothing?](#risk-robustness-1) Minor issue · Robustness and ablations
3. [The diagonal factors in the rewrite of equation \(2\) may appear in reverse order. The text only establishes where the issue might arise.](#risk-rigor-1) Minor issue · Rigor of the argument or design

Check each suggestion against the cited passage. A verbatim quote can still leave the interpretation open.

<details><summary>Introduction scores and reference means</summary>

| Reference group | Papers | Advance | Mechanism | Evidence | Impact | Total |
|---|---|---|---|---|---|---|
| This paper | 1 | 3 | 2.5 | 3 | 2 | 10.5 |
| Accepted | 254 | 2.20 | 1.87 | 1.81 | 1.98 | 7.86 |
| Rejected | 78 | 1.88 | 1.62 | 1.42 | 1.86 | 6.78 |
| CCF-A | 27 | 2.15 | 2.09 | 2.06 | 1.94 | 8.24 |
| CCF-B | 29 | 2.19 | 1.90 | 1.55 | 2.07 | 7.71 |
| CCF-C | 29 | 2.02 | 1.93 | 1.31 | 1.93 | 7.19 |
| Outside CCF | 28 | 1.62 | 1.50 | 1.14 | 1.89 | 6.16 |

</details>

## Revising the introduction

<a id="intro-advance"></a>

### ① Advance over prior work 3 / 4

0.80 above the accepted mean

**Main concern** The introduction extends known hard SQ instances to smaller, shallower networks. It leaves open the depth and size at which hardness begins and whether the result extends beyond SQ algorithms.

**Suggested revision** Compare the two lower bounds side by side under matching input dimensions, network depths and weight constraints.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | The introduction merely asserts novelty or contradicts its own claim of a new capability. |
| 1 | The change is clear, but the closest relevant method or a comparison under matched conditions is missing. |
| 2 | The introduction explains a specific change from related work under comparable conditions. Routine refinements, component swaps and local gains in performance or efficiency reach at most this level. |
| 3 \(this paper\) | The passages identify prior work, a hard requirement or fundamental cost it faced \(or a task it could not perform\), and a comparable result that removes the requirement or cost or achieves that task. A new internal step or better speed or accuracy alone is insufficient. |
| 4 | The passages identify a common limit of a class of approaches, the conditions and matched results. Crossing that limit enables a previously infeasible class of capabilities, overturns a general conclusion or changes feasibility by an order of magnitude. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0081** When $x$ is Gaussian, the aforementioned work of \[CGKM22\] derives hardness for learning two-hidden-layer networks with polynomial size for all SQ algorithms, as well as under cryptographic assumptions \(see also \[DV21\]\).

> **I0082** It is not hard to show \(see supplement\) that this lower bound immediately implies a lower bound for the unsupervised problem.

> **I0026** We show there is no polynomial-time statistical query \(SQ\) algorithm which can learn the distribution of $f\\left\( g\\right\)$ , when $g \\sim \\mathcal{N}\\left\( {0,\\mathrm{{Id}}}\\right\)$ and each output coordinate of $f$ is a one-hidden-layer neural networks of logarithmic hidden size.

> **I0034** - Any ${SQ}$ algorithm which can distinguish between ${D}\_{f}$ and $\\mathcal{N}\\left\( {0,\\mathrm{{Id}}}\\right\)$ with high probability for all $f \\in \\mathcal{F}$ requires ${d}^{\\omega \\left\( 1\\right\) }$ time and/or samples.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-mechanism"></a>

### ② How the mechanism works 2.5 / 4

0.63 above the accepted mean

**Main concern** The introduction describes reducing weights while preserving low-order moments. The cited passages leave a gap between one-dimensional moment matching and a high-dimensional hard instance that stays small.

**Suggested revision** After the moment-preserving construction, explain how the high-dimensional embedding satisfies the network size limit.

For ②, explain how the evaluation distinguishes competing explanations, which assumptions the theorem needs, or how the observations rule out confounders. Avoid inventing a mechanism to raise the score.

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

> **I0049** \[DKS17\] showed that if $D$ ’s moments match those of $\\mathcal{N}\\left\( {0,1}\\right\)$ up to some degree $m$ , then under mild conditions, any SQ algorithm for this task requires at least ${d}^{\\Omega \\left\( m\\right\) }$ queries \(Lemma 3.3\).

> **I0061** It is not hard to ensure the existence of such $f$ with essentially infinite weights \(Corollary 4.2 and Lemma 4.4\).

> **I0063** We design and analyze a certain ODE which defines a one-parameter family of perturbations to $f$ , such that the low-degree moments of the corresponding pushforwards remain unchanged over time.

> **I0064** By evolving along this family over an inverse-polynomial time scale, we obtain a network with polynomially bounded weights whose pushforward matches the low-degree moments of $\\mathcal{N}\\left\( {0,1}\\right\)$ .

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-support"></a>

### ③ Evidence for the claim 3 / 4

1.19 above the accepted mean

**Main concern** The result establishes a worst-case hard family in the SQ model. General computational intractability and a matching upper bound remain open.

**Suggested revision** Give the output dimensions and error conditions separately for the learning lower bound and Gaussian testing result. Cite the corresponding theorem numbers.

<details><summary>Scoring criteria (0–4)</summary>

| Level | Criteria |
|---|---|
| 0 | There is no testable finding, or the result directly contradicts the central claim. |
| 1 | An observation, number or theorem is named. Missing details about the subject, comparison or conditions prevent a judgment about the claim. |
| 2 | A result or proposition supports a routine conclusion in a bounded setting. The main comparison is clear, though controls or generalization remain limited. |
| 3 \(this paper\) | The scope, matching comparison or proposition, and result are explicit. The passages also give a discriminating control for a major confounder, a clear limit on applicability or a counterexample that tests the central conclusion. |
| 4 | The explicit scope and limits match evidence that rules out the strongest alternative. This can be a discriminating control plus independent confirmation in a substantially different setting, or a result under explicit assumptions with a tight bound, necessary condition or counterexample. |

Half points require evidence beyond the lower level and one specific gap to the next level.

</details>

<details><summary>Source passages</summary>

> **I0026** We show there is no polynomial-time statistical query \(SQ\) algorithm which can learn the distribution of $f\\left\( g\\right\)$ , when $g \\sim \\mathcal{N}\\left\( {0,\\mathrm{{Id}}}\\right\)$ and each output coordinate of $f$ is a one-hidden-layer neural networks of logarithmic hidden size.

> **I0032** - For all $f \\in \\mathcal{F},{\\mathrm{d}}\_{\\mathrm{{TV}}}\\left\( {\\mathcal{N}\\left\( {0,\\mathrm{{Id}}}\\right\) ,{D}\_{f}}\\right\) = \\Omega \\left\( 1\\right\) ,{}^{1}$

> **I0033** - Every output coordinate of $f$ is a sum of $O\\left\( {\\log d/\\log \\log d}\\right\)$ ReLUs, with poly\(d\)-bounded weights.

> **I0034** - Any ${SQ}$ algorithm which can distinguish between ${D}\_{f}$ and $\\mathcal{N}\\left\( {0,\\mathrm{{Id}}}\\right\)$ with high probability for all $f \\in \\mathcal{F}$ requires ${d}^{\\omega \\left\( 1\\right\) }$ time and/or samples.

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="intro-leverage"></a>

### ④ Significance and impact 2 / 4

0.02 above the accepted mean

**Main concern** The SQ obstruction persists even when the learner may output any approximating distribution. The introduction leaves its verifiable downstream implications across different tasks unclear.

**Suggested revision** Specify which SQ learners the lower bound rules out, including their tolerance and query budget.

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

> **I0009** The learner is given $n$ samples from $D$ , and their goal is to output the description of some distribution which is close to $D$ .

> **I0026** We show there is no polynomial-time statistical query \(SQ\) algorithm which can learn the distribution of $f\\left\( g\\right\)$ , when $g \\sim \\mathcal{N}\\left\( {0,\\mathrm{{Id}}}\\right\)$ and each output coordinate of $f$ is a one-hidden-layer neural networks of logarithmic hidden size.

> **I0036** Note this implies hardness even of improperly learning such pushforwards: not only is it hard to recover the parameters of the network or output a network close to the underlying distribution ${D}\_{f}$ , but it is hard to learn any distribution close

> **I0037** to ${D}\_{f}$ .

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="body-heading"></a>

## Body review checklist

<details><summary>Introduction claims checked against the body (3)</summary>

<a id="target-1"></a>

① There is a family of small, one-hidden-layer ReLU Gaussian pushforwards that are a constant total variation distance from a standard Gaussian, yet no efficient statistical query \(SQ\) algorithm can distinguish all members from that Gaussian.

> **A009** yet no efficient SQ algorithm can distinguish them from a Gaussian

I = Introduction · B = Body · A = Archived introduction

<a id="target-2"></a>

② The distinguishing lower bound also rules out efficient improper learning in the SQ model: allowing the learner to output a distribution outside the network class does not avoid the lower bound.

> **A010** this implies hardness even of improperly learning such pushforwards

I = Introduction · B = Body · A = Archived introduction

<a id="target-3"></a>

③ A finite-time ODE perturbation yields a ReLU network with polynomially bounded weights while preserving the low-degree moments of its Gaussian pushforward.

> **A016** the low-degree moments of the corresponding pushforwards remain unchanged over time

I = Introduction · B = Body · A = Archived introduction

</details>

<a id="risk-promise_match-1"></a>

### Does duplicating output coordinates preserve the claimed Gaussian indistinguishability?

High risk (could undermine the central claim) · Evidence for the stated claims

If increasing dimension this way changes the testing problem, the higher-dimensional claim needs a separate argument.

**What to check** State the learning lower bound and high-dimensional Gaussian testing result separately. Check the latter’s assumptions for the joint distribution after duplicating coordinates.

> **B0056** by a padding argument \(i.e. by duplicating output coordinates\)

I = Introduction · B = Body · A = Archived introduction

<a id="risk-robustness-1"></a>

### For which noise scales and moment orders does separation persist after smoothing?

Minor issue (clarify the text or correct a typo) · Robustness and ablations

**What to check** Include the dependence of the noise scale on the moment order in the bound. State the result for fixed noise scales separately.

> **B0132** we convolve a suitable scaling of the pushforward by a thin Gaussian

I = Introduction · B = Body · A = Archived introduction

<a id="risk-rigor-1"></a>

### Rigor of the argument or design

Minor issue (clarify the text or correct a typo) · Rigor of the argument or design

The diagonal factors in the rewrite of equation \(2\) may appear in reverse order. The text only establishes where the issue might arise.

**What to check** Substitute the simplified velocity expression back into the same constraint and check the initial condition. If the order is a typo, correct it and explain why the later bounds still hold.

> **B0107** Then \(2\) is equivalent to

I = Introduction · B = Body · A = Archived introduction

<a id="risk-rigor-2"></a>

### Rigor of the argument or design

Details outside the main text · Rigor of the argument or design

The argument for invertibility and continuity refers to a supplementary proof. The main text omits that step.

**What to check** Give the supplementary lemma number and state the assumptions needed to invoke it in the main text.

> **B0116** Fact 2.1, see supplement

I = Introduction · B = Body · A = Archived introduction

<a id="risk-comparators_cost-1"></a>

### Fair comparisons and hidden costs

Details outside the main text · Fair comparisons and hidden costs

The comparison to earlier two-hidden-layer results refers to the supplement for the transfer from a supervised to an unsupervised lower bound.

**What to check** Locate the reduction and compare network sizes and query tolerances for the two settings side by side.

> **B0030** \(see supplement\) that this lower bound immediately implies a lower bound for the unsupervised problem

I = Introduction · B = Body · A = Archived introduction

<details><summary>Technical audit and receipts</summary>

Manuscript 6a0e7009973d6159266fffd6

| Scope | Anonymity | Completeness |
|---|---|---|
| Introduction | Verified archive checks and provenance | Verified archive checks and provenance |
| Body | Verified archive checks and provenance | Verified archive checks and provenance |

Introduction — The archived anonymous manuscript passed the original input checks.

Introduction — This example translates the original scores and reservations and the editor-prepared revision advice and review questions into English.

Body — The corresponding paper and figures passed the archive checks.

Body — The review uses the original body block IDs.

Body — Exact quotation matches and judgment accuracy are assessed separately.

Verified 24 text citations and 0 figure citations by block and file hash. Failed checks — 0. Each use of a passage counts separately.

Each row shows the original receipt. The total includes only new usage and charges for this run.

| Stage | Source | Model | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| Introduction | Archived receipt · Batch | gpt-6.2-sol / medium | 7624 \(cache reads 3729, writes 3892\) | 1271 | <span title="$0.01140945">$0.01</span> |
| Claim selection | Archived receipt · Batch | gpt-6.2-sol / medium | 3978 \(cache reads 0, writes 3975\) | 491 | <span title="$0.00742675">&lt;$0.01</span> |
| Body review | Archived receipt · Batch | gpt-6.2-sol / medium | 24317 \(cache reads 1658, writes 22656\) | 2103 | <span title="$0.0389209">$0.04</span> |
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
