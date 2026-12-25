# VOID — not evidence, do not cite

This directory preserves the complete 2026-12-25 execution of the frozen
`protocol-236-v1` grid. The run physically completed and its harness
self-consistency check (`reproducibility.json`) passed, but the
**pre-registered machinery-invariant control FAILED**. Under
`spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md` §4/§5 this invalidates
the comparison: the run is **void and must not be interpreted or cited as a
result**. No `statistics.json` / `report.md` number in this directory is
confirmatory evidence.

## Control result

Invocation (from `implementation/algolab`):

```bash
.venv/bin/python scripts/check_236_machinery_control.py \
  --bundle experiments/_void/protocol-236-v1-2026-12-25 \
  --reference experiments/protocol-235-v1
```

Exit status: `1` (`pass: false`). Machine-readable output is preserved in
`machinery-control.json` (sidecar, not covered by `checksums.json`).

- `records_compared`: 14,400 control records (trials 0..31).
- 3 reported first-difference problems:
  - `adaptive/beta[45]`
  - `adaptive-cost-aware/beta[57]`
  - `adaptive-cost-aware-family/beta[242]`
- Across the full main-beta control slice, 42 of 4,800 records differ, all in
  those three adaptive arms:
  - `adaptive`: 15 records, trials 3, 16, 26
  - `adaptive-cost-aware`: 9 records, trials 3, 16
  - `adaptive-cost-aware-family`: 18 records, trials 16, 26
- All 4,800 held-out-gamma control records match, and main-beta records for
  the other seven arms match. Alpha differences are expected from the
  registered margin lever.

## Root cause

Each trial uses one policy seeded per `(arm, trial)`, and the same policy
instance/RNG serves both episodes in the fixed rotation `["alpha", "beta"]`.
In the adaptive arms, `select()` draws seven `random.Random.betavariate`
samples per step. Python's Beta/Gamma sampler uses rejection sampling whose
number of underlying RNG draws depends on the posterior parameters. The
registered alpha margin change flips alpha discovery flags, which updates the
alpha Beta posteriors and therefore changes how many RNG draws alpha consumes.
The shared RNG enters beta in a different state, changing later beta operator
selections for the adaptive arms. `adaptive-cost-aware-family` is affected by
the same shared-RNG path even though its beta posterior is initialized from
the family snapshot. Held-out gamma is run in a separate loop with a fresh
policy and only gamma episodes, so it is unaffected.

This is a policy/harness seed-path coupling, not an ML nondeterminism or a
gating-rule change. Full analysis: `docs/quality/protocol-236-control-failure.md`.

## Integrity and status

- The original artifact bytes and `checksums.json` are unchanged; all 50
  recorded SHA-256 digests still verify. `VOID.md` and
  `machinery-control.json` are archive sidecars outside the checksum manifest.
- `reproducibility.json` records only internal harness metadata
  self-consistency; its `"reproducible": true` is **not** the machinery control
  and does not make this run evidence. Its recorded absolute paths point to
  the original canonical location before this directory was moved here.
- The canonical `experiments/protocol-236-v1/` path is intentionally left
  empty so a future conformant protocol/amendment can use it. Do not patch or
  re-label this run as a pass.
