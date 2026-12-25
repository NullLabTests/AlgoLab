# Protocol 236 — Implementation Note for the Alpha Discovery-Margin Lever

- **Date:** 2026-12-25
- **Protocol spec (frozen, unchanged):**
  `spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md`
- **Status:** registered lever implemented and tested; the full frozen
  `protocol-236-v1` grid was executed on 2026-12-25, but its pre-registered
  machinery-invariant control **failed** (42 beta records differ in 3 adaptive
  arms). The comparison is **void** and the complete run is archived as
  non-evidence at
  `implementation/algolab/experiments/_void/protocol-236-v1-2026-12-25/`.
  No conformant `protocol-236-v1` evidence bundle exists. See
  `docs/quality/protocol-236-control-failure.md`.

## 1. What was missing

The implementation and its tests still encoded the protocol-235 contract:

- `algolab.search.workload_hpo` applied one global
  `DISCOVERY_MARGIN = 0.005` to every family (`alpha`, `beta`, `gamma`);
- `HPO_WORKLOAD_VERSION` / `HPO_TASK_SUITE_VERSION` were `1.1.0` and the
  discovery gate version was `1.0.0`;
- `environment_metadata()` recorded only `discovery_margin_absolute`;
- `scripts/run_protocol_236.py` was explicitly labelled non-conformant and
  set only `trials=96`;
- there was no checker for the pre-registered machinery-invariant control.

## 2. Why it is necessary

Protocol 236's **only** registered lever besides `trials: 32 -> 96` is an
alpha-side discovery-margin recalibration. The frozen rationale (§3) is a
measurement-lattice constant for 5-fold CV on `breast_cancer`:

```
2 * (1/114) / 5 = 0.0035088... -> 0.0035
```

`beta` (wine) and `gamma` (digits-900) must stay at `0.005` to preserve
continuity with protocol 235. The gate semantics are otherwise unchanged:
an attempt is a validated discovery iff **both** replicate, split-matched CV
mean accuracies beat the cached baseline by at least the family's margin, and
the same resolved margin must apply uniformly to every arm (prior, main
comparison and held-out evaluation). Without this lever, running the driver
would seal a manifest labelled `protocol-236-v1` whose behavior did not match
its pre-registration (documented as D-2 in `docs/audits/initial-audit.md`).

## 3. How it is implemented

### Workload contract (`src/algolab/search/workload_hpo.py`)

- Versions bumped exactly as registered:
  `HPO_WORKLOAD_VERSION = "1.2.0"`,
  `HPO_TASK_SUITE_VERSION = "1.2.0"`,
  `DISCOVERY_GATE_VERSION = "1.1.0"`.
- `FAMILY_DISCOVERY_MARGINS = {"alpha": 0.0035, "beta": 0.005,
  "gamma": 0.005}`; `discovery_margin(family)` resolves the table and raises
  `KeyError` (fail-closed) for unknown families.
- `run_attempt(..., threshold=None)` resolves `discovery_margin(family)` when
  no explicit override is supplied. Every harness arm calls `run_attempt`
  without an override, so the family margin applies uniformly. A caller that
  explicitly passes a numeric threshold keeps the pre-existing diagnostic
  override; this is never exercised by the harness or by the protocol driver.
- Effects are rounded to the 6-decimal precision written into artifacts
  **before** applying `>= margin`. This removes IEEE-754 cancellation at the
  exact registered boundary (e.g. `0.9035 - 0.9 < 0.0035` in binary floating
  point) without altering any recorded protocol-235 decision (no historical
  beta/gamma effect lies within 2e-6 of `0.005`).
- `environment_metadata()` now records
  `workload_metadata.family_discovery_margins` plus the unchanged global
  `discovery_margin_absolute` / `promotion_threshold` of `0.005`.

### Harness and artifact propagation (`src/algolab/search/harness.py`)

- `_hpo_view()` takes `discovery_gate_version` from the workload constant
  instead of hard-coding `1.0.0`.
- `freeze_manifest` and `environment.json` therefore record workload/task
  versions `1.2.0`, gate version `1.1.0`, and the per-family margin table;
  the top-level `promotion_threshold` remains `0.005` for manifest continuity
  as required by spec §6.
- No gate can be silently bypassed: discovery flags come exclusively from
  `Attempt.discovery` returned by the workload; the harness does not
  reclassify attempts from `promotion_threshold`.

### Driver and control (`scripts/`)

- `scripts/run_protocol_236.py` is now conformant: the warning was removed
  and its notes record the full registered change set. Its frozen grid remains
  `trials=96`, `episodes=2`, `budget=150`, `prior_attempts=20`,
  `prior_seed=101`, `analysis_seed=11`, `seed_base=7`, `top_k=3`, the ten-arm
  protocol-234 set, and no ablations.
- `scripts/check_236_machinery_control.py` implements the §4 control check:
  after a `protocol-236-v1` run it compares beta main records and gamma
  held-out records for trials 0..31 against the sealed `protocol-235-v1`
  bundle and fails on any record difference.
- `scripts/run_protocol_237.py` pins the frozen Protocol 237 grid (`s2`,
  32 trials, 10 arms, `ablations=()`, all margins 0.005); a new backward-
  compatible `search-run --ablations` flag and `verify_bundle.py`
  reconstruction of manifest `ablations` let no-ablation bundles reproduce
  from their manifest. Those historical artifacts remain unchanged.

### Tests (`tests/test_protocol_236.py`, `tests/test_rules_library.py`)

- Registered constants, version metadata, manifest/environment echo, and
  unknown-family failure.
- Exact boundary behavior at `0.0035` for alpha and `0.005` for beta/gamma;
  just-below-boundary rejection; both-replicate requirement; explicit
  threshold behavior; harness smoke with budget/attempt accounting.
- Existing protocol-235 tests remain focused on determinism, held-out
  isolation, flat costs and artifact generation.

## 4. Contracts affected

- `workload_hpo.run_attempt` default threshold changes from a fixed
  `0.005` to family resolution (`None` default); explicit overrides are still
  accepted.
- HPO version identity changes `1.1.0 -> 1.2.0` and gate version
  `1.0.0 -> 1.1.0` for **new** runs. `protocol-235-v1` remains untouched
  under its sealed `1.1.0` manifest, which explicitly records
  `"workload": "hpo"`; its historical bytes/checksums are unchanged.
- Protocol 244's secondary HPO records remain frozen under version `1.1.0`;
  future HPO runs use `1.2.0`.
- Documentation/status rows that previously said "alpha-margin lever not yet
  implemented" are updated to distinguish *implemented* from *executed*.

## 5. How the pre-registration is preserved

- No hypothesis, arm, seed, budget, metric, multiplicity rule, promotion
  threshold or interpretation branch was changed.
- The alpha margin `0.0035`, beta/gamma margins `0.005`, version bumps and
  global `promotion_threshold = 0.005` are copied directly from spec §3/§6.
- The machinery-invariant control remains a precondition before treating a
  sealed 236 bundle as evidence; failing control voids interpretation.

## 6. Execution status and control outcome

The frozen 96-trial grid was executed on 2026-12-25: 57,640 attempts across
the 10 arms (roughly 80 minutes single-core CPU). The harness completed and
its metadata self-consistency check passed, but the pre-registered
machinery-invariant control FAILED against sealed `protocol-235-v1`:

- control records compared: 14,400 (trials 0..31, beta main + gamma held-out);
- all 4,800 gamma held-out records matched;
- 42 of 4,800 beta records differed, only in `adaptive` (15 records: trials
  3, 16, 26), `adaptive-cost-aware` (9 records: trials 3, 16), and
  `adaptive-cost-aware-family` (18 records: trials 16, 26).

Root cause (detailed in `docs/quality/protocol-236-control-failure.md`):
the policy RNG is shared across the alpha and beta episodes of a trial, and
Python's `betavariate` acceptance-rejection sampling consumes a
parameter-dependent number of RNG draws. Alpha posterior updates caused by the
registered margin change therefore shift the RNG state entering beta,
changing adaptive-arm beta selections. This is deterministic policy/seed-path
coupling, not ML nondeterminism or a workload-gating difference.

Under spec §4/§5 the comparison is **void**. The complete raw run is preserved
unchanged (checksums still verify) at
`implementation/algolab/experiments/_void/protocol-236-v1-2026-12-25/` with
a `VOID.md` marker and `machinery-control.json`. Its `statistics.json` and
`report.md` must not be cited as evidence. The canonical
`experiments/protocol-236-v1/` path is left unused so a future conformant
amendment can occupy it.

The original reproduction commands are retained for audit; a fresh identical
run is expected to reproduce the same control failure and must not be treated
as evidence:

```bash
cd implementation/algolab
.venv/bin/python scripts/run_protocol_236.py --force --db /tmp/algolab-236.sqlite3
.venv/bin/python scripts/check_236_machinery_control.py
```

A future test of the higher-n promotion question must be a fresh
pre-registration/amendment that freezes episode-scoped RNG derivation (or
another explicit stream scheme) and acknowledges that policy trajectories
will differ from 235. The existing Protocol 236 implementation and tests
continue to pin the registered lever itself.
