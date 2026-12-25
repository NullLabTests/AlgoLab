# Research Mission Results — Protocols 236–237 and Meta-Search Generalization

- **Date:** 2026-12-25
- **Repository:** `NullLabTests/AlgoLab`, branch `main`
- **Mission scope:** complete Protocol 236's registered implementation
  prerequisite; audit Protocol 237 and make its frozen grid reproducible;
  analyze Protocol 243 vs 244 transfer; document bounded recursive-improvement
  and meta-search benchmark designs; preserve historical evidence.
- **Bottom line:** the registered alpha-margin lever for Protocol 236 is now
  implemented and tested, and Protocol 237 has an exact frozen-grid driver.
  **Neither Protocol 236 nor Protocol 237 was executed**, so no new
  confirmatory result is claimed. Existing evidence remains: a promoted toy
  meta-search policy (Protocol 243) that did **not** transfer to two real
  workloads (Protocol 244).

## A. What changed

### Implementation (Protocol 236 registered lever)

- `implementation/algolab/src/algolab/search/workload_hpo.py`
  - `HPO_WORKLOAD_VERSION` / `HPO_TASK_SUITE_VERSION` bumped `1.1.0 -> 1.2.0`;
    `DISCOVERY_GATE_VERSION` `1.0.0 -> 1.1.0`.
  - Added `FAMILY_DISCOVERY_MARGINS = {"alpha": 0.0035, "beta": 0.005,
    "gamma": 0.005}` and fail-closed `discovery_margin(family)`.
  - `run_attempt(..., threshold=None)` resolves the family margin when no
    explicit diagnostic threshold is supplied; both replicate effects must
    clear it. Effects are rounded to the 6-decimal artifact precision before
    the `>=` comparison to remove binary-float cancellation at the exact
    registered boundary, while `mean_effect` remains the mean of raw effects.
  - `environment_metadata()` records the per-family margin table under
    `workload_metadata.family_discovery_margins`; global
    `DISCOVERY_MARGIN` / `promotion_threshold` stay `0.005` as registered.
- `implementation/algolab/src/algolab/search/harness.py`
  - `_hpo_view()` uses the workload's `DISCOVERY_GATE_VERSION` instead of a
    hard-coded `1.0.0`; added `DEFAULT_ABLATIONS` shared by config and CLI.
- `implementation/algolab/scripts/run_protocol_236.py`
  - Removed the non-conformant warning; the driver now seals the exact frozen
    grid (`trials=96`, alpha margin via the workload, 10 arms, no ablations).
- `implementation/algolab/scripts/check_236_machinery_control.py`
  - New checker for the pre-registered control: candidate Protocol 236
    trials 0..31 beta main and gamma held-out records must byte-match the
    sealed `protocol-235-v1` records.
- `implementation/algolab/scripts/run_protocol_237.py`
  - New exact-grid driver for Protocol 237 (`s2`, `trials=32`, episodes 2,
    budget 150, prior 20, seeds 101/11/7, top-k 3, 10 arms, `ablations=()`).
  - Motivation: the generic `search-run` CLI defaults (episodes 10, prior 60,
    4 default arms, two default ablations) did not match the frozen 237 grid
    and had no way to disable ablations. Leaving this unaddressed would have
    made a CLI-sealed run non-conformant or non-reproducible.
- `implementation/algolab/src/algolab/cli/main.py` and
  `implementation/algolab/scripts/verify_bundle.py`
  - Added optional `search-run --ablations` (empty string disables ablations)
    and made `verify_bundle` reconstruct the manifest's recorded `ablations`
    rather than relying on CLI defaults. This lets sealed `ablations=()`
    bundles (including 236/237) reproduce from their manifest. No historical
    artifact bytes were changed.

### Tests and documentation

- New `tests/test_protocol_236.py`: registered constants/versions, family
  margin table, exact alpha boundary (`0.0035`) vs just-below rejection,
  beta/gamma staying at `0.005`, both-replicate gate, explicit threshold
  behavior, unknown-family fail-closed behavior, driver config conformance,
  artifact/environment propagation and budget accounting, harness keyed-gate
  behavior without bypass, and machinery-control checker matching/mismatch.
- New `tests/test_protocol_237.py`: frozen S2 metadata/operator/cost contract,
  driver config conformance, CLI preservation of `ablations=()`.
- Updated `tests/test_rules_library.py` for Protocol 236 versions/margins.
- Updated `tests/test_verify_bundle.py` for manifest-ablation reconstruction.
- Updated `docs/quality/protocol-236-implementation-note.md`,
  `docs/research/RESEARCH_MISSION_AUDIT.md`,
  `docs/research/META_SEARCH_GENERALIZATION_ANALYSIS.md`,
  `docs/research/RESEARCH_MISSION_RESULTS.md`,
  `docs/research/NEXT_EXPERIMENTS.md`.
- Updated stale status statements in root `README.md`, `docs/STATUS.md`,
  `spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md` (implementation
  status only; hypotheses/contracts untouched), and
  `docs/quality/protocol-236-conflict.md`.
- `.gitignore` ignores the local mission prompt `x-eve-p.txt`.

## B. What experiments ran

### New confirmatory experiments: none

No `protocol-236-v1` or `protocol-237-v1` bundle was sealed in this mission.
The mission explicitly forbids silently reducing the registered sample size;
both remaining runs are CPU-hour-scale grids on the frozen specification:

| Protocol | Grid | Frozen seeds/config | Attempt estimate | Historical timing basis | Estimated CPU wall time |
|---|---|---|---|---|---|
| 236 | `hpo`, trials 96, episodes 2, budget 150, prior 20/family, 10 arms, no ablations | `seed_base=7`, `prior_seed=101`, `analysis_seed=11`, `top_k=3`; alpha margin 0.0035, beta/gamma 0.005; versions 1.2.0 / gate 1.1.0 | 57,640 attempts | `protocol-235-v1`: 19,240 attempts, 1,792.53 operator seconds at 32 trials | ≈ 5,378 s ≈ **90 min** single-core |
| 237 | `s2` (iris/digits-300/held-out wine), trials 32, episodes 2, budget 150, prior 20/family, 10 arms, no ablations | `seed_base=7`, `prior_seed=101`, `analysis_seed=11`, `top_k=3`; all margins 0.005; versions 1.0.0 / gate 1.0.0 | 19,240 attempts (same shape as 235) | 235 attempt geometry; S2 datasets differ in cost | order **30 min** single-core |

Environment reference for the frozen datasets/estimator (from sealed
`protocol-235-v1/environment.json`): `StandardScaler -> KNeighborsClassifier`
(`n_neighbors=5`), 5-fold stratified CV twice per attempt; HPO datasets
breast_cancer (569×30, 2 classes; alpha), wine (178×13, 3 classes; beta),
digits-900 (900×64, 10 classes; held-out gamma); Python 3.14.4, NumPy 2.5.2,
scikit-learn 1.9.0. Protocol 237 uses `s2`: iris (alpha), digits-300
(`RandomState(0)` subsample; beta), and held-out wine (gamma), same seven KNN
operator knobs and flat 10-credit cost.

Reproducible execution commands (run sequentially when a ~1.5–2 hour CPU
budget is available; never reduce `trials` or change margins):

```bash
cd implementation/algolab
.venv/bin/python scripts/run_protocol_236.py --force --db /tmp/algolab-236.sqlite3
.venv/bin/python scripts/check_236_machinery_control.py
.venv/bin/python scripts/run_protocol_237.py --force --db /tmp/algolab-237.sqlite3
```

Only if the 236 control passes (`"pass": true`) may the sealed 236 bundle be
interpreted through the pre-registered decision branches in spec §5.

### Analysis of existing sealed evidence (no new measurements)

- Protocol 243 toy confirmatory (24 trials/family, 8 episodes, budget 40,
  fresh seeds): evolved mean `0.032261` vs baseline `0.013542`
  discoveries/credit; Δ `+0.018720` (95% CI `+0.010324…+0.027454`, p=q
  `0.0005`, d `1.013`); held-out gamma Δ `+0.021296` (CI low `+0.015046`);
  **PROMOTED on toy substrate only**.
- Protocol 244 real transfer (8 trials/family/workload, 8 episodes, budget
  40, fresh seeds; BH over two workloads):
  - `transform`: baseline `0.002976` vs evolved `0.007021`;
    Δ `+0.004045` (CI low `−0.003175`, p `0.4093`, q `0.5052`); held-out
    Δ `0.000000`; **REJECTED_PROSPECTIVE**.
  - `hpo`: baseline `0.000000` vs evolved `0.002500`; Δ `+0.002500`
    (CI low `0.000000`, p=q `0.5052`); held-out gamma Δ `+0.012500` (CI low
    `0.000000`, p `0.2319`); **REJECTED_PROSPECTIVE**.
- Protocol 235 (32 trials/family, HPO): beta ordering static < B < C ≈ C+
  with q < 0.025; frozen commitment best in-domain but collapsed on held-out
  gamma (k21 discovery 29% → 0%); strict ≥2-family H1 not met; adaptive
  cost-aware had the best held-out point estimate (`0.019167`
  discoveries/credit).

## C. What did we discover

1. **Protocol 236's prerequisite is now real and verifiable.** The registered
   alpha-margin lever is implemented exactly as specified, applies uniformly to
   all arms, fails closed on unknown families, preserves explicit diagnostic
   overrides, and no longer allows a `protocol-236-v1`-labelled bundle to be
   sealed under the old global-only margin behavior.
2. **Protocol 237's CLI path was not conformant by default.** Its frozen grid
   requires `trials=32`, episodes `2`, prior `20`, ten protocol-234 arms and
   `ablations=()`, but the generic CLI supplied different defaults and had no
   ablation control. A dedicated driver and a backward-compatible `--ablations`
   flag now pin the registered grid; the manifest-ablation reconstruction gap
   in `verify_bundle.py` was fixed for future reproducibility.
3. **No new scientific performance claim is available from this session.**
   The only new evidence is implementation/test/control-infrastructure
   evidence, not a sealed experimental result.
4. **The existing meta-search evidence is asymmetric and strictly scoped.**
   The evolved policy improves toy discovery efficiency with a large effect
   and positive held-out toy result, but shows only small positive,
   statistically unresolved point estimates on real `transform`/`hpo`
   workloads. No real-workload promotion is demonstrated.

## D. Did anything generalize?

- **Toy → toy held-out family (Protocol 243): yes, on the synthetic toy
  substrate.** The evolved policy improved held-out gamma by `+0.021296`
  discoveries/credit.
- **Toy → real workloads (Protocol 244): no demonstrated transfer.** Both
  real workloads were rejected prospectively under the unchanged gate.
- **Cross-substrate (`s2`, Protocol 237): not executed.** No transfer claim
  exists.
- **HPO higher-n (Protocol 236): not executed.** The prior n=32 HPO ordering
  remains scoped and the ≥2-family promotion bar was not met.

## E. Did AlgoLab improve its own search process?

- **As an experimental/engineering system:** yes, in a narrow verifiable
  sense — it can now implement, gate, seal and test the registered family-keyed
  discovery margin, and it can reproduce protocols with no ablations from
  their manifests.
- **As measured discovery efficiency:** protocol 243 is evidence that one
  evolved policy improves search efficiency on the toy substrate
  (`+0.018720` discoveries/credit, CI excluding 0). This is a policy-level
  improvement measured on held-out seeds/family.
- **As recursive self-improvement:** **not demonstrated.** There is no
  sealed experiment showing successive policy generations improve the rate of
  further policy improvements, nor that a policy improvement persists across
  generations and independent workloads. And the one real-workload transfer
  test (244) was negative.

## F. Did the improvement itself generalize?

**No demonstrated generalization to real workloads or across substrates.**
Protocol 243's improvement generalized across fresh seeds and the toy
held-out family; Protocol 244 did not show transfer to either real workload.
Protocol 236's higher-n real HPO test and Protocol 237's second substrate are
implemented/ready but unexecuted, so cross-substrate generalization remains
open.

## G. What remains unresolved

1. Run Protocol 236 at the full frozen grid and apply the machinery-invariant
   control against 235. Until then, the powered real-HPO promotion question is
   open.
2. Run Protocol 237 on S2 (all margins 0.005) to test substrate stability.
3. Collect per-attempt logs for real-workload meta-transfer to discriminate
   low-power vs sparse-signal vs policy-prior/cost/horizon failure modes
   (see `META_SEARCH_GENERALIZATION_ANALYSIS.md` and `NEXT_EXPERIMENTS.md`).
4. Design and preregister context-conditioned/robust/confidence-aware policy
   proposals only after diagnostic evidence; none are validated yet.
5. Implement and preregister a bounded recursive-improvement protocol with
   successive generations, rollback and independent confirmation; current
   infrastructure has versioned policy proposals and fail-closed promotion
   pieces, but no iterative improvement loop or regression-rate evidence.

## H. Verification

- Targeted tests: `pytest tests/test_protocol_236.py tests/test_protocol_237.py
  tests/test_verify_bundle.py tests/test_search.py tests/test_rules_library.py
  tests/test_protocol_235.py tests/test_provenance_and_s2.py
  tests/test_artifact_integrity.py -q` — passed.
- Lint: `.venv/bin/python -m ruff check ...` — all checks passed.
- Types: `.venv/bin/python -m mypy src/algolab` — success (99 files).
- Full suite: `.venv/bin/python -m pytest -q` — passed (all tests, no
  failures; warnings only).
- Historical bundles: untouched (`git status` shows no modifications under
  `implementation/algolab/experiments/` except the pre-existing untracked
  `protocol-246-draft-pilot-v1/` directory, which was preserved untouched).

## I. Recommended next mission

Execute the now-conformant **Protocol 236** at its frozen 96-trial grid,
verify `check_236_machinery_control.py` passes against the sealed 235 bundle,
and interpret it strictly through its pre-registered branches. This is the
single highest-value pending experiment because its implementation blocker is
resolved and it directly tests whether the real-workload knowledge-loop
promotion claim survives higher statistical power. If compute permits, run
Protocol 237 immediately afterward, then use instrumented transfer diagnostics
before any new policy tuning.
