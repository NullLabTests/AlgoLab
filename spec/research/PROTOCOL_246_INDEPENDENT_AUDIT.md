# PROTOCOL 246 — Independent Implementation Audit (Read-Only)

- Date (UTC): 2026-12-12
- Mode: READ-ONLY audit (no implementation changes, no full experiment, no Protocol 245/historical mutation)
- Repo HEAD at audit: `ef466e9` (`main`)
- Design commit: `96c8400` (`protocol-246: preregistration design for consequential criticism`)
- Implementation commit: `ef466e9` (`protocol-246: implement consequential-criticism harness and tests`)
- Overall classification: **C. NOT READY — DESIGN OR IMPLEMENTATION REQUIRES REVISION**

## 1. Preserved current state

Git status at audit start:
```
?? implementation/algolab/experiments/protocol-246-draft-pilot-v1/
```

Draft pilot preserved (untracked, not overwritten/deleted/modified/promoted): `implementation/algolab/experiments/protocol-246-draft-pilot-v1/`

Draft pilot SHA256 checksums:
```
be433a1175887d766d7527e86a068947f5c34c11785c2773982de1f07382b3f7  ./analysis.json
357e4904fe447c4226a8e63bd9080b76cfbc2a4811899b2efc2da54acbe585e7  ./checksums.sha256
998bd62e357b7c3f68bbf8d84e81e4b2a4af1ac89edefb4dfb9b7630bef72beb  ./communication.jsonl
832cb8e1eaadb1346638544bd38f090510933e35b3488e1ae4d4d1bc220b1f75  ./manifest.json
ea4245647d98d9f41f3fcbee1926c61971f8aa100a94330b001113a1c03efdf0  ./raw_results.json
a455b2fb4341fe8cab8a90067db5f501bfa60f8aca0dd0a8184e87e67c4f49c5  ./summary.json
```

Draft pilot was not used to tune implementation/design/thresholds and is not treated as preregistered evidence.

## 2. Design-to-code traceability

| Design requirement | Implementation location | Evidence | Status | Notes |
|---|---|---|---|---|
| D0 static baseline | `implementation/algolab/src/algolab/collab_p246/runner.py: D0 branch runs fixed confirmation blocks (no adaptation), then one final holdout eval` | run_protocol_246() creates baseline_policy/default; D0 loop evaluates DEV_CONFIRM_BLOCK 4x and does not propose/critique/select; final_policy=current | PARTIAL | Eval-budget equalized via confirmation evals; no proposal/critic compute so total compute differs (see budget section). |
| D1 single-agent iterative | `runner.py D1 branch; agents unused except proposer/selector logic inline` | propose -> evaluate candidate (dev slot) -> greedy accept if cand_dev.solved_per_100_evals > current_dev.solved_per_100_evals; no critic/selector messages | PASS |  |
| D2 multi-role non-consequential critic | `runner.py D2 branch + agents.py CriticAgent/SelectorAgent(binding=False)` | D2 computes critique_msg, logs it, calls selector.decide(binding=False); selector ignores critique and uses greedy delta>0; no revision path because binding False => revision_available False | PASS |  |
| D3 evidence-grounded consequential critic | `runner.py D3 branch + agents.py SelectorAgent(binding=True)` | D3 sets binding=True, revision_available=binding and slots_remaining>0; selector rejects on hard fails/R3/R7, can return revise when soft fails and revision_available; runner performs one revision consuming slot then re-critiques and decides with revision_available False | PARTIAL | Mechanism exists structurally; no test demonstrates an actual triggered rule causing revision/reject in D3. Draft pilot was not used as evidence. |
| Candidate evaluation before criticism | `runner.py` | For D2/D3: proposal logged -> cand_dev = evaluate_strategy(...) -> dev_candidate_evals_used incremented -> critique.critique(...) receives candidate_dev | PASS |  |
| Critic access to actual candidate evidence | `agents.py CriticAgent.critique()` | Signature requires current_dev, candidate_dev, baseline_dev; rules R3-R8 use candidate/current/baseline metrics; evidence refs include dev_eval candidate/current/baseline | PASS |  |
| Machine-checkable criticism rules R0-R8 | `agents.py CriticAgent.critique()` | R0 schema/evidence/diff; R1 candidate eval present; R2 'holdout' string absent from proposal blob; R3 regression; R4 min_delta/noise guard; R5 solved_rate collapse; R6 churn (weight changes/epsilon/beam delta); R7 repeated fingerprint; R8 weak-vs-baseline. Returns checks/hard_fails/soft_fails/recommendation. | PARTIAL | Rules are machine-checkable but some differ from design text: R1 checks presence not budget mismatch; R2 is substring scan over proposal only; R4/R5/R8 semantics simplified; no rule enforces holdout absence in all inputs/logs. |
| Binding selector decisions in D3 | `agents.py SelectorAgent.decide(binding=True)` | Hard fail => reject; R3/R7 => reject; revise only when revision_available and soft fails; accept only for strong delta>=2*min_delta and no R5, or delta>0 and no soft fails; else reject | PASS |  |
| Non-binding critic control in D2 | `agents.py SelectorAgent.decide(binding=False); runner.py D2` | binding False returns greedy accept/reject by delta>0 and records ignored_critique_recommendation; runner never revises D2 | PASS |  |
| Bounded revision mechanism | `runner.py D3 revision block` | On binding revise decision and slots_remaining>0: one revision proposal evaluated (slot consumed), re-critiqued, final selector decide with revision_available=False; no second revision. candidate slots capped at 4. | PASS | Bounded by structure and slot budget; no explicit max_revisions_per_round counter but structurally one. |
| Policy versioning and decision provenance | `strategy.py, runner.py, log.py` | StrategyPolicy has version/parent_id/checksum/content/with_updates; runner stores policy_history with accepted/rejected entries, diffs, checksums; messages logged append-only with proposals/critiques/decisions/revisions | PASS |  |
| Append-only hash-chained communication logs | `collab_p246/log.py` | AppendOnlyLog appends seq/prev_hash/entry_hash over canonical JSON; verify() checks seq continuity, prev_hash linkage, recomputed hash | PASS |  |
| Development/holdout isolation | `tasks.py, runner.py, agents.py` | generate_task uses disjoint seed ranges (holdout offset 1000); runner passes dev_tasks/dev_task_dicts to proposer/critic only; holdout evaluated once via evaluate_strategy(... split='holdout' ...) after final selection; critic rule R2 rejects proposal containing 'holdout' string | PARTIAL | Structural isolation present; no runtime guard preventing accidental future misuse; verifier does not scan for holdout leakage; test only checks log payload strings superficially. |
| Deterministic task generation | `tasks.py, evaluator.py, runner.py` | Pure seeded RNG generation; fixed suite manifest; deterministic evaluator ordering with fixed seed and program_key tie-break; tests confirm deterministic raw results | PASS |  |
| Independent bundle verification | `collab_p246/bundle.py + CLI collab-p246-verify` | verify_bundle checks required files, checksums.sha256 entries, log hash chain, and basic budget/slot invariants from raw_results | PARTIAL | Independent verifier exists but incomplete vs design: no holdout-isolation scan, no schema validation, no manifest/code-revision check, no check for holdout_eval_count==1, no check revision_eval_count<=2 for D3, no check calibration gate artifact, no check seed/protocol freeze metadata. |
| D0-D3 equal total evaluation budgets (1200) | `runner.py, bundle.py, tests` | Budget ledger constants 120 initial + 4*120 slots/confirm + 600 holdout = 1200; runner asserts dev==600 holdout==600 total==1200; bundle verifies; tests assert invariants | PASS | Equal evaluation-unit budget is enforced. |
| Equal total computational budgets (proposal/critic/selector/revision overhead) | `not implemented as measurement/enforcement` | No wall-clock/CPU accounting; D0 does no proposal/critique/selection; D1 proposes only; D2/D3 propose+critique (+selector logic) and D3 may revise (extra proposal+critique+eval slot consumed). Proposal brute-forces program space over dev tasks. | FAIL | Design text emphasized equal eval budgets and stated message overhead separated; user audit requirement asks for total compute accounting. Current implementation accounts only for evaluator-call budgets, not total compute. |
| Dev-only calibration gate | `not found` | No calibration command/function/artifact in collab_p246 runner/CLI/tests; design section 4.4 requires dev-only D0 baseline calibration before full run | FAIL |  |
| 20 paired seeds frozen list / power rationale execution config | `runner.py default seeds [101,103,107,109,113]; CLI accepts --seeds` | DEFAULT_TRIAL_SEEDS has 5 seeds; no frozen 20-seed list; no manifest field for power rationale/min meaningful effect | FAIL |  |
| Statistical analysis per design (primary metric, CI, BH-FDR, min meaningful effect, PASS/FAIL/INCONCLUSIVE, missing/ties/invalid handling) | `collab_p246/analysis.py using algolab.statistics.analyze/benjamini_hochberg` | Uses holdout_solved_per_100_evals, paired bootstrap CI and permutation p-value via analyze(), BH across 3 families per hypothesis; gates PASS if >=2 families with CI low>0 and q<=0.05 else FAIL | PARTIAL | Core metric/CI/BH present. Missing: INCONCLUSIVE state, minimum practically meaningful effect (+0.20), handling of missing/invalid rows/ties/crashes, no calibration eligibility logic, no rule-trigger/consequence-rate analysis, no dev-holdout gap reporting, bootstrap iterations default 2000 not 5000. |
| Benchmark families arith_compose/list_transform/token_rewrite with headroom and no ceiling/floor | `collab_p246/tasks.py and programs.py` | Families exist with disjoint dev/holdout seed ranges and deterministic generators; token_rewrite replaces 245 string ceiling. Headroom not empirically calibrated by committed calibration artifact. | PARTIAL | Structural replacement present. No dev-only calibration evidence/artifact; draft pilot indicates possible floor behavior in some cells but draft pilot not used as tuning evidence. |
| Tests for rule triggering, revision loop, budget equality, holdout isolation, D2 non-binding/D3 binding behavior, determinism | `tests/test_collab_protocol246.py` | 3 tests: determinism+budget invariants+bundle verify; structural D2/D3 revision field/non-D3 no revisions; log holdout leak scan. Existing 245 tests still pass. | PARTIAL | Missing direct tests for actual R0-R8 triggering, actual D3 revision acceptance/rejection path, D2 non-binding when critique would reject, holdout isolation at agent boundary, and calibration gate. |

## 3. Budget fairness assessment

- Evaluation budget equalized: **True**
- Total compute equalized/measured: **False**
- Measures equal evaluation budgets: **True**
- Measures equal total computational budgets: **False**
- Measures both: **False**

Evidence:
- Manifest/runner enforce dev_initial 120 + 4*120 candidate/confirm slots + 600 holdout = 1200 for all conditions; bundle and tests verify.
- No runtime/CPU accounting. D0 performs no propose/critique/decision loops; D1 performs proposal+evaluation; D2 performs proposal+evaluation+critique+selector logging; D3 adds binding selection and possible revision (extra proposal+critique+evaluation slot). Proposal generation brute-forces program space over dev tasks.

Conclusion: **eval-unit budgets are equalized; total computational cost is not.** A 1200-eval cap does not establish equal total compute when proposal/critic/selector/revision overhead differs by condition.

## 4. Benchmark assessment

- families_present: ['arith_compose', 'list_transform', 'token_rewrite']
- dev_holdout_split: True
- deterministic_generation: True
- independent_dev_holdout_instances: By disjoint seed ranges (offset 1000) and deterministic generation; task IDs include family/split/seed.
- meaningful_headroom: Unknown/not calibrated by committed artifact.
- non_trivial_difficulty: Unknown/not calibrated by committed artifact.
- adequate_variation: Structurally varied parameter spaces; empirical variation not calibrated.
- meaningful_differences_between_candidate_strategies: Possible via operator weights/beam/epsilon affecting program ordering/window, but not demonstrated by audited tests.
- accidental_duplicates_or_trivial_equivalence: No obvious duplicate task IDs by construction; no uniqueness audit beyond construction.
- calibration_uses_dev_only: No calibration implemented.
- notes: Draft pilot exists but is untracked and was not used for tuning; it must not be treated as benchmark validation evidence.

## 5. Statistical correctness assessment

- twenty_paired_seeds_supported: Technically supported via --seeds argument, but not frozen/defaulted to 20.
- pairing_implemented: True
- primary_metric: holdout_solved_per_100_evals (holdout_eval.solved_per_100_evals)
- confidence_intervals: Bootstrap percentile CI via algolab.statistics.analyze/bootstrap_ci; deterministic seed passed.
- multiple_comparison_correction: BH-FDR applied per hypothesis across 3 family p-values (separately per hypothesis).
- effect_size: Cohen's d from analyze(); reported.
- minimum_practically_meaningful_improvement_enforced: False
- pass_fail_inconclusive_distinct: False
- missing_runs_ties_failed_evaluations_handling: False
- power_rationale_defensible: Design document gives rationale; implementation does not enforce/encode it.
- Issues:
  - No INCONCLUSIVE state.
  - No +0.20 solved/100 eval minimum effect gate.
  - No invalid/missing-row policy enforcement.
  - Default bootstrap iterations 2000 (design text states 5000).
  - No eligibility/calibration exclusion logic.

## 6. Testing

- Full suite command: `cd implementation/algolab && PYTHONPATH=src python3 -m pytest -q --tb=no`
- Exit status: **1**
- Result: **490 passed, 5 failed, 1 skipped, 16 warnings** (356.15s (0:05:56))
- Failing tests:
  - `tests/test_cli_execution.py::test_full_cli_workflow`
  - `tests/test_cli_execution.py::test_cli_cancel_and_recovery`
  - `tests/test_cli_execution.py::test_worker_is_deterministic_across_cli_invocations`
  - `tests/test_workloads.py::test_script_is_deterministic_per_seed`
  - `tests/test_workloads.py::test_script_multimetric_and_pass_fail`
- Protocol 245 tests: `cd implementation/algolab && PYTHONPATH=src python3 -m pytest -q tests/test_collab_protocol245.py --tb=no` => **9 passed**
- Protocol 246 tests: `cd implementation/algolab && PYTHONPATH=src python3 -m pytest -q tests/test_collab_protocol246.py --tb=no` => **3 passed**
- Regression note: 5 full-suite failures observed; all are outside files changed by Protocol 246 commits (changed: collab_p246/*, tests/test_collab_protocol246.py, cli/main.py). Causality not fully isolated in this audit, but no evidence they are caused by Protocol 246 changes.

## 7. Confirmed defects

- **D1 (high, statistics/gating)**: Analysis returns only PASS/FAIL; design requires PASS/FAIL/INCONCLUSIVE (including insufficient eligible families, integrity failure, wide CI around meaningful threshold). Evidence: collab_p246/analysis.py sets gate PASS/FAIL only; no INCONCLUSIVE path or minimum meaningful effect.
- **D2 (high, experiment preconditions)**: Dev-only calibration gate required by design is not implemented. Evidence: No calibration function/CLI/artifact in collab_p246; design section 4.4 mandates calibration before full run.
- **D3 (high, provenance/freeze)**: Manifest does not pin code revision/commit hash and defaults are not the preregistered 20-seed frozen execution config. Evidence: runner.py manifest includes protocol/version/seeds/budgets but no git commit/code revision; DEFAULT_TRIAL_SEEDS=[101,103,107,109,113].
- **D4 (medium, verifier completeness)**: Bundle verifier does not enforce several design invariants (holdout isolation scan, schema validation, holdout_eval_count==1, D3 revision_eval_count<=2, code revision/freeze metadata). Evidence: collab_p246/bundle.py checks files/checksums/log hash/budget counts and non-D3 revision==0 only.
- **D5 (medium, test adequacy)**: Protocol 246 tests do not demonstrate consequential critic behavior (actual rule-triggered reject/revise) or revision-loop execution. Evidence: test_collab_protocol246.py has no assertion that D3 emits revise/reject due to a rule or that a revision is performed; it only checks structural fields/invariants.

## 8. Potential defects / risks

- **P1 (medium, budget fairness)**: Only evaluation-unit budgets are equalized; total compute is not measured/accounted (proposal/critic/selector overhead differs by condition). Evidence: runner counts eval calls only; D0 has no proposer/critic loops, D1 no critic, D2/D3 run critic and D3 may run extra revision logic. Design text says eval budget identical and revision cost paid as evals.
- **P2 (medium, selector semantics)**: D3 selector can accept small positive deltas (<2*MIN_DELTA) when there are no soft fails, which may weaken overfit/noise guard relative to design intent. Evidence: agents.py: after revise path, accepts if delta >= 2*MIN_DELTA and no R5 OR if delta > 0 and not soft; R4 only flags when delta < MIN_DELTA and no solved_rate gain.
- **P3 (medium, analysis completeness)**: Minimum practically meaningful effect (+0.20 solved/100 evals), rule-trigger/consequence rates, dev-holdout gap reporting, invalid/missing-row handling, and 5000 bootstrap default are not implemented. Evidence: analysis.py only computes BH over CI>0/q<=0.05; default bootstrap_iterations=2000 in runner/analysis.
- **P4 (low, benchmark calibration)**: New task families may still have floor/ceiling/headroom issues; no calibration artifact exists. Evidence: No calibration run; draft pilot not used as evidence.
- **P5 (low, verifier rule)**: R2 checks only proposal string for 'holdout'; it does not inspect all agent inputs/outputs or structured fields deeply. Evidence: agents.py R2 uses blob=str(proposal).lower().

## 9. Reproducibility assessment

- deterministic_unit_test: Protocol 246 determinism test passes (same raw_results for same seeds).
- bundle_checksums: Draft pilot includes checksums.sha256; verify_bundle validates checksums/log/budgets.
- code_revision_pinned: False
- frozen_execution_config: False
- full_rerun_performed: False
- assessment: Limited reproducibility signals present (deterministic test, checksums, hash-chained log). Not sufficient for preregistered execution without code-revision pin, frozen seed/config manifest, calibration artifact, and full-suite green baseline disposition.

## 10. Unresolved questions

- Should 'equal total evaluation budgets' be the preregistered fairness claim, or must total compute be equalized/measured including proposer/critic overhead?
- What are the frozen 20 seeds and exact calibration thresholds/eligible-family policy for execution?
- Should minimum practically meaningful effect (+0.20 solved/100 evals) be enforced in code gates or only in analysis report?
- Is a D3 revision/critique-consequence demonstration required in tests before execution?
- Are the 5 full-suite failures pre-existing/environmental, and if so how will they be dispositioned without modifying unrelated code?
- Should bundle verification enforce holdout isolation and schema/manifest freeze fields?

## 11. Exact prerequisites for a valid full experiment

- Freeze execution preregistration (separate from design draft): 20 seeds, families, budgets, rules, min effect, hypotheses, PASS/FAIL/INCONCLUSIVE rules, calibration procedure, and code revision/commit hash.
- Implement and run dev-only calibration gate; record artifact; do not use holdout.
- Add verifier checks for holdout isolation, holdout_eval_count==1, revision pairing/count constraints, manifest/code revision/frozen config, and schema/required fields.
- Add tests proving D3 critic can trigger reject/revise and that revision loop executes and consumes slots; add D2 non-binding counterfactual test.
- Resolve or formally disposition the 5 existing full-suite failures with evidence (without weakening tests).
- Define and document compute-budget claim precisely (eval-budget equality vs total compute equality) and instrument if total compute is claimed.
- Run full preregistered experiment only after independent review approves the corrected prereg; seal bundle and verify independently.

## 12. Final classification

**C. NOT READY — DESIGN OR IMPLEMENTATION REQUIRES REVISION**

Rationale: the implementation captures the core 246 mechanism skeleton (eval-before-critique, D2 non-binding control, D3 binding rules + bounded revision, eval-budget equalization, logs/checksums) but is not yet preregistration-ready due to missing calibration/frozen execution config, incomplete verifier/gating semantics, insufficient consequence-trigger tests, and unresolved full-suite failures.
