# Next Experiments — Prioritized, Preregistered Designs

- **Date:** 2026-12-25
- **Status:** planning/design document. The completed Protocol 236 run
  (void) and Protocol 237 run (sealed registered negative) are recorded here
  as status; no proposed future experiment in this file has been run or is
  claimed as evidence. Any confirmatory test listed here must be frozen in
  its own specification before execution.

## 0. Ordered priorities

1. **Freeze a Protocol 236 revision with episode-scoped RNG** (the executed
   full frozen 236 run is void: its pre-registered machinery control failed;
   high value, but requires a new preregistration before re-running).
2. **Instrumented real-workload transfer diagnostics** (new preregistered
   protocol; causal mechanism for the 243→244 gap).
3. **Only then**: preregister and test context-conditioned, robust, and
   confidence-aware meta-policy proposals.
4. **Bounded recursive-improvement protocol** (iterative versioned policy
   improvement with independent confirmation and rollback).

*Protocol 237 is complete and sealed as a registered negative on S2; it is
not a remaining execution priority and must not be rerun as confirmatory.*

## 1. Priority 0 — Resolve Protocol 236 RNG coupling under a fresh registration

- **Spec:** `spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md`.
- **Status:** the full frozen 96-trial `protocol-236-v1` grid was executed on
  2026-12-25 and archived as **void/non-evidence** at
  `experiments/_void/protocol-236-v1-2026-12-25/` because the pre-registered
  machinery-invariant control failed (42 beta records in 3 adaptive arms).
  Root cause and audit: `docs/quality/protocol-236-control-failure.md`.
- **Why void:** adaptive policies share one trial RNG across the alpha and
  beta episodes; `random.Random.betavariate` draws a parameter-dependent number
  of values, so alpha posterior changes from the new margin shift the RNG
  state entering beta. No post-hoc redirectivation of this run is valid.
- **Proposed next design (must be preregistered before execution):** freeze
  episode-scoped RNG derivation (or a per-family stream) in a new protocol/
  amendment, explicitly acknowledging trajectories will differ from 235; keep
  the alpha 0.0035 / beta-gamma 0.005 lever, full 96 trials/episodes 2/budget
  150/prior 20/10 arms frozen. Include a fresh control proving that alpha
  changes cannot alter beta/gamma RNG consumption or outcomes.
- **Resource:** ≈57,640 attempts; scale from 235's measured 1,792.53 operator
  seconds gives ≈5,378 s (~90 min) single-core; no n reduction permitted.

## 2. Completed — Protocol 237 (sealed registered negative, not a remaining priority)

- **Spec:** `spec/research/237_SECOND_SUBSTRATE_TRANSFER.md`.
- **Status:** full frozen 32-trial grid executed 2026-12-25 and sealed at
  `experiments/protocol-237-v1/` (19,240 attempts; 1,302.25 measured operator
  seconds). Registered **H1 NOT met**: beta C+>static Δ = +0.008750,
  CI [+0.000625, +0.018125], adjusted p = 0.073463; alpha both comparisons
  pass and beta C+>B passes. H2 PASS, H3 PASS, H4 FAIL. Documented negative
  scoped to S2; no promotion claim. Full audit:
  `docs/quality/protocol-237-result.md`.
- **Frozen grid (preserved):** workload `s2` (alpha=iris, beta=digits-300,
  gamma=held-out wine), trials 32, episodes 2, budget 150, prior 20, same
  seeds `101/11/7`, `top_k=3`, same 10 arms, `ablations=()`; **all margins
  0.005**; workload/task/gate versions 1.0.0.
- **Reproduction:**
  ```bash
  cd implementation/algolab
  .venv/bin/python scripts/verify_bundle.py experiments/protocol-237-v1
  ```
- **Completed checks:** checksums verify for all 50 sealed files; held-out
  raw streams contain gamma only and training streams alpha/beta only;
  environment records S2 shapes; no protocol-235 knowledge carries over
  (separate workload and fresh scratch DB). Independent clean-process
  reproduction (`reproduction-verification.json`) passed: integrity 50 files
  PASS, re-execution 50 artifacts compared PASS, byte-exact report/streams,
  verdict **REPRODUCED**. The generic report banner's "H1 supported" is not
  the registered per-family rule; `claim_readiness` is false.
- **Resource observed:** 19,240 attempts; 1,302.25 measured operator seconds.

## 3. Priority 1 — Instrumented meta-search transfer diagnostics

The causal analysis (`META_SEARCH_GENERALIZATION_ANALYSIS.md`) identifies
missing per-attempt logs as the main obstacle to distinguishing low power
(H-S), sparse/weak operator signal (H-O), cost/horizon effects (H-C), policy
prior mis-specification (H-P), workload mismatch (H-W), and instability
(H-S2).

### Proposed diagnostic protocol D1 (exploratory, not promotion)

- **Question:** why did the Protocol 243-evolved policy fail to transfer in
  Protocol 244?
- **Design:** re-run the unchanged `fixed-baseline` vs `evolved` comparison on
  `transform` and `hpo` with fresh seeds, recording a complete JSONL attempt
  stream per trial: workload, family, trial, episode, candidate set, costs,
  selected operator, selection rationale/exploration flag, prefix stats used,
  `effect_1`, `effect_2`, `mean_effect`, `discovery`, `valid`, credits spent
  and credits remaining at truncation. Report action frequencies, entropy,
  first-win lock-in, per-operator discovery/effect distributions, attempts per
  trial and over-budget truncations.
- **Sample size:** separately preregister n (e.g. 32 trials/family) with a
  prospective power calculation from pilot variance; do not change Protocol
  244's sealed result or gate. Keep this diagnostic exploratory even if it
  looks positive; any promotion requires a fresh confirmatory protocol.
- **Cheap first step:** extract what is already in sealed bundles without
  rerunning: reconstruct available aggregate/replay evidence and verify the
  reported numbers; document that per-attempt logs are absent.
- **Decision table:** effect persists with narrowed CI and low lock-in →
  supports H-S; action traces show early lock-in/cost-prior dominance →
  H-P/H-S2/H-C; near-zero discovery rates across all operators and traces →
  H-O/H-W; effect vanishes at larger n → no true transfer.

### Signal-matched synthetic diagnostic (D2)

Build a non-promotion synthetic workload with the same short horizon and
configurable discovery probability/effect separation, sweep from toy-like
(high signal) to real-like (rare discoveries), and compare fixed/evolved
policies. This discriminates policy-geometry failure from workload-specific
failure without touching real experiment registrations.

### Component ablations (D3)

Preregister matched ablations of the evolved rule on toy and real workloads:
remove gamma term, remove cost prior, epsilon 0 / 0.05 / 0.2,
explore-then-commit, uniform random, static best-known operator. Report
discoveries/credit with CIs and BH correction over pre-declared comparisons.
Do not tune on held-out families.

## 4. Research approaches A–D (assessment and testable designs)

### A. Context-conditioned meta-policies

- **What exists:** family-conditioned knowledge in the search harness
  (`FamilyConditionedKnowledgePolicy`, family prefixes, commit/alloc formats)
  and stateless versioned `SearchPolicy` objects in `algolab.meta_search`.
- **Gap:** meta-search policy selection sees only within-trial prefix
  observations; it does not condition on workload identity/geometry (operator
  cost profile, family, observed discovery rate or prior confidence).
- **Proposed design (future preregistration):** add a structured, versioned
  context-conditioned policy that selects among pre-declared safe presets
  (fixed baseline, explore-first, cost-aware) using only causally available
  context features (workload name, operator costs, prefix observations,
  observed discovery rate). Freeze the feature list, preset set and fallback
  rule before evaluation. Test on held-out workload/family with fresh seeds
  against static, frozen and evolved controls using the same budget.
- **Falsifiable claim:** context conditioning improves held-out discoveries
  per credit over both static and frozen evolved policies without regressing
  in-domain. If it collapses to static or fails held-out, context is not
  informative or evidence is insufficient.

### B. Robust policy selection

- **What exists:** bootstrap/statistical analysis (`algolab.statistics`),
  paired trials, held-out family stage C, protocol-244 multi-workload
  comparison, and checksummed bundles.
- **Gap:** policy selection still optimizes a single environment's mean; there
  is no preregistered multi-environment objective or leave-one-workload-out
  protocol.
- **Proposed design:** compare candidate policies across pre-declared
  training environments using a robust criterion (e.g. maximize worst-case
  or risk-adjusted cost-normalized discovery efficiency, penalize variance),
  then evaluate the selected policy on a held-out workload/family with fresh
  seeds. Report mean, worst-case, variance, performance under shift, and
  cost-normalized discovery rates separately per environment. Use bootstrap
  CIs and a preregistered multi-environment gate.
- **Falsifiable claim:** robust selection improves held-out worst-case
  performance without sacrificing mean performance relative to single-
  environment selection. A policy that wins only in-domain is not evidence of
  transfer.

### C. Adaptive vs frozen vs robust comparison

- **Existing arms:** static baseline, knowledge-informed frozen commitment
  (`knowledge-informed-family-commit`), adaptive and adaptive-cost-aware
  (`adaptive`, `adaptive-cost-aware`, family variants), evolved meta-search
  policy, random floor.
- **Assessment:** meaningful comparisons already exist in protocols 230–235
  and 243–244; do **not** automatically implement all new policies. First use
  the frozen bundles and diagnostic D1–D3 to decide which comparison is
  underpowered or confounded. A future confirmatory protocol should compare
  static, frozen commitment, adaptive, evolved and at most one pre-registered
  robust/contextual policy, with multiple-comparison correction and the same
  held-out discipline.
- **Key confound to control:** optional/informed arms can differ by both
  information and decision rule; keep frozen-commit and adaptive arms
  cost-matched and use identical seeds/families.

### D. Confidence-aware search

- **What exists:** policy objects have `rollback_path` and fail-closed
  promotion; adaptive policies use exploration/priors but have no
  uncertainty-triggered abstention or minimum-evidence switch.
- **Proposed design:** preregister a policy wrapper with:
  - minimum evidence (minimum observations/credits and lower confidence bound)
    before departing from a safe fixed baseline;
  - uncertainty-aware action ranking (e.g. posterior/CI-based score rather
    than point estimate);
  - explicit abstention/fallback to static when evidence is insufficient;
  - reversible deployment (active policy pointer with recorded rollback to the
    previous promoted policy on degradation).
- **Testable hypotheses:** under sparse real-workload rewards the
  confidence-aware policy avoids early lock-in and does not degrade
  held-out/worst-case performance vs static while retaining toy-like gains;
  safety metrics include fallback frequency, rollback count and worst-case
  regression. This remains a proposal until preregistered and evaluated.

## 5. Existing benchmark infrastructure and standardized evaluation design

The repository already has the core primitives: deterministic manifests,
seeds, checksummed bundles, `verify_bundle.py` portable reproduction, paired
bootstrap CIs (`algolab.statistics.analyze`), BH correction, fail-closed
promotion (`promote`), and sealed evidence bundles for 230–244. No new metric
invention is needed. What is missing is a single report generator/schema that
aggregates existing bundle fields without conflating evidence classes.

### Proposed benchmark report dimensions (reuse existing fields)

| Dimension | Existing measurement / source | Proposed report field |
|---|---|---|
| Discovery efficiency | `discoveries_per_credit` primary metric (meta evaluation; search stats) | mean, delta, CI, p/q per arm/family |
| Transfer | Protocol 236 held-out gamma; 237 S2; 243 stage C toy gamma; 244 real stages B/C | held-out delta and CI, workload/family names |
| Robustness | worst-case / variance across workloads in 244, held-out family in 236/237 | min/mean/variance across declared environments |
| Stability | paired bootstrap CIs and seed-level variance; deterministic reexecution verdict | between-seed variance, CI width, reproduction pass flag |
| Sample efficiency | trials × episodes × budget, prior size, attempts/credits consumed | discoveries/credit vs n; evidence units to decision |
| Adaptation | 235/236 ordering and held-out recovery after knob inversion | in-domain vs held-out delta; recovery indicators |
| Generalization | stage C independent family; 237 second substrate; leave-one-workload-out | out-of-training delta/CI; explicit unseen marker |
| Regression | promotion status, failed promotions, rollback count, stage-C degradation | failed-promotion rate; rollback/disengagement rate |
| Compute efficiency | measured operator seconds, attempts, credits, CPU-only runtime | operator seconds/attempt, total attempts, credits |

### Evidence-class separation (mandatory)

Every benchmark row must carry an explicit evidence class:
`training` / `validation` / `held-out` / `prospective` / `historical_replay`
(and `trace_kind` when replay). Never combine replay with prospective,
training with held-out, or toy with real workloads into a single score.
Replay is diagnostic only. Existing Protocol 244 report and bundle are the
reference for separating prospective stage B/C from replay stage A.

### Minimal implementation path (when justified)

Prefer a read-only aggregator/test over editing historical bundles: read
manifest/statistics/evaluation JSON from sealed bundles, validate checksums,
emit a machine-readable table with explicit provenance paths and evidence
classes. Do not modify existing artifacts or create redundant metrics. The
table can be tested against known frozen values (235, 243, 244) without
rerunning experiments.

## 6. Bounded recursive-improvement design (Phase 4)

Goal: test whether AlgoLab can improve its own search policy repeatedly
without degrading generalization, under existing governance. This is **not**
autonomous source-code rewriting and is not claimed until tested.

### Mapping to existing infrastructure

- Versioned structured policy: `algolab.meta_search.policies.SearchPolicy`
  already has `policy_id`, `parent_policy_id`, `version`, config,
  `exact_change`, `rationale`, `expected_effect`, `hypothesis`,
  `relevant_evidence`, `proposed_evaluation`, `resource_budget`,
  `rollback_path`, and content checksum. `propose_policy` creates a
  content-addressed child with incremented version and parent link.
- Evidence/evaluation: prospective stage B/C evaluation and fail-closed
  `promote` gate using deterministic paired trials, bootstrap CIs and held-
  out confirmation; bundle checksums preserve provenance.
- Missing pieces: an explicit active-policy registry/pointer, an iterative
  generation loop with preregistered improvement-proposal budget, rollback
  execution (field exists but no sealed rollback test), independent
  confirmation across generations/workloads, and a metric for recursive
  improvement.

### Proposed protocol stages (future preregistration)

1. **Record active policy and version:** persist `(policy_id, checksum,
   parent_policy_id, version, rollback path)` for the incumbent policy in the
   sealed run manifest.
2. **Collect evidence:** run incumbent on frozen training environments under
   fixed seeds/budgets, recording full prefix/attempt/credit logs.
3. **Generate proposal:** create at most a preregistered number of structured
   child proposals (`propose_policy`) from a fixed finite proposal grammar
   (e.g. weight/exploration/fallback changes), using only training-environment
   history; no held-out data.
4. **Store proposal as versioned artifact:** sealed JSON with checksum,
   parent link, exact change, rationale, hypothesis, expected effect, budget
   and rollback path; fail validation if fields missing.
5. **Evaluate vs incumbent:** paired prospective evaluation on the same
   training environments/seeds; report primary/secondary metrics with CIs and
   multiplicity correction.
6. **Independent/held-out confirmation:** evaluate the candidate on a fresh
   seed held-out family and/or held-out workload, never used for proposal
   generation; apply unchanged fail-closed gate.
7. **Apply statistical promotion criteria:** only promote on prospective
   positive CI and q<alpha plus non-degrading held-out confirmation; otherwise
   retain incumbent and record rejection.
8. **Accept or reject:** append immutable decision with status/reasons; the
   active pointer changes only on PROMOTED.
9. **Preserve complete provenance:** manifest, policy objects, evaluation
   stages, replay diagnostics (if any), checksums and verifier verdict.
10. **Rollback:** implement/test revert of active pointer to the parent
    policy on a preregistered regression trigger; verify historical bundles
    remain valid after rollback.

### Critical recursion metric

Measure **discovery efficiency per unit of compute and experimental budget**
(e.g. validated discoveries per credit, and discoveries per measured CPU
second) at each policy generation. To distinguish ordinary optimization from
recursive improvement, also measure **improvement-generation efficiency**:
the number of prospective/confirmation experiments and credits required for
generation g's policy to be displaced by a better-generation g+1 policy, and
whether successive promoted generations increase the rate of future
promoted improvements under frozen evaluation rules. A sequence of one-off
wins without improving the improvement rate is not evidence of RSI.

### Rollback and safety

- Governance rules, promotion thresholds and held-out partitions are frozen
  outside the improvement loop.
- Candidate proposals cannot modify the evaluator, seeds policy, margins,
  metrics or gate code; only structured policy parameters in a finite grammar.
- Any failed control, nondeterminism, checksum mismatch or held-out
  degradation voids the comparison and triggers rollback.
- Human approval remains required before scaling compute or widening the
  proposal grammar.

## 7. Immediate next scientific bottleneck

Protocol 237 is now sealed as a registered negative on S2, and Protocol 236's
2026-12-25 run is void under its failed machinery-invariant control. The
highest-value unresolved bottleneck is therefore a **fresh Protocol 236
amendment** with preregistered episode-scoped RNG isolation and a new
machinery-invariant control, followed by **instrumented per-attempt logs** for
real meta-transfer to separate power, operator-signal, cost/horizon and
policy-prior explanations. Only with that diagnostic evidence should
context-conditioned, robust, confidence-aware or recursive-improvement
protocols be preregistered; Protocol 237 must not be rerun as confirmatory.
