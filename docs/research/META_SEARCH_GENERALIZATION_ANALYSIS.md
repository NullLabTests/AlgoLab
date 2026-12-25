# Meta-Search Generalization Analysis — Why Protocol 243 Did Not Transfer in Protocol 244

- **Date:** 2026-12-25
- **Evidence:** sealed `protocol-242-v1`, `protocol-243-v1`,
  `protocol-244-v1` bundles and frozen specifications
  `spec/research/242_META_SEARCH_CORRECTED_PROMOTION.md`,
  `spec/research/243_META_SEARCH_CONFIRMATORY.md`,
  `spec/research/244_META_SEARCH_REAL_WORKLOAD_TRANSFER.md`.
- **Status:** post-hoc causal analysis of existing evidence; **no new
  confirmatory claim**. Protocol 244 remains a negative transfer result.

## 1. Observed evidence

| Experiment | Substrate / design | Result |
|---|---|---|
| 242 screen | Toy substrate, 8 trials/family, budget 40, 8 episodes, BH over 3 arms | `evolved` primary Δ=+0.020833/credit (95% CI low +0.003819, raw p=0.0465, BH q=0.0907), held-out Δ=+0.022778; **not promoted** (q>0.05) |
| 243 confirmatory | Same frozen `evolved` policy, fresh seeds, 24 trials/family, 8 episodes, budget 40 | Baseline mean 0.013542 vs evolved 0.032261 discoveries/credit; Δ=+0.018720 (CI +0.010324…+0.027454, p=q=0.000500, d=1.013); held-out gamma Δ=+0.021296 (CI +0.015046…+0.027546); **PROMOTED on toy only** |
| 244 transfer | Same unchanged policy, 8 trials/family, 8 episodes, budget 40, primary `transform`, secondary `hpo`, BH over two workloads | `transform`: baseline 0.002976 vs evolved 0.007021; Δ=+0.004045 (CI low −0.003175, p=0.4093, q=0.5052); held-out Δ=0. `hpo`: baseline 0.000000 vs evolved 0.002500; Δ=+0.002500 (CI low 0.000000, p=q=0.5052); held-out Δ=+0.012500 (CI low 0); both **REJECTED_PROSPECTIVE** |

Important context from the implementation:

- The evaluation code path (`_trial_score` / `_stage`) is structurally the same
  in protocols 243 and 244: a policy sees only prefix observations within one
  trial, `credits` accumulate across up to `episodes=8` steps, the loop stops
  after an attempt that makes `credits > budget`, and each trial starts with
  an empty observation list. The same frozen `evolved` object
  (`alpha=0.0, beta=1.0, gamma=0.5, epsilon=0.05`) is used in both.
- The toy substrate has a very strong and stationary per-family signal:
  8 operators, 3 useful with mean effect `+0.35`, 3 neutral at `+0.02`, 2
  harmful at `−0.35`, discovery threshold `0.15`, effect noise `sigma=0.12`,
  and validity `0.90`. A useful operator yields a per-replicate threshold pass
  probability ≈0.952, so a two-replicate validated discovery occurs with
  probability ≈0.73 per useful attempt; a neutral operator rarely passes
  (≈0.016) and a harmful one practically never does.
- Real HPO at budget 40 with flat 10-credit operators affords about four to
  five attempts per trial; `transform` has costs 5–18 and similarly only a
  handful of attempts. The observed discovery rates on real workloads are
  near zero (baseline mean 0 or 0.00298; candidate mean 0.0025 or 0.00702).
- Protocol 244's replay agreement is 0.5 for both policies/workloads but stage
  A is diagnostic only and cannot explain or promote stage B/C.

The observed pattern is therefore: **a clear positive effect in a
high-signal toy world, and a small positive point estimate on two real
workloads that is statistically unresolved at n=8/family and does not pass
the unchanged fail-closed gate.**

## 2. Competing explanations

### H-S — Insufficient sample size / statistical power

- **Claim:** Real-workload effects are near the noise floor and n=8
  trials/family with only a handful of attempts per trial cannot distinguish a
  small benefit from zero.
- **Supporting evidence:** Both real-workload point estimates are positive
  (transform +0.004045, hpo +0.002500); transform CI crosses zero and hpo CI
  lower bound is exactly 0; minimum attainable permutation/Welch p-values with
  sparse counts produce q=0.5052. Toy protocol 243 needed 24 trials/family and
  had much higher event density (mean 0.032 discoveries/credit).
- **Contradicting evidence:** Protocol 244 was preregistered with n=8 and
  fresh seeds; the fact that an effect might exist at larger n does not rescue
  the current result, and a small positive point estimate is also consistent
  with no true effect. No prospective power analysis using real-workload
  variances was available before execution.

### H-O — Operator distributions differ (weak/small effects vs toy effects)

- **Claim:** The evolved scoring rule relies on operator wins being frequent
  and well separated; real workloads have few or no operators clearing the
  discovery margin often enough for per-trial learning.
- **Supporting evidence:** Toy useful operators clear the two-replicate gate
  with ≈0.73 probability per attempt, whereas real KNN/transform accuracy
  differences are on the order of the registered 0.005 margin and split noise.
  Protocol 244 candidate means are two orders of magnitude smaller than
  protocol 243 candidate mean (0.0323 vs 0.0070/0.0025).
- **Contradicting evidence:** Real workloads do contain some real signal:
  protocol 235/239/240 showed nonzero but workload-specific differences, and
  protocol 244 hpo held-out Δ=+0.0125 is directionally favorable. The data do
  not show that *all* operators are useless, only that discovery events are
  rare and family-dependent.

### H-C — Cost structures and effective search horizon differ

- **Claim:** The policy's cost-aware prior and reward weights were calibrated
  to toy operator costs (5–40 credits) and large effect magnitudes; flat HPO
  costs and small transform costs change its exploration schedule, while the
  40-credit budget caps observations to a small number of attempts.
- **Supporting evidence:** Toy costs vary by operator (rollback 5, tune 10,
  decompose 20, synthesize 40). HPO costs are all 10.0, removing the
  cost-signal dimension entirely; transform costs 5–18 but the effect term is
  tiny. `epsilon=0.05` gives almost no exploration, and the optimistic prior
  `(alpha+beta)/cost` rewards cheap operators, not necessarily informative
  ones. `_trial_score` stops after an over-budget attempt (still charged while
  its discovery is not counted), reducing effective measured attempts.
- **Contradicting evidence:** Protocol 244 used the same `episodes=8`,
  `budget=40` design as 243, and transform has non-flat costs, so cost
  structure alone cannot explain the failure on both real workloads. The
  policy could still be optimal under a different horizon; no horizon ablation
  exists in the sealed evidence.

### H-P — Incorrect prior / policy-config assumptions from the toy environment

- **Claim:** The evolved config (`alpha=0`, `beta=1`, `gamma=0.5`,
  `epsilon=0.05`) and cost-normalized optimistic prior were selected in the
  toy world and do not match real-workload reward geometry.
- **Supporting evidence:** `gamma * avg_effect` is negligible when effects are
  ~0.005 rather than ~0.35; `beta * discoveries/credit` is sparse when
  discoveries are rare. Once an operator gets a single lucky discovery,
  `win_rate=1` can dominate and lock the policy onto that operator for the
  rest of a short trial; with no discovery, untried operators are ranked only
  by cost. This is a brittle empirical-Bayes prior.
- **Contradicting evidence:** The policy's config was selected by protocol
  242/243 on toy data *before* protocol 244, and protocol 242/243 showed it
  beating fixed baseline even after fresh seeds; that does not rule out
  configuration overfit but makes a purely arbitrary config less likely.

### H-W — Workload-family mismatch / absence of transferable structure

- **Claim:** Toy families share a simple stationary hidden-effect table and
  differ only in which operators are useful; real workloads have different
  outcome noisy/nonstationary structure and harder search spaces, so a policy
  evolved on toy operator semantics has no reason to generalize.
- **Supporting evidence:** Toy family effects are exact constants with known
  separation (useful/neutral/harmful); real datasets differ in operator
  semantics, feature geometry, sample size and cross-validation variance
  (breast cancer, wine, digits-900, transform datasets). Protocol 244 evaluates
  each trial from scratch and does not carry learned knowledge across trials
  or workloads. The same policy's `fixed-baseline` is also weak on real
  workloads (hpo baseline mean 0), so the comparison is against a different
  baseline regime than toy.
- **Contradicting evidence:** Protocol 244 deliberately tested two distinct
  real workloads and both point estimates are positive; a total absence of
  transferable structure would not necessarily forbid a small cheap-operator
  advantage. There is no direct test of a *family-conditioned* or
  cross-trial meta-policy on these workloads yet.

### H-S2 / H-M — Search-space and policy-selection instability

- **Claim:** With sparse binary rewards and a few attempts per trial, the
  policy's argmax over noisy per-method statistics is unstable; the toy
  environment's large effect-to-noise ratio masks this instability.
- **Supporting evidence:** Real-workload CI widths are comparable to or larger
  than point estimates; small n and sparse successes yield tie-heavy
  score plateaus, and the tie-break uses name ordering. The policy has no
  uncertainty term or minimum-sample requirement before committing.
- **Contradicting evidence:** Protocol 244 aggregate only; no selection traces
  or action counts are stored, so instability is a mechanism hypothesis rather
  than a measured fact.

### H-R — Replay/evaluation artifacts or hidden leakage

- **Claim:** The apparent 243 gain was caused by a flawed evaluator, seed
  reuse, or leakage, while 244 is a valid negative.
- **Supporting evidence:** Neither 243 nor 244 uses replay for promotion;
  stage A is diagnostic only; bundles are checksummed and independently
  reproduced; 243 explicitly uses fresh seeds after 242; 244 uses fresh seeds
  distinct from 243 and BH over two workload p-values.
- **Contradicting evidence:** No evidence of leakage or evaluator defect was
  found; the code paths are shared and the gate rejects fail-closed. The
  remaining governance caution is that protocol 242 screened and selected
  `evolved` before 243, so the line has a screen-then-confirm structure even
  though 243 used fresh seeds; 243's p=0.0005 and d=1.01 make pure multiplicity
  noise unlikely.

## 3. Evidence supporting and contradicting each explanation

| Explanation | Strongest support in current bundles | Strongest contradiction / gap |
|---|---|---|
| H-S Sample size | Real CIs include/touch zero at n=8; sparse event counts; positive point estimates | No power calculation; n=8 was preregistered; cannot claim a hidden positive without new prospective run |
| H-O Operator distribution | Real discovery means ≈0.0025–0.0070 vs toy 0.0323; toy useful pass ≈0.73 per attempt | Nonzero protocol 235/239 signals and positive hpo held-out delta show real signal exists |
| H-C Cost/horizon | Flat 10-credit HPO; 40-credit budget yields few attempts; cost-normalized prior chooses cheap ops | Transform has varied costs yet also fails; no horizon ablation |
| H-P Prior/policy config | Config weights tuned to toy scales; empirical score locks after one win; gamma term negligible at real effect scale | Config was frozen before 244 and was confirmatory after 242/243 on toy |
| H-W Workload mismatch | Different datasets/operators/noise; no cross-trial state or family-conditioned real meta-policy | Both real point estimates positive; no direct matched-signal ablation |
| H-S2 Instability | Sparse rewards, tiny n, tie-break heuristic | No per-attempt action traces in 244 bundle to quantify lock-in/entropy |
| H-R Evaluator/leakage | Shared code paths, checksums, independent reproduction, fail-closed gate, fresh seeds | Screen→confirm selection history (242→243) remains a design limitation; no leakage found |

## 4. Missing measurements

1. **Per-attempt raw logs for protocol 244.** The sealed bundle contains
   aggregate stage evaluations, replay files, a six-attempt trace and
   promotions, but not every prospective attempt's operator, replicate
   effects, discovery flag, credits and policy observation. Consequently
   action frequencies, lock-in, exploration rate, and per-operator discovery
   rates cannot be reconstructed from the bundle.
2. **Attempt/credit accounting and truncation.** Number of attempts actually
   recorded per trial before the over-budget break, and how many charged
   attempts had their discovery suppressed after `credits > budget`, are not
   reported.
3. **Effect and variance distributions by real workload/family/operator.**
   Needed to estimate true discovery probabilities, signal-to-noise, and
   prospective power for n=8, 24, 96.
4. **Cross-trial and cross-family learning curves.** All trials reset
   observations; there is no measurement of whether a policy improves with
   more observations, whether knowledge transfers between trials, or whether
   family conditioning helps on real workloads.
5. **Baseline operator behavior.** Which operator the fixed policy selects on
   each workload and its per-attempt effect distribution (hpo baseline mean 0
   is especially important to explain).
6. **Policy-selection uncertainty and stability.** Variance across seeds,
   bootstrap intervals for secondary metrics, and whether selected operators
   differ systematically between arms.
7. **Replay coverage/uncertainty.** Replay agreement 0.5 is based on a tiny
   diagnostic trace; it is not a performance estimate and should not be used
   to rank policies.

## 5. Proposed discriminating experiments

All proposals below are **future preregistered designs**, not changes to
protocols 243/244 and not claims of success. Each should use CPU-only,
offline, deterministic seeds and preserve existing bundles.

### E1 — Instrumented real-workload transfer replication (diagnostic + power)

- **Design:** Re-run the unchanged `fixed-baseline` vs `evolved` comparison on
  `transform` and `hpo` as a new protocol, adding a complete per-attempt JSONL
  stream (operator, family, trial, episode, cost, effects, discovery, policy
  score, credits-so-far). Use fresh seeds and a preregistered larger n (e.g.
  32 trials/family) if cost permits; never change thresholds or gates.
- **Discriminates:** H-S (larger n gives narrower CI / clear sign), H-S2
  (action entropy and lock-in visible), H-C (actual attempts per trial).
- **Expected under H-S:** Point effect persists, CI excludes zero or narrows
  predictably; under null, effect shrinks toward zero and CI remains around 0.

### E2 — Signal-matched synthetic ablation (workload geometry)

- **Design:** Keep the toy `run_attempt` machinery but create frozen synthetic
  variants with real-workload-like low discovery rates (e.g. useful effect
  near threshold, high noise, short horizon), and separately create a
  diagnostic workload with a high-signal real operator set. Compare the same
  policies on both. This is an exploratory mechanism study, not a promotion
  test.
- **Discriminates:** H-O vs H-W vs H-P. If the evolved policy fails as soon as
  the effect/rate matches real workloads, the issue is policy geometry; if it
  succeeds on signal-matched real data but not in 244, the issue is
  workload/operator mismatch or sample size.

### E3 — Policy-component ablations on real workloads

- **Design:** Freeze a small set of variants of the evolved rule with
  preregistered comparisons: no gamma term, no cost prior, epsilon 0 vs 0.05
  vs fixed exploration, uniform random, static best-cheap operator, and
  explore-then-commit. Use matched budget/seeds and the same fail-closed gate.
- **Discriminates:** H-P/H-C/H-S2. If removing gamma/cost or adding systematic
  exploration changes outcomes substantially, the failure is policy
  mis-specification; if all arms behave alike, real-workload signal/horizon
  dominates.

### E4 — Cross-workload robust policy selection

- **Design:** Compare mean, worst-case, and variance of policy efficiency
  across toy + transform + hpo using nested leave-one-workload-out
  evaluation: select/tune a policy on two environments, evaluate on the
  held-out environment with fresh seeds. Report cost-normalized discoveries
  and uncertainty; promote only under a pre-registered multi-environment gate.
- **Discriminates:** H-W/H-P and directly tests prompt approach B (robust
  selection). A policy that wins only in-domain is not evidence of transfer.

### E5 — Context-conditioned meta-policy (prompt approach A)

- **Design:** Extend the existing family-conditioned knowledge idea to
  meta-search: context features (workload name, operator costs, family,
  observed discovery rate) select among safe policy presets (fixed,
  explore-first, exploit-cost-aware) with fallback to static when evidence is
  insufficient. Preregister the feature set and held-out workload/family
  before testing.
- **Discriminates:** H-W/H-S2. If context conditioning beats both frozen and
  static on held-out workloads, generalizable context helps; if it collapses
  to static, workload mismatch/insufficient evidence wins.

### E6 — Confidence-aware fallback (prompt approach D)

- **Design:** Add a pre-registered minimum-evidence rule: switch to static
  safe baseline unless posterior/CI evidence favors exploration; include
  abstention and rollback. Test whether it avoids protocol-244-like weak
  commitments without sacrificing toy gains.
- **Discriminates:** H-S2/H-S; primary metric remains discoveries/credit,
  with safety measured as no degradation vs static and rollback frequency.

## 6. Expected outcomes under each hypothesis (decision table)

| If the explanation is... | E1 (larger n / logs) | E2 (signal-matched synth) | E3 (component ablation) | E4/E5 (robust/context) |
|---|---|---|---|---|
| **H-S sample size** | Effect persists; CI narrows to exclude 0 at larger n | Same failure at low event rate; success returns if n/events increase | Ablations still show small positive; exploration slightly helps | Multi-env mean positive but high variance; robust selection may still show gain |
| **H-O operator distribution** | Effects remain small/operator-dependent | Lowering toy effect/rate reproduces failure; high-signal real diagnostic shows gain | Gains concentrated in operators with detectable effects; cost prior secondary | Workload-specific policy wins in-domain, fails leave-one-out |
| **H-C cost/horizon** | Logs show few counted attempts and over-budget truncation; extending horizon/budget changes behavior | Matching horizon reproduces result | Flat-cost HPO shows no cost-prior benefit; exploration matters at short horizon | Robust policy favors low-cost/explore-first only when horizon sufficient |
| **H-P prior/config** | Policy locks onto noisy winners; action traces reveal early commitment | Config weights lose advantage when effects shrunk | Removing gamma/cost prior or increasing epsilon improves | Context-conditioned/robust rule with calibrated prior improves held-out |
| **H-W mismatch** | Real-workload CI stays near zero despite precision; toy remains high-signal | Smooth degradation as toy becomes real-like; no sudden real-specific failure | Component changes do not close gap | Context/robust meta-policy may recover some or honestly abstain; transfer remains limited |
| **H-S2 instability** | High between-trial variance/entropy changes; CI wide | Strong effect stabilizes choices | epsilon/explore-then-commit reduces variance | Robust worst-case selection should reject unstable policies |
| **H-R evaluator/leakage** | Independent logs/checksums still reproduce 243 vs 244 difference | Difference tracks substrate properties, not seeds | Shared evaluator remains invariant | Fresh-seed held-out still separates workloads |

## 7. Current conclusion

The evidence supports **a scoped positive on the toy substrate (243)** and
**a negative transfer result on two real workloads (244)**. The most plausible
near-term explanations are H-S (low power/sparse events), H-O (operator
signal distribution), H-P/H-C (policy prior/cost/horizon mismatch), and H-W
(workload geometry), with H-S2 (instability) plausible but unmeasured and
H-R (evaluator defect/leakage) unsupported. The right next move is not to
silently retune the evolved policy or reopen thresholds, but to run
instrumented diagnostic studies (E1–E3), then preregister a robust/context-
conditioned or confidence-aware proposal (E4–E6) only if diagnostics justify
it.

## 8. Assessment of candidate research approaches (A–D)

- **A. Context-conditioned meta-policies.** Existing family-conditioned
  knowledge exists in the `search` harness (family-tagged priors, family
  policies), but the meta-search `SearchPolicy.select` interface receives only
  candidates, within-trial prefix observations, seed and costs; it never sees
  workload identity or features such as discovery base rate or cost profile.
  Extending context conditioning to meta-search is therefore a genuinely new
  (versionable, structured) policy family, not a configuration toggle. It is
  relevant to H-W/H-P/H-S2, but should be preregistered and tested only after
  diagnostics establish whether context variation is the bottleneck. The
  cheapest existing evidence is the 235 held-out knob inversion (where
  adaptation helped) and the 244 cross-workload comparison (where the frozen
  evolved policy did not).
- **B. Robust policy selection.** Existing paired-trial bootstrap statistics,
  multi-workload evaluation and bundled provenance make a robust selection
  experiment feasible without new infrastructure: compare mean, worst-case,
  variance and shift performance across declared environments, then confirm on
  a held-out environment/family. Current evidence (243 toy mean gain, 244
  small/uncertain real point estimates) is insufficient to select a robust
  policy yet because real-workload per-attempt distributions and between-seed
  variance are not logged per attempt. Relevant to H-S/H-W/H-S2.
- **C. Adaptive vs frozen vs robust selection.** The repository already has
  the core comparison arms: static, frozen family-conditioned commitment,
  adaptive/cost-aware policies, random floor, and the evolved meta-search
  policy. Protocol 235/236 and 243/244 already compare subsets of these. A
  meaningful new comparison should be only one pre-registered robust or
  context-conditioned arm against static + frozen + adaptive/evolved under
  matched seeds/budget and multiplicity control; implementing all variants at
  once would be scientifically wasteful.
- **D. Confidence-aware search.** The promotion gate already fails closed and
  policy objects carry a `rollback_path` field, but selection itself has no
  minimum-evidence rule, uncertainty-aware abstention, or conservative
  fallback; the evolved toy policy can lock onto a first discovery in a short
  trial. A confidence-aware wrapper (minimum observations/CI before departing
  from static; explicit abstention; reversible active-policy pointer/rollback)
  has testable hypotheses under H-S/H-P/H-S2 and is the lowest-complexity
  candidate for a future preregistered test after diagnostics. Implementation
  and evaluation details are deferred to `NEXT_EXPERIMENTS.md`.
