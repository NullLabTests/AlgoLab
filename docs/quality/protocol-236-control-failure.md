# Protocol 236 — Machinery-Invariant Control Failure

- **Date:** 2026-12-25
- **Protocol spec (pre-registered, unchanged):**
  `spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md`
- **Executed grid:** `protocol-236-v1` (hpo, trials 96, episodes 2, budget
  150, prior 20/family, seeds 101/11/7, top-k 3, frozen 10 arms, no
  ablations, alpha margin 0.0035, beta/gamma margin 0.005).
- **Verdict:** **machinery-invariant control FAILED → comparison VOID.**
  No confirmatory claim may be drawn from this execution.
- **Preserved artifacts (non-evidence):**
  `implementation/algolab/experiments/_void/protocol-236-v1-2026-12-25/`
- **Control record:** `machinery-control.json` in that archive; `VOID.md`
  marks the directory non-evidence.

## 1. What happened

The frozen full-grid driver completed (96 trials, all 10 arms, 57,640
attempts; workload/task versions 1.2.0, gate 1.1.0) and wrote the complete
artifact tree, including a harness self-consistency verdict of `true` in
`reproducibility.json`. That verdict only checks manifest/statistics
metadata; it is not the pre-registered control.

Running `scripts/check_236_machinery_control.py` against sealed
`protocol-235-v1` returned exit status 1:

```json
{
  "check": "protocol-236 machinery-invariant control",
  "families": ["beta", "gamma"],
  "pass": false,
  "problems": [
    "adaptive/beta[45]: differs in ['discovery', 'effect_1', 'effect_2', 'mean_effect', 'operator']",
    "adaptive-cost-aware/beta[57]: differs in ['discovery', 'effect_1', 'effect_2', 'mean_effect', 'operator']",
    "adaptive-cost-aware-family/beta[242]: differs in ['effect_1', 'effect_2', 'mean_effect', 'operator']"
  ],
  "records_compared": 14400,
  "trials": [0, 31]
}
```

The checker reports the first differing record per arm/family. Across the
full trials 0..31 control slice:

| Arm | Main-beta differing records / 480 | Trials |
|---|---:|---|
| adaptive | 15 | 3, 16, 26 |
| adaptive-cost-aware | 9 | 3, 16 |
| adaptive-cost-aware-family | 18 | 16, 26 |
| other 7 arms | 0 | — |

All 4,800 held-out-gamma control records match. Alpha records differ where
the registered margin change flips discoveries, as expected. Total beta
mismatch: **42 of 4,800 records**, in three adaptive arms.

Because spec §4 requires trials 0..31 beta and gamma outcomes to
byte-reproduce `protocol-235-v1` and §5 explicitly says a control failure
invalidates the comparison, no H1–H4 interpretation is made here. The raw
`statistics.json` / `report.md` remain archived only for provenance.

## 2. Root cause

This is deterministic cross-episode RNG coupling in the adaptive policy, not
dataset/library nondeterminism and not a difference in workload gating.

1. `PolicyComparison.run()` and `run_held_out()` construct one policy per
   `(arm, trial)` with `rng_seed = analysis_seed + arm_seed + trial`, then
   reuse that same policy (and `random.Random` instance) for every episode in
   the trial (`src/algolab/search/harness.py`).
2. In the main comparison the rotation is `["alpha", "beta"]`. For
   `AdaptivePolicy` and its cost-aware/family subclasses, `select()` draws one
   `self._rng.betavariate(a, b)` per operator (7 draws/selection), and each
   attempt's discovery flag updates that family's Beta posterior.
3. Python's `random.Random.betavariate` delegates to `gammavariate`, whose
   acceptance-rejection loop consumes a parameter-dependent number of
   underlying RNG values. Raising alpha discoveries with the 0.0035 margin
   changes alpha posterior shapes, so alpha consumes a different number of
   RNG values even though both runs execute exactly 15 selections per
   episode. Beta then starts from a shifted RNG state, changing its operator
   choices and outcomes for the three adaptive arms.
4. `adaptive-cost-aware-family` has the same coupling: its beta posterior
   initialization comes from the family snapshot (unaffected by alpha), but
   its selection stream still shares the trial RNG on which alpha ran.
5. The other seven arms do not update Beta parameters in a way that changes
   RNG consumption (static/knowledge-informed are deterministic; random uses
   a fixed number of draws; family/commit/alloc policies are deterministic
   after prior lookup). Held-out gamma uses a fresh policy per trial and only
   gamma episodes, so it matches.

Direct replay confirms the mechanism: replaying adaptive trials 3, 16 and 26
with the recorded alpha discovery flags reproduces each bundle's recorded
alpha operator stream and predicts its recorded beta selections while showing
different RNG internal state entering beta (for example, trial 3 state index
88 in 235 vs 160 in 236). With the same alpha flags, the beta posterior is
identical across bundles; only the RNG position differs.

## 3. Why the run cannot be salvaged as Protocol 236 evidence

- The pre-registered control is part of the frozen decision rules, not a
  post-hoc diagnostic. It failed.
- Reseeding or isolating the RNG per episode would be a policy/seed-rule
  machinery change, not a bug fix that preserves the frozen 236 contract. It
  cannot be applied to this run or retroactively declared equivalent.
- Re-running with any change under the same `protocol-236-v1` label would
  violate the freeze. The full raw run is therefore archived as void rather
  than committed as a sealed canonical bundle.

## 4. Follow-up

The powered real-HPO promotion question remains unresolved. To ask it again
without this coupling, a fresh pre-registration/amendment must freeze an
episode-scoped RNG derivation (or another explicitly specified per-family
stream) and accept that policy trajectories will differ from 235. The
existing Protocol 236 registered lever implementation/tests remain valid;
only this execution's control outcome is void.
