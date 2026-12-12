# PROTOCOL 246 — Remediation Report (Audit-Driven)

- Date (UTC): 2026-12-12
- Scope: remediation only. **No full 20-seed experiment run. No draft pilot promoted. No Protocol 245/historical bundles modified.**
- Design: `96c8400` | Implementation: `ef466e9` | Independent audit: `1156f85`
- Draft pilot preserved and checksum-verified: `True` / `True`

## Overall status

**NOT READY FOR PREREGISTERED EXECUTION** (improved, but blocking items remain).

Core blocking code/test/reporting gaps were partially addressed (stats gate semantics, calibration command/artifact, verifier hardening, consequence tests, code-revision pin, resource counters, execution-prereg draft). Remaining blockers: no executed dev-only calibration artifact for the frozen execution config, no independently reviewed/approved frozen execution prereg with pinned commit hash for the run, no full preregistered 20-seed run, full-suite still has 25 ResourceWarning warnings and prior 5 failures were environment-caused by missing PYTHONPATH in test subprocesses (now pass under PYTHONPATH=src) but should be made robust in tests; evaluation-budget equality is enforced but total compute equality is not claimed/measured as equal.

## Finding dispositions

### D1 — PARTIALLY_RESOLVED
- Original: Analysis returns only PASS/FAIL; no INCONCLUSIVE/min practical effect/invalid handling
- Changes:
  - collab_p246/analysis.py: added PASS/FAIL/INCONCLUSIVE, MIN_PRACTICAL_DELTA=0.20, bootstrap default 5000, missing/misaligned/invalid-row fail-closed handling, gate reason fields, paired seed alignment checks
- Tests:
  - `tests/test_collab_protocol246.py::test_protocol246_analysis_gates_inconclusive_and_min_effect`
- Remaining: Need independent review of gate semantics and execution prereg freeze; no full-run statistical report produced.

### D2 — PARTIALLY_RESOLVED
- Original: Dev-only calibration gate missing
- Changes:
  - collab_p246/calibration.py added; CLI collab-p246-calibrate added; execution prereg draft requires calibration
- Tests:
  - `tests/test_collab_protocol246.py::test_protocol246_calibration_dev_only`
- Remaining: Calibration artifact not executed/frozen for approved execution config; verifier does not yet require calibration artifact presence for run bundles.

### D3 — PARTIALLY_RESOLVED
- Original: Manifest missing code revision pin and frozen 20-seed execution config
- Changes:
  - runner.py adds code_revision (_git_commit), min_practical_delta/bootstrap_iterations in manifest; EXECUTION_PREREG_SEEDS list added; spec/research/246_EXECUTION_PREREGISTRATION_DRAFT.json added
- Tests:
  - `bundle verify checks code_revision presence; existing determinism/budget tests still pass`
- Remaining: Execution prereg is draft/unapproved and code_revision_required placeholder must be pinned to actual run commit; 20-seed freeze not yet approved.

### D4 — PARTIALLY_RESOLVED
- Original: Verifier incomplete
- Changes:
  - collab_p246/bundle.py now fail-closed for missing manifest fields/code_revision/protocol_id mismatch, holdout leak scan in non-holdout log records, row coverage vs manifest, duplicate/missing/extra rows, holdout split/budget checks, revision count sanity
- Tests:
  - `existing bundle verify used in determinism test; manual smoke verify passed`
- Remaining: No schema JSON validation, no calibration artifact checksum linkage check, no explicit holdout_eval_count==1 field check beyond row structure, no statistical-report consistency checks.

### D5 — PARTIALLY_RESOLVED
- Original: Tests do not demonstrate consequential critic behavior/revision
- Changes:
  - Added constructed deterministic tests for D2 non-binding vs D3 binding hard-fail reject, D3 revise on soft fail R4, reject on R3, R7 repeat detection
- Tests:
  - `tests/test_collab_protocol246.py::test_protocol246_d2_non_binding_d3_binding_constructed`
  - `tests/test_collab_protocol246.py::test_protocol246_critic_rules_and_revision_request_constructed`
- Remaining: No end-to-end runner test forcing actual D3 revision execution path in a real run; proposer/critic interaction under revision path not yet integration-tested.

### P1 — PARTIALLY_RESOLVED
- Original: Eval budgets equalized but total compute not measured/accounted; may be misclaimed
- Changes:
  - runner records resource_counters per row (proposal/critique/selector/revision/holdout calls; wall_clock_seconds recorded as null in deterministic artifact) and manifest notes eval-budget equality only; amendment documents limitation
- Tests:
  - `existing tests pass; counters present in row schema by construction`
- Remaining: Wall-clock excluded from deterministic artifacts and not independently validated; no CPU-time/RSS measurement; cannot claim equal total compute.

### P2 — NOT_RESOLVED
- Original: Selector may accept small positive deltas when no soft fails
- Changes:
  - (none)
- Tests:
  - `(none)`
- Remaining: Current selector still accepts delta>0 with no soft fails; may conflict with min practical effect intent. Needs design decision (amendment) + code/test update.

### P3 — PARTIALLY_RESOLVED
- Original: Analysis missing min effect/inconclusive/missing handling/bootstrap 5000
- Changes:
  - analysis.py updated as in D1; runner passes min_practical_delta/bootstrap defaults
- Tests:
  - `test_protocol246_analysis_gates_inconclusive_and_min_effect`
- Remaining: No rule-trigger/consequence-rate/dev-holdout gap report; no invalid-row report in bundle outputs beyond analysis invalid_rows.

### P4 — PARTIALLY_RESOLVED
- Original: Benchmark headroom/calibration unproven
- Changes:
  - calibration module/CLI added
- Tests:
  - `test_protocol246_calibration_dev_only`
- Remaining: No executed calibration artifact reviewed; family eligibility still unknown for frozen execution config.

### P5 — PARTIALLY_RESOLVED
- Original: R2 holdout check only scans proposal string
- Changes:
  - R2 evidence ref added; bundle verifier scans logs for holdout leaks in non-holdout records; tests/checks remain
- Tests:
  - `test_protocol246_holdout_not_in_dev_evals`
- Remaining: R2 is still lexical; no deep schema-level enforcement across all inputs.

## Tests run

- protocol_245: `cd implementation/algolab && PYTHONPATH=$(pwd)/src python3 -m pytest -q tests/test_collab_protocol245.py --tb=no` => exit 0, 9 passed, 0 failed, 0 skipped
- protocol_246: `cd implementation/algolab && PYTHONPATH=$(pwd)/src python3 -m pytest -q tests/test_collab_protocol246.py --tb=no` => exit 0, 7 passed, 0 failed, 0 skipped
- cli_workloads_targeted: `cd implementation/algolab && PYTHONPATH=$(pwd)/src python3 -m pytest -q tests/test_cli_execution.py::test_full_cli_workflow tests/test_cli_execution.py::test_cli_cancel_and_recovery tests/test_cli_execution.py::test_worker_is_deterministic_across_cli_invocations tests/test_workloads.py::test_script_is_deterministic_per_seed tests/test_workloads.py::test_script_multimetric_and_pass_fail --tb=no` => exit 0, 5 passed, 0 failed, 0 skipped (These 5 previously failed in audit when run without PYTHONPATH=src; failures reproduced as environment/import-path (ModuleNotFoundError: algolab). Not caused by Protocol 246.)
- full_suite: `cd implementation/algolab && PYTHONPATH=$(pwd)/src python3 -m pytest --tb=no` => exit 0, 499 passed, 0 failed, 1 skipped, 25 warnings, 387.95s (0:06:27)

## Environment finding (audit failures)

- The 5 previously reported failures were reproduced as import-path/environment failures when tests subprocesses used `python -m algolab.cli` / script execution without `PYTHONPATH=src` (`ModuleNotFoundError: No module named 'algolab'`).
- Under `PYTHONPATH=$(pwd)/src` the same 5 tests pass, and the full suite passes (499 passed, 1 skipped, 25 warnings). No unrelated code was changed to force green.

## Versioned design amendments / artifacts

- `spec/research/246_CONSEQUENTIAL_CRITICISM_AMENDMENT_A.md` (pre-execution amendment draft; preserves original design)
- `spec/research/246_EXECUTION_PREREGISTRATION_DRAFT.json` (draft only, not approved/executed; includes 20-seed freeze template)

## Remaining blockers before any preregistered full run

- Approve/freeze execution preregistration with pinned code revision and 20 seeds (draft only).
- Run and review dev-only calibration artifact for frozen config; handle any ineligible family via documented prereg decision (no holdout).
- Resolve selector/min-effect semantic mismatch (P2) with versioned amendment + tests.
- Add integration test proving D3 revision path executes end-to-end and is reconstructable from logs.
- Strengthen verifier for calibration linkage, schema validation, and analysis consistency.
- Obtain independent review after these fixes before any full 20-seed preregistered run.

## Safety / integrity statement

- No full 20-seed Protocol 246 experiment was run.
- Draft pilot `implementation/algolab/experiments/protocol-246-draft-pilot-v1/` was preserved and checksum-verified; not promoted or used as evidence.
- Protocol 245 and historical bundles were not modified.
