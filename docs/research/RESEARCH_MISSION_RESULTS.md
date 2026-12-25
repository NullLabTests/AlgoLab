# Research Mission Results — Protocols 236–237 and Meta-Search Generalization

- **Date:** 2026-12-25
- **Repository:** `NullLabTests/AlgoLab`, branch `main`
- **Mission scope:** complete Protocol 236's registered implementation
  prerequisite; audit Protocol 237 and make its frozen grid reproducible;
  analyze Protocol 243 vs 244 transfer; document bounded recursive-improvement
  and meta-search benchmark designs; preserve historical evidence.
- **Bottom line:** the registered alpha-margin lever for Protocol 236 is
  implemented and tested. The full frozen **Protocol 236 grid was executed on
  2026-12-25, but its pre-registered machinery-invariant control failed**
  (cross-episode RNG coupling in 3 adaptive arms; 42 beta records differ).
  That comparison is **void**, its raw run is archived as non-evidence, and
  **no confirmatory claim is drawn from it**. Protocol 237's full frozen
  32-trial grid was then executed and sealed: **H1 was NOT met** (C+ > static
  misses the BH threshold on beta, adjusted p = 0.073), so it is a documented
  **registered negative scoped to S2**, with no promotion claim (H2/H3 pass,
  H4 fails). Existing evidence remains: a promoted toy meta-search policy
  (Protocol 243) that did **not** transfer to two real workloads (Protocol
  244).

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
  - Added optional `search-run --promotion-threshold`, `--producer`, and
    `--notes` flags and forwarded those recorded manifest fields in the
    verifier's reconstructed invocation. Without them, clean-process
    reproduction of `protocol-237-v1` regenerated only those three metadata
    files differently (default threshold `0.15`, producer `algolab`, empty
    notes) while all 47 other checked artifacts, including every raw stream
    and `report.md`, matched. Default CLI behavior remains unchanged.

### Tests and documentation

- New `tests/test_protocol_236.py`: registered constants/versions, family
  margin table, exact alpha boundary (`0.0035`) vs just-below rejection,
  beta/gamma staying at `0.005`, both-replicate gate, explicit threshold
  behavior, unknown-family fail-closed behavior, driver config conformance,
  artifact/environment propagation and budget accounting, harness keyed-gate
  behavior without bypass, and machinery-control checker matching/mismatch.
- New `tests/test_protocol_237.py`: frozen S2 metadata/operator/cost contract,
  driver config conformance, CLI preservation of `ablations=()`, and CLI
  propagation of manifest promotion threshold/producer/notes.
- Updated `tests/test_rules_library.py` for Protocol 236 versions/margins.
- Updated `tests/test_verify_bundle.py` for manifest-ablation and
  provenance-field reconstruction.
- Fixed import ordering in `scripts/run_adaptive_skills_experiment.py` so
  repository-wide ruff lint passes (no behavior change).
- Updated `tests/test_artifact_integrity.py` to include the newly sealed
  `protocol-237-v1` bundle.
- Updated `docs/quality/protocol-236-implementation-note.md`,
  `docs/research/RESEARCH_MISSION_AUDIT.md`,
  `docs/research/META_SEARCH_GENERALIZATION_ANALYSIS.md`,
  `docs/research/RESEARCH_MISSION_RESULTS.md`,
  `docs/research/NEXT_EXPERIMENTS.md`, and added
  `docs/quality/protocol-237-result.md`.
- Updated stale status statements in root `README.md`, `docs/STATUS.md`,
  `spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md` (implementation
  status only; hypotheses/contracts untouched),
  `spec/research/237_SECOND_SUBSTRATE_TRANSFER.md` (execution status only;
  hypotheses/contracts untouched), and
  `docs/quality/protocol-236-conflict.md`.
- `.gitignore` ignores the local mission prompt `x-eve-p.txt`.

## B. What experiments ran

### Protocol 236 execution — completed, control FAILED, comparison VOID

The full frozen 96-trial grid was executed (10 arms, 57,640 attempts,
workload/task versions 1.2.0, gate 1.1.0, alpha margin 0.0035 / beta-gamma
0.005). `scripts/check_236_machinery_control.py` returned `"pass": false`:
all 4,800 held-out-gamma control records and 7 arms' beta records matched
`protocol-235-v1`, but 42 of 4,800 main-beta records differed in `adaptive`
(15 records; trials 3, 16, 26), `adaptive-cost-aware` (9; trials 3, 16), and
`adaptive-cost-aware-family` (18; trials 16, 26).

Root cause: one policy/RNG instance is seeded per trial and shared across the
alpha and beta episodes; Python `betavariate` acceptance-rejection sampling
consumes a posterior-dependent number of RNG values, so alpha posterior
updates from the margin change shift the RNG state entering beta for adaptive
arms. This is deterministic policy/seed-path coupling, not ML nondeterminism.
Under spec §4/§5 the comparison is **void**. The complete run is preserved
unchanged as non-evidence at
`experiments/_void/protocol-236-v1-2026-12-25/` with `VOID.md` and
`machinery-control.json`; see `docs/quality/protocol-236-control-failure.md`.
No `statistics.json` or `report.md` value from this run may be interpreted or
cited. The canonical `experiments/protocol-236-v1/` path remains unused.

### Protocol 237 execution — sealed, H1 NOT met, registered negative

The full frozen 32-trial S2 grid was executed on 2026-12-25 and sealed at
`experiments/protocol-237-v1/`: 19,240 attempts, 1,302.25 measured operator
seconds, all 10 protocol-234 arms, no ablations, all margins 0.005,
workload/task/gate versions 1.0.0. Registered decisions:

| Hypothesis | Result |
|---|---|
| H1 transfer | **NOT met** — alpha passes both comparisons (C+>static adj p = 0.001166; C+>B adj p = 0.001166); beta C+>B passes (adj p = 0.001) but C+>static misses the 0.05 BH threshold (Δ = +0.008750, CI [+0.000625, +0.018125], adjusted p = 0.073463). Held-out gamma directionally persists (C+ 0.031250 > static 0.010104 and > B 0.022917) but does not rescue the failed training-family gate |
| H2 format replication | **PASS** — B-com > B-fam+ on both families (alpha +0.021875 adj p = 0.002999; beta +0.026042 adj p = 0.001555) |
| H3 representation | **PASS** — B-fam > pooled B on beta (+0.040625, CI [+0.031250, +0.048958], adj p = 0.001); alpha tie |
| H4 floor | **FAIL** — on beta `knowledge-informed` (0.005208) is below random (0.021458); all informed arms exceed random on alpha |

Under spec §6, "H1 not met" gives a **documented negative scoped to this
task surface**; no promotion claim is made. The generic `report.md` banner
("H1 supported in this environment: C > B > A", echoed by
`statistics.json.interpretation`) is not the registered per-family rule;
`held-out-statistics.json.claim_readiness` reports `claim_ready: false` with
the failing C+>A component. Exploratory observation only: frozen commitment
posted the best training efficiency (0.056250) but dropped to 0.015625 on
held-out wine while adaptive arms retained top held-out efficiency
(adaptive 0.032604, C+ 0.031250), qualitatively echoing the 235 insurance
pattern without satisfying the registered gate. Full audit:
`docs/quality/protocol-237-result.md`.

Protocol 237's frozen grid was not silently altered: the 2026-12-25 run used a
fresh scratch SQLite database, the exact 32-trial/2-episode/150-credit/prior-20
schedule, seeds 101/11/7, top-k 3, the ten protocol-234 arms, no ablations,
and all margins 0.005 under workload/task/gate versions 1.0.0. The generic
report banner's "H1 supported" wording comes from the harness's pooled
directional helper and must not be cited as the registered hypothesis result;
the sealed `held-out-statistics.json.claim_readiness` and the §6 scoreboard
above control interpretation.

Environment reference for the frozen datasets/estimator (from sealed
`protocol-235-v1/environment.json`): `StandardScaler -> KNeighborsClassifier`
(`n_neighbors=5`), 5-fold stratified CV twice per attempt; HPO datasets
breast_cancer (569×30, 2 classes; alpha), wine (178×13, 3 classes; beta),
digits-900 (900×64, 10 classes; held-out gamma); Python 3.14.4, NumPy 2.5.2,
scikit-learn 1.9.0. Protocol 237 uses `s2`: iris (alpha), digits-300
(`RandomState(0)` subsample; beta), and held-out wine (gamma), same seven KNN
operator knobs and flat 10-credit cost.

To re-ask the higher-n HPO question without the RNG coupling, a fresh
pre-registration/amendment must freeze episode-scoped RNG derivation (or an
explicit per-family stream) and acknowledge that trajectories will differ
from 235. The existing Protocol 236 implementation/tests remain valid; only
this execution is void.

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
3. **No promotion claim follows from the new runs, but Protocol 237 supplies
   a sealed registered negative.** Protocol 236's full run is void due to its
   pre-registered control failure; Protocol 237 completed and sealed but its
   H1 failed on beta C+>static significance (adjusted p = 0.073), so the 235
   ordering was not confirmed on S2. This is scoped evidence, not a
   confirmatory performance claim.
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
- **Cross-substrate (`s2`, Protocol 237): no promotion transfer; registered
  negative.** H1 was not met because beta C+>static missed adjusted p < 0.05;
  H2/H3 passed and H4 failed. Held-out wine showed directional persistence
  for C+ over B/static, but the pre-registered decision branch scopes the
  result as negative to S2.
- **HPO higher-n (Protocol 236): executed but void.** The pre-registered
  machinery control failed via cross-episode RNG coupling, so the higher-n
  comparison is not interpretable. The prior n=32 HPO ordering remains scoped
  and the ≥2-family promotion bar was not met.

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

**No demonstrated promotion generalization to real workloads or across
substrates.** Protocol 243's improvement generalized across fresh seeds and
the toy held-out family; Protocol 244 did not show transfer to either real
workload; Protocol 236's higher-n real HPO execution is void (control
failure); and Protocol 237's second-substrate execution is a sealed
registered negative (H1 not met). Cross-substrate promotion generalization
therefore remains unsupported; exploratory held-out patterns are not
promotion evidence.

## G. What remains unresolved

1. Freeze a fresh Protocol 236 amendment with episode-scoped RNG derivation
   to remove the cross-episode coupling that voided the executed comparison.
   Until then, the powered real-HPO promotion question is open.
2. Protocol 237 is now resolved as a sealed registered negative on S2; do not
   re-interpret or rerun it under the same label. A future third substrate or
   a separately preregistered question (e.g. testing the beta C+>static
   boundary at higher power) would require new registration.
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

- Targeted tests: `pytest tests/test_verify_bundle.py tests/test_protocol_237.py
  tests/test_search.py tests/test_artifact_integrity.py -q` — 64 passed
  (including the new manifest provenance-forwarding tests).
- Clean-process reproduction of the sealed bundle:
  `.venv/bin/python scripts/verify_bundle.py experiments/protocol-237-v1
  --out /tmp/protocol-237-reproduction-verification.json` — integrity 50 files
  PASS; re-execution 50 artifacts compared PASS, byte-exact report/streams,
  verdict **REPRODUCED**. The first run matched every result artifact but
  exposed a verifier gap (manifest `promotion_threshold`/`producer`/`notes`
  were not forwarded); the CLI/verifier fix and the passing verdict are
  committed as `reproduction-verification.json`.
- Lint: `.venv/bin/python -m ruff check src tests scripts` — all checks passed.
- Types: `.venv/bin/python -m mypy src/algolab` — success (99 source files).
- Full suite: `.venv/bin/python -m pytest -q` — exit 0, passed (warnings only).
- Previously sealed historical bundles are untouched; `protocol-237-v1/` is
  newly sealed with its checksums and reproduction verdict. The pre-existing
  untracked `protocol-246-draft-pilot-v1/` directory was preserved untouched.

## I. Recommended next mission

Preregister and freeze a Protocol 236 amendment with episode-scoped RNG
isolation, then rerun at the same full frozen 96-trial grid and verify a new
machinery-invariant control. The completed 2026-12-25 run is void and must not
be reinterpreted. Protocol 237 is sealed as a registered negative on S2 (H1
not met); do not rerun it as confirmatory. Any further substrate or diagnostic
work should be separately preregistered, using instrumented transfer
diagnostics before new policy tuning.
