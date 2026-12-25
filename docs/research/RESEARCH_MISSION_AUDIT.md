# Research Mission Audit — AlgoLab

- **Audit date:** 2026-12-25
- **Repository:** `NullLabTests/AlgoLab`, branch `main` at baseline commit
  `5a34872` (tracking `origin/main`)
- **Scope:** pre-execution Phase-0 audit for the cross-substrate
  generalization, meta-search and bounded recursive-improvement mission.
- **Mission specification:** `x-eve-p.txt` (local prompt; ignored by git).

This audit distinguishes what exists in the repository from what a mission
prompt or earlier status document claims. Historical evidence bundles are
treated as read-only.

## 1. Current architecture

- **Core storage/governance:** SQLite append-only event store, checksummed
  JSON/JSONL artifact bundles, deterministic manifest/version records,
  budget ledger and fail-closed verification scripts.
- **Search harness:** `src/algolab/search/harness.py` runs paired seeded
  A/B/C policy comparisons against pluggable workloads. Workloads expose a
  `WorkloadView` (`environment_version`, `task_suite_version`,
  `discovery_gate_version`, families, held-out family, operators, costs and
  `run_attempt`).
- **Substrates:**
  - `toy` — deterministic planted-truth toy with noise and a two-replicate
    discovery gate (`workload`/`toy.py`).
  - `hpo` — real KNN micro-HPO on built-in sklearn datasets
    (`workload_hpo.py`). Protocol 236's alpha-margin lever was **missing** at
    baseline and is implemented by this mission.
  - `s2` — second sklearn KNN suite (`workload_s2.py`), designated protocol
    237 by the resolved identity decision.
  - `transform` — typed feature-transform selection (`workload_transform.py`,
    protocol 239).
  - `compose` — closed 585-program composition grammar
    (`workload_compose.py`, protocol 240).
- **Meta-search layer:** `src/algolab/meta_search/` implements content-addressed
  discovery traces, prefix-only replay, frozen versioned policy objects
  (no agent-rewritten source), a four-stage fail-closed promotion gate using
  `algolab.statistics`, and real-workload transfer evaluation.
- **Additional research lines present beyond the original mission brief:**
  protocols 238–246 and an adaptive-skills subsystem are already committed.
  Protocols 245 and 246 have negative/design-only status; the untracked
  `implementation/algolab/experiments/protocol-246-draft-pilot-v1/` is
  pre-existing unrelated work and is preserved untouched.

## 2. Existing working functionality and evidence

All committed bundles below are hash-sealed; `tests/test_artifact_integrity.py`
re-hashes committed artifacts at rest.

| Protocol | What exists | Evidence / scientific status |
|---|---|---|
| 230–234 | Toy knowledge-loop substrate, cost-aware selection, family priors, prior-size dose response, decision-rule format | Positive scoped claims in `docs/STATUS.md`; sealed bundles under `experiments/protocol-23*` |
| 235 | Real KNN micro-HPO bridge at `n=32`, flat costs, paired CV gate `0.005` | Ordering static < B < C ≈ C+ on beta; strict ≥2-family promotion bar **not met**; held-out gamma adaptive recovery recorded (`experiments/protocol-235-v1/`) |
| 236 | Frozen higher-N real-workload specification (`trials=96`, alpha margin `0.0035`, versions `1.2.0`/gate `1.1.0`) | **Not executed** at baseline; alpha-margin lever was missing. Implemented and tested in this mission; no sealed run yet |
| 237 | Frozen S2 second-substrate specification (`trials=32`, all margins `0.005`) | **Not executed**; CLI-reachable as `search-run --workload s2` |
| 238 | QD basin-escape protocol on toy | Archived result: outcome C / UNRESOLVED-POWER at smoke n |
| 239 | Real typed-transform workload | Adaptive/cost-aware arms do not meet ≥2-family bar; bundle reproduced |
| 240 | Real compose workload | Outcome C / no significant policy advantage at closed grammar scope; portable reproduction verified |
| 241 | Meta-search pilot | Negative pilot; 10-credit budget mis-scaled; post-hoc 40-credit diagnostic also negative; no promotion |
| 242 | Corrected meta-search screen | Directionally positive but BH-FDR q=0.0907; no promotion |
| 243 | Confirmatory toy meta-search | `evolved` promoted on toy substrate: Δ=+0.018720 discoveries/credit, 95% CI low +0.010324, p=q=0.0005; held-out Δ=+0.021296; bundle verified |
| 244 | Real-workload transfer of evolved policy | **Not demonstrated**: transform Δ=+0.004045 (CI low −0.003175, q=0.5052), hpo Δ=+0.002500 (CI low 0, q=0.5052); both `REJECTED_PROSPECTIVE`; sealed bundle verified |
| 245 | Collaborative iterative strategy search | Negative: all gates failed; critic non-consequential; reported in `spec/research/PROTOCOL_245_NEGATIVE_RESULT_ANALYSIS.md` |
| 246 | Consequential criticism | Design/draft + implementation audit/remediation; not a sealed confirmatory result; draft pilot directory untracked and preserved |

The meta-search evidence is therefore **strictly scoped**: protocol 243
demonstrates a toy-substrate improvement; protocol 244 records a negative
transfer result on two real workloads. No real-workload promotion, LLM claim,
or recursive self-improvement claim is supported.

## 3. Known limitations and missing implementation at baseline

1. **Protocol-236 blocker (resolved in this mission):** `workload_hpo` shipped
   `1.1.0` / single `0.005` margin / gate `1.0.0`; the driver warned it was
   non-conformant. Fixed by family-keyed margins, metadata/version bumps and
   fail-closed tests; see `docs/quality/protocol-236-implementation-note.md`.
2. **No sealed 236 or 237 execution.** Both remain "implemented but not run"
   (237 already implemented; 236 lever now implemented). Full 236 is roughly
   a 1–1.5 CPU-hour run, so it was not silently shrunk or launched without
   budget; exact command is recorded.
3. **Transfer evaluation lacks raw attempt logs.** Protocol 244 stores
   aggregate stage evaluations, replay diagnostics and a six-attempt trace,
   not every prospective attempt's operator/effect/credits record. This limits
   post-hoc causal analysis of *why* transfer failed.
4. **Historical HPO semantics:** bumping `workload_hpo` to `1.2.0` changes the
   current code's behavior for new HPO runs. Sealed `protocol-235-v1` and the
   HPO half of `protocol-244-v1` remain untouched under their original
   `1.1.0` manifests; re-executing them byte-for-byte requires the historical
   source state or a version-aware replay path.
5. **No benchmark consolidation:** training, validation, held-out and replay
   results are separately stored, but there is no single standardized report
   generator that compares them without conflating evidence classes.
6. **Protocol 246 draft pilot is not evidence.** It predates/parallels the
   design-only audit line; treat it as unrelated work unless separately
   preregistered and promoted.

## 4. Unresolved scientific questions

- **Q1:** Does adaptive search beat frozen commitment when workload changes?
  Protocol 235/236 address this on KNN micro-HPO, but 236 is unexecuted and
  237 is unexecuted.
- **Q2:** Does additional experimental evidence improve policy selection?
  Protocol 236 raises `n` 32→96 with a calibrated alpha margin; answer pending
  execution/control check.
- **Q3:** Does a policy evolved on one substrate transfer without retraining?
  Current answer: **not demonstrated** (protocol 244).
- **Q4:** Can the system detect when a learned strategy is inappropriate and
  select a safer alternative? Only partially probed by adaptive policies and
  the negative 244 result; no confidence-aware fallback is validated.
- **Q5:** Can search-process improvement be measured independently of task
  improvement? Protocol 243 shows a metric-level toy gain; recursive
  improvement (successive policy improvements raising future discovery rate)
  is **not** demonstrated.

## 5. Dependencies and recommended execution order

1. **Protocol 236 execution** — prerequisite implementation now complete; run
   with frozen grid, then run `scripts/check_236_machinery_control.py`. If
   control passes, interpret via preregistered branches; if it fails, void
   comparison and investigate machinery.
2. **Protocol 237 execution** — independent S2 substrate; uses unchanged
   `0.005` margins and `1.0.0` versions. Run only after 236 is handled so CPU
   budget is sequential and evidence classes stay clear.
3. **Causal follow-up to 243 vs 244** — instrument per-attempt transfer logs
   and test diagnostic explanations (sample size, operator distribution,
   cost structure, prior assumptions, workload-family mismatch, policy
   instability) before attempting a new confirmatory policy.
4. **Bounded recursive-improvement design** — use existing versioned policy
   proposals + fail-closed promotion + rollback path; do not modify governance
   rules or claim RSI without independent held-out replication.
5. **Benchmark consolidation** — only reuse existing metrics/bundles; label
   replay/training/validation/held-out/prospective separately.

## 6. Risks of invalidating existing experimental assumptions

- **Changing historical bundles or thresholds** would break checksum and
  preregistration integrity; this mission does not modify any historical
  bundle, spec hypothesis, seed, arm, funnel or promotion criterion.
- **Treating 236 as conformant without implementation** was the immediate
  risk; implemented now, but sealing still requires the registered control to
  pass against 235.
- **Interpreting 243 as real-world capability or 244 as a failure of the
  policy alone** would overreach; 244 is a negative transfer result under one
  budget/design and lacks raw attempt diagnostics.
- **Version drift:** current `hpo` v1.2.0 differs from historical v1.1.0;
  analyses must check the bundle manifest version and not mix them as one
  sample.
- **Changing promotion gates after seeing data** is prohibited; any new
  hypothesis (e.g. context-conditioned meta-policy) requires its own
  preregistered protocol.

## 7. Phase 0 conclusion

The repository already contains a mature, verifiable experimental base and
protocols through 246. The one concrete prerequisite blocking Protocol 236 is
the registered alpha-margin lever plus family-keyed gate/metadata; that is
implemented and tested in this mission. Full 236 and 237 execution remain
pending because they are CPU-hour-scale frozen grids, not smoke experiments.
The meta-search analysis should proceed as a secondary-evidence causal study,
not as a new confirmatory run.
