# Protocol 246 — Pre-Execution Amendment A (Versioned)

**Status:** Draft amendment (not executed). Preserves original `246_CONSEQUENTIAL_CRITICISM.md` (commit `96c8400`).
**Date:** 2026-12-12
**Reason:** Independent audit `1156f85` found blocking design/implementation mismatches before preregistered execution.

## Preserved original
- Original design remains unchanged: `spec/research/246_CONSEQUENTIAL_CRITICISM.md` (commit `96c8400`).

## Amendments (pre-execution only)

1. **Budget fairness claim (clarified, no invented equivalence).**
   - The harness enforces/measures **evaluation-budget equality**: 1200 eval units/condition/family/seed (600 dev + 600 holdout), 4 candidate slots, revision eval consumes slot.
   - The harness also records **resource counters** (proposal/critique/selector/revision/holdout calls, wall-clock measured locally but excluded from deterministic artifact equality). 
   - **Not claimed:** equal total computational expenditure. Proposal/critic/selector overhead differs by condition and is not converted to eval units.
   - Any preregistered execution must report both: eval-budget equality (invariant) and measured compute counters/limitations.

2. **Statistical gates (strengthened to match audit).**
   - Outcomes: PASS / FAIL / INCONCLUSIVE (distinct).
   - Primary metric: holdout solved_per_100_evals (paired by seed/family).
   - Minimum practically meaningful effect: **+0.20 solved tasks / 100 evals**.
   - Family PASS requires: paired CI lower bound > 0 AND BH-FDR q <= 0.05 AND delta_mean >= 0.20.
   - Missing/misaligned/invalid rows, integrity failures, or insufficient evidence => INCONCLUSIVE (fail closed).
   - Bootstrap iterations for execution prereg: 5000 (deterministic seed).

3. **Calibration gate (required, dev-only).**
   - Run `collab-p246-calibrate` on dev split only before execution.
   - Calibration artifact records difficulty/headroom/variation/duplicate signatures/eligibility.
   - Holdout is never evaluated/used. If a family is ineligible, do not replace after seeing holdout; record and require new prereg decision.

4. **Execution freeze requirements.**
   - Freeze 20 paired seeds, condition defs, task suite version, budgets, metrics, min effect, bootstrap count, gates, calibration procedure, missing-data policy, code revision, schemas.
   - Default 5-seed config remains for smoke/determinism tests only; not for full preregistered claim.

## Non-changes
- No Protocol 245 mutation.
- No historical bundles changed.
- No draft pilot promoted to evidence.
