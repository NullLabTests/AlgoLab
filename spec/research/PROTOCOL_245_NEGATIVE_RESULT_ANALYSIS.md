# PROTOCOL 245 — Negative Result Investigation (Read-Only)

- Date: 2026-12-12
- Scope: read-only diagnostic of existing pilot output. **No implementation code, preregistration, thresholds, task generators, or historical bundles were modified.**
- Source commit: `883e9f6` (`protocol-245: add collaborative iterative optimization harness`)
- Original pilot output (preserved, not overwritten): `/tmp/opencode/p245_full`
- Preserved copy: `/tmp/opencode/p245_full_preserved`
- Checksums recorded: `/tmp/opencode/p245_full_preserved/SHA256SUMS.txt` (copied into this report below)

## 1. Evidence preservation

- Copied `/tmp/opencode/p245_full/` to `/tmp/opencode/p245_full_preserved/` before analysis.
- Verified byte-identical copy for all 7 artifacts (manifest/raw_results/communication/summary/analysis/log_verification/checksums).
- Did **not** rerun with altered parameters. Did **not** use held-out results to select strategies.

```
255ae76174dd8661b75a8273a4a9a7627895c407f29450c03cf2c9f925c9c96a  manifest.json
deec3e76dd73803ffff6b9567a84352e6d8954faeb3b019cccaa3217ad8fa409  raw_results.json
882aac2fb5301da2195fd965f9b234755fc602788692862af3e74eb3f7239b35  communication.jsonl
d0a6d346826a2bc710b3793401f830631a879a18051b544e1c37388836b9f1d3  summary.json
3bf22b8c6ba7f6546b50a7f9373662a5015e49bb31a1cfb089a2e357e44313cb  analysis.json
92c6b4871455a7ba95cf4038635e5dfb3a27d17c95445fcdfef15a05a77c8bc1  log_verification.json
17f768d71d61b757c5d3bcf498b39c8502bf7fe0ca123a1134dd8f316a2087bb  checksums.json
```

## 2. Integrity audit (independent checks)

| Check | Result | Evidence |
|---|---|---|
| Bundle verifier (`collab-verify`) | PASS | `verified:true`, `errors:[]`, `log_verified:true`, `checksums_checked:6` on preserved copy |
| Append-only hash-chained log | PASS | verifier confirmed; 684 entries total |
| Budget equality | PASS | 60/60 rows: `dev_evals_used=600`, `holdout_evals_used=600`, `total=1200` |
| Held-out contamination in messages | PASS (no evidence found) | 0 message payloads contained `holdout_tasks`/`holdout_examples`/holdout split refs; no `holdout_eval` evidence refs in agent messages |
| Condition/family coverage | PASS | 4 conditions × 3 families × 5 seeds = 60 rows |
| Historical bundles touched | PASS | none touched; this analysis is additive |
| Preregistration touched | PASS | not modified |

**Audit conclusion:** No implementation defect was found that invalidates the recorded pilot as a *recorded run*. There are design/interpretability defects (below) that limit what the run can claim.

## 3. Per-family results (all 4 conditions)

Primary metric: `holdout_solved_per_100_evals` (higher is better). Holdout budget fixed to 600 evals for every condition/family/seed. Dev budget fixed to 600.

### arith

| Condition | holdout solved/100 (per seed) | mean | sd | holdout solved (tasks/24) | dev solved/100 mean (reporting) | dev solved (tasks/24) | accepted proposals | collab rounds (C3) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C0_conventional_static | [0.5, 0.5, 0.5, 0.5, 0.5] | 0.500000 | 0.000000 | [3, 3, 3, 3, 3] | 0.666667 | [4, 4, 4, 4, 4] | [0, 0, 0, 0, 0] | n/a |
| C1_single_iterative | [0.5, 0.5, 0.0, 0.666667, 0.166667] | 0.366667 | 0.273861 | [3, 3, 0, 4, 1] | 1.333333 | [1, 1, 2, 2, 2] | [0, 0, 1, 1, 1] | n/a |
| C2_multi_non_iterative | [0.5, 0.5, 0.5, 0.5, 0.5] | 0.500000 | 0.000000 | [3, 3, 3, 3, 3] | 1.000000 | [3, 3, 3, 3, 3] | [0, 0, 0, 0, 0] | [1, 1, 1, 1, 1] |
| C3_multi_iterative | [0.5, 0.5, 0.0, 0.666667, 0.166667] | 0.366667 | 0.273861 | [3, 3, 0, 4, 1] | 1.333333 | [1, 1, 2, 2, 2] | [0, 0, 1, 1, 1] | [4, 4, 4, 4, 4] |

<details><summary>Seed-level detail</summary>

| condition | seed | dev solved/24 | dev solved/100 (reported) | holdout solved/24 | holdout solved/100 | accepted | messages | total evals |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C0_conventional_static | 101 | 4/24 | 0.666667 | 3/24 | 0.500000 | 0 | 2 | 1200 |
| C0_conventional_static | 103 | 4/24 | 0.666667 | 3/24 | 0.500000 | 0 | 2 | 1200 |
| C0_conventional_static | 107 | 4/24 | 0.666667 | 3/24 | 0.500000 | 0 | 2 | 1200 |
| C0_conventional_static | 109 | 4/24 | 0.666667 | 3/24 | 0.500000 | 0 | 2 | 1200 |
| C0_conventional_static | 113 | 4/24 | 0.666667 | 3/24 | 0.500000 | 0 | 2 | 1200 |
| C1_single_iterative | 101 | 1/24 | 0.833333 | 3/24 | 0.500000 | 0 | 8 | 1200 |
| C1_single_iterative | 103 | 1/24 | 0.833333 | 3/24 | 0.500000 | 0 | 8 | 1200 |
| C1_single_iterative | 107 | 2/24 | 1.666667 | 0/24 | 0.000000 | 1 | 8 | 1200 |
| C1_single_iterative | 109 | 2/24 | 1.666667 | 4/24 | 0.666667 | 1 | 8 | 1200 |
| C1_single_iterative | 113 | 2/24 | 1.666667 | 1/24 | 0.166667 | 1 | 8 | 1200 |
| C2_multi_non_iterative | 101 | 3/24 | 1.000000 | 3/24 | 0.500000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 103 | 3/24 | 1.000000 | 3/24 | 0.500000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 107 | 3/24 | 1.000000 | 3/24 | 0.500000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 109 | 3/24 | 1.000000 | 3/24 | 0.500000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 113 | 3/24 | 1.000000 | 3/24 | 0.500000 | 0 | 3 | 1200 |
| C3_multi_iterative | 101 | 1/24 | 0.833333 | 3/24 | 0.500000 | 0 | 12 | 1200 |
| C3_multi_iterative | 103 | 1/24 | 0.833333 | 3/24 | 0.500000 | 0 | 12 | 1200 |
| C3_multi_iterative | 107 | 2/24 | 1.666667 | 0/24 | 0.000000 | 1 | 12 | 1200 |
| C3_multi_iterative | 109 | 2/24 | 1.666667 | 4/24 | 0.666667 | 1 | 12 | 1200 |
| C3_multi_iterative | 113 | 2/24 | 1.666667 | 1/24 | 0.166667 | 1 | 12 | 1200 |

</details>

### list

| Condition | holdout solved/100 (per seed) | mean | sd | holdout solved (tasks/24) | dev solved/100 mean (reporting) | dev solved (tasks/24) | accepted proposals | collab rounds (C3) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C0_conventional_static | [2.166667, 2.166667, 2.166667, 2.166667, 2.166667] | 2.166667 | 0.000000 | [13, 13, 13, 13, 13] | 1.166667 | [7, 7, 7, 7, 7] | [0, 0, 0, 0, 0] | n/a |
| C1_single_iterative | [2.333333, 2.333333, 2.666667, 2.5, 2.666667] | 2.500000 | 0.166667 | [14, 14, 16, 15, 16] | 3.000000 | [2, 2, 4, 2, 8] | [1, 1, 1, 1, 2] | n/a |
| C2_multi_non_iterative | [2.333333, 2.333333, 2.666667, 2.5, 2.833333] | 2.533333 | 0.217307 | [14, 14, 16, 15, 17] | 2.733333 | [7, 7, 8, 8, 11] | [1, 1, 1, 1, 1] | [1, 1, 1, 1, 1] |
| C3_multi_iterative | [2.333333, 2.333333, 2.666667, 2.5, 2.666667] | 2.500000 | 0.166667 | [14, 14, 16, 15, 16] | 3.000000 | [2, 2, 4, 2, 8] | [1, 1, 1, 1, 2] | [4, 4, 4, 4, 4] |

<details><summary>Seed-level detail</summary>

| condition | seed | dev solved/24 | dev solved/100 (reported) | holdout solved/24 | holdout solved/100 | accepted | messages | total evals |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C0_conventional_static | 101 | 7/24 | 1.166667 | 13/24 | 2.166667 | 0 | 2 | 1200 |
| C0_conventional_static | 103 | 7/24 | 1.166667 | 13/24 | 2.166667 | 0 | 2 | 1200 |
| C0_conventional_static | 107 | 7/24 | 1.166667 | 13/24 | 2.166667 | 0 | 2 | 1200 |
| C0_conventional_static | 109 | 7/24 | 1.166667 | 13/24 | 2.166667 | 0 | 2 | 1200 |
| C0_conventional_static | 113 | 7/24 | 1.166667 | 13/24 | 2.166667 | 0 | 2 | 1200 |
| C1_single_iterative | 101 | 2/24 | 1.666667 | 14/24 | 2.333333 | 1 | 8 | 1200 |
| C1_single_iterative | 103 | 2/24 | 1.666667 | 14/24 | 2.333333 | 1 | 8 | 1200 |
| C1_single_iterative | 107 | 4/24 | 3.333333 | 16/24 | 2.666667 | 1 | 8 | 1200 |
| C1_single_iterative | 109 | 2/24 | 1.666667 | 15/24 | 2.500000 | 1 | 8 | 1200 |
| C1_single_iterative | 113 | 8/24 | 6.666667 | 16/24 | 2.666667 | 2 | 8 | 1200 |
| C2_multi_non_iterative | 101 | 7/24 | 2.333333 | 14/24 | 2.333333 | 1 | 3 | 1200 |
| C2_multi_non_iterative | 103 | 7/24 | 2.333333 | 14/24 | 2.333333 | 1 | 3 | 1200 |
| C2_multi_non_iterative | 107 | 8/24 | 2.666667 | 16/24 | 2.666667 | 1 | 3 | 1200 |
| C2_multi_non_iterative | 109 | 8/24 | 2.666667 | 15/24 | 2.500000 | 1 | 3 | 1200 |
| C2_multi_non_iterative | 113 | 11/24 | 3.666667 | 17/24 | 2.833333 | 1 | 3 | 1200 |
| C3_multi_iterative | 101 | 2/24 | 1.666667 | 14/24 | 2.333333 | 1 | 12 | 1200 |
| C3_multi_iterative | 103 | 2/24 | 1.666667 | 14/24 | 2.333333 | 1 | 12 | 1200 |
| C3_multi_iterative | 107 | 4/24 | 3.333333 | 16/24 | 2.666667 | 1 | 12 | 1200 |
| C3_multi_iterative | 109 | 2/24 | 1.666667 | 15/24 | 2.500000 | 1 | 12 | 1200 |
| C3_multi_iterative | 113 | 8/24 | 6.666667 | 16/24 | 2.666667 | 2 | 12 | 1200 |

</details>

### string

| Condition | holdout solved/100 (per seed) | mean | sd | holdout solved (tasks/24) | dev solved/100 mean (reporting) | dev solved (tasks/24) | accepted proposals | collab rounds (C3) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C0_conventional_static | [4.0, 4.0, 4.0, 4.0, 4.0] | 4.000000 | 0.000000 | [24, 24, 24, 24, 24] | 4.000000 | [24, 24, 24, 24, 24] | [0, 0, 0, 0, 0] | n/a |
| C1_single_iterative | [4.0, 4.0, 4.0, 4.0, 4.0] | 4.000000 | 0.000000 | [24, 24, 24, 24, 24] | 13.333333 | [16, 16, 16, 16, 16] | [0, 0, 0, 0, 0] | n/a |
| C2_multi_non_iterative | [4.0, 4.0, 4.0, 4.0, 4.0] | 4.000000 | 0.000000 | [24, 24, 24, 24, 24] | 8.000000 | [24, 24, 24, 24, 24] | [0, 0, 0, 0, 0] | [1, 1, 1, 1, 1] |
| C3_multi_iterative | [4.0, 4.0, 4.0, 4.0, 4.0] | 4.000000 | 0.000000 | [24, 24, 24, 24, 24] | 13.333333 | [16, 16, 16, 16, 16] | [0, 0, 0, 0, 0] | [4, 4, 4, 4, 4] |

<details><summary>Seed-level detail</summary>

| condition | seed | dev solved/24 | dev solved/100 (reported) | holdout solved/24 | holdout solved/100 | accepted | messages | total evals |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C0_conventional_static | 101 | 24/24 | 4.000000 | 24/24 | 4.000000 | 0 | 2 | 1200 |
| C0_conventional_static | 103 | 24/24 | 4.000000 | 24/24 | 4.000000 | 0 | 2 | 1200 |
| C0_conventional_static | 107 | 24/24 | 4.000000 | 24/24 | 4.000000 | 0 | 2 | 1200 |
| C0_conventional_static | 109 | 24/24 | 4.000000 | 24/24 | 4.000000 | 0 | 2 | 1200 |
| C0_conventional_static | 113 | 24/24 | 4.000000 | 24/24 | 4.000000 | 0 | 2 | 1200 |
| C1_single_iterative | 101 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 8 | 1200 |
| C1_single_iterative | 103 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 8 | 1200 |
| C1_single_iterative | 107 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 8 | 1200 |
| C1_single_iterative | 109 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 8 | 1200 |
| C1_single_iterative | 113 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 8 | 1200 |
| C2_multi_non_iterative | 101 | 24/24 | 8.000000 | 24/24 | 4.000000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 103 | 24/24 | 8.000000 | 24/24 | 4.000000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 107 | 24/24 | 8.000000 | 24/24 | 4.000000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 109 | 24/24 | 8.000000 | 24/24 | 4.000000 | 0 | 3 | 1200 |
| C2_multi_non_iterative | 113 | 24/24 | 8.000000 | 24/24 | 4.000000 | 0 | 3 | 1200 |
| C3_multi_iterative | 101 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 12 | 1200 |
| C3_multi_iterative | 103 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 12 | 1200 |
| C3_multi_iterative | 107 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 12 | 1200 |
| C3_multi_iterative | 109 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 12 | 1200 |
| C3_multi_iterative | 113 | 16/24 | 13.333333 | 24/24 | 4.000000 | 0 | 12 | 1200 |

</details>

## 4. Hypothesis outcomes (pre-registered gates)

Gate (per hypothesis): >=2/3 families with paired bootstrap 95% CI lower > 0 AND BH-FDR q <= 0.05. Bootstrap iterations=2000, seed=245 (from bundle).

### H1: C0_conventional_static vs C3_multi_iterative — **FAIL** (0/3 families passed)

| family | delta mean (C3-baseline) | 95% CI low | 95% CI high | p | BH q | Cohen d | gate pass |
|---|---:|---:|---:|---:|---:|---:|---:|
| arith | -0.133333 | -0.366667 | 0.066667 | 0.498751 | 0.7481259370314843 | -0.688529607625285 | False |
| list | 0.333333 | 0.199999 | 0.466667 | 0.056972 | 0.17091454272863568 | 2.828418639481789 | False |
| string | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.0 | 0.0 | False |

### H2: C1_single_iterative vs C3_multi_iterative — **FAIL** (0/3 families passed)

| family | delta mean (C3-baseline) | 95% CI low | 95% CI high | p | BH q | Cohen d | gate pass |
|---|---:|---:|---:|---:|---:|---:|---:|
| arith | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.0 | 0.0 | False |
| list | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.0 | 0.0 | False |
| string | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.0 | 0.0 | False |

### H3: C2_multi_non_iterative vs C3_multi_iterative — **FAIL** (0/3 families passed)

| family | delta mean (C3-baseline) | 95% CI low | 95% CI high | p | BH q | Cohen d | gate pass |
|---|---:|---:|---:|---:|---:|---:|---:|
| arith | -0.133333 | -0.366667 | 0.066667 | 0.498751 | 1.0 | -0.688529607625285 | False |
| list | -0.033333 | -0.100000 | 0.000000 | 1.000000 | 1.0 | -0.17213173250252528 | False |
| string | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.0 | 0.0 | False |

## 5. Why each hypothesis failed (evidence vs plausible explanation)

### H1 (C3 > C0): FAIL
- **Demonstrated:** No family passed the gate. `arith` mean delta negative (-0.133333, CI crosses 0). `list` positive mean delta (+0.333333) but q=0.171 (fails q<=0.05) and only 5 seeds. `string` exact tie (0.0).
- **Demonstrated:** C3 accepted 3 policies on arith and 6 on list but holdout mean was worse on arith and not significantly better on list.
- **Plausible (not proven):** task suite too small/noisy, strategy grammar too weak, or budget split not giving enough signal for selection.

### H2 (C3 > C1): FAIL (identical outcomes)
- **Demonstrated:** C1 and C3 produced identical final policies, identical dev/holdout metrics, and identical acceptance counts for every family/seed (15/15 matched rows).
- **Demonstrated:** Critic emitted 75/75 "accept" recommendations with no risk flags; Selector accepted when dev efficiency improved (same as C1 greedy rule). Collaboration messages were recorded but did not change any decision outcome.
- **Plausible:** critic/selector rules too permissive or too aligned with proposer; no mechanism forcing meaningful disagreement.

### H3 (C3 > C2): FAIL
- **Demonstrated:** On arith C3 was worse than C2 (delta -0.133333). On list C3 slightly worse than C2 (-0.033333). On string tie. C2 (one-round multi-agent) produced same or better holdout than C3 in this pilot.
- **Demonstrated:** Iteration did not accumulate benefit; on arith it coincided with harmful transfer.

## 6. Family-specific interpretation

### arith — harmful transfer / underpowered negative signal
- Holdout solved only 0–4/24 tasks (low signal). C0 stable at 3/24 holdout. C1/C3 accepted some dev-improving policies (seeds 107/109/113) but holdout became 0,4,1 vs 3,3,3 baseline.
- Demonstrated: dev improvement (per reported dev metric) did not transfer to holdout; transfer was negative in 2/3 accepted cases.
- Ceiling/floor: neither full ceiling nor full floor, but very low solve rate (floor-adjacent).

### list — weak positive signal, underpowered / gate fail
- Holdout 13–17/24 (mid-range, diagnostic range). C1/C2/C3 all slightly above C0 mean (+0.333 to +0.367 holdout/100).
- But CI lower bound for H1 was 0.200 (>0) while q=0.171 (>0.05), so fails prereg gate; H3 slightly negative vs C2.
- Demonstrated: no reliable collaborative/iterative advantage over simpler baselines. Possible small improvement over static baseline, but not confirmed under prereg multiplicity/power.

### string — ceiling / non-diagnostic
- All conditions solved 24/24 holdout tasks on every seed (holdout/100 = 4.0). No accepted proposals. C1/C3 dev slices show 16/24 solved in 120-eval slices (metric artifact of budget slicing), but holdout is ceiling.
- Demonstrated: task family is too easy / ceiling for this budget and cannot detect improvement.

## 7. Communication / collaboration audit

- Total log entries: 684. Messages: 345 (proposer 135, selector 135, critic 75). Policy accepted: 23.
- C3 had real multi-role rounds (proposer+critic+selector) recorded for 4 rounds × 5 seeds × 3 families = 60 round-contexts; critic messages present (60 for C3, 15 for C2).
- But critic recommendations were 75/75 accept, 0 revise, 0 reject; no risk flags.
- C1 and C3 outcomes identical across all 15 family×seed cells: collaboration did **not** produce meaningfully different decisions or outcomes in this run.
- This means the experiment exercised the collaboration *mechanism/logging*, but did not demonstrate collaboration *value*.

## 8. Measurement/interpretability defects (confirmed)

1. **Dev metric confound (confirmed):** `dev_solved_per_100_evals` in final results is the last recorded dev metric (often a 120-eval or 300-eval slice), while C0 uses a 600-eval dev slice. Since solved_per_100 = solved/budget_slice*100, smaller slices can look artificially high/low depending on when solves occur. Primary holdout metric is fixed-budget (600) and comparable; dev metric is not safely comparable across conditions as reported.
2. **Ceiling family (confirmed):** `string` holdout is 100% solved by baseline; no headroom.
3. **Critic non-influence (confirmed):** critic always accepted and selector rule also accepted on dev improvement even for "revise"; no observed decision divergence from C1.
4. **Possible selection-on-dev overfitting signal (plausible):** arith accepted dev-improving policies hurt holdout. Needs round-level counterfactual trace to confirm causality.

No defect found that indicates budget cheating, holdout leakage, or log tampering.

## 9. Answers to required scientific questions

1. **Did iterative modification actually occur?** Yes. 23 policy proposals were accepted and policy IDs changed (C1/C3 arith 3 each, list 6 each; C2 list 5).
2. **Did collaboration produce meaningfully different decisions?** No, not in outcomes. Messages/roles were recorded, but C1 and C3 were identical for every family/seed and critic gave 75/75 accept with no risk flags.
3. **Did any strategy improve during development?** Partially/unclear. Some accepted moves satisfied the dev-improvement acceptance rule; but reported dev metric is confounded by slice size, so magnitude is not reliably interpretable from final rows alone. Round-level dev_eval entries exist in the log (evidence available).
4. **Did any development improvement transfer to held-out tasks?** Not reliably. List shows small positive mean deltas vs C0 but fails prereg gate; arith shows negative mean transfer for iterative conditions; string ceiling.
5. **Was the experiment capable of detecting meaningful improvements?** Partially. List had headroom; string did not (ceiling). Arith was low-signal/high-variance. Overall power was limited (5 seeds, 3 families, small effect/noise ratio).
6. **Are the negative findings interpretable?** Yes, but narrowly. Interpretable as: *this specific bounded harness/run did not demonstrate collaborative iterative improvement; collaboration mechanism did not affect decisions; one family ceiling; one family showed harmful transfer; one family underpowered positive trend*. Not interpretable as evidence that collaboration/iteration cannot work.

## 10. Confirmed defects / unresolved questions / next-experiment recommendation

### Confirmed defects
- Dev metric reporting confound across budget slices (comparability defect).
- String family ceiling (task-design defect for detectability).
- Critic/selector non-influence (collaboration-design defect for H2 test).

### Unresolved scientific questions
- Can a critic with veto/repair power change outcomes vs single-agent under same budget?
- Is list-family positive trend real with more seeds / better power?
- Does harmful arith transfer persist with a different strategy grammar or acceptance rule (e.g., require holdout-like proxy / cross-family dev stability)?
- What is the minimum detectable effect for this design?

### Recommendation for Protocol 246 (design only; not executed)
- Keep prereg-245 frozen as negative result. Do not rescue by threshold changes.
- Fix dev-metric reporting (report per-round comparable metrics and final fixed-budget dev eval).
- Replace/repair ceiling `string` family or recalibrate difficulty to avoid 100% baseline solve.
- Make critic consequential: allow reject/revise that blocks acceptance; require selector to justify override with evidence.
- Add acceptance guard against dev-overfit (e.g., require improvement on >=2 dev families / stability check) before holdout.
- Increase seeds/power only after fixing metric/reporting defects; keep budgets equal and holdout sealed.
- Pre-register Protocol 246 as a new protocol with new bundle; do not alter 245 artifacts.

## 11. Stop condition

Investigation complete. No code changed. No reruns with altered parameters. No prereg edits. Report is diagnostic only.
