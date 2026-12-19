# Adaptive Skills v1 — Independent Audit and Remediation

- **Date:** 2026-12-19
- **Scope:** `algolab.adaptive_skills`, held-out evaluation bundle
  `experiments/adaptive-skills-v1/`, tests, driver script and docs.
- **Audit type:** independent read-only review by a separate audit subagent,
  followed by remediation and re-verification.
- **Final verdict:** **PASS WITH RESIDUAL LIMITATIONS** (no blocking findings).

## Original independent audit

The independent reviewer audited the package, tests, generated bundle, docs and
driver without modifying repository files. The initial verdict was
**PASS WITH FINDINGS** with **no blocking findings**: committed bundle
checksums, hash chains, lifecycle reconstruction, trust boundaries, budgets,
leakage checks, deterministic reproduction and reported numbers were verified
correct. The reviewer also reproduced four latent major findings, eight minor
findings and three nits. Those findings and their remediation are recorded
below.

## Findings and remediation

| ID | Finding | Status / remediation |
| --- | --- | --- |
| M1 | Validation-split disjointness was label/string-based; dev tasks could be relabeled as validation. | **Fixed.** Validation now structurally rejects frozen dev/holdout task IDs and seeds, duplicates, family mismatches, suspicious labels, and tasks whose IDs appear in generation content. Tests cover dev-task reuse, duplicate tasks and malformed records. |
| M2 | Extraction holdout check missed nested task IDs/seeds and opaque holdout identifiers. | **Fixed.** Recursive scan rejects any nested `holdout` key/value, frozen holdout task IDs and frozen holdout seeds. Adversarial extraction tests added. |
| M3 | Composition flattening double-counted guards (visible as inflated `guards_applied`) and would double-count nested composed weights. | **Fixed.** Composed implementation provenance now flattens to leaf implementations; engine deduplicates repeated component revisions and guards while still enforcing recursion depth. Bundle regenerated: composed arith `guards_applied=1`, matching no-composition. Nested composition/dedup/node-limit tests added. |
| M4 | Negative-knowledge validation tautologically claimed prevention for guards with no engine effect (reuse guard). | **Fixed.** Negative validation now runs the actual guard-only engine probe and requires measured `prevented_attempts > 0` with zero evals. Naive-enumeration guard validates (24 prevented); reuse guard measures zero prevention and is **REJECTED** (`prevention_available`). Bundle regenerated accordingly. |
| m1 | Retrieval `combined` always empty; `applicability.features` ignored. | **Fixed.** Retrieval checks required feature values, records `combined` for multi-skill/composed selections, and records rejected non-chosen versions. Tests added. |
| m2 | Bundle audit accepted re-checksummed inconsistent summaries/analysis and duplicate rows; created missing store dirs. | **Fixed.** Audit is read-only and cross-checks row uniqueness/completeness, per-task eval sums, summary means, paired comparison aggregates and validation-rate against raw/skills data. Tests cover re-checksummed analysis tamper, duplicate/missing rows, missing store side-effect check. |
| m3 | Validation record status could contradict tests; invalid records could leave skill in VALIDATING. | **Fixed.** `validation.status` must match test outcomes; records are schema-validated before lifecycle transition. Tests added. |
| m4 | Schema strictness gaps (composed/technique implementation kinds, negative evidence refs types, unknown fields). | **Fixed.** Strict top-level fields, negative evidence ref string validation, and skill-kind/implementation-kind consistency enforced. |
| m5 | Trial seeds are deterministic labels, not stochastic seeds. | **Disclosed.** Manifest and analysis explicitly state trial seeds are deterministic repeated-run labels and no seed variance is claimed. |
| m6 | Adversarial test gaps for M1–M4 and audit tampering. | **Fixed.** Test suite expanded to 18 tests covering those gaps. |
| m7 | Broken audit-report doc link and stale negative-guard wording. | **Fixed.** This report exists; architecture and ADR updated to match corrected validation and bundle metrics. |
| n1 | `SkillStore.verify` did not re-check lifecycle semantics. | **Partially addressed.** Record/test consistency is enforced at write time; hash-chain/revision integrity verified. Residual risk noted below. |
| n2 | Latest-only retrieval hid older validated versions behind newer unvalidated revisions. | **Fixed.** Retrieval chooses newest policy-allowed revision per skill while recording other versions as considered/rejected. |
| n3 | Manifest assertion about untouched pilot was self-asserted; zero bootstrap iterations crashed. | **Partially addressed.** Bootstrap iterations validated `>=1`; repository hygiene verified via git status. Self-asserted manifest field remains informational only. |

## Re-verification after remediation

- `PYTHONPATH=src .venv/bin/python -m pytest tests/test_adaptive_skills_unit.py tests/test_adaptive_skills_evaluation.py -q` → **18 passed**.
- Regenerated `experiments/adaptive-skills-v1/` with fixed timestamp:
  `validate_evidence_bundle` returned `ok=True`, no checksum/store/budget/trust/
  leakage/derived-artifact errors.
- Headline retained metrics after remediation: BASELINE 7.333, ADAPTIVE 15.333,
  SUCCESS_ONLY 15.333, FAILURE_ONLY 6.333, BOTH_NO_COMPOSITION 15.333,
  ALL_PROPOSED (untrusted) 14.000; validation rate 7 VALIDATED / 3 REJECTED /
  2 PROPOSED of 12 latest skills; composed arith `guards_applied=1`.
- Determinism re-checked by reproducing identical `checksums.sha256` with the
  fixed timestamp.
- Protocol-246 source/protocol/bundles and the untracked pilot directory were
  not modified.

## Residual risks and limitations (honest)

1. Structural split protection relies on the frozen Protocol-246 task suite and
   its seed/task-ID ranges; a new substrate must supply equivalent typed split
   provenance rather than ad-hoc labels.
2. Bundle audit is self-contained: checksums and invariants detect accidental
   or naive tampering, but an adversary who rewrites all artifacts consistently
   can still forge a self-consistent bundle. External anchoring/signing is
   outside v1 scope.
3. `SkillStore.verify` checks hash chains and revision checksums but does not
   independently replay every lifecycle transition invariant; write paths and
   validation-record consistency enforce them.
4. The evaluation substrate is three frozen synthetic families (72 holdout
   tasks) with deterministic trial labels; bootstrap intervals are descriptive
   paired-task resamples, not population inference.
5. Equal per-task eval budgets are enforced, but `skill_ops` differs greatly for
   arith constraint search (18,308 vs 24 evals); total compute is not equalized.
6. The reuse negative guard has no engine behavior and is rejected; negative
   knowledge demonstrates prevention only for the naive-enumeration guard in the
   failure-only arith arm. Composition adds provenance/packaging but no
   incremental holdout gain in v1.
7. List/token feature-priority skills show modest gains with intervals spanning
   zero and 6 task-level regressions; gains are dominated by arith constraint
   search.

## Recommended next research phase

1. Move to a second independent task substrate with typed split provenance and
   richer control-flow diversity.
2. Add a true multi-episode repeated-mistake benchmark where negative knowledge
   has measurable engine behavior (rather than a vacuous guard).
3. Implement genuinely interacting composition (not only flattened independent
   strategies) with cost-aware selection/retirement policies for regressing
   skills.
4. Add external bundle anchoring or signing if tamper evidence must withstand
   consistent rewrite attacks; complete lifecycle semantic replay in `verify`.
