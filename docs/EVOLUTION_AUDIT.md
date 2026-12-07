# Evolution Audit (2026-12-07)

## Scope
Audit of AlgoLab at commit `865c6de` (`main`, `origin git@github.com:NullLabTests/AlgoLab.git`) before the distributed/verifiable-evolution work. The working directory supplied by the mission (`/home/illy/AlgoLab`) was a different unrelated repo; the real AlgoLab repository is `/home/illy/AlgoLaB`.

## Method
- Read `README.md`, `MASTER_SPEC.md`, `intent.md`, `docs/STATUS.md`, `docs/audits/initial-audit.md`, protocol specs 230-244, and core source.
- Inspected git history, branch, test suite, CLI, storage schema, execution/queue/worker/recovery, budget ledger, evidence/knowledge/search/meta-search modules.
- Ran `PYTHONPATH=implementation/algolab/src python3 -m pytest -q` from `implementation/algolab` (real package layout).

## Repository / history
- Branch: `main`. Recent commits: 865c6de..cb766e5 (verifier reproduction pinning / portable reproduction reporting).
- History includes M0 contracts, M1 deterministic execution core, knowledge-loop protocols 230-235 and research-line artifacts, meta-search protocols 241-244.
- Existing experiment bundles under `implementation/algolab/experiments/` are historical evidence and were not modified.

## Subsystem inventory

| Subsystem | Path | Status | Notes |
|---|---|---|---|
| Core IDs/models/state/events | `src/algolab/core/` | Working | Typed IDs, Pydantic manifests, fail-closed state machines, event envelope. |
| Manifest validation | `src/algolab/validation/`, `schemas/` | Working | JSON Schema boundary validation for hypothesis/candidate/experiment. |
| SQLite storage + append-only | `src/algolab/storage/db.py`, `event_store.py` | Working | Schema v3; append-only triggers for events/ledger_entries/tasks/evidence/operator_uses; provenance columns immutable. |
| Budget ledger | `src/algolab/control/budget.py` | Working | Grant/reserve/charge/release, idempotency keys, monetary override, partial charge, overrun audit. |
| Run queue/worker/recovery | `src/algolab/execution/` | Working | Atomic claim (BEGIN IMMEDIATE), lease/heartbeat, cancellation, subprocess isolation (`shell=False`), artifact hashing, orphan recovery. |
| Workload adapter | `src/algolab/workloads/` | Working/minimal | `quadratic_optimizer` deterministic adapter; search harness has toy/hpo/s2/transform/compose workloads. |
| Aggregation | `src/algolab/execution/aggregation.py` | Working | Observational aggregation; explicitly refuses discovery declaration. |
| Knowledge/evidence | `src/algolab/knowledge/` | Working/research-line | Evidence records append-only; operator stats; registry. Tied to KL research line. |
| Search/meta-search | `src/algolab/search/`, `src/algolab/meta_search/` | Working/research-line | Pre-registered protocol harnesses, policies, replay, transfer evaluation. |
| CLI | `src/algolab/cli/main.py` | Working | M0/M1 commands + search/meta-search commands. |
| Tests | `implementation/algolab/tests/` | Strong for existing scope | 478 passed, 1 skipped, 20 warnings (sklearn deprecation/resource warning noise) on this machine after env fix. |
| Docs | `README.md`, `docs/`, `spec/` | Good but drift exists | Protocol-236 naming conflict was resolved by docs; some claims are historical/research-line specific. |

## What genuinely works
- Deterministic local experiment execution path (expand -> queue -> worker -> artifacts -> aggregate) with idempotent expansion and budget accounting.
- Append-only audit trail for core mutations and evidence records.
- Artifact manifest hashing and recovery reconciliation.
- Pre-registered research harnesses with checksummed bundles (research line).
- Existing test suite passes locally (`478 passed, 1 skipped`).

## Incomplete / risky / misleading
- No explicit distributed worker registry/submission/verification protocol beyond local DB queue semantics.
- No evidence promotion pipeline with machine-enforced states (`PROPOSED..PROMOTED/REJECTED/SUPERSEDED`).
- No independent verification command that replays a run/result and records a verification decision.
- Resource accounting is credits/cost only; no CPU-seconds/memory/storage/network/energy profile model.
- Worker subprocess env allowed relative `PYTHONPATH`; this broke execution when tests/CLI were launched from repo root with relative PYTHONPATH (fixed in this mission).
- "Distributed compute" is not yet a first-class documented/implemented subsystem; existing queue supports multiple local workers but lacks explicit protocol/docs/demo.
- Research-line naming can confuse milestones vs protocols (already documented in STATUS).

## Preserved historical conclusions (not to be rewritten)
- Protocol 230: C missed >=2-family promotion bar.
- Protocol 231: C+ met promotion bar on toy substrate.
- Protocol 235: strict >=2-family promotion bar NOT met at n=32; adaptation-as-insurance observed.
- Protocol 244: no transfer to real transform/hpo workloads; both REJECTED_PROSPECTIVE.
- Nine discovery-gate passes / zero transferred champions remain historical evidence; no promotion criteria weakened.

## Test coverage assessment
- Covered: IDs/models/state machines, event-store append-only, ledger invariants/partial charge, repositories, expansion, queue claim semantics, worker subprocess lifecycle, recovery, aggregation, artifact integrity, CLI, search harnesses, statistics, meta-search.
- Gaps relevant to this mission: no multi-worker same-experiment integration test framed as distributed protocol; no submission dedup/verification/evidence-package tests; no resource-profile accounting tests; no promotion-state enforcement tests.

## Prioritized implementation plan
1. Preserve existing behavior; keep env fix.
2. Add schema v4 additive tables for worker registry, task submissions, verification records, evidence packages (append-only where appropriate).
3. Implement distributed coordinator/verification/evidence modules with explicit versioned schemas.
4. Add CLI surfaces for workers/tasks/evidence/verification/demo.
5. Add deterministic tests: two workers one experiment, duplicate submission rejection, worker failure/recovery, verification pass/fail, evidence promotion guards.
6. Add docs: architecture current/target, distributed compute, evidence model, resource accounting, security, roadmap, reproducibility, evolution report.
7. Run full test suite and record actual results.
