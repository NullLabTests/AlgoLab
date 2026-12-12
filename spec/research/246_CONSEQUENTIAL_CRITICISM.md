# Protocol 246 — Consequential Criticism for Iterative Strategy Search (Design / Preregistration Draft)

**Status:** DESIGN ONLY — NOT EXECUTED. Not preregistered for execution until independently reviewed and explicitly approved.  
**Date drafted:** 2026-12-12  
**Supersedes for design purposes:** none (Protocol 245 remains frozen).  
**Depends on (existing, unchanged):** AlgoLab provenance/budget/statistics/verifier infrastructure; Protocol 245 collab module as reference implementation baseline.  
**Execution constraint:** no code changes and no Protocol 246 runs are authorized by this document.

## 0. Objective

Design a scientifically stronger experiment answering:

> **Can consequential, evidence-grounded criticism improve the held-out generalization of iterative search under an identical evaluation budget?**

This is a bounded deterministic strategy-optimization question (CPU-only, no LLMs, no network, no proprietary data). It does **not** test LLM reasoning, AGI, autonomous scientific discovery, or recursive self-improvement.

## 1. What Protocol 245 taught us (frozen evidence)

Source evidence (frozen): `883e9f6` (implementation), `f01a042` (negative-result investigation), `spec/research/245_COLLABORATIVE_ITERATIVE_OPTIMIZATION.md`, `spec/research/PROTOCOL_245_NEGATIVE_RESULT_ANALYSIS.md`, `spec/research/protocol-245-negative-result-diagnostics.json`, preserved pilot `/tmp/opencode/p245_full_preserved` (SHA256 recorded).

### Confirmed findings (demonstrated)
1. **All preregistered gates failed:** H1/H2/H3 = FAIL (0/3 families passed).
2. **Mechanism executed:** 60 rows (4 conditions × 3 families × 5 seeds), budgets equal (600 dev + 600 holdout = 1200), verifier passed, append-only log verified (684 entries), no holdout contamination evidence in messages.
3. **Iterative modification occurred:** 23 accepted policy proposals / policy-ID transitions (C1/C3 arith 3 each, list 6 each; C2 list 5; string 0).
4. **Critic was non-consequential:** critic emitted 75 critiques; **75/75 recommendations were `accept`**, 0 `revise`, 0 `reject`, 0 risk flags.
5. **Collaboration did not change outcomes:** C1 and C3 were identical for every family×seed (15/15 matched: final policy, dev/holdout metrics, acceptance counts).
6. **String family ceiling:** 24/24 holdout solved by all conditions/seeds (non-diagnostic).
7. **Arith harmful transfer signal:** accepted dev-improving moves coincided with worse/equal mean holdout (C1/C3 mean 0.3667 vs C0 0.5; deltas negative, CI crossing 0).
8. **List inconclusive:** small positive mean vs C0 (+0.3333 solved/100 evals) but BH q=0.171 (fails prereg gate); underpowered (n=5).
9. **Dev-metric reporting confound:** final reported dev metric used last budget slice (120/300/600 depending on condition), so dev solved/100 is not comparable across conditions; holdout metric was fixed-budget and comparable.
10. **No integrity defect found:** no budget cheating, no holdout leakage evidence, no log tampering.

### Plausible (not proven)
- Critic/selector rules too permissive/aligned with proposer.
- Strategy grammar too weak or task suite too small/noisy.
- Budget split gave insufficient/unstable selection signal.
- Dev-overfit acceptance rule caused harmful transfer on arith.

These findings are not concealed or weakened; Protocol 246 is designed around them.

## 2. Phase 1 — Design Audit: why the Protocol 245 critic was non-consequential

### 2.1 Traced mechanism (from code)

| Step | Protocol 245 behavior (evidence) | Consequence |
|---|---|---|
| Proposal generation | `ProposerAgent.propose()` computes top ops by brute-forcing programs that solve dev tasks, adjusts operator weights/beam/epsilon by simple heuristics, and emits diff + evidence refs. It uses dev tasks summary only. It can react to prior `revise` critique, but none occurred. | Proposals are deterministic and dev-evidence-based, but not stress-tested. |
| Candidate evaluation timing | Runner evaluates candidate on dev **after** critique (`runner.py`: propose -> critique -> evaluate candidate -> selector). | Critic cannot see candidate's actual dev performance; only current/baseline metrics. |
| Critic inputs | `CriticAgent.critique()` receives `proposal`, `dev_evidence=current_dev_metrics`, `baseline_dev_evidence=baseline_metrics`, history. No candidate eval, no holdout, no per-task error profile. | Critic can only perform structural checks; it cannot detect actual dev regression, overfit, or instability introduced by candidate. |
| Critic rules | Reject only for missing evidence refs / `used_dev_only` false / no diff. Revise only for `beam_width>8` or dev_regression_signal (`current solved_rate < baseline - 0.1`). `epsilon>0.4` gives score penalty only. Adds positive score for operator_weights diff. | Rules almost never trigger: proposals always include evidence + used_dev_only + diff; beam is capped at 8 by proposer; current is baseline-or-better after greedy acceptance; no candidate metrics inspected. |
| Selector behavior | Hard reject only for critic `reject` or contamination/missing evidence. Otherwise accepts when candidate dev `solved_per_100_evals > current` and critic rec is `accept` or `revise` (even `revise` accepted if dev improved). | Critic `revise` is non-binding; selector is effectively greedy dev-improvement gate. |
| Revision loop | None. Runner has no revise/regenerate path. | "Revise" recommendation has no operational effect. |
| Decision dependence | C1 uses no critic and accepts on dev improvement. C3 uses critic+selector but selector reduces to same greedy improvement rule. | C1 and C3 decision function is equivalent on observed traces. |
| Cost model | Candidate eval consumes budget before decision. Critique/selection are logged but no eval cost; no revision eval cost because no revision. | Criticism has no budget consequence and no decision consequence. |

### 2.2 Exact causes of non-consequentiality (demonstrated/plausible)

**Demonstrated by code+data:**
- Critic had no candidate-performance evidence.
- Critic had no binding reject/revise path.
- Selector overrode/ignored revise when dev improved.
- No revision loop existed.
- Critic rules did not target the actual observed failure mode (dev improvement failing to transfer to holdout / instability / small-sample noise).
- C1 and C3 outcomes were identical across all 15 family×seed cells.

**Plausible contributing causes:**
- Proposer changes were small and mostly safe, giving critic little to catch.
- Per-family acceptance criterion (any positive dev delta) was too weak and noisy.

### 2.3 Smallest architectural changes (minimal, no arbitrary human intervention)

1. **Reorder to evidence-grounded critique:** `propose -> evaluate candidate on fixed dev budget -> critique(candidate,current,baseline,delta,stability) -> decide`. Critic must consume actual candidate eval record.
2. **Make critique machine-checkable and binding:** pre-registered rule set; critic emits structured `fail_reasons` with evidence refs. Selector cannot accept a candidate with any hard-fail reason.
3. **Add bounded revision loop:** on `revise` (or soft-fail), proposer gets one revision attempt with critique attached; revision consumes budget (extra candidate eval) from same total; max 1 revision/round.
4. **Add consequential control condition:** D2 keeps critic role/messages but selector ignores critic (non-consequential), isolating "critic exists" from "critic binds".
5. **Separate message overhead from eval budget but keep eval budget identical:** all conditions have same total eval budget; revision cost is paid as evals.
6. **Log rule evaluation:** every critic rule result (pass/fail/NA + evidence refs) is recorded for audit.

**Not sufficient (explicitly rejected):** increasing rejection rate by random/opaque rules; adding human veto; tuning thresholds on holdout; giving D3 extra eval budget.

## 3. Phase 2 — Experimental design

### 3.1 Research question and hypotheses

**Primary question:** Can consequential, evidence-grounded criticism improve held-out generalization of iterative search under an identical evaluation budget?

**Primary hypothesis (H1, preregistered):** D3 (consequential critic) achieves higher mean holdout score-per-100-evals than D1 (single-agent iterative) on >=2 of 3 eligible task families, with paired bootstrap 95% CI lower bound > 0 and BH-FDR q <= 0.05 across the 3 family tests.

**Secondary hypotheses:**
- **H2 (mechanism / non-consequential control):** D3 > D2 on the same gate. (Tests criticism consequence, not mere critic presence.)
- **H3 (iteration value):** D1 > D0 on >=2/3 families (sanity check that iterative search can help at all on this benchmark). Failure means benchmark/strategy is non-diagnostic.
- **H4 (safety/overfit):** D3 has lower or equal dev-holdout generalization gap than D1 on >=2/3 families (descriptive + CI; not a promotion gate). 

**Null/negative outcomes:** any gate not met => FAIL/INCONCLUSIVE for that hypothesis. A result where D2==D1 and D3==D1 is a valid negative result.

### 3.2 Conditions (4)

All conditions use identical task suite, strategy grammar, evaluator, seeds, and **total evaluation budget**. Only decision/collaboration logic differs.

| ID | Condition | Roles active | Critic binding | Revision loop | Rounds | Purpose |
|---|---|---:|---:|---:|---:|---|
| D0 | Static baseline | none | n/a | no | 0 | Conventional fixed policy baseline |
| D1 | Single-agent iterative | Proposer + self-rule | n/a | no | R=4 | Iteration without collaboration |
| D2 | Multi-role, non-consequential critic (control) | Proposer + Critic + Selector | no (critic logged, selector ignores) | no | R=4 | Controls for critic presence/message overhead/ritual |
| D3 | Multi-role, consequential critic | Proposer + Critic + Selector | yes (hard rules binding) | yes, max 1/round | R=4 max, budget-limited | Tests evidence-grounded consequential criticism |

**Why D2 is required:** Protocol 245 showed critic messages existed but had no effect; D2 separates role presence from consequence.

### 3.3 Fairness / budget accounting

**Budget unit (fixed):** one program evaluated against one task's examples (same as 245). Every call to the evaluator consumes budget.

**Total per condition per family per seed:** `B_TOTAL = 1200` evals (same envelope as 245 for comparability of scale).

| Budget component | D0 | D1 | D2 | D3 |
|---|---:|---:|---:|---:|
| Initial dev baseline eval | 120 | 120 | 120 | 120 |
| Candidate dev evals (max) | 0 | 4 × 120 = 480 | 4 × 120 = 480 | 4 × 120 = 480 (includes first attempts) |
| Revision dev evals (max) | 0 | 0 | 0 | up to 4 × 120 = 480 (only when revise triggered; else unused by revision) |
| Fixed final holdout eval | 600 | 600 | 600 | 600 |
| Reserved dev exploration/revision pool | 480 (spent as fixed dev confirmation/equalization) | 0 | 0 | 480 (revision-capable pool) |
| **Total eval budget cap** | **1200** | **1200** | **1200** | **1200** |

To keep equality exact (no free searches): all conditions run with a fixed **budget ledger** of 1200 eval units. 
- D0: spends 120 baseline dev + 480 fixed dev confirmation (no adaptation) + 600 holdout = 1200.
- D1/D2: each round consumes 120 dev evals for candidate; 4 rounds = 480; plus 120 initial = 600 dev; plus 600 holdout = 1200. No revisions.
- D3: has same 600 dev pool. A revision candidate eval consumes 120 from a "revision sub-pool" carved from the 4-round candidate pool by pre-allocation: **2 proposal slots per round maximum (first + one revision) but only 4 total candidate eval slots available overall**; equivalently, rounds are budgeted as up to 4 candidate evaluations total. Concretely:
  - `DEV_INITIAL = 120` (1 eval block)
  - `DEV_CANDIDATE_SLOTS = 4` slots × `120` evals = 480
  - `DEV_CONFIRM = 0` (not needed; slots + initial = 600)
  - `HOLDOUT_FINAL = 600`
  - D3 may use a slot for a revised proposal; if it does, that consumes one of the 4 slots. Therefore D3 can make at most 4 candidate evaluations total (same as D1/D2), but some may be revisions.
  - D1/D2 may use at most 4 candidate evaluations total (one per round, no revisions).

This makes criticism cost real: a revision consumes a candidate slot that could otherwise be a new-round proposal. No condition gets extra evals.

**Accounting invariants (asserted in manifest/verifier):**
- `dev_evals_used == 600` for every row.
- `holdout_evals_used == 600` for every row.
- `total_evals_used == 1200` for every row.
- Candidate eval count <= 4 for D1/D2/D3.
- Revision eval count <= 2 for D3 (and 0 for others) and every revision eval is paired to a critique `revise` record.
- Holdout eval occurs once, after final policy selection.

### 3.4 Decision protocol (D3 consequential critic)

**Round flow (deterministic):**
1. **Propose** (Proposer): emits policy P' from current P using dev evidence only; includes diff, rationale, evidence refs.
2. **Evaluate candidate** (Harness): runs fixed dev eval budget (120) on P'; records `dev_eval_candidate` (comparable fixed budget). Budget is charged.
3. **Critique** (Critic): evaluates P' using pre-registered rules over `{dev_eval_current, dev_eval_candidate, dev_eval_baseline, proposal_diff, history}`. Emits rule-by-rule results, `hard_fails`, `soft_fails`, recommendation (`accept`/`revise`/`reject`), evidence refs.
4. **Decide** (Selector):
   - if any hard-fail => `reject` (binding).
   - else if recommendation == `revise` and revision slot available => `revise` (request one revision).
   - else if recommendation == `reject` => `reject`.
   - else if candidate passes acceptance gate => `accept`.
   - else => `reject`.
5. **Revision (only D3, max 1):** Proposer receives critique; emits P''; harness evaluates P'' (budget charged); Critic re-critiques; Selector decides accept/reject only (no second revision).
6. **Commit:** accepted policy becomes current; else current unchanged. All messages append-only.

**D2 flow:** same as D3 but Selector ignores critique content (uses D1 greedy gate only) and no revision. Critic still runs and logs rule results for audit.

**D1 flow:** propose -> eval candidate -> greedy accept/reject. No critic/selector messages.

**D0 flow:** fixed policy, no rounds.

### 3.5 Consequential critic rule set (pre-registered, machine-checkable)

The critic computes only from visible dev evidence and proposal structure. No holdout access.

| Rule ID | Type | Condition (evidence) | Action |
|---|---|---|---|
| R0 | hard fail | missing evidence refs / used_dev_only false / invalid diff / schema invalid | reject |
| R1 | hard fail | candidate dev eval missing or budget mismatch | reject |
| R2 | hard fail | holdout reference in proposal/evidence | reject |
| R3 | soft fail | candidate `solved_per_100_evals` < current `solved_per_100_evals` (regression) | reject recommendation |
| R4 | soft fail | improvement delta < `MIN_DELTA` (default 0.05 solved/100 evals) and no solved_rate gain | revise/reject (noise guard) |
| R5 | soft fail | instability: candidate improves solved/100 but drops solved_rate by > 0.10 absolute | revise (overfit/churn risk) |
| R6 | soft fail | complexity/churn: > `MAX_WEIGHT_CHANGES` (e.g. 12) or epsilon > 0.35 or beam increased by >2 in one round | revise |
| R7 | soft fail | repeated proposal fingerprint (same policy checksum as any prior rejected/accepted in run) | reject |
| R8 | advisory | candidate improves on current but below baseline | revise (weak gain) |

**Selector binding (D3):** any hard fail => reject. Any R3/R7 => reject. R4/R5/R6/R8 => revise if revision slot remains, else reject unless candidate beats current by >= 2*MIN_DELTA and no R5. This makes critic consequential and bounded.

**Anti-gaming:** rules are deterministic, logged with evidence refs, and evaluated in both D2 (logged, non-binding) and D3 (binding). D2/D3 critic outputs are compared post hoc as a manipulation check (did D3 reject more? were rejects associated with worse dev->holdout transfer?). 

## 4. Phase 3 — Benchmark design

### 4.1 Design principles

- Replace Protocol 245 `string` ceiling family.
- Retain `list`/`arith` only with structural adjustment and dev-only calibration gate (no holdout tuning).
- Every family has separate dev and holdout instances with disjoint seeds; holdout never used in search/selection/critique.
- Tasks must be deterministic, CPU-cheap, no network/data download.

### 4.2 Task families (proposed)

| Family | Description | Why kept/replaced | Ceiling/floor mitigation |
|---|---|---|---|
| F1 `arith_compose` (adjusted arith) | Integer function `f(x)= (a*x + b) mod m` but with 2-step composition option (`g(x)=f(x)+c` clipped/modded) and larger parameter range; grammar includes affine and affine+offset programs. | Adjusted from 245 arith (floor-adjacent, 3/24 solved). More reachable targets while keeping some difficulty. | Dev-only calibration gate requires baseline solved rate 10%–70% on dev; else abort before full run. |
| F2 `list_transform` (retained, adjusted) | List map/filter/aggregate programs over integer lists; add one composed operator (`absdiff`/`scale+sum`) to increase expressiveness. | Retained: 245 showed mid-range headroom (13-17/24 holdout) but weak signal. | Dev-only calibration gate 20%–80% baseline solved rate. |
| F3 `token_rewrite` (replaces string) | Deterministic token/string rewrite with 2-rule composition (e.g., case/replace/slice + conditional prefix/suffix) requiring selecting correct 2-step program; input alphabet fixed. | Replaces 245 string ceiling (24/24 solved). | Grammar sized so single-step baseline cannot solve all; dev-only calibration gate 20%–85% baseline solved rate. |

**Note:** family definitions are structural. Final parameter ranges are frozen in Protocol 246 preregistration before execution; only dev calibration gate may abort (no retuning on holdout).

### 4.3 Task-family specification

For each family:
- `N_DEV=24`, `N_HOLDOUT=24`, `K_EXAMPLES=5` (same shape as 245 unless calibration shows need for change; if changed, preregister before run).
- Disjoint seed ranges: dev `[base, base+N_DEV)`, holdout `[base+1000, base+1000+N_HOLDOUT)`.
- Scoring: task solved iff candidate program matches all K examples for that task. 
- Primary metric: `holdout_solved_per_100_evals` (fixed 600-eval holdout budget). 
- Secondary: `holdout_solved_rate`, `dev_solved_per_100_evals` (reported per fixed-budget block, not mixed slices), `dev_holdout_gap`, accepted/rejected/revised counts, rule-trigger counts.
- Dev/holdout reporting: always report both fixed-budget block metrics and solved counts.

### 4.4 Dev-only calibration gate (anti-ceiling/floor, no holdout tuning)

Before full run:
1. Run D0 baseline only on **dev** split for each family with fixed seed subset (3 calibration seeds).
2. Require dev solved_rate in [0.10, 0.85] and not all-equal trivial outputs.
3. If a family fails, mark family `INELIGIBLE` and do not run full experiment until family spec is revised in a new prereg revision (no holdout inspection).
4. Calibration artifact is saved; holdout is not evaluated during calibration.

## 5. Phase 4 — Statistical design

### 5.1 Outcomes

| Outcome | Type | Definition |
|---|---|---|
| Holdout solved per 100 evals | Primary | solved holdout tasks / holdout evals * 100, fixed 600 holdout evals |
| Holdout solved rate | Secondary | solved holdout tasks / 24 |
| Dev solved per 100 evals (fixed block) | Secondary | per fixed 120-eval block and overall dev |
| Dev-holdout gap | Secondary | dev solved/100 - holdout solved/100 (same metric family) |
| Generalization harm rate | Secondary | fraction of accepted proposals where holdout delta < 0 |
| Critique consequence rate | Secondary | fraction of D3 rounds where critic changed decision vs D2-style greedy counterfactual |
| Revision utility | Secondary | accepted revised proposals that improve holdout vs unrevised candidate |
| Rule trigger counts | Diagnostic | per rule ID, per condition |

### 5.2 Effect size and CI

- Per family per seed compute paired delta: `delta = metric(condition_candidate) - metric(condition_baseline)`.
- Report mean delta, paired bootstrap 95% CI (percentile), Cohen's d (paired), exact/sign-flip or bootstrap p as implemented by existing `algolab.statistics` (deterministic seed).
- Primary effect threshold (practically meaningful): **+0.20 solved tasks per 100 holdout evals** (~1.2 additional solved tasks per 600-eval holdout block) on a family; final claim requires gate pass, not just threshold.

### 5.3 Multiple-comparison correction

- Primary family-level tests: 3 families for H1. BH-FDR across those 3 p-values (q <= 0.05).
- H2 secondary: BH-FDR across its 3 family tests, reported separately (not pooled with H1).
- H3 sanity: reported separately.
- No optional stopping; no unreported family/hypothesis additions.

### 5.4 Seed count and power rationale

Protocol 245 used 5 seeds (too coarse; bootstrap CIs unstable). Protocol 246 proposes **N=20 paired seeds** (frozen list) per family/condition.

Rationale (practical, CPU-feasible):
- 20 seeds × 4 conditions × 3 families = 240 trial rows (4× 245). Each row is 1200 deterministic eval units; total 288k task-program evals, trivial for CPU.
- Paired design reduces variance from task/seed effects.
- With SD ~0.17 solved/100 (observed list-like variability) and n=20, approximate detectable paired mean delta is ~0.11–0.16 at 80% power (rough normal approximation); bootstrap CI will still be wide but materially better than n=5. 
- Minimum practically meaningful effect is set to +0.20 solved/100 evals; if true effect is smaller, result may be inconclusive (honestly reported).
- If dev-only calibration shows very low variance ceiling/floor risk remains, do not "add seeds after seeing holdout"; only pre-registered seed extension in a new protocol revision.

### 5.5 Acceptance / rejection criteria

- **PASS H1:** >=2/3 eligible families where D3-D1 paired delta 95% CI lower > 0 and BH q <= 0.05.
- **PASS H2:** >=2/3 eligible families where D3-D2 passes same gate.
- **FAIL:** gate not met.
- **INCONCLUSIVE:** insufficient eligible families (<2 after pre-registered calibration exclusions), integrity failure, or high variance with CI spanning both 0 and minimum meaningful effect. 
- No "trend", no one-sided narrative rescue.

### 5.6 Ties, failed runs, missing data

- Ties: delta 0; counted as non-pass.
- Eval/budget/schema mismatch: mark row invalid; do not silently drop. If any invalid row in primary family, family result is `INVALID` unless pre-registered rerun-from-manifest reproduces identically.
- Missing data: none expected (deterministic). Missing artifact => bundle verification failure.
- Crashes: fail closed; preserve partial logs; no manual patching of results.

## 6. Phase 5 — Anti-overfitting and integrity

| Risk | Protocol 245 evidence | 246 safeguard |
|---|---|---|
| Dev-set overfitting / harmful transfer | Arith accepted dev-improving moves hurt holdout | Critic R4/R5/R8 rules; acceptance requires minimum delta and no solved_rate collapse; report generalization gap; primary metric is holdout only |
| Critic gaming / arbitrary rejection | Critic never rejected (non-consequential) | Deterministic rule IDs + evidence refs logged; D2 control compares non-binding critic; reject reasons audited; no hidden rules |
| Selector bias | Selector accepted on dev improvement even when critic said revise | D3 selector binding rules; all overrides forbidden for hard fails |
| Repeated proposal loops | No loop, but possible in future | Policy checksum/fingerprint dedup (R7); max 1 revision/round; max 4 candidate slots |
| Unequal compute consumption | 245 budgets equal but dev slices confounded reporting | Fixed 1200 eval cap/row; fixed holdout 600; fixed dev 600; equal candidate slot counts; revisions consume slots |
| Held-out leakage | No evidence in 245; risk remains | Holdout evaluated once at end; no holdout in proposer/critic/selector inputs; static + runtime assertions; verifier scans logs |
| Post-hoc hypothesis changes | 245 prereg frozen | 246 prereg frozen before execution; any change => new protocol ID |
| Selective reporting | 245 reported negative result | All conditions/families/seeds/rule triggers reported; bundle checksums; append-only logs |
| Ceiling/floor benchmark | String ceiling, arith floor-adjacent | Dev-only calibration gate; replace string; keep list adjusted |
| Dev metric confound | 245 final dev metric used mixed slice sizes | Report per fixed 120-eval block metrics; final dev summary uses fixed-budget blocks only |

**Provenance requirements:** append-only JSONL hash-chained communication log; manifest with code revision, seeds, budgets, rule versions; checksums; clean-process verification command; no mutation of historical bundles.

## 7. Phase 6 — Deliverables for execution phase (when approved)

This design phase delivers only this document. Execution phase (separately approved) must produce:
- `spec/research/246_CONSEQUENTIAL_CRITICISM.md` frozen/preregistered for execution (this draft, revised only by explicit review).
- Additive code under `implementation/algolab/src/algolab/collab/` (new protocol-246 runner/agents/rules) without breaking 245.
- Tests for rule triggering, revision loop, budget equality, holdout isolation, D2 non-binding/D3 binding behavior, determinism.
- Sealed bundle under `implementation/algolab/experiments/protocol-246-v1/`.
- Raw machine-readable results, analysis, verification artifacts, negative-result-friendly report.

## 8. Condition-comparison table

| Dimension | D0 Static | D1 Single iterative | D2 Multi-role non-consequential control | D3 Multi-role consequential critic |
|---|---|---|---|---|
| Iteration | no | yes (4 rounds) | yes (4 rounds) | yes (up to 4 candidate slots) |
| Proposer | no | yes | yes | yes |
| Critic | no | no | yes (logs only) | yes (binding rules) |
| Selector | no | greedy self-rule | greedy (ignores critic) | rule-bound selector |
| Revision loop | no | no | no | yes, max 1/round, budgeted |
| Dev eval budget | 600 | 600 | 600 | 600 |
| Holdout eval budget | 600 | 600 | 600 | 600 |
| Total eval budget | 1200 | 1200 | 1200 | 1200 |
| Max candidate evals | 0 | 4 | 4 | 4 (some may be revisions) |
| Critic can change outcome | n/a | n/a | no | yes (by pre-registered rules) |
| Holdout used in selection | no | no | no | no |
| Primary role in inference | baseline | iteration control | non-consequential-collab control | treatment |

## 9. Budget-accounting specification

```text
Budget unit = one program evaluated against one task example-set.

Per condition/family/seed:
  DEV_INITIAL_EVAL      = 120
  DEV_CANDIDATE_SLOTS   = 4
  DEV_EVAL_PER_SLOT     = 120
  DEV_TOTAL             = 120 + 4*120 = 600
  HOLDOUT_FINAL_EVAL    = 600
  TOTAL                 = 1200

D0: DEV_INITIAL + 4*DEV_CONFIRM_BLOCKS(120, fixed, no adaptation) + HOLDOUT_FINAL = 1200
D1: DEV_INITIAL + 4 candidate evals + HOLDOUT_FINAL = 1200
D2: DEV_INITIAL + 4 candidate evals + HOLDOUT_FINAL = 1200 (critic logs only)
D3: DEV_INITIAL + up to 4 candidate eval slots (first attempts or revisions) + HOLDOUT_FINAL = 1200

Invariant checks (fail closed):
  total_evals_used == 1200
  dev_evals_used == 600
  holdout_evals_used == 600
  candidate_eval_count <= 4
  revision_eval_count <= 2 and revision_eval_count == 0 for D0/D1/D2
  holdout_eval_count == 1 and occurs after final selection
  no holdout task id appears in proposer/critic/selector inputs
```

## 10. Statistical analysis plan

1. **Freeze manifest** before run: families, seeds (20), budgets, rules, hypotheses, code revision.
2. **Run calibration (dev-only)** for family eligibility; record artifact.
3. **Execute** D0-D3 on eligible families with identical seeds/budgets.
4. **Verify bundle** (checksums, log hash chain, budget invariants, holdout isolation, schema).
5. **Compute metrics** from raw results only (no holdout-driven filtering).
6. **Primary analysis:** paired deltas per family seed for D3-D1; bootstrap 95% CI (B=5000, deterministic seed); BH-FDR q across 3 families.
7. **Secondary:** D3-D2, D1-D0, generalization gap, rule-trigger and consequence rates.
8. **Decision:** apply prereg gates; report PASS/FAIL/INCONCLUSIVE per hypothesis.
9. **Sensitivity (labeled non-primary):** solved_rate metric, exclude no rows, permutation check.
10. **Report** negative or inconclusive outcome with same completeness as positive.

## 11. Anticipated failure modes

| Failure mode | Detection | Handling |
|---|---|---|
| D3 critic still never triggers | rule-trigger counts all zero | report as design failure; do not claim criticism tested |
| D3 critic triggers but hurts performance | H1/H2 fail; negative deltas | report negative result |
| Critic over-rejects (arbitrary veto) | D3 accepts far fewer than D1/D2 with no holdout gain | report as harmful over-constraint |
| Revision slots consumed with no benefit | slot accounting + outcome comparison | report cost-of-criticism |
| Benchmark ceiling/floor persists | dev calibration or observed holdout distributions | mark family ineligible/inconclusive; no retune on holdout |
| Dev-holdout gap remains large | gap metric | report overfit; no threshold relaxation |
| D2 differs from D1 unexpectedly | compare D1 vs D2 | investigate message/protocol side effects |
| Non-determinism | replay/checksum mismatch | fail closed; invalidate run |
| Insufficient power | wide CIs spanning 0 and meaningful threshold | report inconclusive |

## 12. Traceability table (every Protocol 245 finding -> Protocol 246 response)

| Protocol 245 finding (evidence) | Protocol 246 design response |
|---|---|
| All H1/H2/H3 failed (0/3 families passed) | New protocol ID; 245 frozen; no threshold rescue; same honesty gates. |
| 23 policy transitions occurred | Preserve iterative policy versioning and append-only proposal records. |
| Critic accepted 75/75 proposals, 0 revise/reject, 0 risk flags | Consequential rule set with hard/soft fails; binding selector; logged rule outcomes; D2 control. |
| C1 and C3 identical on all 15 family/seed cells | D2 non-consequential control + D3 consequential critic; measure decision divergence and outcome divergence. |
| Critic evaluated before candidate dev eval (no candidate evidence) | Reorder: evaluate candidate first, then critique with candidate metrics. |
| Selector accepted even on "revise" when dev improved | Selector binding: hard fails/reject rules cannot be overridden. |
| No revision loop | Bounded 1-revision/round, max 4 candidate slots total. |
| Critic rules never triggered by real failure mode | Rules target regression, minimal delta, instability, churn, dedup, missing evidence. |
| String ceiling (24/24 holdout all conditions) | Replace string with `token_rewrite`; dev-only calibration gate. |
| Arith harmful transfer (dev gains hurt holdout) | R4/R5 overfit/instability guards; generalization-gap reporting; holdout remains primary. |
| List inconclusive (positive mean, q=0.171) | Retain/adjust list; increase seeds to 20; keep prereg gate. |
| Dev metric confound (different slice sizes) | Fixed-budget per-block dev reporting; holdout fixed 600. |
| 5 seeds underpowered | 20 paired seeds with power rationale. |
| No integrity defects found (budgets/log/holdout isolation OK) | Preserve and extend verifier/budget/holdout/log invariants. |
| Collaboration mechanism existed but not collaboration value | Primary claim requires D3>D1 (and mechanism check D3>D2) under equal budget. |

## 13. What a result would establish

### Positive (all required)
- H1 PASS: consequential criticism improves holdout generalization over single-agent iterative search under equal budget on >=2/3 eligible families.
- H2 PASS: improvement is attributable to consequential criticism beyond critic presence.
- Integrity checks pass; no holdout leakage; budgets equal; deterministic replay verified.
**Establishes:** bounded evidence that deterministic evidence-grounded criticism can improve holdout generalization in this task suite. **Does not establish:** LLM-agent improvement, AGI, recursive self-improvement, or transfer to real-world tasks.

### Negative
- H1/H2 fail with valid integrity.
**Establishes:** this criticism mechanism did not improve holdout generalization under this benchmark/budget. Valuable negative result.

### Inconclusive
- <2 eligible families, integrity failure, or CIs too wide around meaningful threshold.
**Establishes:** experiment not diagnostic; report why (power, benchmark, rule non-trigger, etc.).

## 14. Strict operating rules for this document

- DESIGN ONLY. No implementation code modified. No Protocol 246 executed.
- Protocol 245 remains frozen and unchanged.
- No held-out data used to tune this design.
- No LLM APIs, paid services, GPUs, or proprietary datasets.
- Deterministic, CPU-friendly, independently reproducible.

## 15. Stop condition

Design draft complete. **Do not begin implementation until this design is independently reviewed and explicitly approved.**
